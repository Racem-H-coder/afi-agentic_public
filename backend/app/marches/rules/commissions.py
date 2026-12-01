"""Competent bodies per procedure. Exact denominations from the AFI CDC (section III)."""
from app.marches.models import ResultatRegle, Source, source_decret

CAS = "Commission d'achats spécifique aux marchés à procédure simplifiée"
COUV = "Commission d'ouverture des offres"
CEVAL = "Commission d'évaluation des offres"
CCTRL = "Commission de contrôle des marchés compétente"
CICM = "Commission interne de contrôle des marchés de l'AFI / secrétariat permanent"
CA = "Conseil d'administration"
ACHETEUR = "Acheteur public"
SOURCE_PLAN_CS = ("Circuit tiré du plan prévisionnel AFI, feuille « الإستشارات » (« لتعهد لجنة الشرءات بالملف » → "
                  "« رأي السيد الرئيس المدير العام ») ; non tiré du décret.")


DENOMINATIONS_AR = {  # verbatim from the Arabic decree (Art. 2, 51, 58, 72, 163); the two AFI bodies are not in it
    "Commission des achats de l'AFI": "لجنة الشراءات بالوكالة العقارية الصناعية",
    "PDG de l'AFI": "الرئيس المدير العام للوكالة العقارية الصناعية",
    CAS: "لجنة الشراءات الخاصة بالصفقات الخاضعة للإجراءات المبسطة",
    COUV: "لجنة فتح العروض",
    CEVAL: "لجنة تقييم العروض",
    CCTRL: "لجنة مراقبة الصفقات ذات النظر",
    CICM: "اللجنة الداخلية لمراقبة الصفقات",
    CA: "مجلس الإدارة",
    ACHETEUR: "المشتري العمومي",
}


ROLES = {  # French role -> interface language (ar, tn)
    "ouverture, évaluation et proposition d'attribution ; avenants et litiges": {
        "ar": "الفتح والتقييم واقتراح الإسناد ؛ الملاحق والنزاعات", "tn": "الفتح والتقييم واقتراح الإسناد ؛ الملاحق والنزاعات"},
    "décision": {"ar": "القرار", "tn": "القرار"},
    "ouverture des offres": {"ar": "فتح العروض", "tn": "فتح العروض"},
    "évaluation des offres et rapport": {"ar": "تقييم العروض وإعداد التقرير", "tn": "تقييم العروض والتقرير"},
    "avis sur le rapport d'évaluation": {"ar": "إبداء الرأي في تقرير التقييم", "tn": "الرأي في تقرير التقييم"},
    "traitement interne des dossiers": {"ar": "المعالجة الداخلية للملفات", "tn": "المعالجة الداخلية للملفات"},
    "examen des avis des commissions de contrôle, peut passer outre": {
        "ar": "النظر في آراء لجان مراقبة الصفقات، ويمكنه تجاوزها", "tn": "ينظر في آراء لجان المراقبة، وينجم يتجاوزها"},
    "examen de la consultation": {"ar": "النظر في الاستشارة", "tn": "النظر في الاستشارة"},
    "avis": {"ar": "إبداء الرأي", "tn": "الرأي"},
}


def organes_localises(organes: list[dict], langue: str | None) -> list[dict]:
    """Copies of the bodies with `role` and `details` in `langue` (ar / tn, and en for the details; French otherwise);
    ORGANES is never modified."""
    return [{**o, "role": ROLES.get(o["role"], {}).get(langue, o["role"]),
             "details": DETAILS.get(o["details"], {}).get(langue, o["details"])} for o in organes]


def _organe(role, denomination, article, etiquette="Réglementaire", details=None):
    return {"role": role, "denomination": denomination, "denomination_ar": DENOMINATIONS_AR.get(denomination),
            "article": article, "etiquette": etiquette, "details": details}


ORGANES = {
    "simplifiee": [
        _organe("ouverture, évaluation et proposition d'attribution ; avenants et litiges", CAS, "51",
                details="Au moins 4 membres relevant de l'acheteur public, y compris le président, désignés par "
                        "décision de l'acheteur public. Quorum : « بحضور أغلبية أعضائها » (majorité, texte arabe) ; "
                        "la version française indique « tous ses membres » — divergence FR/AR à signaler, le texte "
                        "arabe publié au JORT fait foi. Délai de publicité : « délai raisonnable » fixé par "
                        "l'acheteur public (aucune durée uniforme). Le décret ne fixe pas de délai de convocation "
                        "pour cette commission (le CDC AFI applique 3 jours ouvrables, comme pour la commission d'ouverture des appels d'offres)."),
        _organe("décision", ACHETEUR, "51", details="La commission présente ses propositions à l'acheteur public."),
    ],
    "appel_offres": [
        _organe("ouverture des offres", COUV, "58",
                details="Commission permanente de 3 membres y compris le président, présidée par le représentant "
                        "de l'acheteur public ; convocation au minimum 3 jours ouvrables avant l'ouverture ; quorum : "
                        "majorité des membres dont obligatoirement le président ; séance le jour de la date limite "
                        "de réception des offres."),
        _organe("évaluation des offres et rapport", CEVAL, "63-71"),
        _organe("avis sur le rapport d'évaluation", CCTRL, "72",
                details="Avis dans un délai maximum de 20 jours à compter de la réception d'un dossier complet."),
        _organe("traitement interne des dossiers", CICM, None, etiquette="Interne AFI",
                details="CM ou CSM : repris tel que saisi dans la colonne « CM / CSM » du suivi AFI, jamais "
                        "déduit. Ne pas lui attribuer les compétences de la commission d'achats de l'article 51."),
        _organe("examen des avis des commissions de contrôle, peut passer outre", CA, "163"),
    ],
    "consultation": [
        _organe("examen de la consultation", "Commission des achats de l'AFI", None, etiquette="Interne AFI",
                details=SOURCE_PLAN_CS),
        _organe("avis", "PDG de l'AFI", None, etiquette="Interne AFI", details=SOURCE_PLAN_CS),
    ],
}
CHIFFRES = {  # figures of the decree, as structured values (used by placeholders, never retyped by the LLM)
    "simplifiee": {"membres_min_commission_achats": (4, "membres minimum de la commission d'achats, président compris (Art. 51)"),
                   "convocation_jours_ouvrables_cdc": (3, "convocation, jours ouvrables avant l'ouverture (CDC AFI, durée de la commission d'ouverture des AO)")},
    "appel_offres": {"membres_commission_ouverture": (3, "membres de la commission d'ouverture, président compris (Art. 58)"),
                     "convocation_jours_ouvrables": (3, "convocation, jours ouvrables minimum avant l'ouverture (Art. 58)"),
                     "delai_avis_controle_jours": (20, "délai maximum de l'avis de la commission de contrôle (Art. 72)")},
    "consultation": {},
}
def _details(procedure: str, i: int) -> str:
    return ORGANES[procedure][i]["details"]


DETAILS = {  # French details of a body -> interface language (same content, same order)
    _details("simplifiee", 0): {
        "ar": "4 أعضاء على الأقل تابعين للمشتري العمومي، من بينهم الرئيس، يعيّنون بمقرر من المشتري العمومي. النصاب : "
              "« بحضور أغلبية أعضائها » (الأغلبية، النص العربي) ؛ أما النص الفرنسي فيشير إلى حضور جميع أعضائها : اختلاف "
              "بين النصين يجب التنبيه إليه، والنص العربي المنشور بالرائد الرسمي هو المعتمد. أجل الإشهار : « أجل معقول » "
              "يضبطه المشتري العمومي (لا توجد مدة موحدة). لا يضبط الأمر أجلا لدعوة هذه اللجنة (يطبق كراس شروط الوكالة "
              "3 أيام عمل، على غرار لجنة فتح العروض في طلبات العروض).",
        "tn": "4 أعضاء على الأقل من المشتري العمومي، ومعاهم الرئيس، يتعيّنو بمقرر من المشتري العمومي. النصاب : "
              "« بحضور أغلبية أعضائها » (الأغلبية، النص العربي) ؛ النص الفرنسي يقول الأعضاء الكل : فما فرق بين النصين "
              "لازم نشيرو ليه، والنص العربي المنشور في الرائد الرسمي هو المعتمد. أجل الإشهار : « أجل معقول » يحددو المشتري "
              "العمومي (ما فماش مدة موحدة). الأمر ما يحددش أجل لدعوة اللجنة هاذي (كراس شروط الوكالة يطبق 3 أيام عمل، "
              "كيف لجنة فتح العروض في طلبات العروض).",
        "en": "At least 4 members of the contracting authority, including the chair, appointed by its decision. Quorum: "
              "majority of the members (Arabic text); the French version says all of its members. This FR/AR difference "
              "must be flagged: the Arabic text published in the official gazette prevails. Publication period: a "
              "reasonable time set by the contracting authority (no uniform duration). The decree sets no notice period "
              "for this committee (the AFI specifications apply 3 working days, as for the bid opening committee of "
              "calls for tenders)."},
    _details("simplifiee", 1): {"ar": "تقدم اللجنة مقترحاتها إلى المشتري العمومي.",
                                "tn": "اللجنة تقدم المقترحات متاعها للمشتري العمومي.",
                                "en": "The committee submits its proposals to the contracting authority."},
    _details("appel_offres", 0): {
        "ar": "لجنة قارة تتركب من 3 أعضاء من بينهم الرئيس، يرأسها ممثل المشتري العمومي ؛ تتم دعوتها 3 أيام عمل على الأقل "
              "قبل فتح العروض ؛ النصاب : أغلبية الأعضاء ومن بينهم وجوبا الرئيس ؛ وتعقد جلستها يوم آخر أجل لقبول العروض.",
        "tn": "لجنة قارة فيها 3 أعضاء ومعاهم الرئيس، يرأسها ممثل المشتري العمومي ؛ تتدعى 3 أيام عمل على الأقل قبل فتح "
              "العروض ؛ النصاب : أغلبية الأعضاء ولازم الرئيس معاهم ؛ والجلسة نهار آخر أجل لقبول العروض.",
        "en": "Permanent committee of 3 members including the chair, chaired by the representative of the contracting "
              "authority; notice at least 3 working days before the opening; quorum: majority of the members, the chair "
              "being compulsory; meeting on the deadline day for receiving offers."},
    _details("appel_offres", 2): {
        "ar": "إبداء الرأي في أجل أقصاه 20 يوما من تاريخ تلقي ملف كامل.",
        "tn": "الرأي في أجل أقصاه 20 يوم من نهار ما يوصل ملف كامل.",
        "en": "Opinion within at most 20 days of receiving a complete file."},
    _details("appel_offres", 3): {
        "ar": "لجنة داخلية أو كتابتها القارة : تنقل كما وردت في عمود « CM / CSM » بجدول متابعة الوكالة ولا تستنتج أبدا. "
              "ولا تسند إليها صلاحيات لجنة الشراءات المنصوص عليها بالفصل 51.",
        "tn": "CM ولا CSM : تتنقل كيما مكتوبة في عمود « CM / CSM » في جدول المتابعة متاع الوكالة، وعمرها ما تتستنتج. "
              "وما نعطيوهاش صلاحيات لجنة الشراءات متاع الفصل 51.",
        "en": "CM or CSM: copied as entered in the « CM / CSM » column of the AFI tracking table, never inferred. It must "
              "not be given the powers of the purchasing committee of Article 51."},
    SOURCE_PLAN_CS: {
        "ar": "مسار مأخوذ من المخطط التقديري للوكالة، ورقة « الإستشارات » (« لتعهد لجنة الشرءات بالملف » ثم « رأي السيد "
              "الرئيس المدير العام ») ؛ غير مأخوذ من الأمر.",
        "tn": "المسار مأخوذ من المخطط التقديري متاع الوكالة، ورقة « الإستشارات » (« لتعهد لجنة الشرءات بالملف » وبعدها "
              "« رأي السيد الرئيس المدير العام ») ؛ موش مأخوذ من الأمر.",
        "en": "Circuit taken from the AFI procurement plan, sheet « الإستشارات » (purchasing committee, then opinion of the "
              "Chairman and CEO); not taken from the decree."},
}
ARTICLE_PRINCIPAL = {"simplifiee": "51", "appel_offres": "58", "consultation": "5"}


def organes_selon_verdict(requise: str, verification: dict | None = None) -> ResultatRegle:
    """Commission(s) of the procedure the user CHOSE when the verdict is « conforme »; « non_recommande » (heavier procedure):
    the commission of the TRANCHE (assignment is made on the initial estimate, AFI expert), flagged `commission_de_la_tranche`
    [Interne AFI]; otherwise (anomalie, à vérifier, nature à confirmer) those of the REQUIRED procedure, flagged
    `pour_procedure_requise`. No verification (no procedure chosen) = the required one, not flagged."""
    if verification and verification["statut"] == "conforme":
        return organe_competent(verification["procedure_choisie"])
    if verification and verification["statut"] == "non_recommande":
        return organe_competent(requise, tranche=True)
    return organe_competent(requise, pour_requise=verification is not None)


def organe_competent(procedure: str, pour_requise: bool = False, tranche: bool = False) -> ResultatRegle:
    if procedure not in ORGANES:
        raise ValueError(f"procédure inconnue : {procedure}")
    if procedure == "consultation":
        return ResultatRegle(
            resultat={"procedure": procedure, "organes": ORGANES[procedure], "pour_procedure_requise": pour_requise,
                      "commission_de_la_tranche": tranche},
            formule="consultation (Art. 5) → commission des achats puis avis du PDG (circuit interne AFI)",
            entrees={"procedure": procedure},
            source=Source(texte="Plan prévisionnel AFI 2026", article="feuille « الإستشارات »"),
            etiquette="Interne AFI")
    return ResultatRegle(
        resultat={"procedure": procedure, "organes": ORGANES[procedure], "chiffres": CHIFFRES[procedure],
                  "pour_procedure_requise": pour_requise, "commission_de_la_tranche": tranche},
        formule=f"procédure = {procedure} → organes listés (dénominations exactes du CDC AFI, section III)",
        entrees={"procedure": procedure},
        source=source_decret(ARTICLE_PRINCIPAL[procedure]),
        etiquette="Réglementaire")
