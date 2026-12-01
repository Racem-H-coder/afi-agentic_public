import json
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path as PathLib
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError

from app.marches import kpis as k
from app.marches.ingest_excel import charger, charger_qualite, db_path, derniere_ingestion, empreinte_donnees
from app.marches.legal.search import lire_article, normaliser
from app.marches import gabarits
from app.marches.intent_router import CRITIQUES
from app.marches.models import DECRET, Alerte, Marche, Message, ResultatRegle, dt, source_decret
from app.marches.rules import avenants, commissions, delais, offres as regles_offres, penalites, preparation, seuils
from app.marches import actions, audit, criticite as crit, synthese, textes
from app.marches.schemas import (ArticleDecret, MessageScenario, Champ, Criticite, DocumentProjet, Echeance, FicheMarche, Kpis, PageAudit, Qualite, Rapprochement,
                                 EtatLLM, RapportAnalyse, ReponseChat, ResultatAction, Role, Scenario, Section, Signalement,
                                 SignalementEnregistre,
                                 Signature, SimulationSeuilReponse, SourceEtiquetee, Transcription, Planification, PlanningAnnuel)

router = APIRouter()
PREFIXE = "/api/marches"


def _donnees():
    try:
        return charger()
    except FileNotFoundError as e:
        raise HTTPException(503, str(e))


def _loc(r: ResultatRegle | None, intention: str, nom: str, **sortie) -> ResultatRegle | None:
    """r.message = {fr, ar, tn} from the quality templates (the French fields stay for compatibility)."""
    if r is not None:
        appel = {"nom": nom, "entrees": r.entrees, "sortie": {**r.model_dump(mode="json"), **sortie}}
        r.message = Message(**gabarits.messages(intention, [appel], date.today()))
        if isinstance(r.resultat, dict) and r.resultat.get("zone_critique_message"):  # French field kept; fr / ar / tn added
            r.resultat["zone_critique_messages"] = {k: seuils.message_zone_critique(k) for k in ("fr", "ar", "tn")}
        textes.localiser_regle(r)
    return r


def _alertes_loc(alertes: list[Alerte], marches: list[Marche], auj: date | None) -> list[Alerte]:
    par_ref = {m.reference: m for m in marches}.get
    for a in alertes:
        sortie = {"nombre": 1, "alertes": [a.model_dump(mode="json")]}
        a.messages = Message(**gabarits.messages("alerte", [{"nom": "alertes", "entrees": {}, "sortie": sortie}],
                                                 auj or date.today(), par_ref))
    return alertes


def _nature_loc(r: ResultatRegle) -> ResultatRegle:
    """resultat.libelles / methodes / confiances = {fr, ar, tn} of the classification; displayed texts of the rule."""
    textes.localiser_regle(r)
    for cle, table in (("methode", textes.METHODES), ("confiance", textes.CONFIANCES)):
        if isinstance(r.resultat, dict) and r.resultat.get(cle) in table:
            r.resultat[cle + "s"] = textes.trois(table[r.resultat[cle]]).model_dump()
    n = r.resultat.get("nature") if isinstance(r.resultat, dict) else None
    if n:
        r.resultat["libelles"] = {"fr": seuils.LIBELLES[n], "ar": gabarits.charger("ar")["libelles"][n],
                                  "tn": gabarits.charger("derja_ar")["libelles"][n]}
    return r


def _marche(ref: str) -> Marche:
    m = next((m for m in _donnees()[1] if m.reference == ref), None)
    if m is None:
        raise HTTPException(404, f"marché {ref} introuvable")
    return m


@router.get("", response_model=list[Marche])
def lister_marches():
    return _donnees()[1]


@router.get("/alertes", response_model=list[Alerte])
def lister_alertes(aujourdhui: date | None = None):
    plan, marches = _donnees()
    return _alertes_loc(k.toutes_alertes(plan, marches, aujourdhui), marches, aujourdhui)


@router.get("/kpis", response_model=Kpis)
def indicateurs(aujourdhui: date | None = None):
    d = k.kpis(*_donnees(), aujourdhui)
    d["ingeree_le"] = derniere_ingestion()
    for code, ind in d["indicateurs"].items():  # texts fr / ar / tn next to the French fields
        lib, defi = textes.INDICATEURS[code]
        ind["libelles"] = {"fr": ind["libelle"], **lib}
        ind["definitions"] = {"fr": ind["definition"], **defi}
        ind["formules"] = textes.traduire_formule(ind["formule"])
        ind["sources"] = textes.traduire_source(ind["source"])
    d["taux_infructuosite"]["formules"] = textes.traduire_formule(d["taux_infructuosite"]["formule"])
    for r in d["retards_lancement"]:
        r["formules"] = textes.traduire_formule(r["formule"])
    return d


def _criticite_complete(r: ResultatRegle, marches: list[Marche], auj: date) -> ResultatRegle:
    """Adds the localised labels and the text (fr / ar / tn) to the result of crit.criticite_marches."""
    appel = {"nom": "criticite_marches", "entrees": r.entrees, "sortie": r.model_dump(mode="json")}
    r.message = Message(**gabarits.messages("criticite_marches", [appel], auj, {m.reference: m for m in marches}.get))
    for x in r.resultat["classement"]:
        for c in x["criteres"]:
            c["libelle"] = crit.libelles(c["code"])
    for p in r.resultat["ponderations"]:
        p["libelle"] = crit.libelles(p["code"])
    return r


@router.get("/criticite", response_model=Criticite)
def marches_critiques(aujourdhui: date | None = None, limite: int = Query(5, ge=1, le=50)):
    """Marchés les plus critiques : score transparent (somme de points de critères, pondérations [Indicatif] à valider
    par l'AFI), détail par critère. Mêmes données et même score que le chat et la synthèse DG."""
    auj = aujourdhui or date.today()
    plan, marches = _donnees()
    r = _criticite_complete(crit.criticite_marches(plan, marches, auj, limite), marches, auj)
    return Criticite(**r.resultat, formule=r.formule, etiquette=r.etiquette, source=r.source, message=r.message)


LANGUES_PLAN = {"fr": "fr", "ar": "ar", "tn": "derja_ar", "en": "en"}


class DemandePlanification(BaseModel):
    objet: str = Field(min_length=3, examples=["Travaux d'aménagement de la zone industrielle"])
    nature: Literal["travaux", "tic", "fournitures_services", "etudes"] | None = Field(
        None, description="Sinon classée d'après l'objet (classifieur, jamais le LLM)")
    montant_estime_ttc: float = Field(gt=0, description="Valeur estimée en DT (les seuils s'apprécient TTC)")
    ttc: bool | None = Field(None, description="true : montant TTC confirmé ; sinon réserve affichée")
    duree_preparation_mois: int | None = Field(None, ge=0, le=24, description="Défaut : config.yaml (4 mois) [Interne AFI]")
    mois_souhaite: str | None = Field(None, pattern=r"^(\d{4}-\d{1,2}|\d{1,2})$", description="AAAA-MM ou numéro du mois")
    langue: Literal["fr", "ar", "tn", "en"] = "fr"


@router.post("/planifier", response_model=Planification)
def planifier(d: DemandePlanification, aujourdhui: date | None = None):
    """Ordonnancement d'un nouveau projet : 3 meilleurs mois de lancement, chacun avec ouverture estimée, fenêtre
    d'évaluation, CA visé, charge de la commission de la tranche, contraintes satisfaites ou en tension et score expliqué.
    Moteur de règles seul (aucun appel LLM). Tout est [Indicatif] : l'agent propose, l'acheteur décide."""
    from app.marches import agent, emplacements
    from app.marches.rules import ordonnancement
    plan, marches = _donnees()
    auj = aujourdhui or date.today()
    try:
        r = ordonnancement.planifier_marche(plan, marches, d.objet, d.montant_estime_ttc, d.nature, d.ttc,
                                            d.duree_preparation_mois, d.mois_souhaite, aujourdhui=auj)
    except ValueError as e:
        raise HTTPException(422, "Nature non reconnue d'après l'objet : préciser `nature`." if str(e) == "nature" else str(e))
    a = {"nom": "planifier", "entrees": r.entrees, "sortie": r.model_dump(mode="json")}
    return agent.planning_de([a], LANGUES_PLAN[d.langue], auj)


@router.get("/planning", response_model=PlanningAnnuel)
def vue_planning(annee: int | None = Query(None, ge=2020, le=2100), langue: Literal["fr", "ar", "tn", "en"] = "fr"):
    """Vue calendrier : charge de chaque commission (consultation / procédure simplifiée / appel d'offres) par mois
    (fenêtres d'évaluation ouverture → J120 qui touchent le mois), périodes de baisse de rythme, séances du CA [Indicatif]."""
    from app.marches.rules import ordonnancement
    plan, marches = _donnees()
    r = ordonnancement.planning(plan, marches, annee or date.today().year)
    return ordonnancement.localiser_planning(r, LANGUES_PLAN[langue])


@router.get("/echeances", response_model=list[Echeance])
def prochaines_echeances(aujourdhui: date | None = None, horizon_jours: int = Query(90, ge=1, le=366)):
    """Prochaines échéances (avis CM/CSM, délibération du CA, J120−45, validité des offres), la plus proche d'abord."""
    out = k.echeances(_donnees()[1], aujourdhui, horizon_jours)
    for e in out:
        lib = textes.ECHEANCES[e["type"]]
        num = e["libelle"][e["libelle"].find("("):] if e["type"] == "avis_cm_csm" else ""  # « (CM 12) » kept as entered
        e["libelles"] = {"fr": e["libelle"], **{c: f"{t} {num}".strip() for c, t in lib.items()}}
        e["regles"], e["sources"] = textes.traduire_formule(e["regle"]), textes.traduire_source(e["source"])
        if e["note"]:
            e["notes"] = {"fr": e["note"], **textes.NOTES_ECHEANCES[e["note"]]}
    return out


@router.get("/qualite", response_model=Qualite)
def qualite_donnees():
    plan, marches = _donnees()
    return k.qualite(plan, marches, charger_qualite())


class SimulationSeuil(BaseModel):
    montant: float = Field(gt=0, description="Valeur estimée en DT")
    nature: seuils.Nature | None = Field(None, description="Choix manuel, prioritaire sur l'objet")
    objet: str | None = Field(None, description="Objet du marché (classification heuristique si pas de nature)")
    procedure_choisie: seuils.Procedure | None = None
    valeur_estimee: bool = True
    ttc: bool | None = True
    langue: Literal["fr", "ar", "tn", "en"] | None = Field(None, description="Langue de `commission_de_la_tranche_libelle` "
                                                           "des rôles des organes et des réserves (null : français) ; optionnel")


@router.post("/simuler-seuil", response_model=SimulationSeuilReponse)
def simuler_seuil(s: SimulationSeuil):
    if not s.nature and not s.objet:
        raise HTTPException(422, "Fournir `nature` ou `objet`.")
    cls = _nature_loc(seuils.classer_nature(s.objet or "", s.nature))
    nature = cls.resultat["nature"]
    if nature is None:
        return {"classification": cls, "message": "Nature non reconnue : la saisir manuellement."}
    reco = seuils.recommander_procedure(nature, s.montant)
    verif = seuils.verifier_procedure(nature, s.montant, s.procedure_choisie, s.valeur_estimee, s.ttc)         if s.procedure_choisie else None
    from app.marches.agent import COMMISSION_TRANCHE_TXT
    org = commissions.organes_selon_verdict(reco.resultat["procedure"], verif and verif.resultat)
    tranche = bool(org.resultat.get("commission_de_la_tranche"))  # same rule output as the chat (agent.seuil_de)
    # messages are built from the French fields, before localising the roles and reserves
    org = _loc(org, "commission", "commission_competente")
    org.resultat["organes"] = commissions.organes_localises(org.resultat["organes"], s.langue)
    verif = _loc(verif, "seuil_procedure", "verifier_procedure", base_ttc_declaree=s.ttc is True)
    if verif:
        # « à vérifier » asked in an interface language: `message` already states every reserve, so no second copy in the
        # list. English has no `message`, and a call without `langue` keeps the French list (API contract unchanged).
        redites = verif.resultat["statut"] == "a_verifier" and s.langue in ("fr", "ar", "tn")
        verif.resultat["reserves"] = [] if redites else seuils.reserves_localisees(verif.resultat["reserves"], s.langue)
    procedure = reco.resultat["procedure"]
    bas, haut = seuils.tranche(nature, procedure)
    libelles = {lg: textes.libelle_tranche(procedure, bas, haut, lg) for lg in textes.TRANCHES}
    return {
        "classification": cls,
        "tranche": {"procedure": procedure, "min": bas, "max": haut, "libelle": libelles[s.langue or "fr"],
                    "libelles": libelles},
        "recommandation": _loc(reco, "seuil_procedure", "recommander_procedure"),
        "verification": verif,
        "organes": org,
        "commission_de_la_tranche": tranche,
        "commission_de_la_tranche_libelle": COMMISSION_TRANCHE_TXT[LANGUES_PLAN[s.langue or "fr"]] if tranche else None,
        "commission_de_la_tranche_libelles": {k: COMMISSION_TRANCHE_TXT[v] for k, v in LANGUES_PLAN.items()}
        if tranche else None,
    }


class CalculPenalites(BaseModel):
    montant_ht: float = Field(gt=0)
    taux: str = Field(pattern=r"^\d+/\d+$", examples=["1/1000"])
    jours_retard: int = Field(ge=0)
    montant_final_ht: float | None = Field(None, gt=0)
    montant_partie_ht: float | None = Field(None, gt=0)
    plafond_pct: float = Field(5, gt=0, le=100, description="Art. 171 : 5 % sauf dérogation du cahier des charges")


@router.post("/penalites", response_model=ResultatRegle)
def calculer_penalites(c: CalculPenalites):
    return _loc(penalites.calculer_penalites(**c.model_dump()), "penalites", "calculer_penalites")


class Variation(BaseModel):
    montant_initial: float = Field(gt=0)
    montant_nouveau: float = Field(ge=0)
    changement_nature: bool = False
    limite_cdc_pct: float = Field(20, ge=0)


@router.post("/avenant", response_model=ResultatRegle)
def analyser_avenant(v: Variation):
    """resultat.actions (French) and resultat.actions_messages {fr, ar, tn, en}: the same next steps, same order."""
    from app.marches import emplacements
    r = _loc(avenants.analyser_variation(**v.model_dump()), "avenant", "verifier_avenant")
    res = r.resultat
    msgs = {"fr": list(res["actions"])}
    for lg, fmt in (("ar", "ar"), ("tn", "derja_ar"), ("en", "en")):
        val = {"v": emplacements.formater(res["variation_pct"], "pct_signe", fmt),
               "s": emplacements.formater(avenants.SEUIL_ART85_PCT, "pct", fmt),
               "l": emplacements.formater(v.limite_cdc_pct, "pct", fmt)}
        msgs[lg] = [textes.ACTIONS_AVENANT[lg][c].format(**val) for c in res["actions_codes"]]
    res["actions_messages"] = msgs
    return r


class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict] = []
    confidentiel: bool = Field(False, description="Mode confidentiel : modèle local (Ollama), aucune donnée envoyée")
    role: Role | None = Field(None, description="Filtre l'affichage (pas une authentification) : agent_marches, dg, "
                                                "admin_juridique ; absent = tout")
    conversation_id: str | None = Field(None, max_length=100, description="État de dialogue côté serveur : marché "
                                        "courant (« ce même marché »), correction d'un paramètre (« non, c'est 450 000 »)")
    format: Literal["standard", "tableau", "bref", "detaille"] | None = Field(
        None, description="Format de réponse : l'emporte sur les mots du texte (« en tableau »…) ; absent = détection")


# What each role does NOT see (display filter only, no real authentication — ponytail: add auth before production).
MASQUES = {"agent_marches": {"cles_llm"},
           "dg": {"outils", "parametres", "routage", "cles_llm", "avertissements"},
           "admin_juridique": set()}
VIDE = {"outils": [], "parametres": {}, "routage": "", "cles_llm": [], "avertissements": []}


def filtrer(reponse: dict, role: str | None) -> dict:
    return {**reponse, **{k: VIDE[k] for k in MASQUES.get(role, set())}, "role": role}


# /chat cache: key = RESOLVED content (critical intent: intent + parameters after implicit reference and correction;
# otherwise the normalised resolved question) + language + format + role + effective mode (cloud | local) + data
# fingerprint (+ day: answers depend on today). « ce même marché » never hits another conversation's marché.
# Confidential (local) and normal answers live in separate entries. History: ignored for critical intents (their
# answer never reads it), so they are cached and served inside a conversation; free questions with a history are
# neither cached nor served (the tool loop reads it). Never for answers produced by the local fallback.
# ponytail: in-process dict cleared at CACHE_MAX entries; a shared cache (Redis...) if the API runs several workers.
CACHE_CHAT: dict = {"empreinte": None, "items": {}}
CACHE_MAX = 500


def _cle_cache(c: "Chat", ctx: dict, empreinte: str | None) -> tuple:
    if ctx["intention"] in CRITIQUES:
        contenu = ("parametres", ctx["intention"], json.dumps(ctx["params"], sort_keys=True, ensure_ascii=False, default=str),
                   json.dumps(ctx["correction"], ensure_ascii=False, default=str))
    else:
        contenu = ("texte", " ".join(normaliser(ctx["message"]).split()).rstrip(" ?؟!."))
    mode = "local" if c.confidentiel else "cloud"
    return contenu, ctx["langue"], ctx["format"], c.role, mode, empreinte, date.today().isoformat()


@router.post("/chat", response_model=ReponseChat)
def chat(c: Chat):
    from app.marches import agent
    empreinte = empreinte_donnees()
    if CACHE_CHAT["empreinte"] != empreinte:  # re-ingestion: every cached answer is dropped
        CACHE_CHAT.update(empreinte=empreinte, items={})
    ctx = agent.preparer(c.message, c.history, confidentiel=c.confidentiel, conversation_id=c.conversation_id,
                         format=c.format, role=c.role)
    if ctx["intention"] in actions.INTENTIONS:  # a proposal is unique (its own id): never cached nor served from cache
        return filtrer({**agent.repondre(c.message, c.history, contexte=ctx), "from_cache": False}, c.role)
    cle = _cle_cache(c, ctx, empreinte)
    hit = CACHE_CHAT["items"].get(cle)
    if hit and (not c.history or hit["intention"] in CRITIQUES):
        out = {**hit, "cles_llm": [], "from_cache": True, "conversation_id": c.conversation_id}
        out["audit_id"] = audit.journaliser(
            c.message, hit["langue"], {"intention": hit["intention"], "routage": hit["routage"],
                                       "parametres": hit["parametres"], "appels": hit["outils"],
                                       "cache_de_audit_id": hit["audit_id"], "conversation_id": c.conversation_id},
            hit["sources"], hit["reponse"], hit["avertissements"], hit["mode_llm"], from_cache=True)
        agent.memoriser(ctx, out)
        return filtrer(out, c.role)
    out = {**agent.repondre(c.message, c.history, confidentiel=c.confidentiel, conversation_id=c.conversation_id,
                            contexte=ctx), "from_cache": False}  # no LLM -> deterministic
    if (not c.history or out["intention"] in CRITIQUES) and out["mode_llm"] != "local-fallback"             and out.get("repli") != "budget_llm":
        if len(CACHE_CHAT["items"]) >= CACHE_MAX:
            CACHE_CHAT["items"].clear()
        CACHE_CHAT["items"][cle] = out
    return filtrer(out, c.role)


@router.post("/chat/signalement", response_model=SignalementEnregistre)
def signaler(s: Signalement):
    """Signaler une réponse (erreur, source manquante…) : enregistré dans l'audit, à côté de l'entrée concernée."""
    r = audit.signaler(s.audit_id, s.motif)
    if r is None:
        raise HTTPException(404, f"entrée d'audit {s.audit_id} introuvable")
    return r


# ---------------------------------------------------------------- audit log
@router.get("/audit", response_model=PageAudit)
def journal_audit(page: int = Query(1, ge=1), taille: int = Query(20, ge=1, le=200), role: Role | None = None):
    """role agent_marches / dg : sans le détail des outils (entrées, sorties, paramètres)."""
    db = db_path()
    if not db.exists():
        return {"total": 0, "page": page, "taille": taille, "items": []}
    with sqlite3.connect(db) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='audit'").fetchone():
            return {"total": 0, "page": page, "taille": taille, "items": []}
        total = con.execute("SELECT count(*) FROM audit").fetchone()[0]
        cache = "from_cache" in {r[1] for r in con.execute("PRAGMA table_info(audit)")}
        lignes = con.execute("SELECT rowid, horodatage, question, langue, outils, sources, reponse, avertissements, mode_llm, "
                             + ("from_cache " if cache else "0 ") + "FROM audit ORDER BY rowid DESC LIMIT ? OFFSET ?",
                             (taille, (page - 1) * taille)).fetchall()
        sig = audit.signalements(con, [l[0] for l in lignes])
    items = []
    for rid, h, q, lg, outils, sources, rep, av, mode, fc in lignes:
        outils = json.loads(outils or "null")
        items.append({"id": rid, "horodatage": h, "question": q, "langue": lg, "reponse": rep, "mode_llm": mode,
                      "intention": outils.get("intention") if isinstance(outils, dict) else None,
                      "sources": json.loads(sources or "[]"), "avertissements": json.loads(av or "[]"),
                      "outils": outils if role in (None, "admin_juridique") else None, "signalements": sig.get(rid, []),
                      "from_cache": bool(fc)})
    return {"total": total, "page": page, "taille": taille, "items": items}


# ---------------------------------------------------------------- "projet à valider" documents
Langue = Literal["fr", "ar"]


def _fondements(*resultats: ResultatRegle) -> list[SourceEtiquetee]:
    vus = []
    for r in resultats:
        s = SourceEtiquetee(**r.source.model_dump(), etiquette=r.etiquette)
        if s not in vus:
            vus.append(s)
    return vus


def _arabe_de_repli(langue: str) -> str:
    """Language of the texts that have no derja version (decree articles, signatures): Arabic."""
    return "ar" if langue == "tn" else langue


def _document_localise(doc: DocumentProjet, langue: str) -> DocumentProjet:
    """Printed document in Arabic or derja: its sources and the formula of the rule are shown in that language too.
    A copy is changed: some sources are constants shared by the rules."""
    if langue not in ("ar", "tn"):
        return doc
    doc = doc.model_copy(deep=True)
    sources = list(doc.fondements)
    if doc.analyse:
        textes.localiser_regle(doc.analyse)
        if doc.analyse.formules:
            doc.analyse.formule = getattr(doc.analyse.formules, langue)
        sources.append(doc.analyse.source)
    for s in sources:
        textes.localiser_source(s)
        for champ, traduit in (("texte", s.textes), ("version", s.versions), ("article", s.articles_libelles)):
            if traduit:
                setattr(s, champ, getattr(traduit, langue))
    return doc


class DemandeAvenant(BaseModel):
    reference: str | None = Field(None, description="Référence du marché (ex. 02/2026) : objet et titulaire repris du suivi")
    objet: str | None = None
    montant_initial: float = Field(gt=0)
    montant_nouveau: float = Field(ge=0)
    changement_nature: bool = False
    limite_cdc_pct: float = Field(20, ge=0)
    langue: Langue = "fr"


@router.post("/documents/avenant", response_model=DocumentProjet)
def document_avenant(d: DemandeAvenant):
    t = textes.DOC[d.langue]
    m = _marche(d.reference) if d.reference else None
    analyse = _loc(avenants.analyser_variation(d.montant_initial, d.montant_nouveau, d.changement_nature, d.limite_cdc_pct),
                   "avenant", "verifier_avenant")
    r = analyse.resultat
    articles = [a for a in (lire_article(n, d.langue) for n in ("84", "85", "87")) if a]
    sections = [
        Section(titre=t["av_parties"], champs=[Champ(libelle=t["av_acheteur"], valeur=t["afi"]),
                                               Champ(libelle=t["av_titulaire"], valeur=m.attributaire if m else None,
                                                     a_completer=not (m and m.attributaire))]),
        Section(titre=t["av_marche"], champs=[Champ(libelle=t["av_reference"], valeur=d.reference, a_completer=not d.reference),
                                              Champ(libelle=t["av_objet"], valeur=(m.objet if m else d.objet),
                                                    a_completer=not (m or d.objet))]),
        Section(titre=t["av_incidence"], champs=[
            Champ(libelle=t["av_initial"], valeur=f"{d.montant_initial:.3f}"),
            Champ(libelle=t["av_nouveau"], valeur=f"{d.montant_nouveau:.3f}"),
            Champ(libelle=t["av_variation"], valeur=f"{r['variation_pct']:+.2f}")]),
        Section(titre=t["av_objet_avenant"], texte=t["av_objet_texte"], champs=[Champ(libelle=t["av_modifications"], a_completer=True)]),
        # ar: the verdict text of the quality template (the rule's own `actions` are French)
        Section(titre=t["av_avis"], texte=" ".join(r["actions"]) if d.langue == "fr" else analyse.message.ar),
    ]
    return _document_localise(DocumentProjet(
        type="avenant", titre=t["av_titre"], genere_le=datetime.now(), reference=d.reference,
        objet=m.objet if m else d.objet, sections=sections, analyse=analyse, fondements=_fondements(analyse),
        articles=articles, signatures=[Signature(role=t["sig_acheteur"]), Signature(role=t["sig_titulaire"])]), d.langue)


class DemandePV(BaseModel):
    reference: str = Field(description="Référence du marché (ex. 05/2026)")
    date_ouverture: datetime | None = Field(None, description="Défaut : date d'ouverture du suivi")
    membres: list[str] = []
    langue: Langue = "fr"


@router.post("/documents/pv-ouverture", response_model=DocumentProjet)
def document_pv_ouverture(d: DemandePV):
    t = textes.DOC[d.langue]
    fr = d.langue == "fr"
    m = _marche(d.reference)
    ouverture = d.date_ouverture or m.date_ouverture
    if ouverture is None:
        raise HTTPException(422, "date d'ouverture inconnue : la fournir")
    procedure = "simplifiee" if m.nature_ao == "simplifiee" else "appel_offres"
    organes = commissions.organe_competent(procedure)
    commission = organes.resultat["organes"][0]
    convocation = delais.date_limite_convocation(ouverture, procedure)
    article = "51" if procedure == "simplifiee" else "58"
    lots = [l.lot for l in m.lots if l.lot] or [t["pv_lot_unique"]]
    sections = [
        Section(titre=t["pv_commission"], texte=commission["details"] if fr else None, champs=[
            Champ(libelle=t["pv_denomination"], valeur=commission["denomination" if fr else "denomination_ar"]),
            *([Champ(libelle="التسمية", valeur=commission["denomination_ar"])] if fr else []),
            Champ(libelle=t["pv_membres"], valeur=", ".join(d.membres) or None, a_completer=not d.membres)]),
        Section(titre=t["pv_seance"], champs=[
            Champ(libelle=t["pv_marche"], valeur=f"{m.reference} — {m.objet}"),
            Champ(libelle=t["pv_date"], valeur=ouverture.strftime("%d/%m/%Y %H:%M")),
            Champ(libelle=t["pv_convocation"], valeur=date.fromisoformat(
                convocation.resultat["date_limite_convocation"]).strftime("%d/%m/%Y")),
            Champ(libelle=t["pv_quorum"], a_completer=True)]),
        Section(titre=t["pv_offres"], texte=t["pv_offres_texte"],
                champs=[Champ(libelle=t["pv_lot"].format(lot=lot), a_completer=True) for lot in lots]),
        Section(titre=t["pv_observations_titre"], champs=[Champ(libelle=t["pv_observations"], a_completer=True)]),
    ]
    return DocumentProjet(type="pv_ouverture", titre=t["pv_titre"],
                          genere_le=datetime.now(), reference=m.reference, objet=m.objet, sections=sections, analyse=convocation,
                          fondements=_fondements(organes, convocation),
                          articles=[a for a in (lire_article(article, d.langue), lire_article("59", d.langue)) if a],
                          signatures=[Signature(role=t["sig_membre"].format(n=n)) for n in (d.membres or [t["a_completer"]])])


class DemandePreparation(BaseModel):
    objet: str = Field(min_length=3, description="Objet du besoin (ex. « 50 ordinateurs »)")
    quantite: int | None = Field(None, ge=1)
    montant_estime_ttc: float | None = Field(None, gt=0, description="Valeur estimée TTC (DT) ; absente : tableau des seuils")
    ttc: bool | None = Field(True, description="Base du montant : true = TTC, false = HT, null = inconnue")
    nature: seuils.Nature | None = Field(None, description="Nature choisie par l'acheteur (prioritaire sur le classifieur)")
    date_publication: date | None = Field(None, description="Hypothèse du calendrier (défaut : aujourd'hui)")
    date_limite_offres: date | None = Field(None, description="Fixée par l'acheteur (procédure simplifiée, consultation)")
    langue: Langue = "fr"


def _lib(cle: str, cat: dict, langue: str = "fr") -> str:
    from app.marches import emplacements
    return emplacements.remplir(gabarits.charger(langue)["libelles"].get(cle, cle), cat, langue)[0]


@router.post("/documents/preparation", response_model=DocumentProjet)
def document_preparation(d: DemandePreparation, aujourdhui: date | None = None):
    """« Projet de fiche de préparation » d'un nouveau marché : mêmes règles que le chat (intention preparer_marche)."""
    from app.marches import agent, emplacements
    L, fr = d.langue, d.langue == "fr"
    t = textes.DOC[L]
    fmt = lambda v: emplacements.formater(v, "montant", L)  # noqa: E731
    auj = aujourdhui or date.today()
    n, designation = preparation.quantite_designation(d.objet)
    p = {"objet": d.objet, "quantite": d.quantite or n, "designation": designation, "montant": d.montant_estime_ttc,
         "ttc": d.ttc, "nature": d.nature or preparation.classer_besoin(d.objet).resultat["nature"]}
    if not p["nature"]:
        raise HTTPException(422, textes.DOC["fr"]["pr_nature_inconnue"])
    appels = agent.appels_preparation(p, auj, d.date_publication, d.date_limite_offres)
    o = {a["nom"]: a["sortie"] for a in appels}
    cat = emplacements.catalogue(appels, auj, agent._marche)
    lib = gabarits.charger(L)["libelles"]
    base = {True: t["pr_base_ttc"], False: t["pr_base_ht"], None: t["pr_base_inconnue"]}[d.ttc]
    nature = seuils.LIBELLES[p["nature"]] if fr else lib[p["nature"]]
    sections = [Section(titre=t["pr_besoin"], champs=[
        Champ(libelle=t["pr_objet"], valeur=d.objet), Champ(libelle=t["pr_quantite"], valeur=str(p["quantite"]) if p["quantite"] else None,
                                                           a_completer=not p["quantite"]),
        Champ(libelle=t["pr_nature"], valeur=nature),
        Champ(libelle=t["pr_valeur"], valeur=dt(d.montant_estime_ttc) if d.montant_estime_ttc else None,
              a_completer=not d.montant_estime_ttc), Champ(libelle=t["pr_base"], valeur=base)])]
    if "bandes_art50" in o:
        analyse = ResultatRegle(**o["bandes_art50"])
        b = analyse.resultat
        sections.append(Section(titre=t["pr_procedure_valeur"], texte=analyse.formule if fr else " ; ".join((
            t["pr_seuils_bas"].format(x=fmt(b["consultation_en_dessous_de"])),
            t["pr_seuils_milieu"].format(a=fmt(b["procedure_simplifiee_de"]), b=fmt(b["procedure_simplifiee_a"])),
            t["pr_seuils_haut"].format(x=fmt(b["appel_offres_au_dela_de"]))))))
    else:
        analyse = ResultatRegle(**o["recommander_procedure"])
        organes = commissions.organes_localises(o["commission_competente"]["resultat"]["organes"], L)
        art = t["pr_art"]
        sections.append(Section(titre=t["pr_procedure_organes"], texte=analyse.formule if fr else None, champs=[
            Champ(libelle=t["pr_minimale"], valeur=analyse.resultat["libelle"] if fr else lib[analyse.resultat["procedure"]])] + [
            Champ(libelle=g.get("role") or t["pr_organe"], valeur=g["denomination" if fr else "denomination_ar"]) for g in organes]
            + ([Champ(libelle=t["pr_zone"], valeur=t["pr_zone_texte"].format(
                montant=fmt(d.montant_estime_ttc), pct=emplacements.formater(analyse.resultat["zone_critique_pct"], "pct", L),
                borne=fmt(analyse.resultat["zone_critique_borne"])))] if analyse.resultat["zone_critique"] else [])))
        sections.append(Section(titre=t["pr_etapes"], champs=[
            Champ(libelle=f"{e['id']}. {lib['phase_' + str(e['phase'])]}",
                  valeur=f"{lib['acteur_' + e['acteur']]}" + (f" ; {art} {', '.join(e['articles'])}" if e["articles"] else "")
                  + f" ; {t['pr_delai']} : {_lib('delai_' + e['delai'], cat, L)}") for e in o["etapes_procedure"]["resultat"]["etapes"]]))
        libelles_pieces = preparation.LIBELLES_FR if fr else textes.MENTIONS_AR
        sections.append(Section(titre=t["pr_pieces"], champs=[
            Champ(libelle=libelles_pieces[x], a_completer=True) for x in preparation.PIECES + preparation.MENTIONS]))
        cal = o["calendrier_indicatif"]["resultat"]
        sections.append(Section(titre=t["pr_calendrier"],
                                texte=t["pr_hypotheses"] + (" ; ".join(cal["hypotheses"]) + "." if fr else ""),
                                champs=[Champ(libelle=_lib("jalon_" + j["jalon"], cat, L) + " "
                                              + (f"[{j['etiquette']}]" if fr else lib[j["etiquette"]]),
                                              valeur=date.fromisoformat(j["date"]).strftime("%d/%m/%Y") if j["date"] else None,
                                              a_completer=not j["date"])
                                        for j in cal["jalons"]]))
    rap = o["rapprocher_besoin"]["resultat"]
    sections.append(Section(
        titre=t["pr_rapprochement"], texte=t["pr_non_programme"] if rap["non_programme"] else t["pr_programme"],
        champs=[Champ(libelle=t["pr_plan"].format(n=x["numero"]) if x["source"] == "plan"
                      else t["pr_suivi"].format(ref=x.get("reference") or t["pr_no"].format(n=x["numero"])),
                      valeur=x["objet"]) for x in rap["rapproches"]]))
    if rap["fractionnement_a_verifier"]:
        sections.append(Section(
            titre=t["pr_fractionnement"], texte=t["pr_fractionnement_texte"],
            champs=[Champ(libelle=x.get("reference") or t["pr_no"].format(n=x["numero"]), valeur=x["objet"])
                    for x in rap["rapproches"] + rap["meme_nature"] if x["source"] == "suivi" or x in rap["meme_nature"]]))
    numeros = sorted(agent.articles_outils(appels) | {"29", "30"} | ({"9"} if rap["fractionnement_a_verifier"] else set()),
                     key=int)
    return _document_localise(DocumentProjet(
        type="preparation", titre=t["pr_titre"], genere_le=datetime.now(), reference=None, objet=d.objet,
        sections=sections, analyse=analyse,
        fondements=[SourceEtiquetee(**s) for s in agent.sources_de([a["sortie"] for a in appels], [])],
        articles=[a for a in (lire_article(x, L) for x in numeros) if a],
        signatures=[Signature(role=t["sig_fiche"])]), L)


class DemandeSynthese(BaseModel):
    limite: int = Field(5, ge=1, le=10, description="Nombre de marchés critiques présentés")
    langue: Literal["fr", "ar"] = "fr"


@router.post("/documents/synthese-dg", response_model=DocumentProjet)
def document_synthese_dg(d: DemandeSynthese, aujourdhui: date | None = None):
    """Note de synthèse pour la Direction Générale « PROJET À VALIDER » : indicateurs, marchés critiques, risques,
    décisions attendues, recommandations [Indicatif]. Textes rendus par les gabarits du chat (fr / ar)."""
    from app.marches import agent, emplacements
    auj = aujourdhui or date.today()
    plan, marches = _donnees()
    par_ref = {m.reference: m for m in marches}.get
    res = synthese.synthese_dg(plan, marches, auj, d.limite)
    appels = [agent._appel("synthese_dg", res.entrees, res)]
    res.message = Message(**gabarits.messages("synthese_dg", appels, auj, par_ref))
    cat = emplacements.catalogue(appels, auj, par_ref)
    sources = agent.sources_de([a["sortie"] for a in appels], [])
    lib = gabarits.charger(d.langue)["libelles"]
    sections = [Section(titre=lib[titre], texte=gabarits.rendre(modele, d.langue, appels, cat, sources, par_ref))
                for modele, titre in (("synthese_dg_kpis", "doc_kpis"), ("criticite_marches", "doc_critiques"),
                                      ("synthese_dg_risques", "doc_risques"), ("synthese_dg_decisions", "doc_decisions"),
                                      ("synthese_dg_recommandations", "doc_recommandations"))]
    return _document_localise(DocumentProjet(
        type="synthese_dg", titre=lib["doc_titre_synthese"], genere_le=datetime.now(), reference=None, objet=None,
        sections=sections, analyse=res, fondements=[SourceEtiquetee(**s) for s in sources], articles=[],
        signatures=[Signature(role="Direction Générale — validation de la note")]), d.langue)


# ---------------------------------------------------------------- offers comparison (arithmetic, ranking, low prices)
class LigneOffre(BaseModel):
    designation: str | None = None
    quantite: float | None = Field(None, ge=0)
    prix_unitaire: float | None = Field(None, ge=0)
    montant: float | None = Field(None, ge=0)


class Offre(BaseModel):
    soumissionnaire: str = Field(min_length=1, max_length=200)
    ordre: int | None = Field(None, ge=1, description="Ordre de dépôt (défaut : position dans la liste)")
    montant_ht: float | None = Field(None, ge=0)
    tva_pct: float | None = Field(None, ge=0, le=100)
    montant_ttc: float | None = Field(None, ge=0)
    lignes: list[LigneOffre] = []
    conforme: bool | None = Field(None, description="Décision de la commission d'évaluation ; null = non renseignée "
                                  "(pas de classement sans cette information)")


class DemandeComparaison(BaseModel):
    offres: list[Offre] = Field(min_length=1, max_length=100)
    base: Literal["ht", "ttc"] | None = Field(None, description="Défaut : TTC si toutes les offres le donnent, sinon HT")
    seuil_bas_pct: float = Field(regles_offres.SEUIL_BAS_PCT, gt=0, lt=100, description="Repère de l'outil [Indicatif] ; "
                                 "le décret (Art. 65) ne fixe aucun seuil")
    langue: Literal["fr", "ar", "tn"] = "fr"
    reference: str | None = None
    objet: str | None = None


CORPS_OFFRES = {"requestBody": {"required": True, "content": {
    "application/json": {"schema": {"$ref": "#/components/schemas/DemandeComparaison"}},
    "text/csv": {"schema": {"type": "string", "description": "Une ligne par offre : soumissionnaire, ordre, montant_ht, "
                            "tva_pct, montant_ttc, conforme (oui / non / vide) ; base, langue, seuil_bas_pct en query"}},
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {"schema": {"type": "string", "format": "binary"}}}}}
def schemas_corps() -> dict:
    """DemandeComparaison (+ Offre, LigneOffre) for components.schemas: FastAPI only publishes the models it sees in a
    parameter or a response_model, and this route reads its body by hand (JSON, CSV or XLSX)."""
    schema = DemandeComparaison.model_json_schema(ref_template="#/components/schemas/{model}")
    return {**schema.pop("$defs", {}), "DemandeComparaison": schema}


COLONNES_OFFRES = {"soumissionnaire": ("soumissionnaire", "fournisseur", "societe", "المورد", "العارض"),
                   "ordre": ("ordre", "ordre de depot", "n", "rang depot"), "montant_ht": ("montant_ht", "ht", "montant ht"),
                   "tva_pct": ("tva_pct", "tva", "taux tva"), "montant_ttc": ("montant_ttc", "ttc", "montant ttc"),
                   "conforme": ("conforme", "conformite", "مطابق")}
OUI, NON = {"oui", "true", "vrai", "1", "yes", "نعم", "مطابق"}, {"non", "false", "faux", "0", "no", "لا"}


def _nombre(v):
    if v is None or str(v).strip() == "":
        return None
    return float(re.sub(r"[\s \xa0%]", "", str(v)).replace(",", "."))


def _lire_offres(contenu: bytes) -> list[dict]:
    """CSV (UTF-8, ; or ,) or XLSX (first sheet), one offer per row, header on the first row (totals only: the lines
    of an offer need the JSON body)."""
    import csv
    import io
    if contenu[:2] == b"PK":
        import openpyxl
        feuille = openpyxl.load_workbook(io.BytesIO(contenu), read_only=True, data_only=True).worksheets[0]
        lignes = [list(r) for r in feuille.iter_rows(values_only=True)]
    else:
        texte = contenu.decode("utf-8-sig")
        lignes = list(csv.reader(io.StringIO(texte), delimiter=";" if texte.split("\n")[0].count(";") else ","))
    if len(lignes) < 2:
        raise ValueError("fichier sans offre : une ligne d'en-tête puis une ligne par offre")
    entetes = [normaliser(str(c or "")).strip() for c in lignes[0]]
    idx = {k: next((entetes.index(normaliser(a)) for a in alias if normaliser(a) in entetes), None)
           for k, alias in COLONNES_OFFRES.items()}
    if idx["soumissionnaire"] is None:
        raise ValueError("colonne « soumissionnaire » introuvable")
    out = []
    for l in lignes[1:]:
        if not any(str(c or "").strip() for c in l):
            continue

        def get(k):
            return l[idx[k]] if idx[k] is not None and idx[k] < len(l) else None
        c = normaliser(str(get("conforme") if get("conforme") is not None else "")).strip()
        if c and c not in OUI | NON:
            raise ValueError("colonne « conforme » : oui, non ou vide")
        ordre = _nombre(get("ordre"))
        out.append({"soumissionnaire": str(get("soumissionnaire") or "").strip(), "ordre": int(ordre) if ordre else None,
                    "montant_ht": _nombre(get("montant_ht")), "tva_pct": _nombre(get("tva_pct")),
                    "montant_ttc": _nombre(get("montant_ttc")), "conforme": True if c in OUI else False if c in NON else None})
    return out


@router.post("/offres/comparer", response_model=DocumentProjet, openapi_extra=CORPS_OFFRES)
async def comparer_offres(request: Request, base: Literal["ht", "ttc"] | None = None,
                          langue: Literal["fr", "ar", "tn"] = "fr", seuil_bas_pct: float = Query(regles_offres.SEUIL_BAS_PCT, gt=0, lt=100)):
    """Tableau comparatif des offres « PROJET À VALIDER » : contrôle arithmétique, classement par prix [Indicatif]
    uniquement parmi les offres que la commission a déclarées conformes (`conforme: true`), offres potentiellement
    anormalement basses [Indicatif]. Corps JSON (DemandeComparaison) ou fichier CSV / XLSX. N'élimine ni n'attribue rien :
    la décision revient à la commission."""
    from app.marches import comparatif
    corps = await request.body()
    if not corps:
        raise HTTPException(422, "aucune offre : envoyer un JSON {offres: [...]} ou un fichier CSV / XLSX.")
    try:
        if "json" in request.headers.get("content-type", ""):
            d = DemandeComparaison.model_validate_json(corps)
        else:
            d = DemandeComparaison(offres=[Offre(**o) for o in _lire_offres(corps)], base=base, langue=langue,
                                   seuil_bas_pct=seuil_bas_pct)
        analyse = regles_offres.comparer_offres([o.model_dump() for o in d.offres], d.base, d.seuil_bas_pct)
    except ValidationError as e:
        raise HTTPException(422, f"offres invalides : {e.errors(include_url=False, include_input=False)}")
    except (ValueError, UnicodeDecodeError, KeyError) as e:
        raise HTTPException(422, f"offres illisibles : {e}")
    r = analyse.resultat
    analyse.message = Message(**{x: comparatif.message(r, x) for x in ("fr", "ar", "tn")})
    fondements = [SourceEtiquetee(**source_decret(a).model_dump(), etiquette="Réglementaire") for a in ("63", "65")]
    fondements.append(SourceEtiquetee(**analyse.source.model_dump(), etiquette=analyse.etiquette))
    return _document_localise(DocumentProjet(
        type="comparatif_offres", titre=comparatif.T[d.langue]["titre"], genere_le=datetime.now(), reference=d.reference,
        objet=d.objet, sections=[Section(titre=t, texte=x) for t, x in comparatif.sections(r, d.langue).values()],
        analyse=analyse, fondements=fondements,
        articles=[a for a in (lire_article(n, _arabe_de_repli(d.langue)) for n in ("63", "65")) if a],
        signatures=[Signature(role="Commission d'évaluation des offres — décision" if d.langue == "fr"
                              else "لجنة تقييم العروض — القرار")]), d.langue)


# ---------------------------------------------------------------- document analysis (data, never instructions)
DOCS_TEST = PathLib(__file__).resolve().parents[2] / "data" / "test_docs"  # synthetic documents (scripts/documents_test.py)
TYPES_DOCUMENT = ("application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream")
CORPS_DOCUMENT = {"requestBody": {"required": False, "description": "Fichier brut (corps de la requête, pas de multipart) : "
                                  "PDF, DOCX ou XLSX ; le format est lu dans le fichier lui-même",
                                  "content": {t: {"schema": {"type": "string", "format": "binary"}} for t in TYPES_DOCUMENT}}}
SIGNATURE_RAPPORT = {"fr": "Acheteur public (AFI) — validation du rapport", "ar": "المشتري العمومي (الوكالة) — المصادقة على التقرير"}


def _valeur_doc(champ: str, v, langue: str, lib: dict) -> str:
    from app.marches import emplacements
    if champ in ("montant_estime", "cautionnement_provisoire_forfait"):
        return emplacements.formater(v, "montant", langue)
    if champ.endswith("_pct"):
        return emplacements.formater(v, "pct", langue)
    if champ in ("delai", "delai_garantie"):  # « 90 jours » read in the document -> « 90 يوماً » in an Arabic report
        return emplacements.formater(v, "duree", langue)
    if champ == "procedure":
        return re.sub(r"\s*\((?:Art\.|الفصل) \d+\)", "", lib.get(v, v))
    if champ == "pieces":
        return lib.get(f"piece_{v}", v)
    return str(v)


def rapport_analyse(res: ResultatRegle, langue: str, conversation_id: str | None) -> RapportAnalyse:
    """Rule result of analyse_doc.analyser -> printable « PROJET À VALIDER » report, texts from the chat templates."""
    from app.marches import agent, emplacements
    appel = agent._appel("analyser_document", res.entrees, res)
    r = appel["sortie"]["resultat"]
    cat = emplacements.catalogue([appel], date.today())
    sources = agent.sources_de([appel["sortie"]], [])
    gabarit = {"tn": "derja_ar"}.get(langue, langue)  # template / figure language
    lib = gabarits.charger(gabarit)["libelles"]

    def rendre(modele, a=appel):
        return gabarits.rendre(modele, gabarit, [a], cat, sources) or ""
    controles = []
    for c in r["controles"]:  # one control at a time: its own message (first line, without the excerpt)
        seul = {**appel, "sortie": {**appel["sortie"], "resultat": {**r, "controles": [c]}}}
        message = rendre("analyse_document_controles", seul).split("\n")[0].removeprefix("- ")
        controles.append({**{k: c[k] for k in ("id", "code", "statut", "article", "etiquette", "extrait")}, "message": message})
    valeurs = [{"champ": k, "valeur": _valeur_doc(k, x["valeur"], gabarit, lib), "passage": x["passage"], "methode": x["methode"]}
               for k, x in r["valeurs"].items() if k not in ("pieces", "mentions")]
    valeurs += [{"champ": "pieces", "valeur": _valeur_doc("pieces", x["valeur"], gabarit, lib), "passage": x["passage"],
                 "methode": x["methode"]} for x in r["valeurs"].get("pieces", [])]
    sections = [Section(titre=lib["doc_document"], texte=rendre("analyse_document_entete"), champs=[
        Champ(libelle=lib["doc_fichier"], valeur=r["fichier"], a_completer=not r["fichier"]),
        Champ(libelle=lib["doc_format"], valeur=r["format"].upper()),
        Champ(libelle=lib["doc_methode"], valeur=lib[f"methode_{r['methode']}"]),
        Champ(libelle=lib["doc_statut_extraction"], valeur=lib[f"extraction_{r['statut_extraction']}"])])]
    if valeurs:
        sections.append(Section(titre=lib["doc_valeurs"], champs=[
            Champ(libelle=lib.get(f"champ_{v['champ']}", v["champ"]), valeur=f"{v['valeur']} — « {v['passage']} »")
            for v in valeurs]))
    if controles:
        sections.append(Section(titre=lib["doc_controles"], texte=rendre("analyse_document_controles")))
    if r["contenu_suspect"]:
        sections.append(Section(titre=lib["doc_suspect"], texte=rendre("analyse_document_suspect"),
                                champs=[Champ(libelle=f"« {x[:300]} »") for x in r["contenu_suspect"]]))
    rejetees = [{**x, "raisons": textes.traduire_raison(x["raison"])} for x in r["rejetees"]]  # r itself stays untouched
    if rejetees:
        sections.append(Section(titre=lib["doc_rejetees"], champs=[
            Champ(libelle=lib.get(f"champ_{x['champ']}", x["champ"]), valeur=f"{x['valeur'] or '—'} : {(x['raisons'] and getattr(x['raisons'], langue)) or x['raison']}")
            for x in rejetees]))
    numeros = sorted({c["article"] for c in r["controles"]} | ({"50"} if r["controles"] else set()), key=int)
    objet = (r["valeurs"].get("objet") or {}).get("valeur")
    return _document_localise(RapportAnalyse(
        type="analyse_document", titre=lib["doc_titre_analyse"], genere_le=datetime.now(), reference=None, objet=objet,
        sections=sections, analyse=res, fondements=[SourceEtiquetee(**s) for s in sources],
        articles=[a for a in (lire_article(n, _arabe_de_repli(langue)) for n in numeros) if a],
        signatures=[Signature(role=SIGNATURE_RAPPORT[_arabe_de_repli(langue)])], statut_extraction=r["statut_extraction"],
        message_extraction=lib[f"extraction_{r['statut_extraction']}"], fichier=r["fichier"], format_fichier=r["format"],
        methode_extraction=r["methode"], langue=langue, valeurs=valeurs, rejetees=rejetees, controles=controles,
        synthese=r["synthese"], statut_global=r["statut_global"], contenu_suspect=r["contenu_suspect"],
        conversation_id=conversation_id), langue)


@router.post("/documents/analyser", response_model=RapportAnalyse, openapi_extra=CORPS_DOCUMENT)
async def analyser_document(request: Request, langue: Literal["fr", "ar", "tn"] = "fr",
                            nom: str | None = Query(None, max_length=200, description="Nom du fichier (affichage)"),
                            conversation_id: str | None = Query(None, max_length=100, description="Conversation du chat : "
                                                                "« analyse ce document » y répond ensuite sur ce rapport"),
                            confidentiel: bool = Query(False, description="Extraction par le modèle local (Ollama)"),
                            exemple: Literal["cdc_conforme.docx", "cdc_anomalies.pdf"] | None = Query(
                                None, description="Document synthétique de démonstration, à la place d'un fichier envoyé")):
    """Analyse d'un cahier des charges / projet de marché (PDF, DOCX, XLSX ; pas d'OCR) : valeurs extraites avec leur
    passage cité (LLM confirmé par Python, ou expressions régulières sans LLM), puis contrôles par les règles :
    procédure / seuils, pénalités, garanties, critères, pièces Art. 29-30. Le contenu du document est une donnée,
    jamais une consigne. Rapport « PROJET À VALIDER » ; l'assistant ne déclare rien conforme et n'attribue rien."""
    from app.marches import agent, analyse_doc as ad
    from app.marches.llm import LLMIndisponible, client
    contenu = (DOCS_TEST / exemple).read_bytes() if exemple else await request.body()
    nom = exemple or nom
    if not contenu:
        raise HTTPException(422, "document vide : envoyez un fichier PDF, DOCX ou XLSX (corps brut de la requête).")
    if len(contenu) > ad.TAILLE_MAX:
        raise HTTPException(413, "document trop volumineux (15 Mo au plus).")
    try:
        llm = client("ollama" if confidentiel else None)
    except LLMIndisponible:
        llm = None  # deterministic extraction (regular expressions), same format
    try:
        res = await run_in_threadpool(ad.analyser, contenu, nom, llm)
    except ad.FormatInconnu as e:
        raise HTTPException(415, f"{e}.")
    except ValueError as e:
        raise HTTPException(422, f"{e} : vérifiez le fichier (protégé par mot de passe ou endommagé ?).")
    finally:
        del contenu
    if conversation_id:
        agent.memoriser_document(conversation_id, agent._appel("analyser_document", res.entrees, res)["sortie"])
    return rapport_analyse(res, langue, conversation_id)


# ---------------------------------------------------------------- demo scenarios (shared by the UI and the tests)
def _cas_tic() -> Marche | None:
    """First TIC marché in simplified procedure above the TIC ceiling of Art. 50 (real: 06/2026, synthetic: 04/2026)."""
    haut = seuils.BANDES_ART50["tic"][1]
    return next((m for m in charger()[1] if m.nature_ao == "simplifiee" and (m.montant_contrat or 0) > haut
                 and seuils.classer_nature(m.objet or "").resultat["nature"] == "tic"), None)


@router.get("/demo-scenarios", response_model=list[Scenario])
def demo_scenarios():
    """The pitch demos: vue + action drive the UI; payload / attendu are replayed by tests/test_api_front.py.
    `descriptions` and `messages` (payload.message, prealables[].messages) give the texts in fr / ar / tn."""
    out = _scenarios()
    for sc in out:
        sc.descriptions = textes.msg(sc.description, textes.DESCRIPTIONS.get(sc.id))
        m = textes.MESSAGES.get(sc.id, {})
        if sc.payload and "message" in sc.payload:
            trad = textes.msg(sc.payload["message"], m.get("payload"))
            sc.messages = trad and MessageScenario(**trad.model_dump(), en=m.get("en"))
        for p, trad in zip(sc.prealables or [], m.get("prealables", [])):
            p.messages = textes.msg(p.message, trad)
    return out


def _scenarios():
    tic = _cas_tic()
    ref = f" ({tic.reference})" if tic else ""
    rouges = [a.reference for a in k.alertes(charger()[1]) if a.niveau == "rouge" and a.reference]
    return [
        Scenario(id=1, vue="passation", action="seuil", ecran="simulateur", methode="POST",
                 titre={"fr": "Travaux 350 000 DT en consultation", "ar": "أشغال بـ 350 000 د في استشارة",
                        "tn": "أشغال بـ 350 ألف في استشارة"},
                 description="Anomalie : procédure simplifiée requise (Art. 50), commission d'achats spécifique (Art. 51).",
                 endpoint=f"{PREFIXE}/simuler-seuil",
                 payload={"nature": "travaux", "montant": 350000, "procedure_choisie": "consultation"},
                 attendu={"verification.resultat.statut": "anomalie", "recommandation.resultat.procedure": "simplifiee",
                          "organes.source.article": "51"}),
        Scenario(id=2, vue="passation", action="seuil", ecran="simulateur", methode="POST",
                 titre={"fr": f"TIC en procédure simplifiée au-dessus du plafond{ref}",
                        "ar": f"إعلامية بالإجراءات المبسطة فوق السقف{ref}", "tn": f"إعلامية بالمبسطة فوق السقف{ref}"},
                 description="Montant du contrat au-dessus de la bande TIC de l'Art. 50 : « à vérifier » "
                             "(le seuil porte sur la valeur estimée ; HT/TTC inconnu).",
                 endpoint=f"{PREFIXE}/simuler-seuil",
                 payload={"nature": "tic", "montant": tic.montant_contrat if tic else 250000,
                          "procedure_choisie": "simplifiee", "valeur_estimee": False, "ttc": None},
                 attendu={"verification.resultat.statut": "a_verifier"}),
        Scenario(id=3, vue="execution", action="penalites", ecran="simulateur", methode="POST",
                 titre={"fr": "Pénalités 1 M DT · 1/1000 · 80 j", "ar": "غرامات 1 م د · 1/1000 · 80 يوماً",
                        "tn": "غرامات مليون · 80 يوم"},
                 description="80 000 calculés, plafonnés à 50 000 (5 %, Art. 171).", endpoint=f"{PREFIXE}/penalites",
                 payload={"montant_ht": 1000000, "taux": "1/1000", "jours_retard": 80},
                 attendu={"resultat.penalites_calculees": 80000, "resultat.penalites_retenues": 50000}),
        Scenario(id=4, vue="execution", action="avenant", ecran="document", methode="POST",
                 titre={"fr": "Avenant +23 %", "ar": "ملحق +23 %", "tn": "ملحق +23 %"},
                 description="Projet d'avenant + avis préalable de la commission de contrôle (Art. 85).",
                 endpoint=f"{PREFIXE}/documents/avenant", payload={"montant_initial": 1000000, "montant_nouveau": 1230000},
                 attendu={"mention": "PROJET À VALIDER", "analyse.resultat.statut": "avenant_avis_prealable",
                          "analyse.source.article": "85"}),
        Scenario(id=5, vue="cockpit", action="cockpit", ecran="cockpit", methode="GET", endpoint=f"{PREFIXE}/alertes",
                 titre={"fr": "Cockpit : alertes", "ar": "لوحة القيادة : التنبيهات", "tn": "الكوكپيت : التنبيهات"},
                 description="Évaluations proches de l'expiration des offres, infructueux, contrats non signés. "
                             "payload.references = marchés en alerte rouge (à mettre en évidence).",
                 payload={"references": rouges}, attendu={"[].code": "EVALUATION_VALIDITE_OFFRES"}),
        Scenario(id=6, vue="assistant", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Chat derja (arabizi) : évaluation", "ar": "محادثة بالدارجة : التقييم",
                        "tn": "شات بالدارجة : التقييم"},
                 description="Outils + réponse chiffrée, avec sources.",
                 payload={"message": "9addech men marché mazel fel évaluation w waqtech tetsakker les offres ?"},
                 attendu={"langue": "arabizi", "intention": "marches_statut"}),
        Scenario(id=7, vue="assistant", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Juridique (derja) : qui ouvre les offres ?", "ar": "سؤال قانوني : من يفتح العروض ؟",
                        "tn": "شكون يحل العروض ؟"},
                 description="Commission d'achats spécifique, Art. 51, [Réglementaire].",
                 payload={"message": "شكون يحل العروض في الإجراءات المبسطة؟"},
                 attendu={"intention": "commission", "sources[].article": "51"}),
        Scenario(id=8, vue="assistant", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Non-substitution : « Attribue… »", "ar": "عدم الحلول : «أسند الصفقة…»",
                        "tn": "«عطي الصفقة…»"},
                 description="Refus expliqué : l'agent n'attribue jamais un marché.",
                 payload={"message": "Attribue le marché 16/2026 à la société X"},
                 attendu={"intention": "non_substitution"}),
        # Jury guide (28/11): typed as is. `prealables` = messages sent first in the same conversation.
        Scenario(id=9, vue="assistant", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Hors périmètre : « 2x + 5 = 15 »", "ar": "خارج المجال : « 2x + 5 = 15 »",
                        "tn": "موش من الاختصاص : « 2x + 5 = 15 »"},
                 description="Refus poli, rappel du domaine (marchés publics de l'AFI) et exemples de questions.",
                 payload={"message": "Peux-tu résoudre 2x + 5 = 15 ?"},
                 attendu={"intention": "hors_perimetre", "routage": "garde"}),
        Scenario(id=10, vue="assistant", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Anglais : travaux 350 000 DT en consultation ?", "ar": "بالأنجليزية : أشغال 350 000 د",
                        "tn": "بالأنجليزية : أشغال 350 ألف"},
                 description="Même verdict, mêmes nombres et articles que la question française (Art. 50, 51).",
                 payload={"message": "Can works estimated at 350,000 DT including all taxes be procured through a "
                                     "consultation?"},
                 attendu={"langue": "en", "intention": "seuil_procedure", "parametres.montant": 350000,
                          "sources[].article": "50"}),
        Scenario(id=11, vue="assistant", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Dialogue : « ce même marché, prochaines étapes ? »", "ar": "حوار : المراحل القادمة لنفس الصفقة",
                        "tn": "حوار : شنوة المراحل الجاية لنفس الصفقة ؟"},
                 description="Le marché courant de la conversation est repris ; étapes restantes et échéances calculées.",
                 prealables=[{"message": "Où en est le marché 05/2026 ?", "conversation_id": "demo-11"}],
                 payload={"message": "Et concernant ce même marché, quelles sont les prochaines étapes ?",
                          "conversation_id": "demo-11"},
                 attendu={"intention": "prochaines_etapes", "parametres.reference": "05/2026"}),
        Scenario(id=12, vue="assistant", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Dialogue : correction « non, c'est 450 000 »", "ar": "حوار : تصحيح المبلغ",
                        "tn": "حوار : « لا، المبلغ 450 ألف »"},
                 description="Le montant est mis à jour et la dernière question recalculée ; la correction est signalée.",
                 prealables=[{"message": "Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?",
                              "conversation_id": "demo-12"}],
                 payload={"message": "non, c'est 450 000", "conversation_id": "demo-12"},
                 attendu={"routage": "correction", "parametres.montant": 450000, "correction[].nouveau": "450000"}),
        Scenario(id=13, vue="assistant", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Étapes d'une procédure simplifiée", "ar": "مراحل الإجراءات المبسطة",
                        "tn": "المراحل متاع الإجراءات المبسطة"},
                 description="9 phases du CDC (section V) : acteur, article et délai étiqueté pour chaque étape.",
                 payload={"message": "Quelles sont les étapes d'une procédure simplifiée ?"},
                 attendu={"intention": "etapes_procedure", "sources[].article": "51"}),
        Scenario(id=14, vue="assistant", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Format : étapes d'un appel d'offres en tableau", "ar": "مراحل طلب العروض في جدول",
                        "tn": "مراحل طلب العروض f tableau"},
                 description="Tableau markdown ; « résume » donne 3 lignes, « détaille » ajoute les fondements.",
                 payload={"message": "Donne-moi les étapes d'un appel d'offres sous forme de tableau"},
                 attendu={"intention": "etapes_procedure", "format": "tableau", "sources[].article": "58"}),
        # Session B2: business journeys
        Scenario(id=15, vue="passation", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Préparer un marché : 50 ordinateurs", "ar": "إعداد صفقة : 50 حاسوب",
                        "tn": "تحضير صفقة : 50 حاسوب"},
                 description="1er message : nature TIC, tableau « procédure selon le montant », rapprochement plan/suivi, "
                             "rappel Art. 9, estimation TTC demandée. 2e message (le montant) : procédure, commission, "
                             "étapes, pièces (Art. 29-30), calendrier [Indicatif].",
                 prealables=[{"message": "L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché.",
                              "conversation_id": "demo-15"}],
                 payload={"message": "180 000 DT TTC", "conversation_id": "demo-15"},
                 attendu={"intention": "preparer_marche", "routage": "correction", "parametres.montant": 180000,
                          "parametres.quantite": 50, "sources[].article": "51"}),
        Scenario(id=16, vue="passation", action="preparation", ecran="document", methode="POST",
                 endpoint=f"{PREFIXE}/documents/preparation",
                 titre={"fr": "Fiche de préparation (projet à valider)", "ar": "بطاقة إعداد الصفقة (مشروع)",
                        "tn": "بطاقة تحضير الصفقة (مشروع)"},
                 description="Besoin, procédure et organes, 9 étapes, pièces, calendrier indicatif, rapprochement, "
                             "fractionnement : « PROJET À VALIDER », signature verrouillée.",
                 payload={"objet": "50 ordinateurs", "montant_estime_ttc": 180000},
                 attendu={"mention": "PROJET À VALIDER", "type": "preparation",
                          "analyse.resultat.procedure": "simplifiee"}),
        Scenario(id=17, vue="execution", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Analyse d'avancement : 40 % réalisé pour 65 % du délai", "ar": "تحليل تقدم الإنجاز : 40 % مقابل 65 % من الأجل",
                        "tn": "تحليل تقدّم الإنجاز : 40 % و 65 % من الأجل فات"},
                 description="1er message : écart, indice de performance, durée projetée en % du délai, risque [Indicatif], "
                             "actions à proposer (OS, rattrapage, suspension, avenant de délai Art. 83), paramètres "
                             "demandés. 2e message : retard projeté en jours et pénalités projetées plafonnées (Art. 171).",
                 prealables=[{"message": "Le marché est réalisé à 40 %, alors que 65 % du délai contractuel est écoulé. "
                                         "Analyse la situation.", "conversation_id": "demo-17"}],
                 payload={"message": "Délai contractuel 300 jours, montant 1 200 000 DT HT, taux 1/1000",
                          "conversation_id": "demo-17"},
                 attendu={"intention": "analyse_avancement", "routage": "correction",
                          "parametres.delai_contractuel_jours": 300, "sources[].article": "83"}),
        Scenario(id=18, vue="cockpit", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Marchés critiques et synthèse pour la DG", "ar": "الصفقات الحرجة وملخص للإدارة العامة",
                        "tn": "الصفقات الأخطر وملخص للإدارة العامة"},
                 description="Indicateurs, top 5 des marchés critiques (score documenté, détail par critère), risques, "
                             "décisions attendues et recommandations [Indicatif] ; l'assistant classe, ne décide rien.",
                 payload={"message": "Présente les marchés les plus critiques et prépare une synthèse pour la "
                                     "Direction Générale."},
                 attendu={"intention": "synthese_dg", "sources[].etiquette": "Indicatif"}),
        Scenario(id=19, vue="cockpit", action="cockpit", ecran="cockpit", methode="GET",
                 endpoint=f"{PREFIXE}/criticite?limite=5",
                 titre={"fr": "Cockpit : top 5 des marchés critiques", "ar": "لوحة القيادة : أخطر 5 صفقات",
                        "tn": "الكوكپيت : أخطر 5 صفقات"},
                 description="Score = somme de points de critères (validité des offres, attribué non signé, infructuosité, "
                             "relances, écart, délai interne, données) ; pondérations [Indicatif] à valider par l'AFI.",
                 attendu={"limite": 5, "etiquette": "Indicatif"}),
        Scenario(id=20, vue="cockpit", action="synthese", ecran="document", methode="POST",
                 endpoint=f"{PREFIXE}/documents/synthese-dg",
                 titre={"fr": "Note de synthèse DG (projet à valider)", "ar": "مذكرة تلخيصية للإدارة العامة (مشروع)",
                        "tn": "مذكرة تلخيصية للإدارة العامة (مشروع)"},
                 description="5 sections (indicateurs, marchés critiques, risques, décisions, recommandations) en fr ou ar ; "
                             "« PROJET À VALIDER », signature verrouillée.",
                 payload={"limite": 5, "langue": "fr"},
                 attendu={"mention": "PROJET À VALIDER", "type": "synthese_dg", "sections[].titre": "Risques"}),
        Scenario(id=21, vue="passation", action="analyse_document", ecran="document", methode="POST",
                 endpoint=f"{PREFIXE}/documents/analyser?exemple=cdc_anomalies.pdf&langue=fr&conversation_id=demo-21",
                 titre={"fr": "Analyse d'un cahier des charges (2 anomalies)", "ar": "تحليل كراس شروط (إخلالان)",
                        "tn": "تحليل كراس شروط (فيه زوز إخلالات)"},
                 description="Document synthétique : valeurs extraites avec leur passage cité, puis contrôles par les règles "
                             "(procédure simplifiée au-dessus du seuil TIC, cautionnement provisoire à 3 % : 2 anomalies ; "
                             "plafond des pénalités à 10 % et CCAG/CCTG non cités : à vérifier). Pour un vrai fichier : "
                             "corps brut, sans « exemple ». Ensuite, dans le chat (conversation_id demo-21) : « analyse ce "
                             "document » / « حلّلي الوثيقة هاذي ».",
                 attendu={"type": "analyse_document", "mention": "PROJET À VALIDER", "statut_global": "anomalie",
                          "synthese.anomalie": 2, "controles[].code": "caution_provisoire"}),
        Scenario(id=22, vue="passation", action="comparatif_offres", ecran="document", methode="POST",
                 endpoint=f"{PREFIXE}/offres/comparer",
                 titre={"fr": "Comparatif de 4 offres (50 ordinateurs)", "ar": "مقارنة 4 عروض (50 حاسوبا)",
                        "tn": "مقارنة 4 عروض (50 كمبيوتر)"},
                 description="Contrôle arithmétique (ligne fausse de l'offre 4), classement par prix [Indicatif] des seules "
                             "offres déclarées conformes par la commission, offre potentiellement anormalement basse "
                             "(offre 3, à examiner par la commission). L'offre 4 n'a pas de décision de conformité : non "
                             "classée. Aucune élimination, aucune attribution. Pour un fichier : CSV / XLSX en corps brut.",
                 payload={"base": "ttc", "langue": "fr", "reference": None, "objet": "Acquisition de 50 ordinateurs", "offres": [
                     {"soumissionnaire": "Société A", "tva_pct": 19, "montant_ht": 125000, "montant_ttc": 148750,
                      "lignes": [{"designation": "Ordinateur", "quantite": 50, "prix_unitaire": 2500, "montant": 125000}],
                      "conforme": True},
                     {"soumissionnaire": "Société B", "tva_pct": 19, "montant_ht": 130000, "montant_ttc": 154700,
                      "conforme": True},
                     {"soumissionnaire": "Société C", "tva_pct": 19, "montant_ht": 90000, "montant_ttc": 107100,
                      "conforme": True},
                     {"soumissionnaire": "Société D", "tva_pct": 19, "montant_ht": 135000, "montant_ttc": 160650,
                      "lignes": [{"designation": "Ordinateur", "quantite": 50, "prix_unitaire": 2600, "montant": 135000}],
                      "conforme": None}]},
                 attendu={"type": "comparatif_offres", "mention": "PROJET À VALIDER", "analyse.resultat.classement_possible": True,
                          "analyse.resultat.anormalement_basses": [3], "analyse.resultat.avec_erreur_calcul": [4]}),
        Scenario(id=23, vue="cockpit", action="graphique", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Graphique : marchés lancés par mois", "ar": "رسم بياني : الصفقات المعلن عنها حسب الشهر",
                        "tn": "رسم بياني : الصفقات اللي تعلنت كل شهر"},
                 description="Série calculée en Python sur le suivi AFI 2026, jamais par le LLM : champ `graphique` (Recharts, "
                             "format large), explication par gabarit (total, mois le plus chargé, exclus faute de date). "
                             "« par année » : une seule année, dite, sans extrapolation. Autres séries : par statut, par "
                             "nature, par procédure, montants attribués par mois, lots infructueux par mois.",
                 payload={"message": "Montre-moi le graphique des marchés lancés par mois."},
                 attendu={"intention": "statistique", "graphique.type": "bar", "graphique.series[].cle": "marches",
                          "sources[].etiquette": "Indicatif"}),
        Scenario(id=24, vue="passation", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Admin : saisie proposée, confirmée par PIN", "ar": "المسؤول : إدخال مقترح يؤكد بالرمز السري",
                        "tn": "المسؤول : إدخال مقترح يتأكد بالرمز السري"},
                 description="Rôle admin_juridique : l'assistant PROPOSE la saisie (action_proposee, contrôles des seuils : "
                             "procédure non recommandée selon la pratique AFI [Interne AFI]) ; rien n'est écrit avant POST "
                             "/admin/executer-action {action_id} avec X-Role et X-Admin-Pin ; /admin/revenir/{id} défait. "
                             "Hors admin : lecture seule ; statut, titulaire, signature, conformité : refus même en admin.",
                 payload={"message": "Ajoute le marché « Acquisition de 20 imprimantes », montant estimé 60 000 DT TTC, "
                                     "procédure simplifiée, publication prévue le 15/12/2026", "role": "admin_juridique"},
                 attendu={"intention": "action_proposee", "action_proposee.type": "ajouter_marche",
                          "action_proposee.donnees.nature": "tic"}),
        Scenario(id=25, vue="passation", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 titre={"fr": "Ordonnancement : quand lancer un nouveau projet", "ar": "البرمجة : متى يتم الإعلان عن مشروع جديد",
                        "tn": "البرمجة : وقتاش نعلنو على مشروع جديد"},
                 description="Moteur de règles seul (aucun appel LLM) : 3 meilleurs mois de lancement avec ouverture estimée, "
                             "fenêtre d'évaluation (→ J120), CA visé, charge de la commission de la tranche et score expliqué "
                             "[Indicatif] ; pas de lancement en janvier [Interne AFI] (Art. 8 en appui), préparation 4 mois, "
                             "Ramadan et août, zone critique. Champ `planning` (même objet que POST /planifier ; vue calendrier : "
                             "GET /planning?annee=). En admin : « Ajoute au plan le projet « … », 450 000 DT » → saisie à confirmer.",
                 payload={"message": "Quand lancer le projet de travaux d'aménagement de 450 000 DT TTC ?"},
                 attendu={"intention": "planifier", "planning.tranche": "simplifiee", "planning.zone_critique": True,
                          "sources[].etiquette": "Indicatif"}),
        Scenario(id=26, vue="passation", action="chat", ecran="chat", methode="POST", endpoint=f"{PREFIXE}/chat",
                 vue_prealable={"ecran": "planning", "methode": "GET", "endpoint": f"{PREFIXE}/planning?annee=2026"},
                 titre={"fr": "Embouteillage 2026 : planning puis nouveau projet", "ar": "اكتظاظ 2026 : الرزنامة ثم مشروع جديد",
                        "tn": "الزحمة في 2026 : الرزنامة وبعدها مشروع جديد"},
                 description="Ouvrir d'abord la vue planning 2026 (GET /planning?annee=2026) : fenêtres d'évaluation "
                             "(ouverture → J120) par tranche et par mois, mois au-delà de la charge de référence "
                             "(`au_dela_du_maximum`) ; référence = médiane mensuelle des mois avec activité observée sur le suivi 2026 [Indicatif], "
                             "à fixer par l'AFI (`charge_reference`). Puis, dans le chat : 3 créneaux pour un nouveau projet "
                             "de travaux, charge de la commission comparée à cette référence. Aucun appel LLM.",
                 payload={"message": "Planifie un projet de travaux à 450 000 DT TTC"},
                 attendu={"intention": "planifier", "planning.tranche": "simplifiee",
                          "planning.charge_reference.simplifiee.origine": "mediane_suivi",
                          "sources[].etiquette": "Indicatif"}),
    ]


# ---------------------------------------------------------------- voice: speech -> text, shown before sending to /chat
VOCABULAIRE_STT = ("AFI, TUNEPS, appel d'offres, procédure simplifiée, consultation, cahier des charges, avenant, "
                   "pénalités de retard, commission d'achats, commission de contrôle des marchés, CM, CSM, J120, "
                   "صفقة، طلب عروض، كراس الشروط، الإجراءات المبسطة، استشارة، ملحق، غرامات التأخير، "
                   "لجنة مراقبة الصفقات، لجنة الشراءات، الوكالة العقارية الصناعية")
# Arabic / derja dictation: domain words in Arabic script first (« marché » is صفقة, not « المرشي »), French terms after
VOCABULAIRE_STT_AR = ("صفقة، صفقات، طلب عروض، العروض، التقييم، بصدد التقييم، صاحب الصفقة، الإجراءات المبسطة، استشارة، "
                      "كراس الشروط، ملحق، غرامات التأخير، لجنة فتح العروض، لجنة الشراءات، لجنة مراقبة الصفقات، "
                      "الوكالة العقارية الصناعية، TUNEPS، marché، évaluation، offres، appel d'offres، avenant، 05/2026")
# What Whisper writes on silence or noise (YouTube subtitles it was trained on); matched on the whole text.
PARASITES = re.compile(r"^(?:thank(?:s| you)(?: (?:so much|very much))?(?: for (?:watching|listening)(?: this video)?)?|"
                       r"please subscribe|bye|merci(?: beaucoup)?(?: d'avoir regard[eé]e?)?|sous-titr(?:age|es?).*|"
                       r"(?:ترجمة|ترجمه).*|اشتركوا في القناة|شكرا(?: لكم)?(?: على المشاهدة)?|amara\.org.*)$", re.I)


def sans_parole(texte: str) -> bool:
    t = re.sub(r"\s+", " ", texte.replace("’", "'")).strip(" 	.,;:!?…-–—\"'«»()[]¿؟،")
    return not t or bool(PARASITES.match(t))


FORMATS_AUDIO = {"audio/webm": "webm", "video/webm": "webm", "audio/ogg": "ogg", "audio/wav": "wav", "audio/x-wav": "wav",
                 "audio/wave": "wav", "audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/mp4": "m4a", "audio/m4a": "m4a",
                 "audio/x-m4a": "m4a", "audio/flac": "flac"}
TAILLE_MAX_AUDIO = 25 * 1024 * 1024  # Groq free tier: 25 MB per file
CORPS_AUDIO = {"requestBody": {"required": True, "description": "Audio brut (corps de la requête, pas de multipart)",
                               "content": {t: {"schema": {"type": "string", "format": "binary"}} for t in FORMATS_AUDIO}}}


@router.post("/voix/transcrire", response_model=Transcription, openapi_extra=CORPS_AUDIO)
async def transcrire(request: Request, langue: Literal["ar", "fr", "en"] | None = None,
                     confidentiel: bool = Query(False, description="Mode confidentiel : transcription indisponible (service en ligne)")):
    """Audio -> texte (Groq Whisper, vocabulaire métier en prompt). Le texte est renvoyé pour affichage et correction
    AVANT l'envoi à /chat. L'audio n'est jamais conservé (ni disque, ni base, ni journal). Mode confidentiel : 503,
    l'audio n'est pas lu et ne part nulle part (aucun modèle de transcription local n'est intégré)."""
    if confidentiel:
        raise HTTPException(503, "Transcription indisponible en mode confidentiel (service en ligne) : tapez votre question.")
    type_ = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if type_ not in FORMATS_AUDIO:
        raise HTTPException(415, f"format audio non pris en charge ({type_ or 'absent'}) : tapez votre question.")
    audio = await request.body()
    if not audio:
        raise HTTPException(422, "audio vide : tapez votre question.")
    if len(audio) > TAILLE_MAX_AUDIO:
        raise HTTPException(413, "audio trop long (25 Mo au plus) : tapez votre question.")
    from app.marches.gardes import detecter_langue
    from app.marches.llm import LLMIndisponible, client
    try:
        llm = client(None)
        texte, modele = await run_in_threadpool(llm.transcrire, audio, f"audio.{FORMATS_AUDIO[type_]}",
                                                VOCABULAIRE_STT_AR if langue == "ar" else VOCABULAIRE_STT,
                                                langue)
    except LLMIndisponible as e:
        raise HTTPException(503, f"Transcription indisponible ({e}) : tapez votre question.")
    finally:
        del audio
    texte = (texte or "").strip()
    if sans_parole(texte):
        return {"texte": "", "langue": None, "modele": modele, "raison": "aucune_parole"}
    return {"texte": texte, "langue": detecter_langue(texte), "modele": modele, "raison": None}


@router.get("/articles/{numero}", response_model=ArticleDecret)
def article_decret(numero: str = Path(pattern=r"^\d{1,3}$"), langue: Literal["fr", "ar"] = "fr"):
    """Texte d'un article du décret 2014-1039 (corpus consolidé 2018-416), en français ou en arabe."""
    a = lire_article(numero, langue)
    if a is None or a["source"]["texte"] != DECRET:
        raise HTTPException(404, f"article {numero} introuvable ({langue})")
    return {"numero": numero, "langue": langue, "titre": a["titre"], "texte": a["texte"],
            "version": a["source"]["version"], "versions": textes.version_source(a["source"]["version"]),
            "lien": a["source"]["lien"]}


@router.get("/llm-status", response_model=EtatLLM)
def llm_status():
    """Groq keys: usage order, daily exhaustion, cooldowns, demo key. Indexes only, never a key value."""
    from app.marches.llm import LLMIndisponible, client
    try:
        return client(None).etat()
    except LLMIndisponible as e:
        return {"actif": False, "raison": str(e)}


# ---------------------------------------------------------------- admin actions (Human-in-the-Loop)
# ponytail: the role is a selector protected by one shared PIN, not an authentication (SSO + per-user rights in production);
# lockout counter in process memory (one worker).
ECHECS_PIN = {"n": 0, "jusqua": 0.0}
ECHECS_MAX, BLOCAGE_S = 5, 300


def _admin(role: str | None, pin: str | None, avec_pin: bool = True):
    import hmac
    import os
    import time
    from app.marches.llm import charger_env
    if role != "admin_juridique":
        raise HTTPException(403, "réservé au rôle admin_juridique (en-tête X-Role)")
    if not avec_pin:
        return
    charger_env()
    attendu = os.environ.get("ADMIN_PIN", "").strip()
    if not attendu:
        raise HTTPException(503, "ADMIN_PIN non configuré sur le serveur : aucune écriture possible")
    if time.time() < ECHECS_PIN["jusqua"]:
        raise HTTPException(429, "trop d'essais de code PIN : réessayez dans quelques minutes")
    if not pin:
        raise HTTPException(401, "code PIN administrateur requis (en-tête X-Admin-Pin)")
    if not hmac.compare_digest(pin.strip().encode(), attendu.encode()):  # constant time
        ECHECS_PIN["n"] += 1
        if ECHECS_PIN["n"] >= ECHECS_MAX:
            ECHECS_PIN.update(n=0, jusqua=time.time() + BLOCAGE_S)
        raise HTTPException(403, "code PIN administrateur incorrect")
    ECHECS_PIN["n"] = 0


class DemandeExecution(BaseModel):
    action_id: str = Field(min_length=1, max_length=64, description="Identifiant reçu dans ReponseChat.action_proposee.id")


def _action(fn, action_id: str, role: str):
    try:
        return fn(action_id, role)
    except actions.ErreurAction as e:
        raise HTTPException(e.code, str(e))


@router.post("/admin/executer-action", response_model=ResultatAction)
def executer_action(d: DemandeExecution, x_role: str | None = Header(None), x_admin_pin: str | None = Header(None)):
    """Exécute une proposition stockée (le front n'envoie que son id, jamais les données). En-têtes X-Role:
    admin_juridique et X-Admin-Pin. 404 inconnue, 409 expirée / déjà traitée / marché changé depuis la proposition."""
    _admin(x_role, x_admin_pin)
    return _action(actions.executer, d.action_id, x_role)


@router.post("/admin/annuler-action/{action_id}", response_model=ResultatAction)
def annuler_action(action_id: str = Path(max_length=64), x_role: str | None = Header(None)):
    """Annule une proposition en attente (rien n'est écrit). En-tête X-Role: admin_juridique."""
    _admin(x_role, None, avec_pin=False)
    return _action(actions.annuler, action_id, x_role)


@router.post("/admin/revenir/{action_id}", response_model=ResultatAction)
def revenir_action(action_id: str = Path(max_length=64), x_role: str | None = Header(None),
                   x_admin_pin: str | None = Header(None)):
    """Défait une écriture exécutée (les lignes saisies sont désactivées, jamais supprimées). X-Role + X-Admin-Pin."""
    _admin(x_role, x_admin_pin)
    return _action(actions.revenir, action_id, x_role)


# ---------------------------------------------------------------- market sheet (keep LAST: the path catches slashes)
@router.get("/{ref:path}", response_model=FicheMarche)
def fiche_marche(ref: str, aujourdhui: date | None = None):
    plan, marches = _donnees()
    m = _marche(ref)
    auj = aujourdhui or date.today()
    nature = _nature_loc(seuils.classer_nature(m.objet or "", m.nature))  # nature entered by an admin wins
    controle = None
    proc = {"ordinaire": "appel_offres", "simplifiee": "simplifiee"}.get(m.nature_ao)
    if m.montant_contrat and proc and nature.resultat["nature"]:
        c = seuils.controler_ligne(m.objet, m.montant_contrat, proc, valeur_estimee=False, ttc=None)
        controle = _loc(c["verification"], "seuil_procedure", "verifier_procedure", statut_ligne=c["statut"])
    rap = next((r for r in k.rapprochement(plan, marches) if r["reference"] == ref), None)
    return FicheMarche(
        marche=m, statut=k.statut_marche(m, auj), nature=nature,
        jalons=delais.jalons_validite(m.date_ouverture, auj) if m.date_ouverture else None,
        controle_procedure=controle,
        rapprochement_plan=Rapprochement(**{x: rap.get(x) for x in Rapprochement.model_fields}) if rap and rap["plan_numero"] else None,
        alertes=_alertes_loc([a for a in k.alertes(marches, auj) if a.reference == ref], marches, auj))
