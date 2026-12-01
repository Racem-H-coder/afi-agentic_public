"""Art. 5 / 50 / 41 thresholds and nature classification (estimated value, TTC, DT)."""
import re
from fractions import Fraction
from pathlib import Path
from typing import Literal

import yaml

from app.marches.models import ResultatRegle, dt, Source, source_decret

Nature = Literal["travaux", "tic", "fournitures_services", "etudes"]
Procedure = Literal["consultation", "simplifiee", "appel_offres"]

LIBELLES = {
    "travaux": "Travaux",
    "tic": "Études et fournitures/services du secteur informatique et TIC",
    "fournitures_services": "Fournitures de biens ou services (autres secteurs)",
    "etudes": "Études (autres secteurs)",
}
PROCEDURES = {
    "consultation": "Consultation (Art. 5)",
    "simplifiee": "Procédure simplifiée (Art. 50)",
    "appel_offres": "Appel d'offres (Art. 41)",
}
RANG = {"consultation": 0, "simplifiee": 1, "appel_offres": 2}

# Art. 50 band [bas, haut] per nature. Below bas -> consultation (Art. 5), above haut -> AO (Art. 41).
# Verified on the text: Art. 5 « supérieur ou égal à » / « يساوي أو يفوق » -> marché, so consultation is strict (<);
# Art. 50 « De X à Y » / « من X إلى Y » -> bounds inclusive.
BANDES_ART50: dict[str, tuple[int, int]] = {
    "travaux": (200_000, 500_000),
    "tic": (100_000, 200_000),
    "fournitures_services": (100_000, 300_000),
    "etudes": (50_000, 100_000),
}

# Ordered: first match wins. TIC before études (a TIC study is TIC), études before travaux
# ("مهمة إدارة و تنسيق و مراقبة أشغال..." is a supervision study, not works).
MOTS_CLES: list[tuple[str, list[str]]] = [
    ("tic", ["منظومات اعلامية", "معدات الاعلامية", "الشبكة المعلوماتية"]),
    ("etudes", ["مهمة ادارة و تنسيق و مراقبة", "مهمة ادارة", "مهمة مراقبة", "دراسة"]),  # « وتنسيق » written attached too
    ("fournitures_services", ["اقتناء", "تامين", "تكوينية"]),
    ("travaux", ["اشغال", "تهيئة", "انجاز"]),
]
MOTS_FAIBLES = {"انجاز"}  # "إنجاز مشروع..." alone does not prove works


def normaliser(texte: str) -> str:
    t = re.sub("[إأآٱ]", "ا", texte or "")
    t = t.replace("ـ", "")
    return re.sub(r"\s+", " ", t).strip()


def classer_nature(objet: str, choix_manuel: Nature | None = None) -> ResultatRegle:
    entrees = {"objet": objet, "choix_manuel": choix_manuel}
    if choix_manuel:
        return ResultatRegle(
            resultat={"nature": choix_manuel, "libelle": LIBELLES[choix_manuel], "methode": "manuel",
                      "confiance": "forte", "alternatives": []},
            formule="nature = choix manuel de l'acheteur (prioritaire)",
            entrees=entrees, source=Source(texte="Saisie acheteur public"), etiquette="Interne AFI")
    t = normaliser(objet)
    for nature, mots in MOTS_CLES:
        for mot in mots:
            if mot in t:
                faible = mot in MOTS_FAIBLES
                return ResultatRegle(
                    resultat={"nature": nature, "libelle": LIBELLES[nature], "methode": "heuristique",
                              "mot_cle": mot, "confiance": "faible" if faible else "forte",
                              "alternatives": ["fournitures_services"] if faible else []},
                    formule=f"mot-clé « {mot} » trouvé dans l'objet → {LIBELLES[nature]}",
                    entrees=entrees,
                    source=Source(texte="Heuristique AFI-Pilot (mots-clés de l'objet) — à confirmer par l'acheteur"),
                    etiquette="Indicatif")
    return ResultatRegle(
        resultat={"nature": None, "methode": "heuristique", "confiance": "aucune", "alternatives": list(LIBELLES)},
        formule="aucun mot-clé reconnu → nature à saisir par l'acheteur",
        entrees=entrees, source=Source(texte="Heuristique AFI-Pilot (mots-clés de l'objet)"), etiquette="Indicatif")


CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"
ZONE_CRITIQUE_DEFAUT = 20  # % below the upper bound of the tranche ([Interne AFI], config.yaml: zone_critique_pct)
MESSAGES_ZONE_CRITIQUE = {  # same wording as the zone_critique lines of the 4 templates, without the amounts
    "fr": "Estimation proche du seuil [Interne AFI] : si les offres le dépassent, la commission constate le "
          "dépassement et le dossier remonte à la commission supérieure ; anticiper.",
    "ar": "التقدير قريب من العتبة [داخلي] : إذا تجاوزتها العروض، تعاين اللجنة هذا التجاوز ويحال الملف إلى اللجنة الأعلى ؛ "
          "يتعين الاستباق.",
    "derja_ar": "التقدير قريب من العتبة [داخلي] : كان العروض تعداتها، اللجنة تثبت التجاوز والملف يطلع للجنة الأعلى ؛ "
                "لازم نستبقو.",
    "en": "Estimate close to the threshold [AFI internal]: if the offers exceed it, the commission records the excess "
          "and the file goes up to the higher commission; anticipate.",
}
MESSAGE_ZONE_CRITIQUE = MESSAGES_ZONE_CRITIQUE["fr"]  # French text kept in `zone_critique_message` (compatibility)


def message_zone_critique(langue: str) -> str:
    """Language of the answer (fr | ar | derja_ar | tn | arabizi | en); arabizi and tn: derja in Arabic script."""
    return MESSAGES_ZONE_CRITIQUE[{"arabizi": "derja_ar", "tn": "derja_ar"}.get(langue, langue)]


def zone_critique_pct() -> float:
    v = (yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}).get("zone_critique_pct")
    return float(v) if isinstance(v, (int, float)) and 0 <= v < 100 else float(ZONE_CRITIQUE_DEFAUT)


def zone_critique(nature: Nature, montant: float, procedure: Procedure) -> dict:
    """Estimate within `zone_critique_pct` % below the upper bound of its tranche (consultation: Art. 5 threshold, strict;
    procédure simplifiée: Art. 50 upper bound, included). An appel d'offres has no upper bound. Bounds of the zone included."""
    bas, haut = BANDES_ART50[nature]
    borne = {"consultation": bas, "simplifiee": haut}.get(procedure)
    pct = zone_critique_pct()
    actif = borne is not None and montant >= borne * (100 - Fraction(str(pct))) / 100
    return {"zone_critique": bool(actif), "zone_critique_borne": borne if actif else None, "zone_critique_pct": pct,
            "zone_critique_message": MESSAGE_ZONE_CRITIQUE if actif else None, "zone_critique_etiquette": "Interne AFI"}


def recommander_procedure(nature: Nature, montant_ttc: float, estimation: bool = True) -> ResultatRegle:
    """`estimation=False` (amount of a contract already awarded): no critical zone, the offers are known."""
    bas, haut = BANDES_ART50[nature]
    if montant_ttc < bas:
        proc, art, formule = "consultation", "5", f"{dt(montant_ttc)} < {dt(bas)} → consultation"
    elif montant_ttc <= haut:
        proc, art, formule = "simplifiee", "50", f"{dt(bas)} ≤ {dt(montant_ttc)} ≤ {dt(haut)} → procédure simplifiée"
    else:
        proc, art, formule = "appel_offres", "41", f"{dt(montant_ttc)} > {dt(haut)} → appel d'offres"
    zone = zone_critique(nature, montant_ttc, proc) if estimation else {
        **zone_critique(nature, 0, proc), "zone_critique": False, "zone_critique_borne": None, "zone_critique_message": None}
    return ResultatRegle(
        resultat={"procedure": proc, "libelle": PROCEDURES[proc], "bande_art50": [bas, haut], **zone},
        formule=formule,
        entrees={"nature": nature, "montant_ttc": montant_ttc},
        source=source_decret(art), etiquette="Réglementaire")


def tranche(nature: Nature, procedure: Procedure) -> tuple[int | None, int | None]:
    """(lower, upper) amounts of a procedure for a nature, None when the side is open. Art. 50 bounds are included:
    consultation is strictly below the lower one (Art. 5), the appel d'offres strictly above the upper one (Art. 41)."""
    bas, haut = BANDES_ART50[nature]
    return {"consultation": (None, bas), "simplifiee": (bas, haut), "appel_offres": (haut, None)}[procedure]


NON_RECOMMANDE = "Non recommandé [Interne AFI] : la pratique de l'AFI est de rester dans la procédure de la tranche."
NON_RECOMMANDE_ART50 = ("Non recommandé [Interne AFI] : le texte arabe du décret, qui fait foi, prévoit la procédure simplifiée pour cette "
                        "tranche (le texte français dit « peuvent ») ; la pratique de l'AFI est de rester dans la procédure de la tranche.")


RESERVE_ESTIMEE = "le seuil porte sur la valeur estimée, pas sur le montant du contrat"
RESERVE_TTC_INCONNU = "le seuil est exprimé TTC ; on ignore si ce montant est HT ou TTC"
RESERVE_HT = "le seuil est exprimé TTC ; ce montant est HT"
RESERVES_LOC = {  # French reserve -> interface language
    RESERVE_ESTIMEE: {"ar": "تحتسب العتبة على أساس القيمة التقديرية وليس على أساس مبلغ العقد.",
                      "tn": "العتبة تتحسب على القيمة التقديرية، موش على مبلغ العقد.",
                      "en": "the threshold applies to the estimated value, not to the contract amount"},
    RESERVE_TTC_INCONNU: {"ar": "العتبة محتسبة باعتبار جميع الأداءات ؛ ولا يعرف إن كان هذا المبلغ باعتبار الأداءات أو دونها.",
                          "tn": "العتبة محسوبة بالأداءات، وما نعرفوش المبلغ هذا بالأداءات ولا بلاش.",
                          "en": "the threshold is expressed taxes included, and it is not known whether this amount includes taxes"},
    RESERVE_HT: {"ar": "العتبة محتسبة باعتبار جميع الأداءات ؛ وهذا المبلغ دون اعتبار الأداءات.",
                 "tn": "العتبة محسوبة بالأداءات، والمبلغ هذا بلاش أداءات.",
                 "en": "the threshold is expressed taxes included; this amount excludes taxes"},
}


def reserves_localisees(reserves: list[str], langue: str | None) -> list[str]:
    """The reserves in `langue` (ar / tn / en, French otherwise)."""
    return [RESERVES_LOC.get(x, {}).get(langue, x) for x in reserves]


def verifier_procedure(nature: Nature, montant: float, procedure_choisie: Procedure,
                       valeur_estimee: bool = True, ttc: bool | None = True) -> ResultatRegle:
    """statut: conforme | non_recommande | anomalie | a_verifier.

    non_recommande (AFI practice, [Interne AFI]): a procedure HEAVIER than the one of the tranche. Art. 50 divergence: the
    Arabic text (which prevails) has no « peuvent » (« يتم إبرام … باعتماد الإجراءات المبسّطة »), the French one does; the AFI
    stays in the procedure of the tranche (commissions and circuits differ by tranche). Never an « anomalie ».

    The thresholds apply to the *estimated TTC* value. If the amount is a contract amount, or its
    HT/TTC basis is unknown, a mismatch is reported as `a_verifier`, never as a firm anomaly.
    """
    reco = recommander_procedure(nature, montant, estimation=valeur_estimee)
    requise = reco.resultat["procedure"]
    reserves = []
    if not valeur_estimee:
        reserves.append(RESERVE_ESTIMEE)
    if ttc is not True:
        reserves.append(RESERVE_TTC_INCONNU if ttc is None else RESERVE_HT)

    mentions = []
    if RANG[procedure_choisie] > RANG[requise]:
        statut = "non_recommande"
        mentions.append({"etiquette": "Interne AFI", "texte": "procédure plus lourde que celle de la tranche : non recommandé"})
        message = (f"{PROCEDURES[procedure_choisie]} compatible avec le minimum requis ({PROCEDURES[requise]}). "
                   + (NON_RECOMMANDE_ART50 if requise == "simplifiee" else NON_RECOMMANDE))
    elif RANG[procedure_choisie] == RANG[requise]:
        statut = "conforme"
        message = f"{PROCEDURES[procedure_choisie]} compatible avec le minimum requis ({PROCEDURES[requise]})."
    else:
        statut = "a_verifier" if reserves else "anomalie"
        message = (f"{PROCEDURES[procedure_choisie]} choisie, mais pour {dt(montant)} DT "
                   f"la règle impose au minimum : {PROCEDURES[requise]}.")
        if reserves:
            message += " À vérifier : " + " ; ".join(reserves) + "."
    return ResultatRegle(
        resultat={"statut": statut, "procedure_choisie": procedure_choisie, "procedure_requise": requise,
                  "message": message, "reserves": reserves, "mentions": mentions,
                  **{k: v for k, v in reco.resultat.items() if k.startswith("zone_critique")}},
        formule=reco.formule,
        entrees={"nature": nature, "montant": montant, "procedure_choisie": procedure_choisie,
                 "valeur_estimee": valeur_estimee, "ttc": ttc},
        source=reco.source, etiquette="Réglementaire")


def controler_ligne(objet: str, montant: float, procedure_choisie: Procedure,
                    nature_manuelle: Nature | None = None, valeur_estimee: bool = True,
                    ttc: bool | None = None) -> dict:
    """Classify + check. If the nature is a weak guess and any plausible nature gives a different
    verdict, the line is flagged `nature_a_confirmer`: the tool does not decide alone."""
    cls = classer_nature(objet, nature_manuelle)
    nature = cls.resultat["nature"]
    if nature is None:
        return {"statut": "nature_a_confirmer", "classification": cls, "verification": None, "alternatives": {}}
    verif = verifier_procedure(nature, montant, procedure_choisie, valeur_estimee, ttc)
    alts = {a: verifier_procedure(a, montant, procedure_choisie, valeur_estimee, ttc)
            for a in cls.resultat["alternatives"]}
    statut = verif.resultat["statut"]
    if any(v.resultat["statut"] != statut for v in alts.values()):
        statut = "nature_a_confirmer"
    return {"statut": statut, "classification": cls, "verification": verif, "alternatives": alts}


def bandes(nature: Nature) -> ResultatRegle:
    """Thresholds for a nature, when no amount is given (Art. 5 / 50 / 41)."""
    bas, haut = BANDES_ART50[nature]
    return ResultatRegle(
        resultat={"nature": nature, "libelle": LIBELLES[nature], "consultation_en_dessous_de": bas,
                  "procedure_simplifiee_de": bas, "procedure_simplifiee_a": haut, "appel_offres_au_dela_de": haut},
        formule=f"consultation < {dt(bas)} (Art. 5) ; procédure simplifiée de {dt(bas)} à {dt(haut)} DT TTC (Art. 50) ; "
                f"appel d'offres au-delà (Art. 41)",
        entrees={"nature": nature}, source=source_decret("50"), etiquette="Réglementaire")
