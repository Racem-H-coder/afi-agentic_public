"""Preparing a new marché: nature of the need, file pieces (Art. 29-30), indicative calendar, match with the
2026 plan and tracking table, anti-splitting reminder (Art. 9). Pure functions; the agent chains them with the
threshold, commission and steps rules (agent.flux, intent `preparer_marche`)."""
import re
from datetime import date, timedelta

from app.marches.models import LignePlan, Marche, ResultatRegle, Source, source_decret
from app.marches.rules import delais, seuils

# ---------------------------------------------------------------- nature of the need
GENERIQUES = {"اقتناء"}


def classer_besoin(objet: str) -> ResultatRegle:
    """The objet classifier on the AFI's Arabic objets, then the router's FR/EN/AR/arabizi lexicon
    (« 50 ordinateurs » has none of the Arabic keywords)."""
    from app.marches.intent_router import nature_texte  # pure lexicon function; lazy import avoids a cycle
    c = seuils.classer_nature(objet)
    n = nature_texte(objet)
    # « اقتناء » (acquisition) alone says supplies; « اقتناء 50 حاسوب » is TIC: a specific lexicon word wins over it
    if c.resultat["nature"] and (n in (None, c.resultat["nature"]) or c.resultat.get("mot_cle") not in GENERIQUES):
        return c
    if n is None:
        return c
    return ResultatRegle(
        resultat={"nature": n, "libelle": seuils.LIBELLES[n], "methode": "lexique", "confiance": "forte",
                  "alternatives": []},
        formule=f"mot-clé de l'objet → {seuils.LIBELLES[n]}", entrees={"objet": objet},
        source=Source(texte="Heuristique AFI-Pilot (mots-clés de l'objet) — à confirmer par l'acheteur"),
        etiquette="Indicatif")


# ---------------------------------------------------------------- file pieces (generic list)
PIECES = ["ccag", "cctg", "ccap", "cctp"]  # Art. 29: general and particular documents of the cahiers des charges
MENTIONS = ["parties", "objet", "sous_traitance", "pieces_priorite", "prix", "delai_penalites", "livraison_reception",
            "reglement_paiement", "resiliation", "litiges", "comptable", "date_conclusion"]  # Art. 30, in its order


LIBELLES_FR = {  # French labels of the preparation sheet (POST /documents/preparation)
    "ccag": "Cahier des clauses administratives générales (CCAG)", "cctg": "Cahier des clauses techniques générales (CCTG)",
    "ccap": "Cahier des clauses administratives particulières (CCAP), avec les articles du CCAG auxquels il est dérogé",
    "cctp": "Cahier des clauses techniques particulières (CCTP), avec la description précise des commandes",
    "parties": "Identification des parties contractantes", "objet": "Objet du marché",
    "sous_traitance": "Clause d'incitation à la sous-traitance nationale",
    "pieces_priorite": "Pièces constitutives du marché par ordre de priorité",
    "prix": "Prix, avec son caractère ferme ou révisable", "delai_penalites": "Délai d'exécution et pénalités de retard",
    "livraison_reception": "Conditions de livraison et de réception", "reglement_paiement": "Conditions de règlement et délais de paiement",
    "resiliation": "Cas et conditions de résiliation", "litiges": "Procédures de règlement des litiges",
    "comptable": "Comptable public assignataire ou agent habilité", "date_conclusion": "Date de conclusion du marché"}


def pieces_dossier() -> ResultatRegle:
    return ResultatRegle(
        resultat={"pieces": PIECES, "mentions": MENTIONS, "generique": True},
        formule="Art. 29 : documents généraux et particuliers des cahiers des charges ; Art. 30 : dossier unique "
                "(cahiers des charges + offre) et mentions obligatoires du marché. Liste générique, à adapter.",
        entrees={}, source=source_decret("29"), etiquette="Réglementaire")


# ---------------------------------------------------------------- indicative calendar
PUBLICITE_AO_JOURS = 30  # Art. 53: avis published at least 30 days before the deadline for offers (as in etapes.CHIFFRES)


def calendrier_indicatif(procedure: str, date_publication: date, date_limite_offres: date | None = None) -> ResultatRegle:
    """Milestones from a publication date (hypothesis). The deadline for offers is the earliest legal one for an AO
    (Art. 53); for a simplified procedure or a consultation the decree sets no duration: dates after it are only
    computed when the buyer gives the deadline."""
    ao = procedure == "appel_offres"
    j0 = date_limite_offres or (date_publication + timedelta(days=PUBLICITE_AO_JOURS) if ao else None)
    jalons = [{"id": "C1", "jalon": "publication", "date": date_publication, "etiquette": "Indicatif"},
              {"id": "C2", "jalon": "date_limite_offres" if date_limite_offres or not ao else "date_limite_offres_ao",
               "date": j0, "etiquette": "Réglementaire" if ao else "Indicatif"}]
    if procedure != "consultation":
        conv = delais.date_limite_convocation(j0, procedure) if j0 else None
        jalons.append({"id": "C3", "jalon": "convocation",
                       "date": date.fromisoformat(conv.resultat["date_limite_convocation"]) if conv else None,
                       "etiquette": "Réglementaire" if ao else "Interne AFI"})
        jalons.append({"id": "C4", "jalon": "rapport_evaluation",
                       "date": delais.ajouter_jours_ouvrables(j0, delais.DELAIS["interne_rapport_evaluation"][0])
                       if j0 else None, "etiquette": "Interne AFI"})
        if ao:
            jalons.append({"id": "C5", "jalon": "avis_controle", "date": None, "etiquette": "Réglementaire"})
        jalons.append({"id": "C6", "jalon": "validite_offres",
                       "date": date.fromisoformat(delais.jalons_validite(j0).resultat["j120"]) if j0 else None,
                       "etiquette": "Interne AFI"})
    for j in jalons:
        j["date"] = j["date"].isoformat() if j["date"] else None
    return ResultatRegle(
        resultat={"procedure": procedure, "jalons": jalons, "date_publication": date_publication.isoformat(),
                  "date_limite_saisie": date_limite_offres is not None,
                  "hypotheses": ["publication de l'avis à la date indiquée (défaut : aujourd'hui)",
                                 "envoi en évaluation le jour de l'ouverture"]},
        formule="publication + 30 j (Art. 53, appel d'offres) = date limite = ouverture ; convocation − 3 j ouvrables ; "
                "rapport + 15 j ouvrables (interne) ; J120 = date limite + 1 + 120 j (pilotage AFI)",
        entrees={"procedure": procedure, "date_publication": date_publication.isoformat(),
                 "date_limite_offres": date_limite_offres.isoformat() if date_limite_offres else None},
        source=Source(texte="Calendrier indicatif AFI-Pilot (moteur de délais)", article=None), etiquette="Indicatif")


# ---------------------------------------------------------------- match with the plan and the tracking table
# Families of objects (FR / EN / arabizi words and Arabic stems, normalised): two objets of the same family are
# the same kind of purchase. ponytail: small hand list; extend it when a real objet is missed.
FAMILLES = {
    "materiel_informatique": ["ordinateur", "pc", "laptop", "imprimante", "serveur", "materiel informatique",
                              "computer", "printer", "معدات الاعلامي", "معدات اعلامي", "حاسوب", "حواسيب", "كمبيوتر"],
    "logiciels": ["licence", "logiciel", "software", "license", "ترخيص", "تراخيص", "برمجي", "منظومات اعلامي"],
    "reseau": ["reseau", "network", "الشبكه المعلوماتي", "الشبكة المعلوماتي"],
    "mobilier": ["mobilier", "meuble", "furniture", "اثاث"],
    "vehicules": ["vehicule", "voiture", "vehicle", "وسائل نقل", "سيارات"],
    "fournitures_bureau": ["fournitures de bureau", "papeterie", "consommable", "office supplies", "مواد مكتبي",
                           "مواد ورقي", "مستهلكات"],
    "assurance": ["assurance", "insurance", "تامين"],
    "formation": ["formation", "training", "تكوين", "دورات تكويني"],
}


def _norm(t: str) -> str:
    from app.marches.legal.search import normaliser
    return normaliser(t or "")


def familles(objet: str) -> set[str]:
    q = _norm(objet)
    return {f for f, mots in FAMILLES.items()
            if any((re.search(rf"\b{re.escape(_norm(m))}s?\b", q) if re.match(r"[a-z]", _norm(m)) else _norm(m) in q)
                   for m in mots)}


def rapprocher_besoin(objet: str, nature: str, plan: list[LignePlan], marches: list[Marche], statut_de) -> ResultatRegle:
    """Lines of the 2026 plan and marchés of the tracking table of the same nature; those of the same family of
    objects are « rapprochés » (to be confirmed by the buyer). The others of the same nature feed the Art. 9 reminder."""
    fam = familles(objet)
    proches, autres = [], []
    for p in plan:
        if classer_besoin(p.objet).resultat["nature"] != nature:
            continue
        x = {"source": "plan", "feuille": p.feuille, "numero": p.numero, "objet": p.objet,
             "cout_estime_dt": p.cout_estime_dt, "procedure": p.procedure}
        (proches if fam & familles(p.objet) else autres).append(x)
    for m in marches:
        if not m.objet or classer_besoin(m.objet).resultat["nature"] != nature:
            continue
        x = {"source": "suivi", "reference": m.reference, "numero": m.numero, "objet": m.objet,
             "statut": statut_de(m), "montant_contrat": m.montant_contrat}
        (proches if fam & familles(m.objet) else autres).append(x)
    for i, x in enumerate(proches, 1):
        x["id"] = f"R{i}"
    for i, x in enumerate(autres, 1):
        x["id"] = f"F{i}"
    au_plan = any(x["source"] == "plan" for x in proches)
    return ResultatRegle(
        resultat={"nature": nature, "familles": sorted(fam), "rapproches": proches, "meme_nature": autres,
                  "programme_plan": au_plan, "non_programme": not au_plan,
                  "fractionnement_a_verifier": bool(proches or autres),
                  "nombre": len(proches) + len(autres), "filtre": f"nature={nature}"},
        formule="même nature (classifieur) et même famille d'objets → rapproché (à confirmer par l'acheteur) ; "
                "aucune ligne du plan rapprochée → marché non programmé (à vérifier)",
        entrees={"objet": objet, "nature": nature},
        source=Source(texte="Plan prévisionnel AFI 2026 et tableau de suivi « آجال الصفقات »"), etiquette="Indicatif")


# ---------------------------------------------------------------- request parsing (quantity, designation)
QUANTITE = re.compile(r"(?<![\d/.,])(\d{1,4})\s+(?!dt\b|tnd\b|dinars?\b|د\b|دينار|%|jours?\b|j\b|days?\b|يوم|ايام|أيام|"
                      r"mois\b|ans?\b|k\b|ألف|الف|mille\b)([^\W\d_][\w'’-]*(?:\s+(?:de|d'|du|des|en|à|متاع)?\s*"
                      r"[^\W\d_][\w'’-]*){0,2})", re.I)
STOP = {"pour", "a", "à", "et", "avec", "dans", "lel", "لفائدة", "for", "with", "and", "w"}


def quantite_designation(question: str) -> tuple[int | None, str | None]:
    """« 50 ordinateurs portables » -> (50, "ordinateurs portables"); years and amounts are not quantities."""
    for m in QUANTITE.finditer(question):
        n = int(m.group(1))
        if 1900 <= n <= 2100:
            continue
        mots = []
        for w in m.group(2).split():
            if w.lower() in STOP:
                break
            mots.append(w)
        return n, " ".join(mots).rstrip(".,;:") or None
    return None, None


# The short objet of a request: the noun phrase of the purchase, not the whole sentence.
ACHAT = re.compile(r"(?:acqu[eé]rir|acheter|achat|acquisition|nechri\w*|n?shri\w*|buy|purchase|acquire|procure|"
                   r"شراء|اشتراء|اقتناء|نشري\w*|نشرِ\w*|تقتني|نقتني|نقتنو|اقتني)\s+"
                   r"(?:(?:de|du|des|un|une|les|le|la|some|a|an|the|متاع)\s+|d['’]|l['’])*([^.!?؟;,،\n]+)", re.I)


def objet_court(question: str, repli: bool = True) -> str | None:
    """« 50 ordinateurs » for the jury sentence; « licences antivirus » without a quantity; else the first sentence
    (`repli=False`: None instead, the caller uses a neutral objet).
    ponytail: verb list by hand; an unknown verb falls back to the first sentence (capped at 10 words)."""
    n, designation = quantite_designation(question)
    if n and designation:
        return f"{n} {designation}"
    m = ACHAT.search(question)
    if m:
        mots = []
        for w in m.group(1).split():
            if w.lower() in STOP:
                break
            mots.append(w)
        if mots:
            return " ".join(mots[:4])
    if not repli:
        return None
    return " ".join(re.split(r"[.!?؟\n]", question.strip())[0].split()[:10])
