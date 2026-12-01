"""DG indicators and alerts. Everything is computed by the rules engine — same functions for chat,
simulator and cockpit."""
import copy
import hashlib
import re
from datetime import date, timedelta
from difflib import SequenceMatcher

import yaml

from app.marches.models import Alerte, LignePlan, Marche, ResultatRegle, Source, dt
from app.marches.rules import delais, seuils
from app.marches.rules.seuils import CONFIG

RELANCE = {"الثانية": 2, "الثالثة": 3, "الرابعة": 4, "الخامسة": 5}
# Manual plan <-> suivi matches (suivi N° -> plan AO N°), decided with the team, to be validated by the buyer.
# suivi N° -> (plan AO N°, keyword required in BOTH objects): never applies to another dataset by accident.
CORRESPONDANCES_MANUELLES = {9: (4, "المحرس"), 18: (22, "العقبة")}
SEUIL_RAPPROCHEMENT = 0.85  # ponytail: fuzzy match on Arabic objet; add a manual mapping table if it misfires


def cle_objet(objet: str) -> str:
    t = seuils.normaliser(objet or "")
    t = re.sub(r"\(?\s*للمرة \S+\s*\)?", " ", t)
    t = re.sub(r"من ولاية.*$", " ", t)
    t = re.sub(r"[^\w\s]", " ", t)
    t = re.sub(r"\b(\w+) \1\b", r"\1", t)  # "أشغال أشغال", "المنطقة المنطقة"
    return re.sub(r"\s+", " ", t).strip()


def numero_relance(objet: str) -> int:
    m = re.search(r"للمرة (\S+)", seuils.normaliser(objet or ""))
    return RELANCE.get(m.group(1).strip(".)"), 1) if m else 1


def controle_plan(plan: list[LignePlan]) -> list[dict]:
    """Art. 5/50/41 on the plan's *estimated* value (HT/TTC unknown -> stated as assumption)."""
    out = []
    for p in plan:
        c = seuils.controler_ligne(p.objet, p.cout_estime_dt, p.procedure, valeur_estimee=True, ttc=None)
        out.append({"feuille": p.feuille, "numero": p.numero, "objet": p.objet, "montant_estime": p.cout_estime_dt,
                    "procedure": p.procedure, "statut": c["statut"],
                    "nature": c["classification"].resultat["nature"],
                    "confiance": c["classification"].resultat["confiance"],
                    "verification": c["verification"], "alternatives": c["alternatives"]})
    return out


# The fuzzy matching (~175 ms) is the cost of kpis / criticite / qualite / fiche / synthese-dg. Memoised on the CONTENT of
# the data (plan + suivi + assistant entries): a re-ingestion that changes a file changes the key, so it is invalidated by
# the ingestion itself, and a test passing other data never hits a stale entry.
# ponytail: 8 entries, wiped when full; a persistent cache only if ingestion becomes frequent.
_RAPPROCHEMENTS: dict[str, list[dict]] = {}


def rapprochement(plan: list[LignePlan], marches: list[Marche]) -> list[dict]:
    """Best plan line for each tracked marché (one plan line used at most once). Cached by data content."""
    cle = hashlib.sha1("|".join(x.model_dump_json() for x in [*plan, *marches]).encode()).hexdigest()
    if cle not in _RAPPROCHEMENTS:
        if len(_RAPPROCHEMENTS) >= 8:
            _RAPPROCHEMENTS.clear()
        _RAPPROCHEMENTS[cle] = _rapprochement(plan, marches)
    return copy.deepcopy(_RAPPROCHEMENTS[cle])


def _rapprochement(plan: list[LignePlan], marches: list[Marche]) -> list[dict]:
    paires = sorted(((SequenceMatcher(None, cle_objet(m.objet), cle_objet(p.objet)).ratio(), i, j)
                     for i, m in enumerate(marches) for j, p in enumerate(plan) if m.objet and p.feuille == "appel_offres"),
                    reverse=True)
    pris_m, pris_p, res = set(), set(), {}
    index_plan = {p.numero: j for j, p in enumerate(plan) if p.feuille == "appel_offres"}
    manuels = []
    for i, m in enumerate(marches):
        num_plan, mot = CORRESPONDANCES_MANUELLES.get(m.numero, (None, None))
        j = index_plan.get(num_plan)
        if j is not None and mot in seuils.normaliser(m.objet or "") and mot in seuils.normaliser(plan[j].objet):
            manuels.append((None, i, j))
    for score, i, j in manuels + paires:
        if score is not None and score < SEUIL_RAPPROCHEMENT:
            break
        if i in pris_m or j in pris_p:
            continue
        pris_m.add(i); pris_p.add(j)
        m, p = marches[i], plan[j]
        ecart = (m.montant_contrat - p.cout_estime_dt) / p.cout_estime_dt * 100 if m.montant_contrat else None
        prevu = p.dates_prevues.get("annonce")  # plan column « للإعلان عن المنافسة », "YYYY-MM"
        retard = None
        if m.date_insertion_tuneps and prevu and re.fullmatch(r"\d{4}-\d{2}", prevu):
            t = m.date_insertion_tuneps
            retard = (t.year * 12 + t.month) - (int(prevu[:4]) * 12 + int(prevu[5:]))
        res[i] = {"numero": m.numero, "reference": m.reference, "objet": m.objet, "plan_numero": p.numero,
                  "score": round(score, 3) if score is not None else None,
                  "statut_rapprochement": "automatique" if score is not None else "manuel — à valider par l'acheteur",
                  "estime_dt": p.cout_estime_dt, "attribue_dt": m.montant_contrat,
                  "ecart_pct": round(ecart, 1) if ecart is not None else None,
                  "procedure_plan": p.procedure,
                  "procedure_suivi": {"ordinaire": "appel_offres", "simplifiee": "simplifiee"}.get(m.nature_ao, m.nature_ao),
                  "mois_prevu_annonce": prevu, "date_insertion_tuneps": m.date_insertion_tuneps,
                  "ecart_lancement_mois": retard}
    return [res.get(i, {"numero": m.numero, "reference": m.reference, "objet": m.objet, "plan_numero": None})
            for i, m in enumerate(marches)]


def en_evaluation(m: Marche) -> bool:
    return bool(m.date_envoi_evaluation and not m.date_reception_rapport and not m.infructueux and not m.attributaire)


def alertes(marches: list[Marche], aujourdhui: date | None = None) -> list[Alerte]:
    aujourdhui = aujourdhui or date.today()
    out = []
    for m in marches:
        if en_evaluation(m) and m.date_ouverture:
            v = delais.jalons_validite(m.date_ouverture, aujourdhui)
            r = v.resultat
            depuis = (aujourdhui - m.date_envoi_evaluation).days
            if r["niveau"] in ("rouge", "expiree", "orange"):
                msg = (f"En évaluation depuis {depuis} j (envoi le {m.date_envoi_evaluation:%d/%m/%Y}). "
                       + (f"J120−45 dépassé depuis le {date.fromisoformat(r['j120_45']):%d/%m/%Y}. "
                          if r["jours_depuis_j120_45"] > 0 else "")
                       + (f"Offres valides jusqu'au {date.fromisoformat(r['j120']):%d/%m/%Y} "
                          f"({r['jours_avant_j120']} j restants)." if r["niveau"] != "expiree"
                          else f"Validité des offres (J120) dépassée le {date.fromisoformat(r['j120']):%d/%m/%Y}."))
                out.append(Alerte(code="EVALUATION_VALIDITE_OFFRES",
                                  niveau="orange" if r["niveau"] == "orange" else "rouge",
                                  reference=m.reference, objet=m.objet, message=msg, regle=v))
            e = delais.echeance("interne_rapport_evaluation", m.date_envoi_evaluation, aujourdhui)
            if e.resultat["statut"] == "depasse":
                out.append(Alerte(code="RAPPORT_EVALUATION_INTERNE", niveau="orange", reference=m.reference,
                                  objet=m.objet, regle=e,
                                  message=f"Délai interne AFI de 15 jours ouvrables dépassé depuis le "
                                          f"{date.fromisoformat(e.resultat['echeance']):%d/%m/%Y} (délai interne, non légal ; "
                                          f"{e.resultat['statut_parametre']})."))
        if m.attributaire and m.date_ca and not m.date_signature_pdg:
            msg = (f"Attribué ({m.attributaire}), approuvé par le CA n° {m.num_ca} du {m.date_ca:%d/%m/%Y}, "
                   f"contrat non signé.")
            regle = None
            if m.date_ouverture:
                regle = delais.jalons_validite(m.date_ouverture, aujourdhui)
                if regle.resultat["niveau"] == "expiree":
                    msg += (f" J120 (indicatif) dépassé depuis le "
                            f"{date.fromisoformat(regle.resultat['j120']):%d/%m/%Y} : vérifier la validité des offres "
                            "selon le cahier des charges.")
            out.append(Alerte(code="ATTENTE_SIGNATURE", niveau="orange", reference=m.reference, objet=m.objet,
                              message=msg, regle=regle))
        lots_inf = [l for l in m.lots if l.infructueux]
        if m.infructueux or lots_inf:
            n = numero_relance(m.objet)
            msg = ("Appel d'offres infructueux" if m.infructueux else
                   f"{len(lots_inf)} lot(s) sur {len(m.lots)} infructueux")
            if n > 1:
                msg += f" (lancement n° {n})"
            out.append(Alerte(code="INFRUCTUEUX", niveau="orange" if n > 2 else "info",
                              reference=m.reference, objet=m.objet, message=msg + "."))
    ordre = {"rouge": 0, "orange": 1, "info": 2}
    return sorted(out, key=lambda a: ordre[a.niveau])


MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
MOIS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December"]
COLONNE_LANCEMENT = "للإعلان عن المنافسة"  # plan column used for the launch ("annonce"); "preparation_cdc" is shown beside it


def _mois(texte: str | None) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{4})-(\d{2})", texte or "")
    return (int(m[1]), int(m[2])) if m and 1 <= int(m[2]) <= 12 else None


def alertes_plan(plan: list[LignePlan], marches: list[Marche], aujourdhui: date | None = None) -> list[Alerte]:
    """PLAN_NON_LANCE [Interne AFI]: the launch month of an appel d'offres line of the plan is over (the whole month) and no
    tracked marché matched to the line has been launched (TUNEPS insertion or opening). Plan columns: « annonce »
    (« للإعلان عن المنافسة », the launch: the only one the tracking table lets us verify) and « preparation_cdc » (shown).
    Consultations are not tracked in the suivi: never alerted."""
    auj = aujourdhui or date.today()
    rap = rapprochement(plan, marches)
    lancees = {r["plan_numero"] for r, m in zip(rap, marches) if r["plan_numero"] and lance(m)}
    out = []
    for p in plan:
        mois = _mois(p.dates_prevues.get("annonce"))
        if p.feuille != "appel_offres" or mois is None or p.numero in lancees or (auj.year, auj.month) <= mois:
            continue
        cdc = _mois(p.dates_prevues.get("preparation_cdc"))
        retard = (auj.year - mois[0]) * 12 + auj.month - mois[1]
        nom = lambda mm: f"{MOIS_FR[mm[1] - 1]} {mm[0]}"  # noqa: E731
        msg = (f"Plan n° {p.numero} (feuille appels d'offres) : lancement prévu en {nom(mois)} non réalisé (aucun marché lancé rapproché dans le suivi)"
               + (f" ; cahier des charges prévu en {nom(cdc)}" if cdc else "") + " [Interne AFI].")
        regle = ResultatRegle(
            resultat={"plan_numero": p.numero, "mois_lancement_prevu": f"{mois[0]}-{mois[1]:02d}",
                      "mois_cdc_prevu": f"{cdc[0]}-{cdc[1]:02d}" if cdc else None, "mois_de_retard": retard},
            formule="mois de lancement prévu au plan (colonne « " + COLONNE_LANCEMENT + " ») révolu et aucun marché du suivi "
                    "rapproché de cette ligne n'est lancé (insertion TUNEPS ou ouverture)",
            entrees={"plan_numero": p.numero, "aujourdhui": auj.isoformat()},
            source=Source(texte=SOURCE_PLAN, article=f"colonne « {COLONNE_LANCEMENT} »"), etiquette="Interne AFI")
        out.append(Alerte(code="PLAN_NON_LANCE", niveau="orange", reference=None, objet=p.objet, message=msg, regle=regle,
                          plan_numero=p.numero))
    return out


def toutes_alertes(plan: list[LignePlan], marches: list[Marche], aujourdhui: date | None = None) -> list[Alerte]:
    """Alerts of the tracked marchés + PLAN_NON_LANCE, by level (the plan ones after the marché ones of the same level)."""
    ordre = {"rouge": 0, "orange": 1, "info": 2}
    return sorted(alertes(marches, aujourdhui) + alertes_plan(plan, marches, aujourdhui), key=lambda a: ordre[a.niveau])


def lance(m: Marche) -> bool:
    return bool(m.date_insertion_tuneps or m.date_ouverture)


def _id(m) -> str:
    return m.reference or f"n° {m.numero} (non lancé)"


SOURCE_SUIVI = "Tableau de suivi AFI « آجال الصفقات »"
SOURCE_PLAN = "Plan prévisionnel AFI 2026, feuille « طلبات العروض »"


def indicateurs(plan: list[LignePlan], marches: list[Marche], rap: list[dict]) -> dict:
    """BF16: each indicator carries its definition, formula, source and the elements counted (traceable)."""
    ao = [p for p in plan if p.feuille == "appel_offres"]
    realises = sorted({r["plan_numero"] for r, m in zip(rap, marches) if r["plan_numero"] and lance(m)})  # rap ∥ marches
    inf = [m for m in marches if m.infructueux]
    inf_lots = [m for m in marches if not m.infructueux and any(l.infructueux for l in m.lots)]
    np_ = [m for m in marches if m.non_programme]
    absents = [r for r in rap if r["plan_numero"] is None]

    def ind(code, libelle, valeur, definition, formule, elements, source, **extra):
        return {"code": code, "libelle": libelle, "valeur": valeur, "definition": definition, "formule": formule,
                "elements": elements, "source": source, "etiquette": "Indicatif", **extra}
    return {
        "programmes": ind("programmes", "Appels d'offres programmés", len(ao),
                          "Lignes de la feuille « طلبات العروض » du plan prévisionnel. Les consultations (feuille "
                          "« الإستشارات ») ne sont pas suivies dans le tableau des AO et sont exclues.",
                          f"nombre de lignes AO du plan = {len(ao)}", [f"plan n° {p.numero}" for p in ao], SOURCE_PLAN,
                          consultations_hors_indicateur=sum(p.feuille == "consultation" for p in plan)),
        "realises": ind("realises", "Appels d'offres programmés réalisés (lancés)", len(realises),
                        "Lignes AO du plan rapprochées d'un marché suivi déjà lancé (date d'insertion TUNEPS ou "
                        "d'ouverture renseignée). Rapprochement par objet (score ≥ 0,85) ou manuel, à valider.",
                        f"{len(realises)} / {len(ao)} lignes programmées"
                        + (f" = {len(realises) / len(ao) * 100:.1f} %" if ao else ""),
                        [f"plan n° {n}" for n in realises], f"{SOURCE_PLAN} × {SOURCE_SUIVI}",
                        taux_pct=round(len(realises) / len(ao) * 100, 1) if ao else None),
        "infructueux": ind("infructueux", "Marchés infructueux", len(inf),
                           "Marchés suivis déclarés « غير مثمر » pour tous leurs lots. Les marchés partiellement "
                           "infructueux (certains lots) sont listés à part, non comptés.",
                           f"marchés entièrement infructueux = {len(inf)} ; partiellement : {len(inf_lots)}",
                           [_id(m) for m in inf], SOURCE_SUIVI, partiellement=[_id(m) for m in inf_lots]),
        "non_programmes": ind("non_programmes", "Marchés non programmés", len(np_),
                              "Marchés dont la colonne « insertion au plan » du suivi ne porte pas de date (« / » ou "
                              "texte). Complément, à vérifier : marchés suivis sans ligne rapprochée dans le plan "
                              "fourni (ils peuvent relever d'un autre plan).",
                              f"marchés marqués non insérés au plan = {len(np_)} ; sans rapprochement : {len(absents)}",
                              [_id(m) for m in np_], f"{SOURCE_SUIVI}, colonne « insertion au plan »",
                              sans_rapprochement_a_verifier=[r["reference"] or f"n° {r['numero']} (non lancé)"
                                                             for r in absents]),
    }


def retards_lancement(rap: list[dict]) -> list[dict]:
    """Planned announcement month (plan) vs actual TUNEPS insertion, per matched marché. Indicative only."""
    return [{"reference": r["reference"], "plan_numero": r["plan_numero"], "mois_prevu_annonce": r["mois_prevu_annonce"],
             "date_insertion_tuneps": r["date_insertion_tuneps"], "ecart_mois": r["ecart_lancement_mois"],
             "statut_rapprochement": r["statut_rapprochement"], "etiquette": "Indicatif",
             "formule": "mois(insertion TUNEPS) − mois prévu au plan (« للإعلان عن المنافسة »), au mois près"}
            for r in rap if r.get("ecart_lancement_mois") is not None]


def kpis(plan: list[LignePlan], marches: list[Marche], aujourdhui: date | None = None) -> dict:
    aujourdhui = aujourdhui or date.today()
    unites = [l for m in marches for l in (m.lots or [m])]  # a lot counts as one procedure unit
    avec_resultat = [u for u in unites if u.infructueux or u.attributaire]
    inf = [u for u in avec_resultat if u.infructueux]
    rap = rapprochement(plan, marches)
    ecarts = [r for r in rap if r.get("ecart_pct") is not None]
    ctrl = controle_plan(plan)
    return {
        "date_reference": aujourdhui.isoformat(),
        "marches_suivis": len(marches),
        "unites_lots": len(unites),
        "en_evaluation": [m.reference for m in marches if en_evaluation(m)],
        "attribues_non_signes": [m.reference for m in marches if m.attributaire and m.date_ca and not m.date_signature_pdg],
        "taux_infructuosite": {
            "valeur_pct": round(len(inf) / len(avec_resultat) * 100, 1) if avec_resultat else None,
            "formule": f"lots infructueux / lots avec résultat = {len(inf)} / {len(avec_resultat)}",
            "etiquette": "Indicatif"},
        "relances_multiples": [{"reference": m.reference, "lancement": numero_relance(m.objet), "infructueux": m.infructueux}
                               for m in marches if numero_relance(m.objet) > 1],
        "montant_attribue_dt": round(sum(m.montant_contrat or 0 for m in marches), 3),
        "ecarts_estimation_attribution": [
            {**r, "message": f"estimé {dt(r['estime_dt'])} → attribué {dt(r['attribue_dt'])} DT ({r['ecart_pct']:+.0f} %)"
                             + (f" ; procédure plan {r['procedure_plan']} → suivi {r['procedure_suivi']}"
                                if r["procedure_plan"] != r["procedure_suivi"] else "")}
            for r in ecarts],
        "reserve_ecarts": "Estimation du plan : HT ou TTC non précisé ; montants attribués : base HT/TTC à vérifier.",
        "indicateurs": indicateurs(plan, marches, rap),
        "retards_lancement": retards_lancement(rap),
        "non_programmes_a_verifier": [{"numero": r["numero"], "reference": r["reference"], "objet": r["objet"]}
                                      for r in rap if r["plan_numero"] is None],
        "controle_plan": {"lignes": len(ctrl),
                          "anomalies": sum(c["statut"] in ("anomalie", "a_verifier") for c in ctrl),
                          "natures_a_confirmer": [f"{c['feuille']} n° {c['numero']}" for c in ctrl
                                                  if c["statut"] == "nature_a_confirmer"]},
    }


def qualite(plan: list[LignePlan], marches: list[Marche], constats_ingestion: list[dict]) -> dict:
    rap = rapprochement(plan, marches)
    vus = {r["plan_numero"] for r in rap if r["plan_numero"]}
    return {
        "constats_ingestion": constats_ingestion,
        "rapprochements_manuels_a_valider": [r for r in rap if r["plan_numero"] and r.get("score") is None],
        "lignes_plan_non_rapprochees": [{"numero": p.numero, "objet": p.objet, "montant_estime": p.cout_estime_dt}
                                        for p in plan if p.feuille == "appel_offres" and p.numero not in vus],
        "marches_absents_du_plan": [{"numero": r["numero"], "reference": r["reference"], "objet": r["objet"],
                                     "note": "à vérifier : peut figurer dans un autre plan (fournitures…)"}
                                    for r in rap if r["plan_numero"] is None],
    }


def statut_marche(m: Marche, aujourdhui: date | None = None) -> str:
    aujourdhui = aujourdhui or date.today()
    if m.infructueux:
        return "infructueux"
    if en_evaluation(m):
        return "en_evaluation"
    if m.attributaire:
        if m.date_signature_pdg:
            return "signe"
        return "attribue_non_signe" if m.date_ca else "attribue"
    if m.date_ouverture:
        return "ouvert" if m.date_ouverture.date() <= aujourdhui else "en_publication"
    return "non_lance"


NIVEAUX_ECHEANCE_DEFAUT = {"critique_jours": 7, "attention_jours": 30}  # [Indicatif], config.yaml: echeances_niveaux


def seuils_niveaux_echeance() -> dict[str, int]:
    v = (yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}).get("echeances_niveaux") or {}
    return {k: v[k] if isinstance(v.get(k), int) and v[k] >= 0 else d for k, d in NIVEAUX_ECHEANCE_DEFAUT.items()}


def niveau_echeance(jours_restants: int, seuils_jours: dict[str, int]) -> str:
    """critique | attention | normal, bounds included."""
    if jours_restants <= seuils_jours["critique_jours"]:
        return "critique"
    return "attention" if jours_restants <= seuils_jours["attention_jours"] else "normal"


def echeances(marches: list[Marche], aujourdhui: date | None = None, horizon_jours: int = 90) -> list[dict]:
    """Upcoming deadlines (today .. today + horizon), soonest first: control commission opinion (CM/CSM),
    board (CA), validity of offers. Nothing is invented: no legal deadline for the CA -> J120 is the constraint."""
    auj = aujourdhui or date.today()
    out = []
    paliers = seuils_niveaux_echeance()

    def ajouter(m, type_, libelle, d, regle_txt, etiquette, source, note=None):
        d = d.date() if hasattr(d, "date") and callable(d.date) else d
        if auj <= d <= auj + timedelta(days=horizon_jours):
            out.append({"reference": m.reference, "objet": m.objet, "type": type_, "libelle": libelle,
                        "date": d.isoformat(), "jours_restants": (d - auj).days, "regle": regle_txt,
                        "niveau": niveau_echeance((d - auj).days, paliers), "niveau_seuils": paliers,
                        "etiquette": etiquette, "source": source, "note": note})
    for m in marches:
        if m.infructueux or m.date_signature_pdg:
            continue
        if m.date_soumission_cm and not m.avis_cm and not m.date_ca:
            e = delais.echeance("art72_avis_controle", m.date_soumission_cm, auj)
            ajouter(m, "avis_cm_csm", f"Avis de la commission de contrôle ({m.num_cm or 'CM/CSM'})",
                    date.fromisoformat(e.resultat["echeance"]), e.formule, "Réglementaire", "Décret 2014-1039, Art. 72",
                    "Hypothèse : dossier complet à la date de soumission ; CM/CSM repris du suivi, jamais déduit.")
        if not m.date_ouverture:
            continue
        j = delais.jalons_validite(m.date_ouverture, auj).resultat
        j120, j45 = date.fromisoformat(j["j120"]), date.fromisoformat(j["j120_45"])
        if m.avis_cm and not m.date_ca:
            ajouter(m, "decision_ca", "Délibération du conseil d'administration avant expiration des offres", j120,
                    "J120 = ouverture + 1 j + 120 j", "Indicatif", SOURCE_SUIVI,
                    "Le décret ne fixe pas de délai au CA : la contrainte est la validité des offres (cahier des charges).")
        if en_evaluation(m):
            ajouter(m, "j120_45", "Seuil de pilotage J120−45 (clôturer l'évaluation)", j45,
                    "J120 − 45 j", "Interne AFI", SOURCE_SUIVI)
        ajouter(m, "validite_offres", "Expiration de la validité des offres (J120)", j120,
                "J120 = ouverture + 1 j + 120 j", "Interne AFI", SOURCE_SUIVI,
                "Paramètre de pilotage AFI : la durée réelle est fixée par le cahier des charges du marché.")
    return sorted(out, key=lambda x: (x["date"], x["reference"] or ""))
