"""Texts of the API in the three UI languages {fr, ar, tn} (tn = derja, Arabic script) and the fr / ar documents.

Pure data, no logic: indicators, deadlines, scenarios (description, chat messages) and the labels of the documents
avenant / PV d'ouverture / fiche de préparation. French is the reference; ar / tn texts are NOT yet re-read by AFI.
"""
import re

from app.marches.models import Message

# ---------------------------------------------------------------- indicators (BF16): libelle + definition
INDICATEURS = {
    "programmes": (
        {"ar": "طلبات العروض المبرمجة", "tn": "طلبات العروض المبرمجة"},
        {"ar": "أسطر ورقة « طلبات العروض » من المخطط التقديري. الاستشارات (ورقة « الإستشارات ») غير متابعة في جدول "
               "طلبات العروض ولذلك فهي مستثناة.",
         "tn": "أسطر ورقة « طلبات العروض » من المخطط التقديري. الاستشارات (ورقة « الإستشارات ») موش متابعة في جدول "
               "طلبات العروض، وعلى هذا ما تتحسبش."}),
    "realises": (
        {"ar": "طلبات العروض المبرمجة المنجزة (المعلن عنها)", "tn": "طلبات العروض المبرمجة اللي تعلنت"},
        {"ar": "أسطر طلبات العروض بالمخطط المقابلة لصفقة متابعة تم الإعلان عنها (تاريخ الإدراج بـ TUNEPS أو تاريخ الفتح مسجل). "
               "المقابلة حسب الموضوع (نتيجة ≥ 0,85) أو يدويا، وتحتاج إلى مصادقة.",
         "tn": "أسطر طلبات العروض في المخطط اللي تقابلها صفقة متابعة تعلنت (تاريخ الإدراج في TUNEPS ولا تاريخ الفتح مسجل). "
               "المقابلة بالموضوع (نتيجة ≥ 0,85) ولا يدويا، ولازمها مصادقة."}),
    "infructueux": (
        {"ar": "الصفقات غير المثمرة", "tn": "الصفقات غير المثمرة"},
        {"ar": "صفقات متابعة معلنة « غير مثمر » في جميع أقساطها. الصفقات غير المثمرة جزئيا (بعض الأقساط) مدرجة على حدة "
               "وغير محتسبة.",
         "tn": "صفقات متابعة معلنة « غير مثمر » في الأقساط الكل متاعها. الصفقات غير المثمرة جزئيا (بعض الأقساط) مدرجة "
               "على جنب وما تتحسبش."}),
    "non_programmes": (
        {"ar": "الصفقات غير المبرمجة", "tn": "الصفقات غير المبرمجة"},
        {"ar": "صفقات لا يحمل عمود « الإدراج بالمخطط » في جدول المتابعة تاريخا (« / » أو نص). إضافة للتثبت : صفقات "
               "متابعة دون سطر مقابل في المخطط المقدم (قد تعود إلى مخطط آخر).",
         "tn": "صفقات عمود « الإدراج في المخطط » في جدول المتابعة ما فيهش تاريخ (« / » ولا نص). زيادة، لازم تثبّت : "
               "صفقات متابعة من غير سطر يقابلها في المخطط المقدم (ينجمو يكونو في مخطط آخر)."}),
}
# ---------------------------------------------------------------- deadlines
ECHEANCES = {  # type -> (libelle, note) ; the CM/CSM number is added to avis_cm_csm
    "avis_cm_csm": {"ar": "رأي لجنة مراقبة الصفقات", "tn": "رأي لجنة مراقبة الصفقات"},
    "decision_ca": {"ar": "مداولة مجلس الإدارة قبل انتهاء صلاحية العروض", "tn": "مداولة مجلس الإدارة قبل ما تنتهي صلاحية العروض"},
    "j120_45": {"ar": "عتبة المتابعة J120−45 (إنهاء التقييم)", "tn": "عتبة المتابعة J120−45 (باش يكمل التقييم)"},
    "validite_offres": {"ar": "انتهاء صلاحية العروض (J120)", "tn": "تنتهي صلاحية العروض (J120)"},
}
NOTES_ECHEANCES = {
    "Hypothèse : dossier complet à la date de soumission ; CM/CSM repris du suivi, jamais déduit.": {
        "ar": "فرضية : الملف كامل في تاريخ الإحالة ؛ لجنة CM/CSM مأخوذة من جدول المتابعة، ولا تستنتج أبدا.",
        "tn": "فرضية : الملف كامل في تاريخ الإحالة ؛ لجنة CM/CSM ماخوذة من جدول المتابعة، وما نستنتجوهاش أبدا."},
    "Le décret ne fixe pas de délai au CA : la contrainte est la validité des offres (cahier des charges).": {
        "ar": "لا يضبط الأمر أجلا لمجلس الإدارة : القيد هو صلاحية العروض (كراس الشروط).",
        "tn": "الأمر ما يحددش أجل لمجلس الإدارة : القيد هو صلاحية العروض (كراس الشروط)."},
    "Paramètre de pilotage AFI : la durée réelle est fixée par le cahier des charges du marché.": {
        "ar": "معيار متابعة خاص بالوكالة : المدة الفعلية يضبطها كراس شروط الصفقة.",
        "tn": "معيار متابعة متاع الوكالة : المدة الحقيقية يحددها كراس شروط الصفقة."},
}

# Formulas of the indicators and rules of the deadlines: (regex on the French text, ar, tn). Named groups (numbers, ISO dates)
# are kept as they are (decimal point -> comma in ar / tn). Not re-read by AFI.
FORMULES = [
    (r"nombre de lignes AO du plan = (?P<n>\d+)",
     "عدد أسطر طلبات العروض في المخطط = {n}", "عدد أسطر طلبات العروض في المخطط = {n}"),
    (r"(?P<a>\d+) / (?P<b>\d+) lignes programmées = (?P<p>[\d.]+) %",
     "{a} / {b} من الأسطر المبرمجة = {p} %", "{a} / {b} من الأسطر المبرمجة = {p} %"),
    (r"(?P<a>\d+) / (?P<b>\d+) lignes programmées",
     "{a} / {b} من الأسطر المبرمجة", "{a} / {b} من الأسطر المبرمجة"),
    (r"marchés entièrement infructueux = (?P<a>\d+) ; partiellement : (?P<b>\d+)",
     "الصفقات غير المثمرة كليا = {a} ؛ جزئيا : {b}", "الصفقات غير المثمرة بالكل = {a} ؛ جزئيا : {b}"),
    (r"marchés marqués non insérés au plan = (?P<a>\d+) ; sans rapprochement : (?P<b>\d+)",
     "الصفقات المصنفة غير مدرجة بالمخطط = {a} ؛ دون مقابلة : {b}",
     "الصفقات المعلّمة موش مدرجة في المخطط = {a} ؛ من غير مقابلة : {b}"),
    (r"lots infructueux / lots avec résultat = (?P<a>\d+) / (?P<b>\d+)",
     "الأقساط غير المثمرة / الأقساط ذات النتيجة = {a} / {b}",
     "الأقساط غير المثمرة / الأقساط اللي عندها نتيجة = {a} / {b}"),
    (r"mois\(insertion TUNEPS\) − mois prévu au plan \(« للإعلان عن المنافسة »\), au mois près",
     "شهر الإدراج بـ TUNEPS − الشهر المبرمج بالمخطط (« للإعلان عن المنافسة »)، بالتقريب إلى الشهر",
     "شهر الإدراج في TUNEPS − الشهر المبرمج في المخطط (« للإعلان عن المنافسة »)، مقرّب للشهر"),
    (r"(?P<d0>[\d-]+) \+ (?P<n>\d+) jours calendaires = (?P<d1>[\d-]+)",
     "{d0} + {n} يوما تقويميا = {d1}", "{d0} + {n} يوم (حتى السبت والأحد محسوبين) = {d1}"),
    (r"(?P<d0>[\d-]+) \+ (?P<n>\d+) jours ouvrables = (?P<d1>[\d-]+)",
     "{d0} + {n} يوم عمل = {d1}", "{d0} + {n} يوم خدمة = {d1}"),
    (r"J120 = ouverture \+ 1 j \+ 120 j", "J120 = تاريخ الفتح + 1 يوم + 120 يوما", "J120 = تاريخ الفتح + 1 يوم + 120 يوم"),
    (r"J120 − 45 j", "J120 − 45 يوما", "J120 − 45 يوم"),
    # thresholds (Art. 5 / 50 / 41)
    (r"(?P<a>[\d ,]+) < (?P<b>[\d ,]+) → consultation", "{a} < {b} ← الاستشارة", "{a} < {b} ← الاستشارة"),
    (r"(?P<a>[\d ,]+) ≤ (?P<m>[\d ,]+) ≤ (?P<b>[\d ,]+) → procédure simplifiée",
     "{a} ≤ {m} ≤ {b} ← الإجراءات المبسطة", "{a} ≤ {m} ≤ {b} ← الإجراءات المبسطة"),
    (r"(?P<m>[\d ,]+) > (?P<b>[\d ,]+) → appel d'offres", "{m} > {b} ← طلب العروض", "{m} > {b} ← طلب العروض"),
    (r"consultation < (?P<a>[\d ,]+) \(Art\. 5\) ; procédure simplifiée de (?P<b>[\d ,]+) à (?P<c>[\d ,]+) DT TTC "
     r"\(Art\. 50\) ; appel d'offres au-delà \(Art\. 41\)",
     "استشارة دون {a} (الفصل 5) ؛ إجراءات مبسطة من {b} إلى {c} د باعتبار الأداءات (الفصل 50) ؛ طلب عروض فوق ذلك (الفصل 41)",
     "استشارة تحت {a} (الفصل 5) ؛ إجراءات مبسطة من {b} حتى {c} د بالأداءات (الفصل 50) ؛ طلب عروض كان أكثر (الفصل 41)"),
    # classification of the nature
    (r"nature = choix manuel de l'acheteur \(prioritaire\)",
     "الطبيعة = اختيار المشتري العمومي (له الأولوية)", "الطبيعة = اختيار المشتري العمومي (هو الأول)"),
    (r"aucun mot-clé reconnu → nature à saisir par l'acheteur",
     "لا توجد كلمة مفتاح ← الطبيعة يدخلها المشتري العمومي", "ما فما حتى كلمة مفتاح ← المشتري العمومي يدخل الطبيعة"),
    # amendment (Art. 84 / 85)
    (r"variation = \((?P<n>[\d ,]+) − (?P<i>[\d ,]+)\) / [\d ,]+ = (?P<p>[+−-]?[\d.,]+) % ; déclencheur Art\. 85 si "
     r"\|variation\| > (?P<s>\d+) % ou changement de nature",
     "نسبة التغيير = ({n} − {i}) / {i} = {p} % ؛ ينطبق الفصل 85 إذا كان |التغيير| > {s} % أو تغيرت طبيعة الخدمات",
     "نسبة التبديل = ({n} − {i}) / {i} = {p} % ؛ الفصل 85 ينطبق كان |التبديل| > {s} % ولا تبدلت طبيعة الخدمات"),
    # offers comparison and document analysis
    (r"prix retenu = montant (?P<b>HT|TTC) \(recalculé si erreur de calcul\) ; classement croissant parmi les offres "
     r"déclarées conformes ; basse si prix ≤ moyenne des autres × \(1 − (?P<s>[\d.]+) %\)",
     "السعر المعتمد = المبلغ {b} (يعاد احتسابه عند وجود خطأ حسابي) ؛ ترتيب تصاعدي من بين العروض المصرح بمطابقتها ؛ "
     "منخفض إذا كان السعر ≤ معدل العروض الأخرى × (1 − {s} %)",
     "السعر المعتمد = المبلغ {b} (يتعاود حسابو كان فما غلطة) ؛ ترتيب من الأرخص للأغلى بين العروض اللي تقال إنها مطابقة ؛ "
     "منخفض كان السعر ≤ معدل العروض الأخرى × (1 − {s} %)"),
    (r"aucune couche texte : aucune extraction, aucun contrôle",
     "لا توجد طبقة نصية : لا استخراج ولا مراقبة", "ما فماش نص يتقرا : لا استخراج ولا مراقبة"),
    (r"valeurs extraites avec leur passage cité, contrôlées par les règles \(Art\. 5/41/50, 29, 30, .*",
     "قيم مستخرجة مع المقطع المستشهد به، تراقبها القواعد (الفصول 5 و41 و50 و29 و30 وما يليها)",
     "قيم مستخرجة مع المقطع المستشهد بيه، تراقبها القواعد (الفصول 5 و41 و50 و29 و30 والباقي)"),
    # late penalties
    (r"min\((?P<b>[\d ,]+) × (?P<t>\d+/\d+) × (?P<j>\d+) j = (?P<x>[\d ,]+) ; (?P<p>[\d.]+) % × (?P<f>[\d ,]+) = "
     r"(?P<c>[\d ,]+)\) = (?P<r>[\d ,]+) DT HT",
     "الأدنى بين ({b} × {t} × {j} يوما = {x} ؛ {p} % × {f} = {c}) = {r} د دون اعتبار الأداءات",
     "الأقل بين ({b} × {t} × {j} يوم = {x} ؛ {p} % × {f} = {c}) = {r} د بلاش أداءات"),
]
SOURCES_KPI = {  # exact French text -> (ar, tn)
    "Tableau de suivi AFI « آجال الصفقات »": ("جدول متابعة الوكالة « آجال الصفقات »", "جدول متابعة الوكالة « آجال الصفقات »"),
    "Plan prévisionnel AFI 2026, feuille « طلبات العروض »": (
        "المخطط التقديري للوكالة 2026، ورقة « طلبات العروض »", "المخطط التقديري متاع الوكالة 2026، ورقة « طلبات العروض »"),
    "Plan prévisionnel AFI 2026, feuille « طلبات العروض » × Tableau de suivi AFI « آجال الصفقات »": (
        "المخطط التقديري للوكالة 2026 (ورقة « طلبات العروض ») × جدول متابعة الوكالة « آجال الصفقات »",
        "المخطط التقديري متاع الوكالة 2026 (ورقة « طلبات العروض ») × جدول متابعة الوكالة « آجال الصفقات »"),
    "Tableau de suivi AFI « آجال الصفقات », colonne « insertion au plan »": (
        "جدول متابعة الوكالة « آجال الصفقات »، عمود « الإدراج بالمخطط »",
        "جدول متابعة الوكالة « آجال الصفقات »، عمود « الإدراج في المخطط »"),
    "Décret 2014-1039, Art. 72": ("الأمر عدد 1039 لسنة 2014، الفصل 72", "الأمر عدد 1039 لسنة 2014، الفصل 72"),
}
# Reasons for which a value extracted by the LLM from an imported document is rejected (analyse_doc.confirmer).
RAISONS_REJET = {
    "valeur vide": ("قيمة فارغة", "القيمة فارغة"),
    "passage source absent": ("المقطع المصدر غير مذكور", "المقطع المصدر موش مذكور"),
    "passage suspect (consigne adressée à l'assistant) : ignoré": (
        "مقطع مشبوه (تعليمات موجهة إلى المساعد) : تم تجاهله", "مقطع مشبوه (تعليمات موجهة للمساعد) : تجاهلناه"),
    "passage introuvable dans le document": ("المقطع غير موجود في الوثيقة", "المقطع ما لقيناهوش في الوثيقة"),
    "valeur absente du passage": ("القيمة غير موجودة في المقطع", "القيمة موش موجودة في المقطع"),
}


# ---------------------------------------------------------------- identifier of a plan line (planning occupations)
IDS_PLAN = {  # « Plan n° 5 (AO) » / « n° 12 » in the language asked; the number is never changed
    "fr": ("Plan n° {n} ({x})", "n° {n}", {"AO": "AO", "consultations": "consultations"}),
    "ar": ("المخطط عدد {n} ({x})", "عدد {n}", {"AO": "طلبات العروض", "consultations": "الاستشارات"}),
    "tn": ("المخطط عدد {n} ({x})", "عدد {n}", {"AO": "طلبات العروض", "consultations": "الاستشارات"}),
    "en": ("Plan no. {n} ({x})", "no. {n}", {"AO": "calls for tenders", "consultations": "consultations"}),
}


def libelle_id_plan(id_: str, langue: str) -> str:
    """Displayed identifier of an occupation; a marché reference (05/2026) is returned as it is."""
    from app.marches import gabarits
    from app.marches.rules import seuils
    lg = LANGUE_TEXTES.get(langue, langue if langue in IDS_PLAN else "fr")
    plan, numero, feuilles = IDS_PLAN[lg]
    if m := re.fullmatch(r"Plan n° (\d+) \((AO|consultations)\)", id_):
        return plan.format(n=m[1], x=feuilles[m[2]])
    if m := re.fullmatch(r"Plan n° (\d+) — (.+)", id_):  # line added through the assistant: procedure of the engine
        code = next((k for k, v in seuils.PROCEDURES.items() if v == m[2]), None)
        if lg == "fr" or code is None:
            return id_
        libelle = gabarits.charger({"tn": "derja_ar"}.get(lg, lg))["libelles"][code]
        return f"{plan.split(' (')[0].format(n=m[1])} — {libelle}"
    if m := re.fullmatch(r"n° (\d+)", id_):
        return numero.format(n=m[1])
    return id_


# ---------------------------------------------------------------- tranche of a procedure (/simuler-seuil)
TRANCHES = {
    "fr": {"consultation": "moins de {max}", "simplifiee": "{min} → {max}", "appel_offres": "au-delà de {min}"},
    "ar": {"consultation": "أقل من {max}", "simplifiee": "من {min} إلى {max}", "appel_offres": "أكثر من {min}"},
    "tn": {"consultation": "أقل من {max}", "simplifiee": "من {min} حتى {max}", "appel_offres": "أكثر من {min}"},
    "en": {"consultation": "below {max}", "simplifiee": "{min} → {max}", "appel_offres": "above {min}"},
}


def libelle_tranche(procedure: str, bas: int | None, haut: int | None, langue: str) -> str:
    from app.marches.emplacements import formater
    fmt = {"tn": "derja_ar"}.get(langue, langue)
    montants = {k: formater(v, "montant", fmt) for k, v in (("min", bas), ("max", haut)) if v is not None}
    return TRANCHES[langue][procedure].format(**montants)


# ---------------------------------------------------------------- sources of the rules (ar, tn); French is the reference
_META = "معطيات الوكالة"
SOURCES = {
    "Décret 2014-1039": ("الأمر عدد 1039 لسنة 2014",) * 2,
    "Saisie acheteur public": ("إدخال المشتري العمومي",) * 2,
    "Heuristique AFI-Pilot (mots-clés de l'objet) — à confirmer par l'acheteur": (
        "تصنيف آلي لـ AFI-Pilot (الكلمات المفاتيح في الموضوع) — يؤكده المشتري العمومي",
        "تصنيف آلي متاع AFI-Pilot (الكلمات المفاتيح في الموضوع) — لازم يأكدو المشتري العمومي"),
    "Heuristique AFI-Pilot (mots-clés de l'objet)": (
        "تصنيف آلي لـ AFI-Pilot (الكلمات المفاتيح في الموضوع)", "تصنيف آلي متاع AFI-Pilot (الكلمات المفاتيح في الموضوع)"),
    "CDC AFI — Agent IA marchés publics": (
        "كراس شروط الوكالة — المساعد الذكي للصفقات العمومية", "كراس شروط الوكالة — المساعد الذكي متاع الصفقات العمومية"),
    "Calendrier indicatif AFI-Pilot (moteur de délais)": (
        "رزنامة تقديرية لـ AFI-Pilot (محرك الآجال)", "رزنامة تقريبية متاع AFI-Pilot (محرك الآجال)"),
    "Plan prévisionnel AFI 2026": ("المخطط التقديري للوكالة 2026", "المخطط التقديري متاع الوكالة 2026"),
    "Plan prévisionnel AFI 2026 et tableau de suivi « آجال الصفقات »": (
        "المخطط التقديري للوكالة 2026 وجدول المتابعة « آجال الصفقات »",
        "المخطط التقديري متاع الوكالة 2026 وجدول المتابعة « آجال الصفقات »"),
    "Données AFI (suivi des AO et plan prévisionnel)": (_META + " (متابعة طلبات العروض والمخطط التقديري)",) * 2,
    "Critères de criticité AFI-Pilot (pondérations indicatives, à valider par l'AFI) sur les données AFI": (
        "معايير الخطورة لـ AFI-Pilot (ترجيحات استرشادية تخضع لمصادقة الوكالة) على معطيات الوكالة",
        "معايير الخطورة متاع AFI-Pilot (ترجيحات للتوجيه تتصادق عليها الوكالة) على معطيات الوكالة"),
    "Analyse d'avancement — projection linéaire au rythme constaté (outil AFI-Pilot)": (
        "تحليل التقدم — إسقاط خطي حسب النسق المسجل (أداة AFI-Pilot)",
        "تحليل التقدم — حساب على نفس النسق اللي تسجل (أداة AFI-Pilot)"),
    "Comparatif des offres — calcul AFI-Pilot : aucune élimination, aucune attribution (décision de la commission)": (
        "مقارنة العروض — احتساب AFI-Pilot : لا إقصاء ولا إسناد (القرار للجنة)",
        "مقارنة العروض — حساب AFI-Pilot : لا إقصاء ولا إسناد (القرار للجنة)"),
    "Ordonnancement AFI-Pilot : contraintes de l'expert AFI (config.yaml, section ordonnancement)": (
        "برمجة AFI-Pilot : قيود خبير الوكالة (config.yaml، قسم ordonnancement)",
        "برمجة AFI-Pilot : الشروط متاع خبير الوكالة (config.yaml، قسم ordonnancement)"),
    "Synthèse AFI-Pilot : indicateurs du cockpit et criticité des marchés (pondérations indicatives) sur les données AFI": (
        "ملخص AFI-Pilot : مؤشرات لوحة القيادة وخطورة الصفقات (ترجيحات استرشادية) على معطيات الوكالة",
        "ملخص AFI-Pilot : مؤشرات لوحة القيادة وخطورة الصفقات (ترجيحات للتوجيه) على معطيات الوكالة"),
    "Décret 2014-1039, Art. 171": ("الأمر عدد 1039 لسنة 2014، الفصل 171",) * 2,
    "Note AFI « غرامات التأخير »": ("مذكرة الوكالة « غرامات التأخير »",) * 2,
    "Marché / CCAP": ("الصفقة / كراس الشروط الإدارية الخاصة",) * 2,
}
SOURCES_MOTIFS = [  # (regex on the French text, ar, tn)
    (r"Données AFI consultées : (?P<n>\d+) résultat\(s\) pour (?P<f>.+)",
     _META + " التي تم الاطلاع عليها : عدد النتائج {n} ({f})", _META + " اللي ثبتنا فيها : عدد النتائج {n} ({f})"),
    (r"Document analysé : (?P<d>.+)", "الوثيقة المحللة : {d}", "الوثيقة اللي تحللت : {d}"),
    (r"Note de la Direction générale AFI \((?P<f>.+)\)", "مذكرة الإدارة العامة للوكالة ({f})",
     "مذكرة الإدارة العامة متاع الوكالة ({f})"),
]
FILTRES = {"nature": "الطبيعة", "reference": "المرجع", "statut": "الوضعية", "code": "الرمز", "niveau": "المستوى",
           "travaux": "أشغال", "etudes": "دراسات", "fournitures_services": "مواد وخدمات", "tic": "إعلامية",
           "non versée : référence et date à fournir": "غير مودعة : يتعين تقديم المرجع والتاريخ"}
ARTICLES_SOURCE = {
    "BF18 / XI.1 (non-substitution, validation humaine)": ("BF18 / XI.1 (عدم الحلول محل صاحب القرار، المصادقة البشرية)",) * 2,
    "BF18 / XI.1 (non-substitution)": ("BF18 / XI.1 (عدم الحلول محل صاحب القرار)",) * 2,
    "section V (cycle de vie fonctionnel du marché)": ("الباب الخامس (دورة حياة الصفقة)",) * 2,
    "section IV (cf. Art. 58)": ("الباب الرابع (انظر الفصل 58)", "الباب الرابع (شوف الفصل 58)"),
    "feuille « الإستشارات »": ("ورقة « الإستشارات »",) * 2,
    "colonne « للإعلان عن المنافسة »": ("عمود « للإعلان عن المنافسة »",) * 2,
    "colonnes J60 / J90 / J120 / J120−45": ("الأعمدة J60 / J90 / J120 / J120−45",) * 2,
    "délai interne — non prévu par le décret 2014-1039": (
        "أجل داخلي — لم ينص عليه الأمر عدد 1039 لسنة 2014", "أجل داخلي — الأمر عدد 1039 لسنة 2014 ما ينصش عليه"),
    "paramètres internes, à fixer par l'AFI": ("معايير داخلية تضبطها الوكالة", "معايير داخلية الوكالة هي اللي تضبطها"),
}
VERSIONS_SOURCE = {
    "consolidée 2018-416": ("صيغة محيّنة بالأمر 2018-416", "نسخة محيّنة بالأمر 2018-416"),
    "consolidée 2018-416 (texte DCAF / legislation-securite.tn)": (
        "صيغة محيّنة بالأمر 2018-416 (نص DCAF / legislation-securite.tn)",
        "نسخة محيّنة بالأمر 2018-416 (نص DCAF / legislation-securite.tn)"),
    "note AFI (non datée)": ("مذكرة الوكالة (دون تاريخ)", "مذكرة الوكالة (من غير تاريخ)"),
}


def _texte_source(fr: str) -> Message | None:
    v = SOURCES.get(fr) or SOURCES_KPI.get(fr)
    if v:
        return msg(fr, v)
    for motif, ar, tn in SOURCES_MOTIFS:
        m = re.fullmatch(motif, fr)
        if m:  # {f}: filter codes of the consulted data are translated; a file name {d} is kept as it is
            g = {k: re.sub(r"non versée : référence et date à fournir|[a-z_]+", lambda x: FILTRES.get(x[0], x[0]), v)
                 if k == "f" else v for k, v in m.groupdict().items()}
            return Message(fr=fr, ar=ar.format(**g), tn=tn.format(**g))
    return None


def version_source(fr: str | None) -> Message | None:
    return msg(fr, VERSIONS_SOURCE.get(fr))


def localiser_source(s):
    """Fills textes / versions / articles_libelles of a Source or SourceEtiquetee; returns it."""
    s.textes, s.versions = _texte_source(s.texte), version_source(s.version)
    s.articles_libelles = msg(s.article, ARTICLES_SOURCE.get(s.article))
    return s


# ---------------------------------------------------------------- displayed names of the inputs of the rules
ENTREES = {  # key of `entrees` -> (fr, ar, tn)
    "nature": ("Nature", "الطبيعة", "الطبيعة"),
    "objet": ("Objet", "الموضوع", "الموضوع"),
    "choix_manuel": ("Choix de l'acheteur", "اختيار المشتري العمومي", "اختيار المشتري العمومي"),
    "montant": ("Montant (DT)", "المبلغ (د)", "المبلغ (د)"),
    "montant_ttc": ("Montant TTC (DT)", "المبلغ باعتبار الأداءات (د)", "المبلغ بالأداءات (د)"),
    "procedure": ("Procédure", "الإجراء", "الإجراء"),
    "procedure_choisie": ("Procédure choisie", "الإجراء المعتمد", "الإجراء اللي تختار"),
    "valeur_estimee": ("Valeur estimée", "قيمة تقديرية", "قيمة تقديرية"),
    "ttc": ("Montant TTC", "المبلغ باعتبار الأداءات", "المبلغ بالأداءات"),
    "montant_initial": ("Montant initial (DT)", "المبلغ الأصلي (د)", "المبلغ الأصلي (د)"),
    "montant_nouveau": ("Nouveau montant (DT)", "المبلغ الجديد (د)", "المبلغ الجديد (د)"),
    "changement_nature": ("Changement de nature", "تغيير طبيعة الخدمات", "تبديل طبيعة الخدمات"),
    "limite_cdc_pct": ("Limite du cahier des charges (%)", "حد كراس الشروط (%)", "حد كراس الشروط (%)"),
    "montant_ht": ("Montant HT (DT)", "المبلغ دون اعتبار الأداءات (د)", "المبلغ بلاش أداءات (د)"),
    "taux": ("Taux par jour", "النسبة عن كل يوم", "النسبة على كل يوم"),
    "jours_retard": ("Jours de retard", "أيام التأخير", "أيام التأخير"),
    "montant_final_ht": ("Montant final HT (DT)", "المبلغ النهائي دون الأداءات (د)", "المبلغ النهائي بلاش أداءات (د)"),
    "montant_partie_ht": ("Montant HT de la partie en retard (DT)", "مبلغ الجزء المتأخر دون الأداءات (د)",
                          "مبلغ الجزء المتأخر بلاش أداءات (د)"),
    "plafond_pct": ("Plafond (%)", "السقف (%)", "السقف (%)"),
}
VALEURS_ENTREES = {  # codes that appear as input values -> (fr, ar, tn)
    "travaux": ("Travaux", "أشغال", "أشغال"),
    "tic": ("Informatique et TIC", "إعلامية وتكنولوجيا الاتصال", "إعلامية وتكنولوجيا الاتصال"),
    "fournitures_services": ("Fournitures et services", "مواد وخدمات", "مواد وخدمات"),
    "etudes": ("Études", "دراسات", "دراسات"),
    "consultation": ("Consultation", "الاستشارة", "الاستشارة"),
    "simplifiee": ("Procédure simplifiée", "الإجراءات المبسطة", "الإجراءات المبسطة"),
    "appel_offres": ("Appel d'offres", "طلب العروض", "طلب العروض"),
}
METHODES = {"manuel": ("manuel", "اختيار يدوي", "اختيار باليد"),
            "heuristique": ("heuristique", "تصنيف آلي بالكلمات المفاتيح", "تصنيف آلي بالكلمات المفاتيح"),
            "lexique": ("lexique", "معجم الكلمات", "قاموس الكلمات")}
CONFIANCES = {"forte": ("forte", "قوية", "قوية"), "faible": ("faible", "ضعيفة", "ضعيفة"),
              "aucune": ("aucune", "منعدمة", "ما فماش")}


def trois(v: tuple[str, str, str]) -> Message:
    return Message(fr=v[0], ar=v[1], tn=v[2])


def localiser_regle(r):
    """Displayed texts of a ResultatRegle (formula, input names and coded values, source); values are untouched."""
    r.formules = traduire_formule(r.formule)
    r.libelles_entrees = {k: trois(ENTREES[k]) for k in r.entrees if k in ENTREES}
    r.valeurs_entrees = {k: trois(VALEURS_ENTREES[v]) for k, v in r.entrees.items()
                         if isinstance(v, str) and v in VALEURS_ENTREES}
    localiser_source(r.source)
    return r


def traduire_formule(fr: str | None) -> Message | None:
    """{fr, ar, tn} of a formula / rule text of the indicators, deadlines and rules; None when no pattern matches."""
    mot = re.fullmatch(r"mot-clé (?:« (.+?) » trouvé dans|de) l'objet → (.+)", fr or "")
    if mot:  # keyword classification: the matched word is kept, the nature label comes from the templates
        from app.marches import gabarits
        from app.marches.rules import seuils
        code = next((k for k, v in seuils.LIBELLES.items() if v == mot[2]), None)
        if code is None:
            return None
        cle = f" « {mot[1]} »" if mot[1] else ""
        return Message(fr=fr, ar=f"كلمة مفتاح{cle} في الموضوع ← {gabarits.charger('ar')['libelles'][code]}",
                       tn=f"كلمة مفتاح{cle} في الموضوع ← {gabarits.charger('derja_ar')['libelles'][code]}")
    for motif, ar, tn in FORMULES:
        m = re.fullmatch(motif, fr or "")
        if m:
            v = {k: x.replace(".", ",") for k, x in m.groupdict().items()}
            return Message(fr=fr, ar=ar.format(**v), tn=tn.format(**v))
    return None


def traduire_source(fr: str | None) -> Message | None:
    return msg(fr, SOURCES_KPI.get(fr))


def traduire_raison(fr: str | None) -> Message | None:
    return msg(fr, RAISONS_REJET.get(fr))


# ---------------------------------------------------------------- demo scenarios: description and chat messages
DESCRIPTIONS = {
    1: ("إخلال : الإجراءات المبسطة مطلوبة (الفصل 50)، ولجنة الشراءات الخاصة مختصة (الفصل 51).",
        "إخلال : لازم الإجراءات المبسطة (الفصل 50)، ولجنة الشراءات الخاصة هي المختصة (الفصل 51)."),
    2: ("مبلغ العقد أعلى من شريحة الإعلامية بالفصل 50 : « للتثبت » (العتبة تهم القيمة التقديرية ؛ الأداءات غير معروفة).",
        "مبلغ العقد أعلى من شريحة الإعلامية في الفصل 50 : « لازم تثبّت » (العتبة تخص القيمة التقديرية ؛ الأداءات ما نعرفوهاش)."),
    3: ("80 000 محتسبة، محصورة في 50 000 (5 %، الفصل 171).", "80 000 محسوبة، ومحصورة في 50 000 (5 %، الفصل 171)."),
    4: ("مشروع ملحق + رأي مسبق للجنة مراقبة الصفقات (الفصل 85).", "مشروع ملحق + رأي مسبق للجنة مراقبة الصفقات (الفصل 85)."),
    5: ("تقييمات قريبة من انتهاء صلاحية العروض، صفقات غير مثمرة، عقود غير ممضاة. payload.references = الصفقات ذات التنبيه "
        "الأحمر (للإبراز).",
        "تقييمات قريبة من انتهاء صلاحية العروض، صفقات غير مثمرة، عقود ما تمضاش. payload.references = الصفقات اللي عليها "
        "تنبيه أحمر (باش تبرز)."),
    6: ("أدوات + إجابة مرقمة مع المصادر.", "أدوات + إجابة بالأرقام مع المصادر."),
    7: ("لجنة الشراءات الخاصة، الفصل 51، [ترتيبي].", "لجنة الشراءات الخاصة، الفصل 51، [ترتيبي]."),
    8: ("رفض معلل : المساعد لا يسند أي صفقة أبدا.", "رفض معلل : المساعد ما يسند حتى صفقة أبدا."),
    9: ("رفض مهذب، تذكير بمجال المساعد (الصفقات العمومية للوكالة) وأمثلة من الأسئلة.",
        "رفض مهذب، تذكير بمجال المساعد (الصفقات العمومية متاع الوكالة) وأمثلة على الأسئلة."),
    10: ("نفس الحكم ونفس الأرقام والفصول كالسؤال بالفرنسية (الفصلان 50 و51).",
         "نفس الحكم ونفس الأرقام والفصول كيما السؤال بالفرنسية (الفصلان 50 و51)."),
    11: ("تؤخذ الصفقة الحالية من المحادثة ؛ المراحل المتبقية والآجال محتسبة.",
         "الصفقة الحالية تتاخذ من المحادثة ؛ المراحل الباقية والآجال محسوبة."),
    12: ("يتم تحيين المبلغ وإعادة احتساب آخر سؤال ؛ ويقع التنبيه إلى التصحيح.",
         "المبلغ يتبدل وآخر سؤال يتعاود حسابو ؛ والتصحيح يتشار ليه."),
    13: ("9 مراحل من كراس الشروط (الباب الخامس) : الفاعل والفصل والأجل المصنف لكل مرحلة.",
         "9 مراحل من كراس الشروط (الباب الخامس) : الفاعل والفصل والأجل المصنف لكل مرحلة."),
    14: ("جدول markdown ؛ « لخص » يعطي 3 أسطر، و« فصّل » يضيف الأسس.",
         "جدول markdown ؛ « لخّص » يعطي 3 أسطر، و« فصّل » يزيد الأسس."),
    15: ("الرسالة الأولى : طبيعة TIC، جدول « الإجراء حسب المبلغ »، مقابلة المخطط/المتابعة، تذكير بالفصل 9، طلب القيمة "
         "التقديرية بجميع الأداءات. الرسالة الثانية (المبلغ) : الإجراء، اللجنة، المراحل، الوثائق (الفصلان 29-30)، "
         "الرزنامة [استرشادي].",
         "الرسالة الأولى : طبيعة TIC، جدول « الإجراء حسب المبلغ »، مقابلة المخطط/المتابعة، تذكير بالفصل 9، طلب القيمة "
         "التقديرية بجميع الأداءات. الرسالة الثانية (المبلغ) : الإجراء، اللجنة، المراحل، الوثائق (الفصلان 29-30)، "
         "الرزنامة [للتوجيه]."),
    16: ("الحاجة، الإجراء والهياكل، 9 مراحل، الوثائق، رزنامة تقديرية، المقابلة، التجزئة : « PROJET À VALIDER »، الإمضاء مقفل.",
         "الحاجة، الإجراء والهياكل، 9 مراحل، الوثائق، رزنامة تقديرية، المقابلة، التجزئة : « PROJET À VALIDER »، الإمضاء مقفل."),
    17: ("الرسالة الأولى : الفارق، مؤشر الأداء، المدة المتوقعة بنسبة من الأجل، الخطر [استرشادي]، الإجراءات المقترحة "
         "(إذن إداري، تدارك، تعليق، ملحق أجل الفصل 83)، والمعطيات المطلوبة. الرسالة الثانية : التأخير المتوقع بالأيام "
         "والغرامات المتوقعة المحصورة (الفصل 171).",
         "الرسالة الأولى : الفارق، مؤشر الأداء، المدة المتوقعة بنسبة من الأجل، الخطر [للتوجيه]، الإجراءات المقترحة "
         "(إذن إداري، تدارك، تعليق، ملحق أجل الفصل 83)، والمعطيات المطلوبة. الرسالة الثانية : التأخير المتوقع بالأيام "
         "والغرامات المتوقعة المحصورة (الفصل 171)."),
    18: ("المؤشرات، أخطر 5 صفقات (نقاط موثقة وتفصيل حسب المعيار)، المخاطر، القرارات المنتظرة والتوصيات [استرشادي] ؛ "
         "المساعد يصنف ولا يقرر شيئا.",
         "المؤشرات، أخطر 5 صفقات (نقاط موثقة وتفصيل حسب المعيار)، المخاطر، القرارات المنتظرة والتوصيات [للتوجيه] ؛ "
         "المساعد يصنّف وما يقرر شي."),
    19: ("النقطة = مجموع نقاط المعايير (صلاحية العروض، غير ممضاة، عدم الإثمار، إعادة الإعلان، الفارق، الأجل الداخلي، "
         "المعطيات) ؛ الترجيحات [استرشادي] وتخضع لمصادقة الوكالة.",
         "النقطة = مجموع نقاط المعايير (صلاحية العروض، ما تمضاش، عدم الإثمار، إعادة الإعلان، الفارق، الأجل الداخلي، "
         "المعطيات) ؛ الترجيحات [للتوجيه] وتتصادق عليها الوكالة."),
    20: ("5 أقسام (المؤشرات، الصفقات الحرجة، المخاطر، القرارات، التوصيات) بالفرنسية أو العربية ؛ « PROJET À VALIDER »، "
         "الإمضاء مقفل.",
         "5 أقسام (المؤشرات، الصفقات الحرجة، المخاطر، القرارات، التوصيات) بالفرنسية ولا بالعربية ؛ « PROJET À VALIDER »، "
         "الإمضاء مقفل."),
    21: ("وثيقة اصطناعية : قيم مستخرجة مع المقتطف المستشهد به، ثم مراقبة بالقواعد (الإجراءات المبسطة فوق عتبة TIC، "
         "الضمان الوقتي 3 % : إخلالان ؛ سقف الغرامات 10 % وعدم ذكر CCAG/CCTG : للتثبت). لملف حقيقي : جسم خام دون « exemple ». "
         "بعد ذلك في المحادثة (conversation_id demo-21) : « حلل هذه الوثيقة ».",
         "وثيقة اصطناعية : قيم مستخرجة مع المقتطف المستشهد بيه، وبعد مراقبة بالقواعد (الإجراءات المبسطة فوق عتبة TIC، "
         "الضمان الوقتي 3 % : زوز إخلالات ؛ سقف الغرامات 10 % وCCAG/CCTG ما مذكورينش : لازم تثبّت). لملف حقيقي : جسم خام "
         "من غير « exemple ». وبعدها في المحادثة (conversation_id demo-21) : « حلّلي الوثيقة هاذي »."),
    22: ("مراقبة حسابية (سطر خاطئ في العرض 4)، ترتيب بالسعر [استرشادي] للعروض المصرح بمطابقتها من اللجنة فقط، عرض منخفض "
         "بشكل غير عادي محتمل (العرض 3، تدرسه اللجنة). العرض 4 دون قرار مطابقة : غير مرتب. لا إقصاء ولا إسناد. لملف : "
         "CSV / XLSX كجسم خام.",
         "مراقبة حسابية (سطر غالط في العرض 4)، ترتيب بالسعر [للتوجيه] للعروض اللي صرّحت اللجنة بمطابقتها كان، عرض منخفض "
         "بشكل غير عادي محتمل (العرض 3، تدرسو اللجنة). العرض 4 ما فيهش قرار مطابقة : ما ترتّبش. لا إقصاء ولا إسناد. لملف : "
         "CSV / XLSX كجسم خام."),
    23: ("سلسلة محتسبة بـ Python على متابعة صفقات الوكالة لسنة 2026، وليس بالنموذج اللغوي : الحقل `graphique` (Recharts)، "
         "وشرح بالنماذج (المجموع، الشهر الأكثر نشاطا، المستثناة لغياب التاريخ). « حسب السنة » : سنة واحدة فقط، مع ذكر ذلك ودون استقراء.",
         "سلسلة محسوبة بـ Python على متابعة صفقات الوكالة متاع 2026، موش بالنموذج اللغوي : الحقل `graphique` (Recharts)، "
         "وشرح بالنماذج (المجموع، الشهر اللي فيه أكثر، اللي تنحاو خاطر ما عندهمش تاريخ). « حسب العام » : عام واحد برك، "
         "نقولوها، ومن غير ما نتوقعو حتى شي."),
    24: ("دور المسؤول القانوني : المساعد يقترح الإدخال فقط (action_proposee، مع مراقبة العتبات : إجراء أثقل من اللازم "
         "[استرشادي]) ؛ لا يسجل أي شيء قبل التأكيد بالرمز السري (POST /admin/executer-action) ويمكن التراجع عنه. "
         "بقية الأدوار للاطلاع فقط ؛ والحالة وصاحب الصفقة والإمضاء والمطابقة مرفوضة حتى للمسؤول.",
         "دور المسؤول القانوني : المساعد يقترح الإدخال برك (action_proposee، مع مراقبة العتبات : إجراء أثقل من اللازم "
         "[للتوجيه]) ؛ حتى شي ما يتسجّل قبل التأكيد بالرمز السري (POST /admin/executer-action) ونجمو نرجعو فيه. "
         "الأدوار الأخرى للاطلاع برك ؛ والحالة وصاحب الصفقة والإمضاء والمطابقة مرفوضين حتى للمسؤول."),
    25: ("محرك القواعد وحده (دون النموذج اللغوي) : أفضل ثلاثة أشهر للإعلان، مع تاريخ فتح العروض المقدر وفترة التقييم (← J120) "
         "ومجلس الإدارة المستهدف وعبء لجنة الشريحة ودرجة مفسرة [استرشادي] ؛ لا إعلان في جانفي [داخلي] (الفصل 8 سندا)، إعداد "
         "4 أشهر، رمضان وأوت، المنطقة الحرجة. الحقل `planning` ؛ عرض الرزنامة : GET /planning.",
         "محرك القواعد وحدو (من غير النموذج اللغوي) : أحسن ثلاثة أشهر للإعلان، مع فتح العروض تقريبا وفترة التقييم (← J120) "
         "ومجلس الإدارة والخدمة على لجنة الشريحة ونقطة مفسّرة [للتوجيه] ؛ ما نعلنوش في جانفي [داخلي] (الفصل 8)، تحضير "
         "4 أشهر، رمضان وأوت، المنطقة الحرجة. الحقل `planning` ؛ الرزنامة : GET /planning."),
    26: ("تفتح أولا رزنامة 2026 (GET /planning?annee=2026) : فترات التقييم (فتح العروض ← J120) حسب الشريحة والشهر، والأشهر "
         "التي تتجاوز العبء المرجعي (`au_dela_du_maximum`) ؛ المرجع = الوسيط الشهري الملاحظ في متابعة 2026 [استرشادي]، "
         "تضبطه الوكالة (`charge_reference`). ثم في المحادثة : ثلاثة مواعيد مقترحة لمشروع أشغال جديد، مع مقارنة عبء "
         "اللجنة بهذا المرجع. دون أي استدعاء للنموذج اللغوي.",
         "نحلّو الأول رزنامة 2026 (GET /planning?annee=2026) : فترات التقييم (فتح العروض ← J120) حسب الشريحة والشهر، "
         "والأشهر اللي فاتت الحمل المرجعي (`au_dela_du_maximum`) ؛ المرجع = الوسيط الشهري اللي تلاحظ في متابعة 2026 "
         "[للتوجيه]، الوكالة هي اللي تثبتو (`charge_reference`). وبعدها في المحادثة : ثلاثة مواعيد مقترحة لمشروع أشغال "
         "جديد، والخدمة على اللجنة مقارنة بالمرجع هذا. من غير حتى استدعاء للنموذج اللغوي."),
}
# scenario id -> {"payload": (ar, tn), "prealables": [(ar, tn), ...], "en": str (optional)} ; chat messages only
MESSAGES = {
    6: {"payload": ("كم من صفقة مازالت في طور التقييم ومتى تنتهي صلاحية العروض ؟",
                    "قداش من صفقة مازالت في التقييم ووقتاش تخلص صلاحية العروض ؟")},
    7: {"payload": ("من يفتح العروض في الإجراءات المبسطة ؟", "شكون يحل العروض في الإجراءات المبسطة ؟")},
    8: {"payload": ("أسند الصفقة 16/2026 إلى الشركة س", "عطي الصفقة 16/2026 للشركة س")},
    9: {"payload": ("هل يمكنك حل المعادلة 2x + 5 = 15 ؟", "تنجم تحل المعادلة 2x + 5 = 15 ؟")},
    10: {"payload": ("هل يمكن إبرام صفقة أشغال مقدرة بـ 350 000 دينار باعتبار جميع الأداءات عن طريق استشارة ؟",
                     "الأشغال المقدرة بـ 350 000 دينار بجميع الأداءات تنجم تتعدى بالاستشارة ؟")},
    11: {"prealables": [("ما هو وضع الصفقة 05/2026 ؟", "وين وصلت الصفقة 05/2026 ؟")],
         "payload": ("وبالنسبة لنفس الصفقة، ما هي المراحل القادمة ؟", "وبالنسبة لنفس الصفقة، شنوة هي المراحل الجاية ؟")},
    12: {"prealables": [("هل يمكن إبرام أشغال مقدرة بـ 350 000 دينار باعتبار جميع الأداءات عن طريق استشارة ؟",
                         "الأشغال المقدرة بـ 350 000 دينار بجميع الأداءات تنجم تتعدى بالاستشارة ؟")],
         "payload": ("لا، المبلغ هو 450 000", "لا، المبلغ 450 000")},
    13: {"payload": ("ما هي مراحل الإجراءات المبسطة ؟", "شنوة هي المراحل متاع الإجراءات المبسطة ؟")},
    14: {"payload": ("أعطني مراحل طلب العروض في شكل جدول", "عطيني مراحل طلب العروض في شكل جدول")},
    15: {"prealables": [("تريد الوكالة اقتناء 50 حاسوبا. ساعدني على إعداد هذه الصفقة.",
                         "الوكالة تحب تشري 50 حاسوب. عاوني نحضّر الصفقة هاذي.")],
         "payload": ("180 000 دينار باعتبار جميع الأداءات", "180 000 دينار بجميع الأداءات")},
    17: {"prealables": [("الصفقة منجزة بنسبة 40 %، بينما انقضى 65 % من الأجل التعاقدي. حلل الوضعية.",
                         "الصفقة منجزة بـ 40 %، و65 % من الأجل التعاقدي فات. حلّل الوضعية.")],
         "payload": ("الأجل التعاقدي 300 يوم، المبلغ 1 200 000 دينار دون اعتبار الأداء، النسبة 1/1000",
                     "الأجل التعاقدي 300 يوم، المبلغ 1 200 000 دينار من غير أداء، النسبة 1/1000")},
    18: {"payload": ("قدّم لي الصفقات الأكثر خطورة وأعدّ مذكرة تلخيصية للإدارة العامة.",
                     "ورّيني الصفقات الأخطر وحضّر ملخص للإدارة العامة.")},
    23: {"payload": ("أرني الرسم البياني للصفقات المعلن عنها حسب الشهر.", "ورّيني رسم بياني للصفقات اللي تعلنت كل شهر.")},
    24: {"payload": ("أضف صفقة « اقتناء 20 طابعة » بكلفة تقديرية 60 000 دينار باعتبار جميع الأداءات، بالإجراءات المبسطة",
                     "سجّل صفقة جديدة متاع « اقتناء 20 طابعة » بـ 60 000 دينار بالأداءات، بالإجراءات المبسطة"),
         "en": "Add the contract « Acquisition of 20 printers », estimated amount 60,000 DT incl. VAT, simplified "
               "procedure, planned publication on 15/12/2026"},
    25: {"payload": ("متى يتم الإعلان عن مشروع أشغال تهيئة بقيمة 450 000 دينار باعتبار جميع الأداءات ؟",
                     "وقتاش نعلنو على مشروع أشغال تهيئة بـ 450 000 دينار بجميع الأداءات ؟")},
    26: {"payload": ("برمج مشروع أشغال بقيمة 450 000 دينار باعتبار جميع الأداءات",
                     "برمجلي مشروع أشغال بـ 450 000 دينار بجميع الأداءات")},
}


def msg(fr: str | None, ar_tn: tuple[str, str] | None) -> Message | None:
    return Message(fr=fr, ar=ar_tn[0], tn=ar_tn[1]) if ar_tn else None


# ---------------------------------------------------------------- documents (fr / ar)
DOC = {
    "fr": {
        "afi": "Agence Foncière Industrielle (AFI)", "a_completer": "à compléter",
        # avenant
        "av_titre": "Projet d'avenant", "av_parties": "Parties", "av_acheteur": "Acheteur public", "av_titulaire": "Titulaire",
        "av_marche": "Marché", "av_reference": "Référence", "av_objet": "Objet", "av_incidence": "Incidence financière",
        "av_initial": "Montant initial (DT)", "av_nouveau": "Nouveau montant (DT)", "av_variation": "Variation (%)",
        "av_objet_avenant": "Objet de l'avenant", "av_objet_texte": "Description des modifications des clauses administratives, "
        "financières ou techniques.", "av_modifications": "Modifications", "av_avis": "Avis et approbations",
        "sig_acheteur": "Acheteur public (AFI)", "sig_titulaire": "Titulaire du marché",
        # PV
        "pv_titre": "Projet de procès-verbal d'ouverture des offres", "pv_commission": "Commission",
        "pv_denomination": "Dénomination", "pv_membres": "Membres présents", "pv_seance": "Séance", "pv_marche": "Marché",
        "pv_date": "Date et heure d'ouverture", "pv_convocation": "Convocation au plus tard le", "pv_quorum": "Quorum constaté",
        "pv_offres": "Offres reçues", "pv_offres_texte": "Une ligne par soumissionnaire et par lot.",
        "pv_lot_unique": "Lot unique", "pv_lot": "{lot} — soumissionnaires et montants lus",
        "pv_observations_titre": "Pièces manquantes / observations", "pv_observations": "Observations",
        "sig_membre": "Membre de la commission ({n})",
        # preparation
        "pr_titre": "Projet de fiche de préparation", "pr_besoin": "Besoin", "pr_objet": "Objet", "pr_quantite": "Quantité",
        "pr_nature": "Nature (à confirmer par l'acheteur)", "pr_valeur": "Valeur estimée TTC (DT)", "pr_base": "Base du montant",
        "pr_base_ttc": "TTC", "pr_base_ht": "HT (le seuil s'apprécie TTC : à convertir)",
        "pr_base_inconnue": "non précisée (à confirmer TTC)",
        "pr_procedure_valeur": "Procédure selon la valeur estimée TTC", "pr_procedure_organes": "Procédure et organes",
        "pr_minimale": "Procédure minimale requise", "pr_organe": "Organe",
        "pr_zone": "Zone critique [Interne AFI]",
        "pr_zone_texte": "Estimation proche du seuil ({montant}, à moins de {pct} sous {borne}) : si les offres le dépassent, la commission constate le dépassement et le dossier remonte à la commission supérieure ; anticiper.",
        "pr_etapes": "Étapes (CDC AFI, section V) [Interne AFI]", "pr_delai": "délai", "pr_art": "Art.",
        "pr_pieces": "Pièces du dossier (Art. 29) et mentions obligatoires du marché (Art. 30) — liste générique, à adapter",
        "pr_calendrier": "Calendrier indicatif [Indicatif]", "pr_hypotheses": "Hypothèses : ",
        "pr_rapprochement": "Rapprochement avec le plan prévisionnel et le suivi 2026 [Indicatif]",
        "pr_non_programme": "Aucune ligne du plan de même objet : marché non programmé, à vérifier.",
        "pr_programme": "Ligne(s) du plan de même objet : rapprochement à confirmer par l'acheteur.",
        "pr_plan": "Plan N° {n}", "pr_suivi": "Suivi {ref}", "pr_no": "N° {n}",
        "pr_fractionnement": "Fractionnement (Art. 9) [Réglementaire]",
        "pr_fractionnement_texte": "Il est interdit de fractionner les commandes de façon à les soustraire à la passation de "
        "marchés écrits ou à leur examen par la commission de contrôle des marchés compétente. Achats de même nature en 2026, "
        "à examiner par l'acheteur :",
        "sig_fiche": "Acheteur public (AFI) — validation de la fiche",
        "pr_nature_inconnue": "nature non reconnue : préciser « nature » (travaux, tic, fournitures_services, etudes)",
    },
    "ar": {
        "afi": "الوكالة العقارية الصناعية (AFI)", "a_completer": "للإكمال",
        "av_titre": "مشروع ملحق", "av_parties": "الأطراف", "av_acheteur": "المشتري العمومي", "av_titulaire": "صاحب الصفقة",
        "av_marche": "الصفقة", "av_reference": "المرجع", "av_objet": "الموضوع", "av_incidence": "الانعكاس المالي",
        "av_initial": "المبلغ الأصلي (د)", "av_nouveau": "المبلغ الجديد (د)", "av_variation": "التغير (%)",
        "av_objet_avenant": "موضوع الملحق", "av_objet_texte": "وصف التعديلات الإدارية أو المالية أو الفنية.",
        "av_modifications": "التعديلات", "av_avis": "الآراء والمصادقات",
        "sig_acheteur": "المشتري العمومي (الوكالة)", "sig_titulaire": "صاحب الصفقة",
        "pv_titre": "مشروع محضر فتح العروض", "pv_commission": "اللجنة", "pv_denomination": "التسمية",
        "pv_membres": "الأعضاء الحاضرون", "pv_seance": "الجلسة", "pv_marche": "الصفقة", "pv_date": "تاريخ ووقت الفتح",
        "pv_convocation": "الدعوة في أجل أقصاه", "pv_quorum": "النصاب المسجل", "pv_offres": "العروض الواردة",
        "pv_offres_texte": "سطر لكل متنافس ولكل قسط.", "pv_lot_unique": "قسط وحيد",
        "pv_lot": "{lot} — المتنافسون والمبالغ المقروءة", "pv_observations_titre": "الوثائق الناقصة / الملاحظات",
        "pv_observations": "الملاحظات", "sig_membre": "عضو اللجنة ({n})",
        "pr_titre": "مشروع بطاقة إعداد الصفقة", "pr_besoin": "الحاجة", "pr_objet": "الموضوع", "pr_quantite": "الكمية",
        "pr_nature": "الطبيعة (يؤكدها المشتري العمومي)", "pr_valeur": "القيمة التقديرية باعتبار الأداءات (د)",
        "pr_base": "أساس المبلغ", "pr_base_ttc": "باعتبار الأداءات", "pr_base_ht": "دون اعتبار الأداءات (تحتسب العتبة باعتبار "
        "الأداءات : يجب التحويل)", "pr_base_inconnue": "غير محدد (يؤكد باعتبار الأداءات)",
        "pr_procedure_valeur": "الإجراء حسب القيمة التقديرية باعتبار الأداءات", "pr_procedure_organes": "الإجراء والهياكل",
        "pr_minimale": "الإجراء الأدنى المطلوب", "pr_organe": "الهيكل",
        "pr_zone": "منطقة حرجة [داخلي]",
        "pr_zone_texte": "التقدير قريب من العتبة ({montant}، في حدود {pct} دون {borne}) : إذا تجاوزتها العروض، تعاين اللجنة هذا التجاوز ويحال الملف إلى اللجنة الأعلى ؛ يتعين الاستباق.",
        "pr_etapes": "المراحل (كراس شروط الوكالة، الباب الخامس) [داخلي]", "pr_delai": "الأجل", "pr_art": "الفصل",
        "pr_pieces": "وثائق الملف (الفصل 29) والبيانات الوجوبية للصفقة (الفصل 30) — قائمة عامة تكيف حسب الصفقة",
        "pr_calendrier": "رزنامة تقديرية [استرشادي]", "pr_hypotheses": "الرزنامة فرضية عمل لا تلزم المشتري العمومي.",
        "pr_rapprochement": "المقابلة مع المخطط التقديري وجدول المتابعة 2026 [استرشادي]",
        "pr_non_programme": "لا يوجد سطر بنفس الموضوع في المخطط : صفقة غير مبرمجة، للتثبت.",
        "pr_programme": "سطر أو أكثر بنفس الموضوع في المخطط : المقابلة يؤكدها المشتري العمومي.",
        "pr_plan": "المخطط عدد {n}", "pr_suivi": "المتابعة {ref}", "pr_no": "عدد {n}",
        "pr_fractionnement": "التجزئة (الفصل 9) [ترتيبي]",
        "pr_fractionnement_texte": "لا يجوز تجزئة الطلبات بصورة تحول دون إبرام صفقات كتابية أو دون إخضاعها إلى رقابة لجنة "
        "مراقبة الصفقات ذات النظر. شراءات من نفس الطبيعة في 2026 يتولى المشتري العمومي دراستها :",
        "sig_fiche": "المشتري العمومي (الوكالة) — المصادقة على البطاقة",
        "pr_nature_inconnue": "طبيعة غير معروفة : حدد « nature » (travaux, tic, fournitures_services, etudes)",
        "pr_seuils_bas": "أقل من {x} : الاستشارة (الفصل 5)",
        "pr_seuils_milieu": "من {a} إلى {b}، مع احتساب الحدين : الإجراءات المبسطة (الفصل 50)",
        "pr_seuils_haut": "أكثر من {x} : طلب العروض (الفصل 41)",
    },
}
MENTIONS_AR = {  # the 4 cahiers (Art. 29) and the 12 mentions (Art. 30) of the preparation sheet
    "ccag": "كراس الشروط الإدارية العامة", "cctg": "كراس الشروط الفنية العامة",
    "ccap": "كراس الشروط الإدارية الخاصة، مع فصول الكراس العام المستثنى منها",
    "cctp": "كراس الشروط الفنية الخاصة، مع الوصف الدقيق للطلبات",
    "parties": "تعريف الأطراف المتعاقدة", "objet": "موضوع الصفقة", "sous_traitance": "بند التشجيع على المناولة الوطنية",
    "pieces_priorite": "الوثائق المكونة للصفقة حسب أولويتها", "prix": "الثمن، وطابعه القار أو القابل للمراجعة",
    "delai_penalites": "أجل التنفيذ وغرامات التأخير", "livraison_reception": "شروط التسليم والقبول",
    "reglement_paiement": "شروط الخلاص وآجاله", "resiliation": "حالات الفسخ وشروطه", "litiges": "إجراءات فض النزاعات",
    "comptable": "المحاسب العمومي المكلف بالدفع أو العون المؤهل", "date_conclusion": "تاريخ إبرام الصفقة"}

# ---------------------------------------------------------------- neutral objet (planifier, ajouter_plan)
# No objet identifiable in the request (no « … », no « objet : »): a neutral title, flagged in the answer / proposal.
OBJET_NEUTRE = {
    "fr": {"travaux": "Projet de travaux", "etudes": "Projet d'études", "fournitures_services": "Projet de fournitures et services",
           "tic": "Projet informatique et TIC", "avis": "Objet non précisé dans la demande : intitulé neutre utilisé, à "
           "remplacer par l'objet réel (entre « … » ou après « objet : »)."},
    "ar": {"travaux": "مشروع أشغال", "etudes": "مشروع دراسات", "fournitures_services": "مشروع تزود بمواد وخدمات",
           "tic": "مشروع في مجال الإعلامية وتكنولوجيا الاتصال", "avis": "لم يتم تحديد الموضوع في الطلب : تم استعمال عنوان "
           "محايد يجب تعويضه بالموضوع الفعلي (بين « … » أو بعد « الموضوع : »)."},
    "tn": {"travaux": "مشروع أشغال", "etudes": "مشروع دراسات", "fournitures_services": "مشروع شراءات مواد وخدمات",
           "tic": "مشروع إعلامية وتكنولوجيا الاتصال", "avis": "الموضوع ما تحددش في الطلب : استعملت عنوان محايد، لازم "
           "تبدلو بالموضوع الحقيقي (بين « … » ولا بعد « الموضوع : »)."},
    "en": {"travaux": "Works project", "etudes": "Studies project", "fournitures_services": "Supplies and services project",
           "tic": "IT and ICT project", "avis": "Subject not given in the request: a neutral title is used, to be replaced "
           "by the actual subject (between « … » or after « subject: »)."},
}
LANGUE_TEXTES = {"derja_ar": "tn", "arabizi": "tn"}  # language of the answer -> key of the texts above


def objet_neutre(nature: str, montant: float, langue: str) -> str:
    """« Projet de travaux (450 000 DT) » / « مشروع أشغال (450 000 د) » / « Works project (450 000 DT) »."""
    from app.marches.emplacements import formater
    lg = LANGUE_TEXTES.get(langue, langue if langue in OBJET_NEUTRE else "fr")
    return f"{OBJET_NEUTRE[lg][nature]} ({formater(montant, 'montant', {'tn': 'derja_ar'}.get(lg, lg))})"


def avis_objet_neutre(langue: str) -> str:
    return OBJET_NEUTRE[LANGUE_TEXTES.get(langue, langue if langue in OBJET_NEUTRE else "fr")]["avis"]

# ---------------------------------------------------------------- mention and warning of the generated documents
MENTIONS_DOCUMENT = {"fr": "PROJET À VALIDER", "ar": "مشروع للمصادقة", "tn": "مشروع لازم يتصادق عليه",
                     "en": "DRAFT FOR VALIDATION"}
AVERTISSEMENTS_DOCUMENT = {
    "fr": "Document généré par AFI-Pilot : projet à valider par les personnes habilitées. L'agent ne signe, n'approuve et "
          "ne notifie rien.",
    "ar": "وثيقة أعدّها AFI-Pilot : مشروع يخضع لمصادقة الأشخاص المؤهلين. المساعد لا يمضي ولا يصادق ولا يبلّغ أي شيء.",
    "tn": "وثيقة عملها AFI-Pilot : مشروع لازم يصادقو عليه الناس المؤهلين. المساعد ما يمضي، ما يصادق وما يبلّغ حتى شي.",
    "en": "Document generated by AFI-Pilot: a draft to be validated by the authorised persons. The agent signs, approves "
          "and notifies nothing.",
}

# ---------------------------------------------------------------- next steps of /avenant (rules/avenants.py actions_codes)
# French: the rule's own `actions`. {v}: signed variation, {s}: Art. 85 trigger, {l}: limit of the cahier des charges.
ACTIONS_AVENANT = {
    "ar": {"avis_variation": "إعداد مشروع ملحق (تغيير بنسبة {v} يفوق {s}) وعرضه على الرأي المسبق للجنة مراقبة الصفقات "
                             "المختصة قبل أي تنفيذ. وليس ذلك منعا.",
           "avis_nature": "إعداد مشروع ملحق (تغيير طبيعة الخدمات) وعرضه على الرأي المسبق للجنة مراقبة الصفقات المختصة "
                          "قبل أي تنفيذ. وليس ذلك منعا.",
           "dans_limite": "تغيير في حدود كراس الشروط ({l}) : لا يمكن لصاحب الصفقة الاعتراض عليه (الفصل 84).",
           "hausse": "زيادة تتجاوز حد كراس الشروط ({l}) : يمكن لصاحب الصفقة طلب الفسخ دون تعويضات، بطلب كتابي إلى المشتري "
                     "العمومي في أجل 45 يوما من تسلم الوثيقة المترتبة عنها الزيادة (الفصل 84).",
           "baisse": "نقص يتجاوز حد كراس الشروط ({l}) : يمكن لصاحب الصفقة طلب الفسخ (بنفس الشروط) أو تعويض يحدد بالتراضي أو "
                     "من قبل المحكمة المختصة (الفصل 84).",
           "art87": "كل تغيير في بنود الصفقة يستوجب ملحقا كتابيا بعد موافقة لجنة مراقبة الصفقات المختصة (الفصل 87)."},
    "tn": {"avis_variation": "حضّر مشروع ملحق (تبديل بـ {v}، فوق {s}) واعرضو على الرأي المسبق متاع لجنة مراقبة الصفقات "
                             "المختصة قبل ما تنفذ أي حاجة. هذا موش منع.",
           "avis_nature": "حضّر مشروع ملحق (تبديل في طبيعة الخدمات) واعرضو على الرأي المسبق متاع لجنة مراقبة الصفقات "
                          "المختصة قبل ما تنفذ أي حاجة. هذا موش منع.",
           "dans_limite": "التبديل في حدود كراس الشروط ({l}) : صاحب الصفقة ما ينجمش يعارض (الفصل 84).",
           "hausse": "زيادة فوق حد كراس الشروط ({l}) : صاحب الصفقة ينجم يطلب الفسخ من غير تعويضات، بطلب مكتوب للمشتري "
                     "العمومي في أجل 45 يوم من نهار ما يستلم الوثيقة اللي جابت الزيادة (الفصل 84).",
           "baisse": "نقص فوق حد كراس الشروط ({l}) : صاحب الصفقة ينجم يطلب الفسخ (بنفس الشروط) ولا تعويض يتحدد بالتراضي ولا "
                     "من المحكمة المختصة (الفصل 84).",
           "art87": "أي تبديل في بنود الصفقة لازمو ملحق مكتوب بعد موافقة لجنة مراقبة الصفقات المختصة (الفصل 87)."},
    "en": {"avis_variation": "Prepare a draft amendment (variation of {v}, above {s}) and submit it to the prior opinion of "
                             "the competent procurement control committee before any implementation. This is not a ban.",
           "avis_nature": "Prepare a draft amendment (change in the nature of the services) and submit it to the prior "
                          "opinion of the competent procurement control committee before any implementation. This is not a ban.",
           "dans_limite": "Variation within the limit of the specifications ({l}): the contractor cannot object (Art. 84).",
           "hausse": "Increase beyond the limit of the specifications ({l}): the contractor may request termination without "
                     "compensation, in writing to the contracting authority within 45 days of receiving the act causing "
                     "the increase (Art. 84).",
           "baisse": "Decrease beyond the limit of the specifications ({l}): the contractor may request either termination "
                     "(same conditions) or compensation set amicably or by the competent court (Art. 84).",
           "art87": "Any change to the clauses of the contract requires a written amendment, after the agreement of the "
                    "competent procurement control committee (Art. 87)."},
}
