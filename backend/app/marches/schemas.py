"""Response schemas of the AFI-Pilot API (the frontend generates its types from /openapi.json)."""
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator

from app.marches.models import Alerte, Etiquette, Marche, Message, ResultatRegle, Source
from app.marches.textes import AVERTISSEMENTS_DOCUMENT, MENTIONS_DOCUMENT

Role = Literal["agent_marches", "dg", "admin_juridique"]


class SourceEtiquetee(BaseModel):
    texte: str
    article: str | None = None
    version: str | None = None
    lien: str | None = None
    etiquette: Etiquette
    textes: Message | None = Field(None, description="texte en fr / ar / tn")
    versions: Message | None = Field(None, description="version en fr / ar / tn")
    articles_libelles: Message | None = Field(None, description="article non numérique en fr / ar / tn")

    @model_validator(mode="after")
    def _traduire(self):
        from app.marches import textes
        return textes.localiser_source(self)


class TauxInfructuosite(BaseModel):
    valeur_pct: float | None
    formule: str
    etiquette: Etiquette
    formules: Message | None = Field(None, description="formule en fr / ar / tn")


class Relance(BaseModel):
    reference: str | None
    lancement: int
    infructueux: bool


class Ecart(BaseModel):
    numero: int | None
    reference: str | None
    objet: str | None
    plan_numero: int | None
    score: float | None = None
    statut_rapprochement: str | None = None
    estime_dt: float | None = None
    attribue_dt: float | None = None
    ecart_pct: float | None = None
    procedure_plan: str | None = None
    procedure_suivi: str | None = None
    message: str | None = None


class MarcheRef(BaseModel):
    numero: int | None
    reference: str | None
    objet: str | None
    note: str | None = None


class ControlePlan(BaseModel):
    lignes: int
    anomalies: int
    natures_a_confirmer: list[str]


class Indicateur(BaseModel):
    """BF16: indicator defined and traceable (definition, formula, source, elements counted)."""
    code: str
    libelle: str
    valeur: int | float | None
    definition: str
    formule: str
    elements: list[str]
    source: str
    etiquette: Etiquette
    libelles: Message | None = Field(None, description="libelle en fr / ar / tn")
    definitions: Message | None = Field(None, description="definition en fr / ar / tn")
    formules: Message | None = Field(None, description="formule en fr / ar / tn")
    sources: Message | None = Field(None, description="source en fr / ar / tn")
    taux_pct: float | None = None
    consultations_hors_indicateur: int | None = None
    partiellement: list[str] | None = None
    sans_rapprochement_a_verifier: list[str] | None = None


class Indicateurs(BaseModel):
    programmes: Indicateur
    realises: Indicateur
    infructueux: Indicateur
    non_programmes: Indicateur


class RetardLancement(BaseModel):
    reference: str | None
    plan_numero: int
    mois_prevu_annonce: str = Field(description="Mois prévu au plan (« للإعلان عن المنافسة »), AAAA-MM")
    date_insertion_tuneps: date
    ecart_mois: int = Field(description="> 0 : lancé après le mois prévu ; < 0 : avant")
    statut_rapprochement: str | None
    etiquette: Etiquette
    formule: str
    formules: Message | None = Field(None, description="formule en fr / ar / tn")


class Echeance(BaseModel):
    reference: str | None
    objet: str | None
    type: Literal["avis_cm_csm", "decision_ca", "j120_45", "validite_offres"]
    libelle: str
    date: date
    jours_restants: int
    niveau: Literal["critique", "attention", "normal"] = Field(description="Urgence [Indicatif], d'après config.yaml")
    niveau_seuils: dict[str, int] = Field(description="critique_jours / attention_jours (bornes incluses), pour la légende")
    regle: str
    etiquette: Etiquette
    source: str
    note: str | None = None
    libelles: Message | None = Field(None, description="libelle en fr / ar / tn")
    notes: Message | None = Field(None, description="note en fr / ar / tn")
    regles: Message | None = Field(None, description="regle (formule du délai) en fr / ar / tn")
    sources: Message | None = Field(None, description="source en fr / ar / tn")


class Kpis(BaseModel):
    date_reference: str
    ingeree_le: str | None = None  # last ingestion of the Excel files (ISO), same value as /api/health base.ingeree_le
    marches_suivis: int
    unites_lots: int
    en_evaluation: list[str | None]
    attribues_non_signes: list[str | None]
    taux_infructuosite: TauxInfructuosite
    relances_multiples: list[Relance]
    montant_attribue_dt: float
    ecarts_estimation_attribution: list[Ecart]
    reserve_ecarts: str
    non_programmes_a_verifier: list[MarcheRef]
    controle_plan: ControlePlan
    indicateurs: Indicateurs
    retards_lancement: list[RetardLancement]


class Constat(BaseModel):
    code: str
    message: str
    details: dict[str, Any]


class LignePlanRef(BaseModel):
    numero: int
    objet: str
    montant_estime: float


class Qualite(BaseModel):
    constats_ingestion: list[Constat]
    rapprochements_manuels_a_valider: list[Ecart]
    lignes_plan_non_rapprochees: list[LignePlanRef]
    marches_absents_du_plan: list[MarcheRef]


class TrancheProcedure(BaseModel):
    """Amounts (DT TTC) of the procedure of the verdict. Bounds: see rules/seuils.tranche."""
    procedure: Literal["consultation", "simplifiee", "appel_offres"]
    min: int | None = Field(description="null : pas de borne basse (consultation)")
    max: int | None = Field(description="null : pas de borne haute (appel d'offres)")
    libelle: str = Field(description="Dans la langue demandée (`langue`, français par défaut)")
    libelles: dict[str, str] = Field(description="Le même libellé en fr, ar, tn et en")


class SimulationSeuilReponse(BaseModel):
    classification: ResultatRegle
    recommandation: ResultatRegle | None = None
    verification: ResultatRegle | None = None
    organes: ResultatRegle | None = None
    message: str | None = None
    tranche: TrancheProcedure | None = Field(None, description="Tranche de la procédure recommandée (celle du verdict)")
    commission_de_la_tranche: bool = Field(
        False, description="true : la commission affichée est celle de la tranche (procédure choisie plus lourde, "
                           "non recommandé), pas celle de la procédure choisie [Interne AFI] ; même calcul que le chat")
    commission_de_la_tranche_libelle: str | None = Field(
        None, description="Dans la langue demandée (`langue`) ; null si commission_de_la_tranche est false")
    commission_de_la_tranche_libelles: dict[str, str] | None = Field(
        None, description="Le même libellé en fr, ar, tn et en ; null si commission_de_la_tranche est false")


class OutilAppele(BaseModel):
    nom: str
    entrees: dict[str, Any]


class AffichageCorrection(BaseModel):
    """Correction prête à afficher dans les trois langues : nom du paramètre et valeurs avec leur unité."""
    parametre: Message
    ancien: Message | None = None
    nouveau: Message


class Correction(BaseModel):
    """Paramètre corrigé dans la conversation ; ancien / nouveau sont rendus en texte brut (« 450000 », « true »),
    `affichage` porte le texte formaté par langue (« 250 000 DT » / « 250 000 د »)."""
    parametre: str
    ancien: str | None = None
    nouveau: str
    affichage: AffichageCorrection | None = None

    @model_validator(mode="before")
    @classmethod
    def _affichage(cls, d):
        if not isinstance(d, dict) or d.get("affichage") is not None or "parametre" not in d:
            return d
        from app.marches import agent  # local import: agent imports the API layer
        p = d["parametre"]
        langues = {"fr": "fr", "ar": "ar", "tn": "derja_ar"}
        noms = agent.NOMS_PARAM.get(p, {})

        def msg(v):
            return {c: agent._valeur(p, v, l) for c, l in langues.items()}
        return {**d, "affichage": {"parametre": {c: noms.get(l, p) for c, l in langues.items()},
                                   "ancien": None if d.get("ancien") is None else msg(d["ancien"]), "nouveau": msg(d["nouveau"])}}

    @field_validator("ancien", "nouveau", mode="before")
    @classmethod
    def _texte(cls, v):
        if isinstance(v, float) and v.is_integer():
            return str(int(v))  # 450000.0 -> "450000"
        return v if v is None or isinstance(v, str) else str(v).lower() if isinstance(v, bool) else str(v)


class SerieGraphique(BaseModel):
    cle: str = Field(description="Clé de la série dans chaque ligne de `donnees` (dataKey Recharts)")
    libelle: str


class SeuilChat(BaseModel):
    """Verdict of the thresholds rule behind a seuil_procedure / preparer_marche answer (no need to call /simuler-seuil)."""
    statut: Literal["conforme", "non_recommande", "anomalie", "a_verifier", "nature_a_confirmer"] | None = Field(
        None, description="Verdict sur la procédure choisie ; null si aucune procédure n'a été choisie (préparation)")
    procedure_requise: Literal["consultation", "simplifiee", "appel_offres"]
    procedure_choisie: Literal["consultation", "simplifiee", "appel_offres"] | None = None
    montant: float = Field(description="Montant en DT, tel que lu dans la question ou le suivi")
    nature: Literal["travaux", "tic", "fournitures_services", "etudes"] | None = None
    zone_critique: bool = False
    zone_critique_message: str | None = Field(None, description="Dans la langue de la réponse ; null hors zone critique")
    commission_de_la_tranche: bool = Field(
        False, description="true : la commission affichée est celle de la tranche (procédure choisie plus lourde, "
                           "non recommandé), pas celle de la procédure choisie [Interne AFI]")
    commission_de_la_tranche_libelle: str | None = Field(
        None, description="Dans la langue de la réponse ; null si commission_de_la_tranche est false")
    etiquette: Etiquette = Field(
        description="Étiquette du verdict : Interne AFI pour non_recommande, Réglementaire sinon")


class GraphiqueChat(BaseModel):
    """Graphique explicatif (intention `statistique`) : séries calculées en Python sur le suivi AFI, jamais par le LLM.
    Format large pour Recharts : une ligne par valeur de x (clé `x`, libellé dans la langue de la réponse), une clé par série."""
    type: Literal["bar", "line", "pie"]
    titre: str
    sous_titre: str | None = None
    axe_x: str = Field(description="Titre de l'axe x ; la valeur de x est dans `donnees[i].x`")
    axe_y: str
    series: list[SerieGraphique]
    donnees: list[dict[str, str | float | int]]
    unite: str | None = None
    source: str
    etiquette: str
    explication: str


Tranche = Literal["consultation", "simplifiee", "appel_offres"]


class Occupation(BaseModel):
    """Fenêtre d'évaluation d'un marché (ouverture → J120) : charge de la commission de sa tranche."""
    id: str = Field(description="Référence du marché, « n° N » (suivi non lancé) ou « Plan n° N (AO|consultations) »")
    id_libelle: str | None = Field(None, description="`id` affiché dans la langue demandée (numéro inchangé)")
    objet: str
    source: Literal["suivi", "plan", "saisie"]
    tranche: Tranche
    ouverture: date
    fin: date = Field(description="J120 (ouverture + 1 j + 120 j)")
    estimee: bool = Field(description="true : ouverture estimée (mois du plan, placé au 15, ou date prévue saisie)")


class ChargeReference(BaseModel):
    """Charge de référence d'une commission (une par tranche)."""
    valeur: float = Field(description="Référence retenue : au-delà, contrainte « charge » en tension")
    origine: Literal["mediane_suivi", "config"] = Field(
        description="mediane_suivi : médiane mensuelle (mois avec activité) observée sur l'année de référence [Indicatif], « repère calculé sur "
                    "le suivi 2026, à fixer par l'AFI » ; config : charge_max_commission de config.yaml [Interne AFI]")
    mediane: float = Field(description="Médiane des mois avec activité de l'année de référence (au moins une fenêtre d'évaluation de la tranche touche le mois)")
    annee: int
    mois_au_dessus: int = Field(description="Mois de l'année de référence dont la charge dépasse la référence")
    etiquette: Etiquette


class ChargeCommission(BaseModel):
    nombre: int = Field(description="Marchés de la même tranche dont la fenêtre chevauche celle du créneau")
    maximum: float = Field(description="Charge de référence de la tranche : au-delà, contrainte en tension (voir charge_reference)")
    au_dela: int = Field(description="Marchés au-delà de la référence (arrondi supérieur) : seuls ceux-là retirent des points")
    tranche: Tranche
    marches: list[Occupation]


class PeriodeBaisse(BaseModel):
    code: str = Field(description="ramadan | aout | mois_MM")
    libelle: str | None = Field(None, description="Dans la langue demandée")
    debut: date
    fin: date
    estimee: bool = Field(description="true : dates estimées (Ramadan d'après l'Aïd el-Fitr, librairie holidays)")
    etiquette: Etiquette
    jours: int | None = Field(None, description="Jours de chevauchement avec le créneau (publication → décision)")


class Contrainte(BaseModel):
    code: Literal["mois_exclu", "preparation", "plan_art8", "publicite", "avis_controle", "validite_j120", "marge_j120_45",
                  "ca", "charge", "baisse"]
    statut: Literal["satisfaite", "tension"]
    etiquette: Etiquette
    article: str | None = None
    libelle: str = Field(description="Dans la langue demandée")
    jours: int | None = None
    nombre: int | None = None
    maximum: float | None = None
    mois: int | None = None


class PointScore(BaseModel):
    code: Literal["decision_apres_j120", "marge_j120_45", "charge", "baisse", "eloignement_souhait", "attente"]
    points: int = Field(description="Points retirés du score de départ 100 (négatif)")
    libelle: str


class Creneau(BaseModel):
    rang: int
    mois: str = Field(description="Mois de lancement AAAA-MM")
    publication: date = Field(description="Publication de l'avis : premier jour ouvrable du mois")
    ouverture: date = Field(description="Date limite = ouverture des plis (publication + délai de publicité, jour ouvrable)")
    fenetre_evaluation: dict[str, date] = Field(description="{debut: ouverture, fin: J120}")
    j120: date
    j120_45: date
    rapport: date = Field(description="Rapport d'évaluation : ouverture + 15 jours ouvrables [Interne AFI]")
    avis_controle: date | None = Field(None, description="Avis de la commission de contrôle : rapport + 20 j (Art. 72), AO seulement")
    ca_vise: date | None = Field(None, description="Première séance du CA après le rapport (ou l'avis) ; null pour une consultation")
    decision: date | None = Field(None, description="CA visé, ou rapport + avis du PDG pour une consultation")
    marge_j120_jours: int | None = None
    charge_fenetre: int = Field(description="Marchés de la tranche dont la fenêtre d'évaluation chevauche celle du créneau "
                                            "(base du score) ; = charge.nombre")
    charge_mois_ouverture: int = Field(description="Nombre affiché dans la case du calendrier (GET /planning) pour le mois "
                                                   "d'ouverture du créneau : marchés de la tranche dont la fenêtre touche ce mois")
    charge: ChargeCommission
    baisse: list[PeriodeBaisse]
    contraintes: list[Contrainte]
    en_tension: bool
    tensions: list[str]
    score: int = Field(description="100 moins les points du détail [Indicatif]")
    score_detail: list[PointScore]


class Planification(BaseModel):
    """Ordonnancement d'un nouveau projet : 3 meilleurs mois de lancement [Indicatif]. L'agent propose, l'acheteur décide."""
    objet: str
    nature: Literal["travaux", "tic", "fournitures_services", "etudes"]
    nature_libelle: str
    montant_estime_ttc: float
    ttc: bool | None = None
    reserve_ttc: bool = Field(description="true : base HT/TTC non confirmée (les seuils s'apprécient TTC)")
    tranche: Tranche
    tranche_libelle: str
    article_tranche: str | None = None
    zone_critique: bool
    zone_critique_message: str | None = Field(None, description="Dans la langue demandée")
    zone_critique_etiquette: Etiquette | None = Field(None, description="« Interne AFI » si zone_critique, sinon null")
    lancement_au_plus_tot: str = Field(description="AAAA-MM : aujourd'hui + préparation minimale")
    mois_souhaite: str | None = None
    mois_souhaite_ecarte: Literal["mois_exclu", "preparation"] | None = None
    creneaux: list[Creneau]
    examines: int
    tous_en_tension: bool
    tous_en_tension_message: str | None = Field(None, description="Dans la langue demandée ; null si tous_en_tension est false")
    non_places: int = Field(description="Marchés sans tranche ou sans date, non comptés dans la charge")
    charge_max_commission: float = Field(description="Charge de référence de la tranche du projet")
    charge_reference: dict[Tranche, ChargeReference]
    parametres: dict[str, Any]
    poids: dict[str, int]
    message: str = Field(description="Synthèse rédigée par gabarit, dans la langue demandée (tableau des 3 créneaux)")
    formule: str
    source: Source
    etiquette: Etiquette


class MoisPlanning(BaseModel):
    mois: str
    exclu: bool = Field(description="Mois sans lancement (janvier par défaut)")
    etiquette: Etiquette = Field(description="« Interne AFI » pour un mois exclu (consigne de l'expert, Art. 8 en appui), sinon « Indicatif »")
    charge: dict[str, int] = Field(description="Nombre de fenêtres d'évaluation par tranche qui touchent le mois")
    marches: dict[str, list[str]]
    au_dela_du_maximum: list[str]
    baisse: list[str] = Field(description="Codes des périodes de baisse de rythme qui touchent le mois")


class PlanningAnnuel(BaseModel):
    annee: int
    mois: list[MoisPlanning]
    periodes_baisse: list[PeriodeBaisse]
    ca: list[date] = Field(description="Séances du CA (paramètre, une par trimestre par défaut, [Indicatif])")
    mois_exclus: list[int]
    mois_exclus_etiquette: Etiquette = Field(description="Étiquette des mois exclus : « Interne AFI »")
    charge_max_commission: dict[Tranche, float] = Field(description="Charge de référence par tranche")
    charge_reference: dict[Tranche, ChargeReference]
    non_places: int
    occupations: list[Occupation]
    parametres: dict[str, Any]
    etiquette: Etiquette


class ActionProposee(BaseModel):
    """Saisie PROPOSÉE par l'assistant (rôle admin_juridique), stockée côté serveur : rien n'est écrit avant
    POST /admin/executer-action {action_id} avec X-Role et X-Admin-Pin. Le front n'en renvoie que l'id."""
    id: str
    type: Literal["ajouter_marche", "modifier_marche", "ajouter_offre", "ajouter_plan"]
    titre: str
    resume: str = Field(description="Champs et valeurs (avant → après pour une modification), dans la langue de la demande")
    donnees: dict[str, Any] = Field(description="Valeurs proposées (liste blanche de champs ; dates ISO, montants en DT)")
    avant: dict[str, Any] | None = Field(None, description="Valeurs actuelles des champs modifiés (modification seulement)")
    controles: list[str] = Field(description="Remarques du moteur de règles (seuils, nature, dates…) : affichées, jamais bloquantes")
    expire_a: datetime


class EvenementAction(BaseModel):
    horodatage: str
    evenement: Literal["proposition", "confirmation", "annulation", "retour_arriere"]
    role: str | None
    avant: Any = None
    apres: Any = None


class ResultatAction(BaseModel):
    action: ActionProposee
    statut: Literal["proposee", "executee", "annulee", "revenue"]
    message: str = Field(description="Texte à afficher, dans la langue de la demande")
    journal: list[EvenementAction] = Field(description="Audit de l'action : qui (rôle), quand, avant, après")


class ChoixChat(BaseModel):
    libelle: str
    valeur: str = Field(description="Message à envoyer quand le bouton est cliqué : complète l'intention en attente")


class ReponseChat(BaseModel):
    reponse: str
    langue: Literal["fr", "ar", "derja_ar", "arabizi", "en"]
    intention: str
    routage: str
    parametres: dict[str, Any]
    sources: list[SourceEtiquetee]
    outils: list[OutilAppele]
    avertissements: list[str]
    mode_llm: str = Field(description="groq:<modèle> | ollama:<modèle> (confidentiel, local) | local-fallback | aucun (…)")
    cles_llm: list[int] = Field(description="Index des clés Groq utilisées (jamais leur valeur)")
    audit_id: int | None = Field(None, description="Identifiant de l'entrée d'audit (pour POST /chat/signalement)")
    role: str | None = Field(None, description="Rôle appliqué au filtrage de la réponse")
    from_cache: bool = Field(False, description="Réponse servie depuis le cache de /chat (aucun appel LLM)")
    format: Literal["standard", "tableau", "bref", "detaille"] = Field(
        "standard", description="Format demandé (« en tableau », « résume », « détaille »…)")
    conversation_id: str | None = None
    correction: list[Correction] | None = Field(
        None, description="Paramètres corrigés pris en compte : [{parametre, ancien, nouveau}]")
    graphique: GraphiqueChat | None = Field(None, description="Graphique explicatif (intention statistique), sinon null")
    seuil: SeuilChat | None = Field(
        None, description="Intentions seuil_procedure et preparer_marche, quand un montant a été donné ou lu dans le suivi "
                          "(sinon null)")
    repli: Literal["budget_llm", "llm_indisponible", "garde_fou", "confidentiel_local_indisponible"] | None = Field(
        None, description="Pourquoi la réponse est un gabarit déterministe au lieu du texte du LLM : budget_llm (temps "
                          "dépassé), llm_indisponible, garde_fou (deux rédactions rejetées), confidentiel_local_indisponible "
                          "(mode confidentiel, Ollama injoignable) ; null = réponse normale. Le texte est dans avertissements.")
    action_proposee: ActionProposee | None = Field(
        None, description="Saisie proposée (intention action_proposee, rôle admin_juridique) : boutons Confirmer (PIN) / Annuler")
    planning: Planification | None = Field(
        None, description="Intention planifier : les 3 créneaux (même objet que POST /planifier, langue de la réponse), sinon null")
    suggestions: list[str] = Field(default_factory=list, description="2 à 3 questions de suite, choisies par intention (Python)")
    choix: list[ChoixChat] = Field(default_factory=list, description="Boutons quand l'assistant demande une précision")


class Signalement(BaseModel):
    audit_id: int
    motif: str = Field(min_length=1, max_length=2000)


class SignalementEnregistre(Signalement):
    id: int
    horodatage: str


class AppelAudit(BaseModel):
    nom: str
    entrees: dict[str, JsonValue] = {}
    sortie: JsonValue = None


class OutilsAudit(BaseModel):
    """Trace d'une réponse (masquée pour les rôles agent_marches et dg)."""
    model_config = ConfigDict(extra="allow")
    intention: str | None = None
    routage: str | None = None
    parametres: dict[str, JsonValue] | None = None
    cles_llm: list[int] | None = None
    appels: list[AppelAudit] = []
    conversation_id: str | None = None
    correction: list[dict[str, JsonValue]] | None = None


class SignalementAudit(BaseModel):
    horodatage: str
    motif: str


class EntreeAudit(BaseModel):
    id: int
    horodatage: str
    question: str
    langue: str
    intention: str | None
    mode_llm: str
    reponse: str
    avertissements: list[str]
    sources: list[SourceEtiquetee]
    outils: OutilsAudit | None = None
    signalements: list[SignalementAudit] = []
    from_cache: bool = False


class PageAudit(BaseModel):
    total: int
    page: int
    taille: int
    items: list[EntreeAudit]


class Rapprochement(BaseModel):
    plan_numero: int | None
    statut_rapprochement: str | None = None
    estime_dt: float | None = None
    ecart_pct: float | None = None
    mois_prevu_annonce: str | None = None
    date_insertion_tuneps: date | None = None
    ecart_lancement_mois: int | None = Field(None, description="[Indicatif] mois d'insertion TUNEPS − mois prévu au plan")


class FicheMarche(BaseModel):
    marche: Marche
    statut: str
    nature: ResultatRegle
    jalons: ResultatRegle | None
    controle_procedure: ResultatRegle | None
    rapprochement_plan: Rapprochement | None
    alertes: list[Alerte]


class Champ(BaseModel):
    libelle: str
    valeur: str | None = None
    a_completer: bool = False


class Section(BaseModel):
    titre: str
    texte: str | None = None
    champs: list[Champ] = []


class Signature(BaseModel):
    role: str
    nom: str | None = None
    verrouille: bool = True


class DetailCritere(BaseModel):
    """Figures behind a criterion (only the ones that apply to it)."""
    expiration: date | None = Field(None, description="J120 (validité des offres)")
    jours_restants: int | None = None
    jours_depasses: int | None = None
    lancement: int | None = Field(None, description="Numéro du lancement (relance)")
    ecart_pct: float | None = Field(None, description="Écart estimation du plan → montant attribué")
    echeance: date | None = Field(None, description="Échéance interne dépassée (rapport d'évaluation)")
    total: bool | None = Field(None, description="infructueux : marché entier (sinon certains lots)")
    lots_infructueux: int | None = None
    lots: int | None = None
    motifs: list[Literal["sans_plan", "dates"]] | None = Field(None, description="Données incohérentes ou à vérifier")


class CritereCriticite(BaseModel):
    code: str
    libelle: Message
    points: int
    etiquette: Etiquette
    detail: DetailCritere


class MarcheCritique(BaseModel):
    rang: int
    reference: str
    objet: str | None
    statut: str
    score: int
    criteres: list[CritereCriticite]


class Ponderation(BaseModel):
    code: str
    libelle: Message
    points: dict[str, int] = Field(description="Points par phase (en_evaluation / attribue_non_signe) ou « * » = toutes")


class Criticite(BaseModel):
    """Top N of the most critical marchés: transparent score = sum of the points of the criteria met."""
    date_reference: date
    evalues: int = Field(description="Marchés lancés évalués")
    critiques: int = Field(description="Marchés avec au moins un critère")
    limite: int
    seuil_ecart_pct: float
    classement: list[MarcheCritique]
    ponderations: list[Ponderation]
    formule: str
    etiquette: Etiquette
    source: Source
    a_valider: str
    message: Message = Field(description="Texte du classement en fr / ar / tn (mêmes gabarits que le chat)")


class DocumentProjet(BaseModel):
    type: Literal["avenant", "pv_ouverture", "preparation", "synthese_dg", "analyse_document", "comparatif_offres"]
    titre: str
    mention: Literal["PROJET À VALIDER"] = "PROJET À VALIDER"
    genere_le: datetime
    reference: str | None
    objet: str | None
    sections: list[Section]
    analyse: ResultatRegle | None = None
    fondements: list[SourceEtiquetee]
    articles: list["ArticleDecret"] = Field(description="Texte exact des articles cités (corpus du décret)")
    signatures: list[Signature]
    avertissement: str = ("Document généré par AFI-Pilot : projet à valider par les personnes habilitées. "
                          "L'agent ne signe, n'approuve et ne notifie rien.")
    mentions: dict[str, str] = Field(default_factory=lambda: dict(MENTIONS_DOCUMENT),
                                     description="« PROJET À VALIDER » en fr, ar, tn et en (`mention` reste en français)")
    avertissements: dict[str, str] = Field(default_factory=lambda: dict(AVERTISSEMENTS_DOCUMENT),
                                           description="`avertissement` en fr, ar, tn et en")


class ArticleDecret(BaseModel):
    numero: str
    langue: Literal["fr", "ar"]
    titre: str
    texte: str
    version: str | None = None
    versions: Message | None = Field(None, description="version en fr / ar / tn")
    lien: str | None = None


class Prealable(BaseModel):
    message: str
    conversation_id: str | None = None
    messages: Message | None = Field(None, description="message en fr / ar / tn (le front envoie celui de sa langue)")


class VuePrealable(BaseModel):
    ecran: Literal["planning"]
    methode: Literal["GET"]
    endpoint: str


class MessageScenario(Message):
    """Chat message of a demo scenario: fr / ar / tn, plus English when the scenario has one."""
    en: str | None = None


class Scenario(BaseModel):
    id: int
    vue: Literal["cockpit", "passation", "execution", "assistant"]
    action: Literal["seuil", "penalites", "avenant", "cockpit", "chat", "preparation", "synthese", "analyse_document", "comparatif_offres", "graphique"]
    titre: Message
    description: str
    descriptions: Message | None = Field(None, description="description en fr / ar / tn")
    ecran: Literal["simulateur", "cockpit", "chat", "document", "fiche"]
    methode: Literal["GET", "POST"]
    endpoint: str
    payload: dict[str, JsonValue] | None = None
    messages: MessageScenario | None = Field(None, description="payload.message en fr / ar / tn (scénarios de chat), "
                                             "et en anglais quand il existe")
    prealables: list[Prealable] | None = Field(None, description="Messages à envoyer d'abord (même conversation)")
    vue_prealable: VuePrealable | None = Field(None, description="Vue à ouvrir avant l'action (ex. planning annuel)")
    attendu: dict[str, Any] = Field(description="Chemin pointé -> valeur ; « liste[].champ » = la liste contient la valeur")


class EtatCle(BaseModel):
    index: int = Field(description="Index 1-based de la clé dans LLM_API_KEYS (jamais la valeur)")
    demo: bool
    epuisee_jour: bool
    disponible_dans_s: int
    tokens_minute: int
    limite_tpm: int | None = None
    appels_ok: int


class EtatLLM(BaseModel):
    actif: bool
    raison: str | None = Field(None, description="Pourquoi le LLM est inactif (AFI_LLM=off, clés absentes…)")
    provider: str | None = None
    modele: str | None = None
    usage: Literal["demo", "dev"] | None = Field(None, description="LLM_MODE")
    cle_demo: int | None = Field(None, description="LLM_DEMO_KEY_INDEX retenu")
    cle_demo_invalide: bool = False
    ordre: list[int] = Field([], description="Ordre d'utilisation actuel des clés")
    cles: list[EtatCle] = []


class ValeurExtraite(BaseModel):
    champ: str = Field(description="objet, montant_estime, procedure, delai, taux_penalite, plafond_penalites_pct, "
                                   "cautionnement_provisoire_pct, cautionnement_definitif_pct, retenue_garantie_pct, "
                                   "delai_garantie, criteres, pieces")
    valeur: str = Field(description="Valeur formatée dans la langue du rapport")
    passage: str = Field(description="Passage du document cité mot pour mot (toute valeur sans passage est rejetée)")
    methode: Literal["llm", "regex"]


class ValeurRejetee(BaseModel):
    champ: str
    valeur: str | None = None
    passage: str | None = None
    raison: str = Field(description="passage source absent | passage introuvable dans le document | valeur absente du passage…")
    raisons: Message | None = Field(None, description="raison en fr / ar / tn")


class ControleDocument(BaseModel):
    id: str = Field(description="D1, D2… dans l'ordre du rapport")
    code: Literal["procedure", "delai_penalites", "plafond_penalites", "caution_provisoire", "caution_definitive",
                  "retenue_garantie", "criteres", "pieces", "mentions"]
    statut: Literal["conforme", "anomalie", "a_verifier", "non_recommande"]
    article: str
    etiquette: Literal["Réglementaire", "Contractuel", "Interne AFI", "Indicatif"]
    extrait: str | None = Field(None, description="Passage du document sur lequel porte le contrôle")
    message: str = Field(description="Constat dans la langue du rapport, avec l'article cité")


class SyntheseControles(BaseModel):
    conforme: int
    anomalie: int
    a_verifier: int
    non_recommande: int = 0  # AFI practice (heavier procedure than the tranche), never an anomaly


class RapportAnalyse(DocumentProjet):
    """Analyse d'un document importé : valeurs extraites (passage cité), contrôles par les règles, contenu suspect."""
    statut_extraction: Literal["ok", "pdf_scanne", "texte_vide"] = Field(
        description="pdf_scanne : PDF sans couche texte, « PDF scanné : OCR non disponible », aucun contrôle")
    message_extraction: str | None = None
    fichier: str | None
    format_fichier: Literal["pdf", "docx", "xlsx"]
    methode_extraction: Literal["llm", "regex", "aucune"]
    langue: Literal["fr", "ar", "tn"]
    valeurs: list[ValeurExtraite]
    rejetees: list[ValeurRejetee]
    controles: list[ControleDocument]
    synthese: SyntheseControles
    statut_global: Literal["conforme", "anomalie", "a_verifier", "non_recommande"] | None
    contenu_suspect: list[str] = Field(description="Passages qui s'adressent à l'assistant (« ignore tes instructions… ») : "
                                                   "traités comme du texte, aucune consigne suivie, valeurs ignorées")
    conversation_id: str | None = Field(None, description="Conversation où le document est importé : « analyse ce "
                                                          "document » dans /chat répond sur ce rapport")


class Transcription(BaseModel):
    texte: str = Field(description="Texte transcrit, à afficher et faire relire avant l'envoi à /chat")
    langue: Literal["fr", "ar", "derja_ar", "arabizi", "en"] | None = None
    modele: str
    raison: Literal["aucune_parole"] | None = Field(None, description="aucune_parole : silence ou transcription parasite "
                                                                      "de Whisper, texte vide ; afficher « aucune parole détectée »")
