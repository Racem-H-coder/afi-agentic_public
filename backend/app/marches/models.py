from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, WithJsonSchema

Etiquette = Literal["Réglementaire", "Contractuel", "Interne AFI", "Indicatif"]

DECRET = "Décret 2014-1039"
VERSION = "consolidée 2018-416"
LIEN_DECRET = "https://www.lois.tn/doc/16035?text=fr"


class Message(BaseModel):
    """Verdict in the three UI languages, rendered from the quality templates (templates/fr|ar|derja_ar.yaml)."""
    fr: str | None = None
    ar: str | None = None
    tn: str | None = None


class Source(BaseModel):
    texte: str
    article: str | None = None
    version: str | None = None
    lien: str | None = None
    # {fr, ar, tn} of the three fields above, filled by the API (textes.localiser_source); the French fields stay
    textes: Message | None = None
    versions: Message | None = None
    articles_libelles: Message | None = None


def dt(x: float) -> str:
    """French amount format: 1 234 567,890"""
    return f"{x:,.3f}".replace(",", " ").replace(".", ",")


def source_decret(article: str) -> Source:
    return Source(texte=DECRET, article=article, version=VERSION, lien=LIEN_DECRET)


class ResultatRegle(BaseModel):
    # object specific to each rule (keys documented in /docs per endpoint); no runtime check: rules put tuples, dates…
    resultat: Annotated[Any, WithJsonSchema({"type": "object", "additionalProperties": True, "title": "Resultat"})]
    formule: str
    entrees: dict[str, Any]
    source: Source
    etiquette: Etiquette
    message: Message | None = None  # filled by the API (gabarits.messages); the rules stay pure
    formules: Message | None = None  # {fr, ar, tn} of `formule`, symbols and figures unchanged (API only)
    libelles_entrees: dict[str, Message] | None = None  # displayed name of each key of `entrees`
    valeurs_entrees: dict[str, Message] | None = None  # displayed value of the inputs that are codes (nature…)


class LignePlan(BaseModel):
    feuille: Literal["appel_offres", "consultation"]
    numero: int
    objet: str
    cout_estime_dt: float  # converted from thousands of DT; HT/TTC unknown
    delai_jours: int | None = None
    procedure: Literal["appel_offres", "simplifiee", "consultation"]
    procedure_texte: str | None = None
    financement: str | None = None
    dates_prevues: dict[str, str | None] = {}  # label -> "YYYY-MM" (or raw text if unparsed)
    source: str = "excel"  # « saisie assistant » for a plan line added through the assistant (action ajouter_plan)
    badge: str | None = None


class LigneSuivi(BaseModel):
    numero: int | None = None  # parent N°; lots inherit it
    reference: str | None = None
    lot: str | None = None
    objet: str | None = None
    nature_ao: Literal["ordinaire", "simplifiee", "cadre"] | None = None
    delai_contractuel: int | None = None
    etat_texte: str | None = None  # col 7/8/9 free text (publication, evaluation, not received)
    progression: str | None = None
    attributaire: str | None = None
    infructueux: bool = False
    non_programme: bool = False
    date_insertion_plan: date | None = None
    date_insertion_tuneps: date | None = None
    date_ouverture: datetime | None = None
    date_envoi_evaluation: date | None = None
    date_reception_rapport: date | None = None
    autorisation_dg: bool | None = None
    date_limite_plus1: datetime | None = None
    j60: datetime | None = None
    j90: datetime | None = None
    j120: datetime | None = None
    j120_45: datetime | None = None
    num_cm: str | None = None
    date_soumission_cm: date | None = None
    avis_cm: str | None = None
    num_ca: str | None = None
    date_ca: date | None = None
    observation_ca: str | None = None
    date_signature_pdg: date | None = None
    date_enregistrement: date | None = None
    montant_contrat: float | None = None


class OffreSaisie(BaseModel):
    """Offer entered through the assistant (table offres), never a decision: no compliance, no ranking."""
    id: int
    soumissionnaire: str
    montant: float
    date_depot: date | None = None
    source: str = "saisie assistant"
    badge: str = "saisie assistant, à valider"


class Marche(LigneSuivi):
    lots: list[LigneSuivi] = []
    # Fields an admin can enter through the assistant (actions.py overlay; never written into the Excel rows)
    nature: Literal["travaux", "tic", "fournitures_services", "etudes"] | None = None
    procedure_prevue: Literal["consultation", "simplifiee", "appel_offres"] | None = None
    montant_estime: float | None = None
    ttc: bool | None = None
    date_publication_prevue: date | None = None
    date_limite_prevue: date | None = None
    date_ouverture_prevue: date | None = None
    observations: str | None = None
    source: str = "excel"  # « saisie assistant » for a marché entered through the assistant
    badge: str | None = None  # « saisie assistant, à valider » on a marché entered or corrected through the assistant
    champs_saisis: list[str] = []
    offres: list[OffreSaisie] = []


class Alerte(BaseModel):
    code: str
    niveau: Literal["rouge", "orange", "info"]
    reference: str | None
    objet: str | None
    message: str  # French, kept for compatibility
    messages: Message | None = None  # fr / ar / tn
    regle: ResultatRegle | None = None
    plan_numero: int | None = None  # PLAN_NON_LANCE: line of the plan (feuille « طلبات العروض »); reference is then null
