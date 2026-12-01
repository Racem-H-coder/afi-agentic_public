"""Texts of the offers comparison (fr / ar / tn): fixed sentences, every figure comes from the rule result.

Not rendered by the chat templates (the offers come from a structured request, there is no chat intent):
ponytail: one small dict per language here; the derja (tn) and Arabic texts are NOT yet reviewed by the AFI.
"""
from app.marches.emplacements import formater

LANGUES = {"fr": "fr", "ar": "ar", "tn": "derja_ar"}
ARTICLE = {"fr": "Art.", "ar": "الفصل", "tn": "الفصل"}
T = {
    "fr": {
        "titre": "Tableau comparatif des offres", "bases": {"HT": "HT", "TTC": "TTC"},
        "sec_offres": "Offres reçues (ordre de dépôt)", "sec_arith": "Contrôle arithmétique",
        "sec_classement": "Classement par prix", "sec_basses": "Offres potentiellement anormalement basses",
        "sec_decision": "Décision",
        "cols_offres": ["N°", "Soumissionnaire", "Montant retenu ({base})", "Décision de la commission", "Calcul"],
        "cols_classement": ["Rang", "N°", "Soumissionnaire", "Montant ({base})"],
        "decision": {True: "Déclarée conforme", False: "Déclarée non conforme", None: "Non renseignée"},
        "calcul_ok": "Sans erreur", "calcul_ko": "Erreur à corriger", "sans_prix": "—", "egalite": " (égalité de prix)",
        "base_deduite": "Base de comparaison {base}, déduite des montants fournis (hypothèse à confirmer).",
        "base_donnee": "Base de comparaison {base}.",
        "e_ligne": "- Offre n° {ordre} ({nom}) : ligne {ligne} « {designation} » : {quantite} × {prix_unitaire} = {attendu}, montant lu {lu}.",
        "e_ligne_incomplete": "- Offre n° {ordre} ({nom}) : ligne {ligne} « {designation} » : quantité, prix unitaire et montant incomplets.",
        "e_total_ht": "- Offre n° {ordre} ({nom}) : somme des lignes {attendu} HT, total lu {lu}.",
        "e_ttc": "- Offre n° {ordre} ({nom}) : HT × (1 + {tva}) = {attendu} TTC, montant lu {lu}.",
        "aucune_erreur": "Aucune erreur de calcul détectée.",
        "correction": "Le montant recalculé sert à la comparaison, à titre indicatif ; la correction des erreurs de calcul relève de la commission d'évaluation (Art. 63).",
        "classement": "Classement par prix croissant, uniquement parmi les offres que la commission a déclarées conformes [Indicatif] : la décision revient à la commission.",
        "sans_classement": {
            "decision_non_renseignee": "Aucun classement : la commission n'a pas encore indiqué quelles offres sont conformes. Renseigner « conforme » pour chaque offre.",
            "aucune_offre_conforme": "Aucun classement : aucune offre n'a été déclarée conforme par la commission.",
            "aucun_prix": "Aucun classement : les offres déclarées conformes n'ont pas de montant."},
        "non_classees": "Non classées (pas de décision de conformité renseignée) : {liste}.",
        "basses_aucune": "Aucune offre ne se situe à plus de {seuil} sous la moyenne des autres offres. Repère de l'outil [Indicatif] : le décret ne fixe aucun seuil (Art. 65).",
        "basses_non_evaluable": "Moins de 3 offres chiffrées : la comparaison à la moyenne des autres offres n'est pas possible.",
        "basse": "- Offre n° {ordre} ({nom}) : {montant}, soit {ecart} par rapport à la moyenne des autres offres ({moyenne}) : potentiellement anormalement basse, à examiner par la commission [Indicatif].",
        "basses_suite": "L'acheteur public ne peut proposer de rejeter une offre anormalement basse qu'après avoir demandé par écrit des précisions et vérifié les justifications (Art. 65).",
        "decision_texte": "Ce tableau est un outil d'aide à la décision : il n'élimine et n'attribue aucune offre. L'évaluation, l'élimination éventuelle et la proposition d'attribution relèvent de la commission d'évaluation des offres (Art. 63). PROJET À VALIDER.",
    },
    "ar": {
        "titre": "جدول مقارنة العروض", "bases": {"HT": "دون الأداءات", "TTC": "باعتبار الأداءات"},
        "sec_offres": "العروض الواردة (حسب ترتيب الإيداع)", "sec_arith": "المراقبة الحسابية",
        "sec_classement": "الترتيب حسب السعر", "sec_basses": "العروض التي قد تكون مفرطة الانخفاض",
        "sec_decision": "القرار",
        "cols_offres": ["عدد", "العارض", "المبلغ المعتمد ({base})", "قرار اللجنة", "الاحتساب"],
        "cols_classement": ["الرتبة", "عدد", "العارض", "المبلغ ({base})"],
        "decision": {True: "مصرّح بمطابقته", False: "مصرّح بعدم مطابقته", None: "غير مبيّن"},
        "calcul_ok": "دون خطأ", "calcul_ko": "خطأ يجب تصحيحه", "sans_prix": "—", "egalite": " (تساوي في السعر)",
        "base_deduite": "أساس المقارنة : المبالغ {base}، مستنتج من المبالغ المقدمة (فرضية تُؤكَّد).",
        "base_donnee": "أساس المقارنة : المبالغ {base}.",
        "e_ligne": "- العرض عدد {ordre} ({nom}) : السطر {ligne} « {designation} » : {quantite} × {prix_unitaire} = {attendu}، المبلغ المقروء {lu}.",
        "e_ligne_incomplete": "- العرض عدد {ordre} ({nom}) : السطر {ligne} « {designation} » : الكمية أو سعر الوحدة أو المبلغ ناقص.",
        "e_total_ht": "- العرض عدد {ordre} ({nom}) : مجموع الأسطر {attendu} دون اعتبار الأداء، المجموع المقروء {lu}.",
        "e_ttc": "- العرض عدد {ordre} ({nom}) : المبلغ دون اعتبار الأداء × (1 + {tva}) = {attendu} باعتبار الأداء، المبلغ المقروء {lu}.",
        "aucune_erreur": "لم يتم رصد أي خطأ حسابي.",
        "correction": "يُعتمد المبلغ المعاد احتسابه للمقارنة على سبيل الإرشاد، وتصحيح الأخطاء الحسابية من مشمولات لجنة تقييم العروض (الفصل 63).",
        "classement": "ترتيب تصاعدي حسب السعر، من بين العروض التي صرّحت اللجنة بمطابقتها فقط [استرشادي] : القرار يعود إلى اللجنة.",
        "sans_classement": {
            "decision_non_renseignee": "لا ترتيب : لم تبيّن اللجنة بعد العروض المطابقة. يجب تحديد « المطابقة » لكل عرض.",
            "aucune_offre_conforme": "لا ترتيب : لم تصرّح اللجنة بمطابقة أي عرض.",
            "aucun_prix": "لا ترتيب : العروض المصرّح بمطابقتها بدون مبلغ."},
        "non_classees": "غير مرتّبة (قرار المطابقة غير مبيّن) : {liste}.",
        "basses_aucune": "لا يوجد عرض يقلّ بأكثر من {seuil} عن معدل بقية العروض. معيار الأداة [استرشادي] : لا يحدد الأمر أي عتبة (الفصل 65).",
        "basses_non_evaluable": "أقل من 3 عروض مسعّرة : لا يمكن المقارنة بمعدل بقية العروض.",
        "basse": "- العرض عدد {ordre} ({nom}) : {montant}، أي {ecart} مقارنة بمعدل بقية العروض ({moyenne}) : قد يكون مفرط الانخفاض ويُعرض على اللجنة للنظر [استرشادي].",
        "basses_suite": "لا يمكن للمشتري العمومي أن يقترح إقصاء عرض مفرط الانخفاض إلا بعد طلب إيضاحات كتابية والتثبت من التبريرات (الفصل 65).",
        "decision_texte": "هذا الجدول أداة مساعدة على اتخاذ القرار : لا يقصي ولا يسند أي عرض. تقييم العروض وإقصاؤها عند الاقتضاء واقتراح الإسناد من مشمولات لجنة تقييم العروض (الفصل 63). مشروع للمصادقة.",
    },
    "tn": {
        "titre": "جدول مقارنة العروض", "bases": {"HT": "بلا أداءات", "TTC": "بالأداءات"},
        "sec_offres": "العروض اللي وصلت (بترتيب الإيداع)", "sec_arith": "مراقبة الحساب",
        "sec_classement": "الترتيب حسب السوم", "sec_basses": "العروض اللي سومها ممكن يكون منخفض بشكل موش عادي",
        "sec_decision": "القرار",
        "cols_offres": ["عدد", "العارض", "المبلغ المعتمد ({base})", "قرار اللجنة", "الحساب"],
        "cols_classement": ["الرتبة", "عدد", "العارض", "المبلغ ({base})"],
        "decision": {True: "اللجنة قالت مطابق", False: "اللجنة قالت موش مطابق", None: "ما تحددش"},
        "calcul_ok": "بلا غلطة", "calcul_ko": "فما غلطة لازم تتصحح", "sans_prix": "—", "egalite": " (نفس السوم)",
        "base_deduite": "المقارنة بالمبالغ {base}، استنتجناها من المبالغ المعطاة (فرضية، لازم تتأكد).",
        "base_donnee": "المقارنة بالمبالغ {base}.",
        "e_ligne": "- العرض عدد {ordre} ({nom}) : السطر {ligne} « {designation} » : {quantite} × {prix_unitaire} = {attendu}، والمبلغ المكتوب {lu}.",
        "e_ligne_incomplete": "- العرض عدد {ordre} ({nom}) : السطر {ligne} « {designation} » : الكمية ولا سعر الوحدة ولا المبلغ ناقص.",
        "e_total_ht": "- العرض عدد {ordre} ({nom}) : مجموع الأسطر {attendu} بلا أداء، والمجموع المكتوب {lu}.",
        "e_ttc": "- العرض عدد {ordre} ({nom}) : المبلغ بلا أداء × (1 + {tva}) = {attendu} بالأداءات، والمبلغ المكتوب {lu}.",
        "aucune_erreur": "ما لقينا حتى غلطة في الحساب.",
        "correction": "المبلغ اللي عاودنا حسابو يتستعمل للمقارنة كإرشاد، وتصحيح غلطات الحساب مسؤولية لجنة تقييم العروض (الفصل 63).",
        "classement": "الترتيب من الأرخص للأغلى، بين العروض اللي اللجنة قالت إنها مطابقة برك [للتوجيه] : القرار للجنة.",
        "sans_classement": {
            "decision_non_renseignee": "ما فماش ترتيب : اللجنة مازالت ما حددتش شكون المطابق. لازم تعمر « المطابقة » لكل عرض.",
            "aucune_offre_conforme": "ما فماش ترتيب : اللجنة ما قالت على حتى عرض إنو مطابق.",
            "aucun_prix": "ما فماش ترتيب : العروض المطابقة ما عندهاش مبلغ."},
        "non_classees": "ما ترتبوش (قرار المطابقة ما تحددش) : {liste}.",
        "basses_aucune": "ما فما حتى عرض أرخص بأكثر من {seuil} من معدل العروض الأخرى. معيار الأداة [للتوجيه] : الأمر ما حدد حتى عتبة (الفصل 65).",
        "basses_non_evaluable": "أقل من 3 عروض فيها أسعار : ما نجموش نقارنو بمعدل العروض الأخرى.",
        "basse": "- العرض عدد {ordre} ({nom}) : {montant}، يعني {ecart} مقارنة بمعدل العروض الأخرى ({moyenne}) : سومو ممكن يكون منخفض بشكل موش عادي، واللجنة تنظر فيه [للتوجيه].",
        "basses_suite": "المشتري العمومي ما ينجمش يقترح إقصاء عرض سومو منخفض بشكل موش عادي كان بعد ما يطلب إيضاحات بالكتابة ويتثبت في التبريرات (الفصل 65).",
        "decision_texte": "الجدول هذا أداة مساعدة على القرار : ما يقصي وما يسند حتى عرض. تقييم العروض والإقصاء كان فما والاقتراح بالإسناد مسؤولية لجنة تقييم العروض (الفصل 63). مشروع للمصادقة.",
    },
}


def _m(v, langue):
    return "—" if v is None else formater(v, "montant", LANGUES[langue])


def _tableau(entetes: list[str], lignes: list[list[str]]) -> str:
    return "\n".join(["| " + " | ".join(entetes) + " |", "|" + "---|" * len(entetes)]
                     + ["| " + " | ".join(l) + " |" for l in lignes])


def sections(res: dict, langue: str) -> dict[str, tuple[str, str]]:
    """res = ResultatRegle.resultat -> {clé: (titre, texte)}."""
    t = T[langue]
    base = t["bases"][res["base"].upper()]
    nom = {o["ordre"]: o["soumissionnaire"] for o in res["offres"]}
    offres = [[str(o["ordre"]), o["soumissionnaire"], _m(o["montant_retenu"], langue), t["decision"][o["conforme"]],
               t["calcul_ko"] if o["erreurs_calcul"] else t["calcul_ok"]] for o in res["offres"]]
    texte_offres = t["base_deduite" if res["base_deduite"] else "base_donnee"].format(base=base) + "\n\n" + _tableau(
        [c.format(base=base) for c in t["cols_offres"]], offres)
    erreurs = []
    for o in res["offres"]:
        for e in o["erreurs_calcul"]:
            f = {k: (_m(v, langue) if k in ("attendu", "lu", "prix_unitaire") else v) for k, v in e.items()}
            f["designation"] = e.get("designation") or "—"
            f["quantite"] = f"{e['quantite']:g}" if e.get("quantite") is not None else ""
            f["tva"] = f"{e['tva_pct']:g} %" if e.get("tva_pct") is not None else ""
            erreurs.append(t["e_" + e["code"]].format(ordre=o["ordre"], nom=o["soumissionnaire"], **f))
    arith = "\n".join(erreurs + ["", t["correction"]]) if erreurs else t["aucune_erreur"]
    if res["classement_possible"]:
        par_ordre = {o["ordre"]: o for o in res["offres"]}
        lignes = [[str(par_ordre[i]["rang"]), str(i), nom[i], _m(par_ordre[i]["montant_retenu"], langue)
                   + (t["egalite"] if par_ordre[i]["egalite"] else "")] for i in res["classement"]]
        classement = t["classement"] + "\n\n" + _tableau([c.format(base=base) for c in t["cols_classement"]], lignes)
        reste = [str(o["ordre"]) for o in res["offres"] if o["conforme"] is None and o["ordre"] not in res["classement"]]
        if reste:
            classement += "\n\n" + t["non_classees"].format(liste=", ".join(reste))
    else:
        classement = t["sans_classement"][res["raison_sans_classement"]]
    if not res["comparaison_moyenne_evaluable"]:
        basses = t["basses_non_evaluable"]
    elif not res["anormalement_basses"]:
        basses = t["basses_aucune"].format(seuil=formater(res["seuil_bas_pct"], "pct", LANGUES[langue]))
    else:
        par_ordre = {o["ordre"]: o for o in res["offres"]}
        basses = "\n".join(t["basse"].format(
            ordre=i, nom=nom[i], montant=_m(par_ordre[i]["montant_retenu"], langue),
            ecart=formater(par_ordre[i]["ecart_moyenne_pct"], "pct_signe", LANGUES[langue]),
            moyenne=_m(res["moyenne_prix"], langue)) for i in res["anormalement_basses"]) + "\n\n" + t["basses_suite"]
    return {"offres": (t["sec_offres"], texte_offres), "arith": (t["sec_arith"], arith),
            "classement": (t["sec_classement"], classement), "basses": (t["sec_basses"], basses),
            "decision": (t["sec_decision"], t["decision_texte"])}


def message(res: dict, langue: str) -> str:
    return "\n\n".join(f"**{titre}**\n{texte}" for titre, texte in sections(res, langue).values())
