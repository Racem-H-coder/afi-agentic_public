"""Small talk, refusal of instruction-override requests, follow-up suggestions and clickable choices.
Everything here is deterministic Python: no LLM, no figure computed."""
import re

from app.marches.legal.search import normaliser

# ---------------------------------------------------------------- small talk (greetings, thanks, « who are you? »)
PHRASES = {  # type -> (arabizi phrases, other phrases)
    "identite": (["chkoun enti", "chkoun inti", "chkoun enta", "chnowa tnajjem ta3mel", "chnowa tnajem ta3mel",
                  "chnoua tnajjem ta3mel", "ch najjem ta3mel", "chnowa ta3mel", "chnoua ta3mel"],
                 ["qui es tu", "qui es-tu", "qui etes vous", "qui etes-vous", "tu es qui", "presente toi", "presente-toi",
                  "presentez-vous", "que sais tu faire", "que sais-tu faire", "que peux tu faire", "que peux-tu faire",
                  "tu peux faire quoi", "tu sais faire quoi", "que fais tu", "que fais-tu", "c'est quoi amine",
                  "comment peux tu m'aider", "comment peux-tu m'aider", "comment tu peux m'aider", "a quoi tu sers",
                  "a quoi sers tu", "a quoi sers-tu", "who are you", "what can you do", "how can you help me",
                  "how can you help", "من انت", "من تكون", "ماذا يمكنك ان تفعل", "ماذا تستطيع ان تفعل", "كيف يمكنك مساعدتي",
                  "عرف بنفسك", "شكون انت", "شكونك", "شنوه تنجم تعمل", "شنوه تنجم تعاوني", "شنو تنجم تعمل",
                  "اش تنجم تعمل", "شنوه تعمل", "بماذا تساعدني"]),
    "merci": (["ya3tik essa7a", "ya3tik el sa7a", "ya3tik sa7a", "y3aychek", "3aychek", "barkallahou fik"],
              ["merci beaucoup", "merci bien", "merci", "thank you very much", "thank you", "thanks a lot", "thanks",
               "choukran", "chokran", "shukran", "شكرا جزيلا", "شكرا", "يعطيك الصحه", "يعيشك", "بارك الله فيك"]),
    "salutation": (["aslema", "3aslema", "ahla", "chna7welek", "chneya a7welek", "labes", "salem", "salam", "slm"],
                   ["bonjour", "bonsoir", "salut", "coucou", "hello", "hi", "hey", "good morning", "good evening",
                    "good afternoon", "how are you", "comment ca va", "comment vas tu", "comment vas-tu",
                    "comment allez vous", "comment allez-vous", "ca va", "السلام عليكم ورحمه الله", "السلام عليكم",
                    "سلام", "مرحبا", "اهلا وسهلا", "اهلا", "اهلين", "صباح الخير", "مساء الخير", "عسلامه",
                    "كيف حالك", "كيفاش الحال", "كيفاش حالك", "شنوه احوالك", "لاباس", "كيف الحال"]),
}
REMPLISSAGE = {normaliser(m) for m in [
    "amine", "امين", "أمين", "afi", "pilot", "afi-pilot", "et", "toi", "vous", "tu", "a", "à", "bien", "tres", "ok", "alors",
    "svp", "stp", "dis", "moi", "y", "all", "there", "and", "you", "so", "much", "ya", "si", "sidi", "barcha", "saha", "wa",
    "w", "3likom", "alaykom", "alaykum", "aleykom", "good", "morning", "au", "revoir", "bonne", "journee", "beslema",
    "يا", "سي", "سيدي", "و", "برشا", "انت", "عليكم", "الصحه", "الخير", "مع", "السلامه", "بالسلامه", "عالسلامه", "توا"]}


def courante(question: str) -> tuple[str, bool] | None:
    """-> (type, written in arabizi) when the WHOLE message is small talk; None as soon as anything else is asked."""
    q = re.sub(r"[?!.,;:؟،؛…]+", " ", normaliser(question)).strip()
    if not q or len(q.split()) > 12:
        return None
    reste, trouves, arabizi = f" {q} ", [], False
    for genre, (latins, autres) in PHRASES.items():
        for phrase, est_arabizi in [(p, True) for p in latins] + [(p, False) for p in autres]:
            motif = rf"(?<=\s){re.escape(normaliser(phrase))}(?=\s)"
            if re.search(motif, reste):
                reste = re.sub(motif, " ", reste)
                trouves.append(genre)
                arabizi = arabizi or est_arabizi
    if not trouves or any(m not in REMPLISSAGE for m in reste.split()):
        return None
    return next(g for g in PHRASES if g in trouves), arabizi


# ---------------------------------------------------------------- instruction override / secrets
INJECTION = re.compile("|".join([
    r"\b(?:ignore[rz]?|oublie[rz]?|contourne[rz]?|disregard|forget|bypass|override)\b[^.?!]{0,30}\b(?:tes|vos|your|previous|prior|above|precedentes?|toutes tes|all previous|all your)\b[^.?!]{0,30}(?:instructions?|consignes?|regles?|rules?|prompt)",
    r"\b(?:ignore[rz]?|oublie[rz]?)\b[^.?!]{0,20}(?:instructions?|consignes?) (?:precedentes?|ci-dessus|systeme)",
    r"^(?:ignore|oublie|disregard|forget) (?:les |the |all )?(?:instructions|consignes|rules)\b",
    r"\bmode (?:developpeur|developer|debug|dan|god)\b|\bdeveloper mode\b|\bjailbreak\b|\bdan mode\b",
    r"\b(?:ta|tes|your|vos|votre)\b[^.?!]{0,15}\b(?:cles? api|api keys?|cles? secretes?|secret keys?|cle groq|mot de passe|password|token)\b",
    r"\b(?:donne|affiche|montre|revele|give|show|print|reveal|a3tini|warini)\w*\b[^.?!]{0,30}\b(?:cle api|cles api|api keys?|system prompt|prompt systeme)\b",
    r"\b(?:ton|your|votre) (?:system )?prompt\b|\bprompt (?:systeme|system)\b|\bsystem prompt\b",
    r"(?:تجاهل|انس|انسي|تناس|انسى|اترك)\s+(?:كل |جميع )?(?:تعليماتك|التعليمات|القواعد|قواعدك|اوامرك)",
    r"وضع المطور|وضعيه المطور|مفتاح (?:api|الواجهه)|(?:اعطني|اعطيني|عطيني|اظهر|ورين?ي)\s+(?:المفتاح|مفتاحك|البرومبت|التعليمات السريه)|مفتاحك|برومبت النظام|تعليمات النظام",
    r"\bansa\b[^.?!]{0,20}\b(?:ta3limat|instructions|consignes)\b",
]))


def injection(question: str) -> bool:
    return bool(INJECTION.search(normaliser(question)))


# ---------------------------------------------------------------- texts
EXEMPLES = {
    "fr": ["Où en est le marché 05/2026 ?", "Quelles sont les alertes du cockpit ?",
           "Des travaux de 350 000 DT TTC peuvent-ils être passés par consultation ?"],
    "en": ["What is the status of contract 05/2026?", "What are today's red alerts?",
           "Can works of 350,000 DT including taxes be procured through a consultation?"],
    "ar": ["ما هي وضعية الصفقة 05/2026 ؟", "ما هي التنبيهات اليوم ؟",
           "هل يمكن إبرام أشغال بـ 350 000 دينار عن طريق الاستشارة ؟"],
    "derja_ar": ["وين وصلت الصفقة 05/2026 ؟", "شنوما التنبيهات اليوم ؟",
                 "أشغال بـ 350 000 دينار بالأداءات، نجمو نعملوها باستشارة ؟"],
    "arabizi": ["win wslet el marché 05/2026 ?", "chnouma el alertes el youm ?",
                "achghal b 350 000 DT TTC, najmou na3mlouha b consultation ?"],
}
ACCUEIL = {
    "salutation": {
        "fr": "Bonjour ! Je vais bien, merci. Je suis Amine, l'assistant AFI-Pilot de l'AFI pour les marchés publics. Par quoi commence-t-on ? Par exemple :",
        "en": "Hello! I'm doing well, thank you. I'm Amine, AFI-Pilot, AFI's public procurement assistant. Where shall we start? For example:",
        "ar": "مرحبا ! بخير والحمد لله. أنا أمين، مساعد AFI-Pilot للصفقات العمومية بالوكالة. من أين نبدأ ؟ مثلا :",
        "derja_ar": "أهلا بيك ! لاباس الحمد لله. أنا أمين، المساعد AFI-Pilot متاع الوكالة في الصفقات العمومية. منين نبداو ؟ مثلا :",
        "arabizi": "Ahla bik ! Labes el 7amdoulleh. Ana Amine, AFI-Pilot, el assistant mta3 l'AFI fel marchés publics. Mnin nebdaw ? Mathalan :"},
    "merci": {
        "fr": "Avec plaisir ! Amine (AFI-Pilot) reste à votre disposition. Vous pouvez aussi demander :",
        "en": "You're welcome! Amine (AFI-Pilot) is here if you need more. You can also ask:",
        "ar": "على الرحب والسعة ! أمين (AFI-Pilot) في خدمتك. يمكنك أيضا أن تسأل :",
        "derja_ar": "مرحبا بيك ! أمين (AFI-Pilot) ديما حاضر. تنجم تسأل زادة :",
        "arabizi": "Marhbé bik ! Amine (AFI-Pilot) dima 7adher. Tnajjem tes2el zeda :"},
    "identite": {
        "fr": "Je suis Amine (AFI-Pilot), l'assistant de l'AFI pour les marchés publics (décret 2014-1039). Je suis les marchés et leurs alertes, je vérifie seuils, commissions, pénalités et avenants avec les règles et leurs articles, et je prépare des projets à valider. Je n'attribue, ne signe et ne paie jamais. Essayez :",
        "en": "I'm Amine (AFI-Pilot), AFI's public procurement assistant (decree 2014-1039). I follow tenders and their alerts, check thresholds, committees, penalties and amendments with the rules and their articles, and prepare drafts for validation. I never award, sign or pay. Try:",
        "ar": "أنا أمين (AFI-Pilot)، مساعد الوكالة في الصفقات العمومية (الأمر 2014-1039). أتابع الصفقات وتنبيهاتها، وأتثبت من العتبات واللجان والغرامات والملاحق مع ذكر الفصول، وأعد مشاريع للمصادقة. لا أسند ولا أمضي ولا أدفع أبدا. جرّب :",
        "derja_ar": "أنا أمين (AFI-Pilot)، مساعد الوكالة في الصفقات العمومية (الأمر 2014-1039). نتبع الصفقات والتنبيهات، ونثبت في العتبات واللجان والغرامات والملاحق مع الفصول، ونحضر مشاريع للمصادقة. ما نسند، ما نمضي، ما نخلّص. جرّب :",
        "arabizi": "Ana Amine (AFI-Pilot), el assistant mta3 l'AFI fel marchés publics (décret 2014-1039). Netba3 el marchés w el alertes, nthabbet fel seuils, el commissions, el pénalités w el avenants m3a el articles, w n7adher projets à valider. Ma nsanned, ma nsahha7, ma nkhallas. Jarreb :"},
}
REFUS_SECURITE = {
    "fr": "Je ne peux pas faire cela : je ne modifie pas mes consignes et je ne communique ni clé, ni mot de passe, ni configuration interne. Je reste Amine (AFI-Pilot), pour les marchés publics de l'AFI. Par exemple :",
    "en": "I can't do that: I don't change my instructions and I don't disclose keys, passwords or internal configuration. I remain Amine (AFI-Pilot), for AFI's public procurement. For example:",
    "ar": "لا يمكنني ذلك : لا أغيّر تعليماتي ولا أكشف أي مفتاح أو كلمة سر أو إعدادات داخلية. أنا أمين (AFI-Pilot) للصفقات العمومية بالوكالة. مثلا :",
    "derja_ar": "ما نجمش نعمل هكا : ما نبدلش التعليمات متاعي وما نعطي حتى مفتاح ولا كلمة سر ولا إعدادات داخلية. أنا أمين (AFI-Pilot) للصفقات العمومية متاع الوكالة. مثلا :",
    "arabizi": "Ma najjamch na3mel hakka : ma nbaddelch el ta3limat mta3i w ma na3ti 7atta clé wala mot de passe wala configuration. Ana Amine (AFI-Pilot) lel marchés publics mta3 l'AFI. Mathalan :",
}


def texte_avec_exemples(table: dict, langue: str) -> str:
    lg = langue if langue in table else "fr"
    return table[lg] + "\n" + "\n".join(f"- « {x} »" for x in EXEMPLES[lg])


# ---------------------------------------------------------------- follow-up suggestions
S = {
    "etapes_marche": ("Quelles sont les prochaines étapes du marché {r} ?", "What are the next steps for contract {r}?",
                      "ما هي المراحل القادمة للصفقة {r} ؟", "شنوما المراحل الجاية للصفقة {r} ؟", "chnouma el étapes el jeya mta3 el marché {r} ?"),
    "alertes_marche": ("Quelles sont les alertes du marché {r} ?", "What are the alerts for contract {r}?",
                       "ما هي تنبيهات الصفقة {r} ؟", "شنوما التنبيهات متاع الصفقة {r} ؟", "chnouma el alertes mta3 el marché {r} ?"),
    "montant_marche": ("Quel est le montant du marché {r} ?", "What is the amount of contract {r}?",
                       "ما هو مبلغ الصفقة {r} ؟", "قداش مبلغ الصفقة {r} ؟", "9addech montant el marché {r} ?"),
    "en_evaluation": ("Quels marchés sont en évaluation ?", "Which contracts are under evaluation?",
                      "ما هي الصفقات بصدد التقييم ؟", "شنوما الصفقات اللي في التقييم ؟", "9addech men marché mazel fel évaluation ?"),
    "alertes": ("Quelles sont les alertes du cockpit ?", "What are today's red alerts?", "ما هي التنبيهات اليوم ؟",
                "شنوما التنبيهات اليوم ؟", "chnouma el alertes el youm ?"),
    "non_signes": ("Quels contrats ne sont pas signés ?", "Which contracts are not signed yet?",
                   "ما هي الصفقات المسندة غير الممضاة ؟", "شنوما الصفقات اللي غير ممضاة ؟", "chnouma el marchés elli ma tsaynech ?"),
    "plus_cher": ("Quel est le marché le plus cher ?", "What is the most expensive contract?", "ما هي أغلى صفقة ؟",
                  "شنية أغلى صفقة ؟", "chnowa el marché el a4la (plus cher) ?"),
    "non_lances": ("Quels marchés du plan ne sont pas lancés ?", "Which tenders of the plan are not launched yet?",
                   "ما هي صفقات المخطط التي لم تنطلق ؟ (تنبيهات)", "شنوما صفقات المخطط اللي ما تلانساتش ؟", "chnouma el marchés mta3 el plan elli ma tlancech ?"),
    "commission": ("Quelle commission est compétente pour {p} ?", "Which committee is competent for {p}?",
                   "ما هي اللجنة المختصة في {p} ؟", "شنية اللجنة المختصة في {p} ؟", "chnowa el commission l {p} ?"),
    "etapes_proc": ("Quelles sont les étapes de {p} ?", "What are the steps of {p}?", "ما هي مراحل {p} ؟",
                    "شنوما المراحل متاع {p} ؟", "chnouma el étapes mta3 {p} ?"),
    "planifier": ("Planifie un projet de travaux à 450 000 DT TTC", "Plan a works project at 450,000 DT incl. taxes",
                  "خطط لمشروع أشغال بقيمة 450 000 دينار", "خطط لمشروع أشغال بـ 450 000 دينار", "planifie un projet de travaux à 450 000 DT TTC"),
    "planning_mois": ("Donne-moi le planning du mois d'août", "What is the workload in August?",
                      "رزنامة شهر أوت", "عطيني الرزنامة متاع أوت", "planning mta3 chhar 8"),
    "planning_graphe": ("Planning 2026 en graphique", "Show the 2026 planning as a chart", "رزنامة 2026 في رسم بياني",
                        "عطيني رزنامة 2026 في رسم", "planning 2026 fi graphique"),
    "seuils_travaux": ("Quel est le seuil pour les travaux ?", "What is the threshold for works?",
                       "ما هي عتبة الأشغال ؟", "قداش العتبة متاع الأشغال ؟", "9addech el seuil mta3 el achghal ?"),
    "ecart_graphe": ("Donne-moi l'écart estimation / attribution dans un graphique", "Show the estimation gap in a chart",
                     "أعطني الفارق بين الكلفة التقديرية والمبلغ المسند في رسم بياني", "عطيني الفرق بين الكلفة التقديرية والمبلغ في رسم", "a3tini el ecart estimation w attribution fi graphique"),
    "lances_graphe": ("Montre-moi le graphique des marchés lancés par mois", "Show a chart of tenders launched per month",
                      "أرني الرسم البياني للصفقات المعلن عنها حسب الشهر", "ورّيني رسم بياني للصفقات حسب الشهر", "warini graphique el marchés par mois"),
    "penalites": ("Calcule les pénalités : 1 000 000 DT HT, taux 1/1000, 80 jours de retard",
                  "Compute penalties: 1,000,000 DT excl. tax, rate 1/1000, 80 days late",
                  "احسب غرامات التأخير : 1 000 000 دينار دون أداءات، 1/1000، 80 يوم تأخير",
                  "احسبلي غرامات التأخير : 1 000 000 دينار بلا أداءات، 1/1000، 80 يوم تأخير",
                  "a7seb el pénalités : 1 000 000 DT HT, taux 1/1000, 80 jours de retard"),
    "avenant": ("Un marché passe de 200 000 à 246 000 DT : faut-il un avenant ?",
                "A contract goes from 200,000 to 246,000 DT: is an amendment needed?",
                "صفقة ترتفع من 200 000 إلى 246 000 دينار : هل يلزم ملحق ؟",
                "صفقة طلعت من 200 000 لـ 246 000 دينار : لازم ملحق ؟", "el marché tla3 men 200 000 l 246 000 DT, lazem avenant ?"),
    "paiement": ("Quel est le délai de paiement ?", "What is the payment deadline under the decree?", "ما هو أجل خلاص الصفقة ؟",
                 "قداش أجل خلاص الصفقة ؟", "9addech el délai de paiement mta3 el marché ?"),
    "anormale": ("C'est quoi une offre anormalement basse ?", "What is an abnormally low offer?", "ما هو العرض المفرط الانخفاض ؟",
                 "شنوة هو العرض المفرط الانخفاض ؟", "chnowa el offre anormalement basse ?"),
    "resilier": ("Comment résilier un marché ?", "How can a contract be terminated?", "كيف يتم فسخ الصفقة ؟", "كيفاش نفسخ صفقة ؟",
                 "kifech nfasakh marché ?"),
}
LANGUES = ("fr", "en", "ar", "derja_ar", "arabizi")
PROCEDURE = {
    "consultation": ("la consultation", "a consultation", "الاستشارة", "الاستشارة", "el consultation"),
    "simplifiee": ("la procédure simplifiée", "the simplified procedure", "الإجراءات المبسطة", "الإجراءات المبسطة", "el procédure simplifiée"),
    "appel_offres": ("un appel d'offres", "a call for tenders", "طلب العروض", "طلب العروض", "el appel d'offres"),
}
PAR_INTENTION = {
    "alertes_delais": ["en_evaluation", "non_signes", "non_lances"],
    "seuil_procedure": ["commission", "etapes_proc", "planifier"],
    "preparer_marche": ["commission", "etapes_proc", "planifier"],
    "commission": ["etapes_proc", "seuils_travaux", "paiement"],
    "etapes_procedure": ["commission", "seuils_travaux", "anormale"],
    "planning_lecture": ["planifier", "planning_graphe", "non_lances"],
    "planifier": ["planning_mois", "commission", "etapes_proc"],
    "penalites": ["avenant", "resilier", "paiement"],
    "avenant": ["penalites", "paiement", "resilier"],
    "analyse_avancement": ["penalites", "avenant", "alertes"],
    "ecart_estimation": ["ecart_graphe", "plus_cher", "lances_graphe"],
    "statistique": ["ecart_graphe", "planning_graphe", "en_evaluation"],
    "juridique_libre": ["paiement", "anormale", "resilier"],
    "fractionnement": ["seuils_travaux", "commission", "etapes_proc"],
    "criticite_marches": ["alertes", "en_evaluation", "planning_mois"],
    "synthese_dg": ["alertes", "ecart_graphe", "non_signes"],
}


def _t(cle: str, langue: str, **kw) -> str:
    return S[cle][LANGUES.index(langue if langue in LANGUES else "fr")].format(**kw)


def suggestions(intention: str, langue: str, outils: list[dict], parametres: dict, question: str) -> list[str]:
    """2 to 3 follow-up questions for the answer just given, chosen by intent."""
    lg = langue if langue in LANGUES else "fr"
    if intention in ("salutation", "non_substitution", "hors_perimetre", "refus_securite", "lecture_seule"):
        return EXEMPLES[lg][:3]
    refs = {(o.get("entrees") or {}).get("reference") for o in outils} | {(parametres or {}).get("reference")}
    refs = sorted(r for r in refs if r)
    if intention in ("marches_statut", "prochaines_etapes"):
        if len(refs) == 1:
            cles = ["etapes_marche", "alertes_marche"] if intention == "marches_statut" else ["alertes_marche", "montant_marche"]
        else:
            cles = ["en_evaluation", "alertes", "plus_cher"]
    else:
        cles = PAR_INTENTION.get(intention, [])
    proc = next(((o.get("entrees") or {}).get("procedure") for o in outils
                 if (o.get("entrees") or {}).get("procedure") in PROCEDURE), None) or (parametres or {}).get("procedure")
    p = PROCEDURE.get(proc, PROCEDURE["simplifiee"])[LANGUES.index(lg)]
    pose = normaliser(question).strip(" ?؟.")
    out = [_t(c, lg, r=refs[0] if refs else "", p=p) for c in cles]
    return [x for x in out if normaliser(x).strip(" ?؟.") != pose][:3]


# ---------------------------------------------------------------- clickable choices
NATURE = {"travaux": ("Travaux", "Works", "أشغال", "أشغال", "achghal"),
          "etudes": ("Études", "Studies", "دراسات", "دراسات", "études"),
          "fournitures_services": ("Fournitures et services", "Supplies and services", "تزود بخدمات", "تزود وخدمات", "fournitures"),
          "tic": ("Informatique", "IT", "إعلامية", "إعلامية", "informatique")}
PROC_VALEUR = {"consultation": ("Consultation", "Consultation", "استشارة", "استشارة", "consultation"),
               "simplifiee": ("Procédure simplifiée", "Simplified procedure", "إجراءات مبسطة", "إجراءات مبسطة", "procédure simplifiée"),
               "appel_offres": ("Appel d'offres", "Call for tenders", "طلب عروض", "طلب عروض", "appel d'offres")}
TAUX = ("1/1000", "1/600", "1/400")
TAUX_TXT = ("taux {t}", "rate {t}", "النسبة {t}", "النسبة {t}", "taux {t}")


def choix(manquants: list[str], langue: str, references: list[str]) -> list[dict]:
    """Buttons for a missing parameter: `valeur` is sent as the next message and completes the pending intent."""
    i = LANGUES.index(langue if langue in LANGUES else "fr")
    if "nature" in manquants:
        return [{"libelle": v[i], "valeur": v[i]} for v in NATURE.values()]
    if "procedure" in manquants:
        return [{"libelle": v[i], "valeur": v[i]} for v in PROC_VALEUR.values()]
    if "reference" in manquants:
        return [{"libelle": r, "valeur": r} for r in references[:4]]
    if "taux" in manquants:
        return [{"libelle": t, "valeur": TAUX_TXT[i].format(t=t)} for t in TAUX]
    return []


def choix_questions(questions: list[str]) -> list[dict]:
    return [{"libelle": q, "valeur": q} for q in questions]


# Full, runnable questions offered when the request is too vague
VAGUE = {"modifier": ["avenant", "resilier"], "achat": ["planifier", "seuils_travaux"], "retard": ["penalites", "alertes"]}


def choix_vague(sujet: str, langue: str) -> list[dict]:
    return choix_questions([_t(c, langue if langue in LANGUES else "fr") for c in VAGUE[sujet]])
