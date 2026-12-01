"""Deadline engine: legal / internal / contractual / indicative. Pure functions, injectable `aujourdhui`."""
from datetime import date, datetime, timedelta
from pathlib import Path

import holidays
import yaml

from app.marches.models import ResultatRegle, Source, source_decret

RAPPEL_JOURS = 5  # reminder threshold: internal management parameter, creates no legal deadline

# Decision: legal deadlines are calendar days unless the text says "ouvrables" (Art. 51); the
# assumption is displayed in every result.
DELAIS = {
    "art72_avis_controle": (20, "calendaires", "72", "Avis de la commission de contrôle sur le rapport d'évaluation",
                            "réception d'un dossier complet (documents et éclaircissements requis)"),
    "art101_decomptes_travaux": (8, "calendaires", "101", "Constatation et acceptation des décomptes provisoires de travaux",
                                 "terme fixé par le marché ou, à défaut, demande du titulaire avec justifications"),
    "art101_constatation_fournitures": (15, "calendaires", "101", "Constatation des prestations de fournitures et services",
                                        "livraison"),
    "art102_notification_motifs": (15, "calendaires", "102", "Notification des motifs empêchant l'acompte ou le paiement pour solde",
                                   "constatation"),
    "art103_mandatement": (30, "calendaires", "103", "Mandatement / émission de l'acte équivalent",
                           "constatation des droits à acomptes ou solde, ou régularisation du dossier (Art. 102)"),
    "art103_mandatement_cas_45j": (45, "calendaires", "103",
                                   "Mandatement — projets de bâtiments civils réalisés par le maître d'ouvrage délégué",
                                   "constatation des droits à acomptes ou solde, ou régularisation du dossier (Art. 102)"),
    "art103_paiement_comptable": (15, "calendaires", "103", "Paiement par le comptable public / agent habilité",
                                  "réception de l'ordre de paiement (pièces justificatives complètes)"),
    "art104_soumission_reglement_definitif": (90, "calendaires", "104", "Soumission du règlement définitif à la commission de contrôle",
                                              "réception définitive"),
    "art104_examen_reglement_definitif": (20, "calendaires", "104", "Examen du règlement définitif par la commission",
                                          "réception de toutes les pièces et éclaircissements requis"),
    "art84_demande_resiliation": (45, "calendaires", "84", "Demande écrite de résiliation par le titulaire (augmentation au-delà de la limite)",
                                  "réception de l'acte entraînant l'augmentation"),
    "interne_rapport_evaluation": (15, "ouvrables", None, "Établissement / transmission du rapport d'évaluation",
                                   "réception ou transfert du dossier complet par le secrétariat"),
}

CONFIG = Path(__file__).resolve().parents[1] / "config.yaml"
NON_VERSEE = "paramètre interne — note DG non versée, à valider"


def note_dg() -> str:
    """Reference of the DG note behind the internal 15-day deadline ("" while it has not been provided)."""
    return str((yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}).get("note_dg_reference") or "").strip()


def statut_parametre_interne() -> str:
    ref = note_dg()
    return f"paramètre interne — {ref}" if ref else NON_VERSEE


def source_interne() -> Source:
    return Source(texte=f"Note de la Direction générale AFI ({note_dg() or 'non versée : référence et date à fournir'})",
                  article="délai interne — non prévu par le décret 2014-1039")
SOURCE_EXCEL = Source(texte="Tableau de suivi AFI « آجال الصفقات »", article="colonnes J60 / J90 / J120 / J120−45")


def _jour(d: date | datetime) -> date:
    return d.date() if isinstance(d, datetime) else d


FERIES_TN = holidays.country_holidays("TN")  # religious holidays are estimates (« تقديري »)
HYPOTHESE_OUVRABLES = ("Jours ouvrables = lundi–vendredi hors jours fériés tunisiens (librairie `holidays`) ; "
                       "dates des fêtes religieuses estimées.")


def est_ouvrable(d: date) -> bool:
    return d.weekday() < 5 and d not in FERIES_TN


def ajouter_jours_ouvrables(d: date, n: int) -> date:
    """n > 0 forwards, n < 0 backwards."""
    pas = timedelta(days=1 if n > 0 else -1)
    n = abs(n)
    while n > 0:
        d += pas
        if est_ouvrable(d):
            n -= 1
    return d


def _statut(echeance: date, aujourdhui: date, realise: date | None) -> tuple[str, int]:
    restant = (echeance - aujourdhui).days
    if realise:
        return ("respecte" if realise <= echeance else "realise_en_retard"), restant
    if restant < 0:
        return "depasse", restant
    return ("imminent" if restant <= RAPPEL_JOURS else "en_cours"), restant


def echeance(code: str, date_declencheur: date | datetime, aujourdhui: date | None = None,
             date_realisation: date | datetime | None = None) -> ResultatRegle:
    jours, unite, article, libelle, declencheur = DELAIS[code]
    aujourdhui = aujourdhui or date.today()
    d0 = _jour(date_declencheur)
    fin = ajouter_jours_ouvrables(d0, jours) if unite == "ouvrables" else d0 + timedelta(days=jours)
    realise = _jour(date_realisation) if date_realisation else None
    statut, restant = _statut(fin, aujourdhui, realise)
    interne = article is None
    return ResultatRegle(
        resultat={"code": code, "libelle": libelle, "echeance": fin.isoformat(), "statut": statut,
                  "jours_restants": restant, "declencheur": declencheur,
                  "categorie": "interne" if interne else "legal",
                  **({"statut_parametre": statut_parametre_interne()} if interne else {}),
                  "note": ("Délai interne AFI : jamais un délai légal du décret ; activable après validation de la note DG."
                           if interne else "Hypothèse : jours calendaires (le texte ne précise pas « ouvrables »)."),
                  **({"hypothese_ouvrables": HYPOTHESE_OUVRABLES} if unite == "ouvrables" else {})},
        formule=f"{d0.isoformat()} + {jours} jours {unite} = {fin.isoformat()}",
        entrees={"code": code, "date_declencheur": d0.isoformat(), "aujourdhui": aujourdhui.isoformat(),
                 "date_realisation": realise.isoformat() if realise else None},
        source=source_interne() if interne else source_decret(article),
        etiquette="Interne AFI" if interne else "Réglementaire")


def jalons_validite(date_ouverture: date | datetime, aujourdhui: date | None = None) -> ResultatRegle:
    """J60/J90/J120 from (opening + 1 day), as in the AFI Excel; J120−45 = last comfortable point to close."""
    aujourdhui = aujourdhui or date.today()
    dl1 = _jour(date_ouverture) + timedelta(days=1)
    j = {"date_limite_plus1": dl1, "j60": dl1 + timedelta(days=60), "j90": dl1 + timedelta(days=90),
         "j120": dl1 + timedelta(days=120)}
    j["j120_45"] = j["j120"] - timedelta(days=45)
    if aujourdhui > j["j120"]:
        niveau = "expiree"
    elif aujourdhui > j["j120_45"]:
        niveau = "rouge"
    elif aujourdhui > j["j60"]:
        niveau = "orange"
    else:
        niveau = "vert"
    return ResultatRegle(
        resultat={**{k: v.isoformat() for k, v in j.items()}, "niveau": niveau,
                  "jours_avant_j120": (j["j120"] - aujourdhui).days,
                  "jours_depuis_j120_45": (aujourdhui - j["j120_45"]).days,
                  "note": "Paramètres de pilotage AFI. La durée réelle de validité des offres est fixée par le "
                          "cahier des charges du marché."},
        formule=f"DL+1 = {dl1} ; J120 = DL+1 + 120 j = {j['j120']} ; J120−45 = {j['j120_45']}",
        entrees={"date_ouverture": _jour(date_ouverture).isoformat(), "aujourdhui": aujourdhui.isoformat()},
        source=SOURCE_EXCEL, etiquette="Interne AFI")


def date_limite_convocation(date_ouverture: date | datetime, procedure: str) -> ResultatRegle:
    """Latest date to convene: Art. 58 (opening commission) « au minimum trois jours ouvrables ».
    Art. 51 sets no convocation deadline for the simplified-procedure purchasing commission: the AFI CDC
    (section IV) applies the same 3 working days -> labelled Interne AFI, not regulatory."""
    d0 = _jour(date_ouverture)
    fin = ajouter_jours_ouvrables(d0, -3)
    simplifiee = procedure == "simplifiee"
    note = HYPOTHESE_OUVRABLES
    if simplifiee:
        note += (" L'article 51 ne fixe pas de délai de convocation pour la commission d'achats ; "
                 "règle reprise du CDC AFI (section IV), sur le modèle de l'article 58.")
    return ResultatRegle(
        resultat={"date_limite_convocation": fin.isoformat(), "unite": "ouvrables", "note": note},
        formule=f"{d0.isoformat()} − 3 jours ouvrables = {fin.isoformat()} (au plus tard)",
        entrees={"date_ouverture": d0.isoformat(), "procedure": procedure},
        source=Source(texte="CDC AFI — Agent IA marchés publics", article="section IV (cf. Art. 58)")
        if simplifiee else source_decret("58"),
        etiquette="Interne AFI" if simplifiee else "Réglementaire")
