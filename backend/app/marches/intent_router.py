"""Deterministic intent routing + parameter extraction.

Lexicon first (FR / AR / derja / arabizi, normalized); the LLM is only a constrained classifier when the
lexicon does not decide, and only extracts numeric parameters, which are then checked against the question.
"""
import json
import re

from app.marches.gardes import extraire, norm_chiffres
from app.marches.legal.search import normaliser

INTENTIONS = ["analyse_document", "synthese_dg", "criticite_marches", "planifier", "preparer_marche", "analyse_avancement", "seuil_procedure", "commission", "penalites", "avenant", "alertes_delais", "marches_statut",
              "ecart_estimation", "fractionnement", "etapes_procedure", "prochaines_etapes", "statistique", "non_substitution",
              "juridique_libre", "hors_perimetre", "planning_lecture"]
CRITIQUES = set(INTENTIONS) - {"juridique_libre", "non_substitution", "hors_perimetre"}

LEXIQUE = {
    "analyse_document": ["analyse ce document", "analyser ce document", "analyse le document", "analyse du document",
                         "analyse ce fichier", "analyse le fichier", "analyse ce cahier des charges",
                         "analyse le cahier des charges", "verifie ce document", "controle ce document",
                         "examine ce document", "document importe", "fichier importe",
                         "حلل الوثيقه", "حلل هذه الوثيقه", "تحليل الوثيقه", "راجع الوثيقه", "تثبت من الوثيقه",
                         "حلل كراس الشروط", "تحليل كراس الشروط", "الوثيقه المحمله", "حللي الوثيقه", "حللي الملف",
                         "حللي كراس الشروط", "شوفلي الوثيقه", "ثبتلي في الوثيقه", "راجعلي الوثيقه",
                         "7allel el document", "7allelli el document", "7alalli el document", "7allel el fichier",
                         "analysili el document", "chouf el document", "thabbetli fel document",
                         "analyse this document", "analyze this document", "analyse the document",
                         "analyze the document", "review this document", "check this document", "analyse the file",
                         "analyze the file", "uploaded document"],
    "synthese_dg": ["synthese pour la direction", "synthese pour le dg", "synthese pour la dg", "synthese dg",
                    "synthese a la direction", "note de synthese", "note pour la direction", "note a la direction",
                    "point pour le dg", "briefing dg",
                    "ملخص للادارة العامه", "ملخص للمدير العام", "مذكره تلخيصيه", "مذكره موجزه للادارة", "ملخص للادارة",
                    "تقرير موجز للادارة", "ملخص موجه للمدير", "synthese lel direction", "synthese lel dg", "resume lel dg",
                    "resume lel direction", "ta9rir lel dg", "ta9rir lel direction", "summary for the director general",
                    "summary for the dg", "dg summary", "dg briefing", "briefing for the director", "executive summary",
                    "note for the director", "summary for management", "brief for the director general"],
    "criticite_marches": ["plus critiques", "plus critique", "marches critiques", "marche critique", "plus risques",
                          "marches prioritaires", "classement des marches", "top 5", "marches a risque",
                          "اخطر الصفقات", "الصفقات الحرجه", "الصفقه الحرجه", "الاكثر حرجا", "الاكثر خطوره",
                          "الصفقات الاكثر خطوره", "الصفقات الاكثر حرجا", "الصفقات الاهم", "a5tar el marchés",
                          "a5tar marchés", "marchés critiques", "marchés 7arja", "7arja", "most critical",
                          "critical tenders", "critical contracts", "critical marches", "highest risk", "riskiest",
                          "top critical"],
    "planifier": ["planifie ce", "planifier ce", "planifie le projet", "planifier le projet", "planifie un", "planifier un",
                  "planifie mon", "planifie notre", "ordonnancement", "ordonnancer", "place ce projet", "placer ce projet",
                  "place le projet", "placer le projet", "quand lancer", "quand faut-il lancer",
                  "quand devons-nous lancer", "quand doit-on lancer", "quand peut-on lancer", "quel mois lancer",
                  "meilleur mois", "meilleurs mois",
                  "وقتاش نعلنو", "وقتاش نعلن", "وقتاش نطلقو", "متى نعلن", "متى يتم الاعلان", "متى يجب الاعلان",
                  "افضل شهر", "افضل موعد للاعلان", "برمجه المشروع", "برمج المشروع", "برمج مشروع", "برمجه مشروع", "برمجلي", "برمجلنا", "نبرمجو", "شهر الاعلان",
                  "waktech n3elnou", "wa9tech n3elnou", "wa9tech n3almou", "waqtech n3elnou", "waktech n3almou",
                  "wa9tech nlanciw", "waktech nlanciw", "a7sen chhar",
                  "when should we launch", "when to launch", "when can we launch", "best month", "best months",
                  "schedule this project", "schedule the project", "plan this project", "fit this project",
                  "launch month"],
    "preparer_marche": ["preparer ce marche", "preparer le marche", "preparer un marche", "preparer ce dossier",
                        "aide-moi a preparer", "aidez-moi a preparer", "souhaite acquerir", "veut acquerir",
                        "voudrait acquerir", "souhaite acheter", "nous voulons acheter", "اعداد صفقه", "تحضير صفقه",
                        "اعداد الصفقه", "تحضير الصفقه", "حضرلي الصفقه", "نحضر الصفقه", "نحضرو الصفقه", "تحب تشري",
                        "نحب نشريو", "تريد اقتناء", "ترغب في اقتناء", "تعتزم اقتناء", "n7adher el marche",
                        "n7adhrou el marche", "7adharli el marche", "n7eb nechri", "t7eb techri", "nechriw",
                        "prepare this tender", "prepare a tender", "prepare the tender", "help me prepare",
                        "wants to buy", "wants to acquire", "would like to acquire", "would like to buy"],
    "analyse_avancement": ["avancement", "realise a", "execute a", "acheve a", "du delai contractuel", "delai ecoule",
                           "du delai est ecoule", "delai consomme", "retard d'execution", "نسبه الانجاز", "منجزه بنسبه",
                           "انجزت بنسبه", "نسبه التقدم", "تقدم الاشغال", "من الاجل التعاقدي", "من مده التنفيذ",
                           "من اجل التنفيذ", "من الاجال", "تقدمت", "فات من", "مضي من", "t9addem", "t9addmet",
                           "fet men", "mel delai", "men el delai", "% complete", "percent complete", "progress",
                           "contractual time", "contract time", "time has elapsed", "elapsed", "behind schedule"],
    "seuil_procedure": ["seuil", "consultation", "peut-il etre passe", "peuvent-ils etre passes", "conforme aux seuils",
                        "quelle procedure", "procedure requise", "حدود", "عتبه", "استشاره", "عن طريق الاستشاره",
                        "estichara", "istichara", "ay procedure", "chnowa el procedure", "اي اجراء", "conforme", "عتبات", "مطابق",
                        "threshold", "which procedure", "what procedure", "compliant", "procured through", "etre passe",
                        "be procured"],
    "commission": ["commission", "qui ouvre", "qui evalue", "ouvre et evalue", "لجنه", "يحل العروض", "يفتح العروض",
                   "فتح العروض", "تقييم العروض", "lajna", "lajnet", "y7ell", "t7ell", "y9ayyem", "quorum",
                   "شكون يحل", "شكون يقيم", "chkoun y7ell", "organe competent", "committee", "who opens",
                   "who evaluates"],
    "penalites": ["penalit", "غرامات", "غرامه", "خطايا", "jours de retard", "jour retard", "يوم تاخير", "ايام تاخير",
                  "days late", "days of delay", "liquidated damages"],
    "avenant": ["avenant", "ملحق", "variation", "masse", "يرتفع", "ارتفع", "yetla3", "tla3", "زياده في", "نقصان",
                "passe de", "mol7a9", "amendment", "addendum", "increases from", "goes from", "rises from"],
    "alertes_delais": ["alerte", "cockpit", "expire", "expir", "validite", "صلاحيه", "تنتهي", "tetsakker", "yetsakker",
                       "tetsaker", "يتسكر", "تتسكر", "j120", "rouge", "حمراء", "تنبيه", "alert", "validity",
                       "red alert", "machekl", "mochkel", "mochkla", "mashekl", "مشكل", "مشاكل", "مشكله", "avec des problemes", "en probleme",
                       "with problems", "problematic", "pas lance", "non lance", "pas encore lance", "ne sont pas lances",
                       "لم تنطلق", "لم يتم اطلاق", "ما تلانساتش", "ma tlancech", "not launched", "not yet launched"],
    "marches_statut": ["en evaluation", "en cours d'evaluation", "بصدد التقييم", "في التقييم",
                       "fel evaluation", "fel ta9yim", "non signe", "pas encore signe", "signes", "infructu", "غير مثمر",
                       "غير المثمره", "combien de marches", "قداش من صفقه", "كم من صفقه", "9addech men marche", "statut",
                       "taux d'infructuosite", "attribues", "مازالت في", "mazel fel", "الصفقات التي", "ou en est",
                       "situation du marche", "etat du marche", "وضعيه", "under evaluation", "being evaluated",
                       "how many tenders", "how many contracts", "not signed", "unsuccessful", "status",
                       # AFI data: holder, amount, ranking, lists (« Qui est le titulaire du marché 05/2026 ? »)
                       "titulaire du marche", "qui est le titulaire", "titulaire mta3", "attributaire du marche",
                       "montant du marche", "montant du contrat", "plus cher", "plus gros marche", "plus important marche",
                       "moins cher", "liste des marches", "quels marches", "quels contrats", "les marches de travaux",
                       "marches de travaux", "marches d'etudes", "marches de fournitures", "concernent", "صاحب الصفقه",
                       "مبلغ الصفقه", "قيمه الصفقه", "اغلى صفقه", "اكبر صفقه", "قائمه الصفقات", "اشنوما الصفقات",
                       "شنوما الصفقات", "شكون ربح", "chkoun rbe7", "el titulaire", "most expensive", "largest contract",
                       "which contracts", "list of contracts", "who won", "contract holder"],
    "ecart_estimation": ["ecart", "estimation", "sous-evalu", "estime et attribue", "الفارق", "الكلفه التقديريه",
                         "الفرق بين", "estimation gap", "difference between the estimate"],
    "fractionnement": ["fractionn", "morcel", "تجزئه", "تقسيم الطلبات", "t9assem", "tejzi2a", "tajzi2a", "splitting",
                       "split the order"],
    "etapes_procedure": ["etapes", "deroulement", "phases", "cycle de vie", "comment se deroule", "مراحل", "خطوات",
                         "المراحل", "marahel", "steps", "stages", "how does a"],
    "prochaines_etapes": ["prochaine", "etapes suivantes", "etape suivante", "reste a faire", "et maintenant",
                          "next step", "what's next", "what remains", "القادمه", "الموالي", "الجايه", "شنوه باقي",
                          "chnowa ba3d", "jeya", "jeyin", "ba3d chnowa"],
}
# Charts (statistique): a strong word (graphique, par mois, شهريا, chart…) decides on its own; a weak one
# (répartition, évolution, distribution…) only when nothing else is asked: « travaux de distribution d'eau » stays a
# threshold question, and « passé par procédure simplifiée » is never « par procédure ».
STAT_FORTS = ["graphique", "courbe", "histogramme", "diagramme", "camembert", "par mois", "mensuel", "chaque mois", "par annee",
              "par an ", "annuel", "par statut", "par nature", "شهريا", "حسب الشهر", "حسب الاشهر", "بالشهر", "كل شهر",
              "على حساب الشهر", "سنويا", "حسب السنه", "حسب العام", "رسم بياني", "منحني", "حسب الوضعيه", "حسب الحاله",
              "حسب الطبيعه", "حسب طريقه الابرام", "bel chhar", "kol chhar", "7sab el chhar", "fi kol chhar", "bel 3am",
              "7sab el 3am", "per month", "by month", "monthly", "per year", "by year", "yearly", "chart", "a graph",
              "the graph", "graph of", "by status", "by nature"]
GRAPHE = re.compile(r"graph|graphique|courbe|histogramme|diagramme|\bchart|grafik|رسم|منحني")


def demande_graphique(question: str) -> bool:
    return bool(GRAPHE.search(normaliser(question)))


STAT_FAIBLES = ["repartition", "evolution", "distribution", "breakdown", "trend", "by procedure", "توزيع", "تطور", "tawzi3",
                "tatawor"]
LEXIQUE["statistique"] = STAT_FORTS + STAT_FAIBLES
LEXIQUE_N = {k: [normaliser(m) for m in v] for k, v in LEXIQUE.items()}
STAT_FORTS_N = [normaliser(m) for m in STAT_FORTS]
PRIORITE = ["analyse_document", "synthese_dg", "criticite_marches", "planifier", "preparer_marche", "prochaines_etapes", "etapes_procedure", "fractionnement", "penalites", "avenant", "commission",
            "marches_statut", "alertes_delais", "ecart_estimation", "analyse_avancement", "seuil_procedure", "statistique"]
# A question about the steps of a process wins over the words it contains ("étapes de la consultation")
DOMINANTES = ["analyse_document", "synthese_dg", "criticite_marches", "planifier", "preparer_marche", "prochaines_etapes", "etapes_procedure"]


# The control commission (Art. 72, 85, 104, 163) is not a "who opens/evaluates" question: legal route.
CONTROLE = [normaliser(m) for m in ["commission de controle", "commission de contrôle", "لجنة مراقبة", "لجنة المراقبة",
                                     "لجنة مراقبة الصفقات", "مراقبة الصفقات", "lajnet el mora9aba", "lajna mta3 el mora9aba",
                                     "review committee", "control committee"]]


# A plain purchase request (« je veux acheter des licences ») with no sharper signal = prepare the marché.
# ponytail: verb + object regex; a question word (« peut-on acheter… ») keeps the legal route.
ACHAT = re.compile(r"\b(?:acheter|acquerir|acquisition|achat|commander|buy|purchase|procure|acquire|nechri|nechriw|nechtri|nchri)\s+\w"
                   r"|(?:نشري|نشريو|نشتري|شراء|اقتناء|نقتني|اقتناء)\s+\S")
QUESTION_ACHAT = re.compile(r"\b(?:quel|quelle|quels|quelles|combien|pourquoi|comment|peut-on|peut on|est-ce|est-il|puis-je|what|which|how|why|"
                            r"can we|can i|may we|is it|chnowa|chnoua|kifech|3lech|wa9tech)\b|(?:^|\s)(?:هل|كيف|شنو|شنوه|علاش|واش|قداش)(?:\s|$)")


def scores_lexique(question: str) -> dict[str, int]:
    q = normaliser(question)
    s = {k: sum(m in q for m in v) for k, v in LEXIQUE_N.items()}
    if s["statistique"] and not _contient(q, DOMAINE + STAT_DOMAINE):  # « graphique de la météo »: not ours
        s["statistique"] = 0
    if any(c in q for c in CONTROLE):
        s["commission"] = 0
    if zone(question) and not any(v for k, v in s.items() if k not in ("marches_statut", "alertes_delais")):
        s["marches_statut"] += 1  # « Quels marchés concernent Kondar ? »
    if PLAN_IMPERATIF_EN.match(q):  # « Plan a works project at 450,000 DT »; « can I plan… », « the plan… »: no
        s["planifier"] += 1
    return s


# English imperative only (the verb opens the request, « project » follows): a legal question citing « plan » is not one
PLAN_IMPERATIF_EN = re.compile(r"^(?:please\s+|can you\s+|could you\s+|kindly\s+)?(?:plan|schedule)\s+"
                               r"(?:a|an|the|this|our|my|that)\s+(?:[a-z]+\s+){0,3}project\b")


DEFINITION = re.compile(r"^(?:c'est quoi|c est quoi|qu'est-ce qu|qu est-ce qu|que signifie|definition|quel est le delai|"
                        r"quelle est la duree|quel est le role|ما هو|ما هي|ما معنى|شنوه هو|شنوه هي|شنوة|chnowa|chnouma|"
                        r"what is|what are|what does)\b")
DONNEE = re.compile(r"cockpit|alert|تنبيه|\bnos\b|\bnotre\b|\bmes\b|aujourd|en cours|en evaluation|\d{2}/20\d{2}|متاعنا|عندنا|"
                    r"اليوم|\bmta3na\b|\b3andna\b|today|our ")


def router(question: str, llm=None, refus: bool = False) -> dict:
    """-> {"intention", "methode": lexique|llm|defaut|reference, "scores"}."""
    if refus:
        return {"intention": "non_substitution", "methode": "garde", "scores": {}}
    s = scores_lexique(question)
    from app.marches import planning_chat
    if (planning_chat.lecture(question) and not s["planifier"] and not PLAN_IMPERATIF_EN.match(normaliser(question))
            and not [n for n in extraire(question)[1] if n >= 1000 and not 2000 <= n <= 2100]):
        return {"intention": "planning_lecture", "methode": "lexique", "scores": s}  # « planning du mois d'août »
    q0 = normaliser(question)
    if (DEFINITION.search(q0) and not DONNEE.search(q0) and not PCT.search(norm_chiffres(question))
            and not [n for n in extraire(question)[1] if n >= 1000]
            and not any(v for k, v in s.items() if k != "alertes_delais")):
        return {"intention": "juridique_libre", "methode": "lexique_definition", "scores": s}  # « délai de validité des offres »
    if (max(s.values()) == 0 and nature_texte(question)
            and [n for n in extraire(question)[1] if n >= 1000 and not 2000 <= n <= 2100]):
        return {"intention": "seuil_procedure", "methode": "lexique_nature_montant", "scores": {**s, "seuil_procedure": 1}}
    meilleur = max(s.values())
    dominante = next((k for k in DOMINANTES if s[k]), None)
    if not dominante and s["analyse_avancement"] and PCT.search(norm_chiffres(question)):  # « réalisé à 40 % »
        dominante = "analyse_avancement"
    q = normaliser(question)
    if not dominante and s["statistique"] and s["ecart_estimation"]:  # « l'écart … dans un graphique »: gap chart
        dominante = "ecart_estimation"
    if not dominante and s["statistique"] and (any(m in q + " " for m in STAT_FORTS_N)
                                               or not any(v for k, v in s.items() if k != "statistique")):
        dominante = "statistique"
    if dominante:
        return {"intention": dominante, "methode": "lexique", "scores": s}
    if meilleur == 0 and ACHAT.search(q) and not QUESTION_ACHAT.search(q):
        return {"intention": "preparer_marche", "methode": "lexique", "scores": {**s, "preparer_marche": 1}}
    top = [k for k in PRIORITE if s[k] == meilleur]
    if meilleur > 0 and len(top) == 1:
        return {"intention": top[0], "methode": "lexique", "scores": s}
    if meilleur > 0 and llm is None:
        return {"intention": top[0], "methode": "lexique_priorite", "scores": s}
    if meilleur == 0 and REFERENCE.search(question):  # « Où en est le 11/2026 ? »: a marché, no other signal
        return {"intention": "marches_statut", "methode": "reference", "scores": s}
    if llm is not None:
        choix = classer_llm(question, llm, candidats=top if meilleur > 0 else INTENTIONS)
        if choix:
            return {"intention": choix, "methode": "llm", "scores": s}
    return {"intention": top[0] if meilleur > 0 else "juridique_libre", "methode": "defaut", "scores": s}


# ---------------------------------------------------------------- out of scope (before routing)
DOMAINE = [normaliser(m) for m in [
    "marche", "marches", "صفقه", "صفقات", "الصفقه", "الصفقات", "appel d'offres", "tuneps", "cahier des charges",
    "كراس الشروط", "decret", "article", "الفصل", "fasl", "tender", "procurement", "bid", "contract", "contrat",
    "soumission", "offre", "عروض", "عرض", "achat", "شراء", "commande", "lot", "اقساط", "afi", "الوكاله", "acheteur",
    "titulaire", "fournisseur", "attributaire", "mazel", "marché",
    # decree concepts (an accord-cadre question carries no other signal)
    "accord-cadre", "accords-cadres", "accord cadre", "cautionnement", "caution", "garantie", "avenant", "penalite",
    "commission", "consultation", "procedure", "seuil", "paiement", "reception", "resiliation", "litige", "sous-traitan",
    "concurrence", "bon de commande", "ordre de service", "acompte", "maitre d'ouvrage", "framework agreement", "bond",
    "guarantee", "amendment", "penalt", "committee", "threshold", "payment", "termination", "dispute", "subcontract",
    "bidder", "bidding", "tendering", "offer", "offers", "supplier", "invoice", "اتفاقيه اطاريه", "اتفاق اطاري", "ضمان", "كفاله", "ملحق", "غرامه", "لجنه", "استشاره",
    "اجراءات", "عتبه", "استلام", "فسخ", "نزاع", "مناولة", "مناقصه",
    # battery 29/11: vague but in-domain words (project, supplier, invoice, deadline, envelopes, bidder, budget…)
    "projet", "fournisseur", "facture", "delai", "dossier", "plis", "soumissionnaire", "montant", "budget",
    "ordre de service", "decompte", "cockpit", "alerte", "planning", "calendrier", "embouteillage", "ramadan",
    "conseil d'administration", "workload", "رزنامه", "اكتظاظ", "رمضان", "مجلس الاداره", "مشروع", "مزود", "ممون", "فاتوره", "اجل", "ملف", "ظروف",
    "عارض", "مبلغ", "ميزانيه", "مرشي", "مارشي", "machrou3", "fournisseur", "factura", "marchi"]]
# A chart request needs a procurement term (DOMAINE + these), else it goes through the normal out-of-scope / precision path.
STAT_DOMAINE = [normaliser(m) for m in [
    "montant", "amount", "attribu", "award", "مبلغ", "مبالغ", "قسط", "sfa9a", "sfa9at", "infructu", "unsuccessful"]]
HORS = [normaliser(m) for m in [
    "equation", "resoudre", "derivee", "integrale", "meteo", "il fait beau", "temperature", "pluie", "recette",
    "cuisine", "cuisiner", "couscous", "gateau", "python", "javascript", "html", "sql", "ecris un code", "ecris un programme",
    "football", "blague", "poeme", "chanson", "horoscope", "solve", "weather", "recipe", "cook", "joke", "poem", "song",
    "write code", "write a program", "معادله", "الطقس", "طقس", "الجو", "وصفه", "طبخ", "كسكسي", "كود", "برمجه", "نكته",
    "قصيده", "كوره", "ta9s", "tabkha", "kosksi", "noukta", "match de foot"]]
EQUATION = re.compile(r"\d\s*[xyz]\b\s*[-+*/^²=]|\b[xyz]\s*[\^²]|\d\s*[-+*/×÷^]\s*\d[^=\n]*=\s*(?:\?|\d)", re.I)


def _contient(q: str, mots: list[str]) -> bool:
    """Latin words as whole words ("afi" is not in "afin"), Arabic / multi-word terms as substrings."""
    return any((re.search(rf"\b{re.escape(m)}", q) if re.match(r"[a-z]", m) else m in q) for m in mots)


def hors_perimetre(question: str) -> bool:
    """Deterministic out-of-scope signal (maths, weather, recipes, code...), vetoed by any procurement word or intent
    signal: « 1/1000 × 80 jours » is a penalty question, never maths."""
    q = normaliser(question)
    if _contient(q, DOMAINE) or max(scores_lexique(question).values()) > 0:
        return False
    return _contient(q, HORS) or bool(EQUATION.search(question))


# ---------------------------------------------------------------- ambiguous: no procurement term at all -> ask
SEUIL_ARTICLE = 7.0  # ponytail: BM25 is IDF-driven (a rare word like « novembre » scores 6.5): crude, tune with real questions


def a_preciser(question: str) -> bool:
    """No procurement term (router lexicon, thematic index, marché reference, purchase request, article cited) and no
    article above the BM25 threshold: the agent asks for a precision instead of answering on the substance."""
    from app.marches.legal import search, topics
    q = normaliser(question)
    if (_contient(q, DOMAINE) or max(scores_lexique(question).values()) > 0 or REFERENCE.search(question) or ACHAT.search(q)
            or topics.detecter_themes(question) or search.articles_cites(question)):
        return False
    return all(r["score"] < SEUIL_ARTICLE for r in search.rechercher(question, 1))


# ---------------------------------------------------------------- answer format
FORMATS = {
    "tableau": ["tableau", "sous forme de tableau", "en tableau", "جدول", "jadwal", "as a table", "in a table", "table"],
    "detaille": ["detaille", "en detail", "explique en detail", "بالتفصيل", "مفصل", "تفصيل", "bel tafsil", "tafsil",
                 "detailed", "in detail"],
    "bref": ["resume", "bref", "court", "en bref", "synthese", "باختصار", "اختصار", "ملخص", "short", "briefly", "summary",
             "summarize", "summarise", "b ikhtisar", "bel 9sir", "fi kelmtin"],
}


def detecter_format(question: str) -> str:
    q = normaliser(question)
    for m in LEXIQUE_N["synthese_dg"]:  # « synthèse pour la DG », « ملخص للمدير العام »: a document, not « en bref »
        q = q.replace(m, " ")
    return next((f for f, mots in FORMATS.items() if _contient(q, [normaliser(m) for m in mots])), "standard")


# A message that only asks to re-present the last answer (« wa9tha 7ottli en tableau ») vs. one that carries its own
# request (« aamali tableau fih el les travaux eli fehom machekl »): the format words alone are not a follow-up.
CADRE_FORMAT = {normaliser(m) for m in [
    "mets", "mets-le", "mets-la", "mettre", "met", "donne", "donne-le", "donne-moi", "fais", "fais-le", "refais", "rends",
    "presente", "affiche", "ecris", "reecris", "le", "la", "les", "l", "ca", "cela", "ceci", "en", "sous", "forme", "de",
    "d", "un", "une", "format", "svp", "stp", "s'il", "te", "vous", "plait", "merci", "maintenant", "plus", "et", "puis",
    "wa9tha", "waqtha", "wa9ta", "7ottli", "7ottlou", "7otli", "7otha", "7ottha", "hotli", "hotha", "aamali", "3amli",
    "3amlou", "3amelli", "el", "fi", "ala", "3la", "chkel", "chakl", "bel", "b", "aatini", "3tini",
    "put", "make", "give", "show", "turn", "display", "it", "that", "this", "in", "into", "as", "a", "an", "the", "please",
    "now", "format", "form", "can", "you", "could", "me", "again", "of",
    "حطهالي", "حطها", "حطو", "حط", "اجعلها", "اجعله", "اعطني", "عملها", "اعرضها", "في", "على", "شكل", "ب", "من", "فضلك",
    "الان", "هكذا"]}


def reformat_seul(question: str) -> bool:
    """The message itself asks for a format (table / short / detailed) and carries no request of its own."""
    if detecter_format(question) == "standard":
        return False
    mots = re.findall(r"[\w'-]+", normaliser(question))
    restes = [m for m in mots if m not in CADRE_FORMAT and not _contient(m, [normaliser(w) for ws in FORMATS.values() for w in ws if " " not in w])]
    return len(mots) <= 4 or len(restes) <= 1


# ---------------------------------------------------------------- greeting (before routing)
SALUTATIONS = {normaliser(m) for m in [
    "salem", "salam", "slm", "aslema", "3aslema", "ahla", "ahlan", "marhba", "marhaba", "bonjour", "bonsoir", "salut",
    "coucou", "hello", "hi", "hey", "good", "morning", "evening", "afternoon", "merci", "thanks", "thank", "you", "choukran",
    "barcha", "saha", "السلام", "عليكم", "سلام", "مرحبا", "اهلا", "اهلين", "صباح", "الخير", "مساء", "عسلامه", "شكرا",
    "يعطيك", "الصحه", "عالسلامه", "يا", "سي", "سيدي", "أهلا", "و", "wa", "w", "3likom", "alaykom", "alaykum", "aleykom"]}


# Vague question of the domain (« je veux modifier un marché », « aide-moi pour un achat », « un fournisseur en
# retard »): a targeted clarification with examples, never the generic message. Short questions only, no figure, no
# marché reference: anything sharper goes through the normal routing.
SUJETS_VAGUES = {
    "modifier": re.compile(r"\bmodifi|\bchanger\b|\bchange\b|تعديل|نعدل|نبدل|بدل|nbaddel|n3adel|\bmodify\b"),
    "achat": re.compile(r"\bachats?\b|\bacheter\b|شراء|نشري|nechri|nchri|\bpurchase\b|\bbuy\b"),
    "retard": re.compile(r"\bretard|fournisseur|تاخير|متاخر|مزود|ممون|m3atel|m3attel|\blate\b|\bsupplier\b"),
}


def sujet_vague(question: str) -> str | None:
    q = normaliser(question)
    mots = re.findall(r"\w+", q)
    if not mots or len(mots) > 9 or REFERENCE.search(question) or [n for n in extraire(question)[1] if n >= 10]:
        return None
    if any(v for k, v in scores_lexique(question).items() if k not in ("alertes_delais",)):  # « mochkla » is weak
        return None
    if ACHAT.search(q) and len(mots) > 3 and not re.search(r"\b(?:un|une|mon|ce|a|an)\s+achat\b", q):
        return None  # « je veux acheter des licences »: a purchase to prepare
    return next((k for k, r in SUJETS_VAGUES.items() if r.search(q)), None)


def salutation(question: str) -> bool:
    mots = re.findall(r"[\w'-]+", normaliser(question))
    return bool(mots) and len(mots) <= 5 and all(m in SALUTATIONS for m in mots)


# ---------------------------------------------------------------- dialogue: implicit reference, correction
IMPLICITE = [normaliser(m) for m in [
    "ce meme marche", "ce marche", "le meme marche", "ce dernier", "celui-ci", "ce dossier", "ce meme dossier",
    "نفس الصفقه", "الصفقه هاذي", "الصفقه هذه", "هذه الصفقه", "هاذي", "هذي", "hedhi", "hadhi", "nafs el marche",
    "el marche hedha", "it", "this tender", "this contract", "same tender", "same contract", "that tender"]]
CORRECTION = re.compile(r"^\s*(?:(?:non|pardon|plutot|correction|je voulais dire|en fait|erreur|لا|عفوا|سامحني|بالاحري|"
                        r"smahli|sama7ni|sorry|actually|i meant|rather)\b[\s,;:.!،-]*|(?:la|no)\s*[,،]\s*"
                        # follow-up on another value: « et pour les études ? », « و بالنسبة للدراسات ؟ », « w ken etudes ? »
                        r"|(?:et pour|et si|et en|et avec|و بالنسبه|وبالنسبه|w ken|w lel|and for|what about|how about)\b"
                        r"[\s,;:.!،-]*)", re.I)
NEGATION = re.compile(r"\s(?:pas|et non|au lieu de|plutot que|موش|مش|ماشي|ليس|بدل|عوض|mech|moch|not|instead of|"
                      r"rather than)\s", re.I)


def reference_implicite(question: str) -> bool:
    return _contient(normaliser(question), IMPLICITE)


def correction(question: str, etat: dict) -> dict | None:
    """« non, c'est 450 000 » / « pardon, travaux pas fournitures » / « لا، المبلغ 450 ألف » -> new values of the
    last intent's parameters (only those that change). A completion of missing parameters needs no marker."""
    q = normaliser(question)
    marque = CORRECTION.match(q)
    # a correction is a short message; a completion of missing parameters may list several of them
    if (not marque and not etat.get("manquants")) or len(q.split()) > (14 if marque else 24):
        return None
    texte = NEGATION.split(" " + q[marque.end():] if marque else " " + q)[0]  # the part before « pas / موش / not »
    intention, avant = etat["intention"], etat["parametres"]
    nouveaux = {}
    if intention in SCHEMAS:
        nouveaux.update({k: v for k, v in _regex(intention, texte).items() if v is not None})
        if intention == "avenant" and "montant_initial" in nouveaux and "montant_nouveau" not in nouveaux:
            nouveaux = {"montant_nouveau": nouveaux.pop("montant_initial"), **nouveaux}  # one amount: the new one
        if intention == "avenant" and "variation_pct" in nouveaux:
            nouveaux.update(montant_initial=None, montant_nouveau=None)
    if intention in ("seuil_procedure", "commission", "etapes_procedure"):
        nouveaux["procedure"] = premier(texte, PROCEDURES)
    if intention in ("seuil_procedure", "preparer_marche", "planifier"):
        nouveaux.update(nature=nature_texte(texte), ttc=ttc(texte))
    if intention in ("preparer_marche", "planifier"):
        nouveaux["montant"] = _regex("seuil_procedure", texte).get("montant")
    if intention == "planifier":
        nouveaux.update(mois_souhaite=mois_souhaite(texte), duree_preparation_mois=duree_preparation(texte))
    if intention == "analyse_avancement":
        nouveaux.update({k: v for k, v in avancement(texte).items() if v is not None})
    ref = REFERENCE.search(texte)
    if ref:
        nouveaux["reference"] = ref.group(1)
    nouveaux = {k: v for k, v in nouveaux.items() if (v is not None or k in ("montant_initial", "montant_nouveau"))
                and v != avant.get(k)}
    # words of the same intent (or of its complements) do not make the message a new question
    autres = [v for k, v in scores_lexique(question).items() if k not in (intention, *COMPLEMENTS.get(intention, ()))]
    nu = bool(etat.get("manquants")) and q.strip(" .!") in valeurs_seules()  # a clicked button: « Consultation »
    if not any(v is not None for v in nouveaux.values()) or (not marque and not nu and max(autres) > 0):
        return None
    return nouveaux


def valeurs_seules() -> set[str]:
    """Bare procedure / nature answers: they complete the pending question, whatever other intent the word suggests."""
    from app.marches import conversation
    return {normaliser(v) for t in (conversation.PROC_VALEUR, conversation.NATURE) for libelles in t.values() for v in libelles}


def classer_llm(question, llm, candidats) -> str | None:
    """Constrained classification only: the answer must be one of the listed intents."""
    aide = (" (hors_perimetre = sans rapport avec les marchés publics : maths, météo, cuisine, code…)"
            if "hors_perimetre" in candidats else "")
    try:
        r = llm.complete(messages=[
            {"role": "system", "content": "Classe la question d'un agent des marchés publics dans UNE intention parmi : "
             + ", ".join(candidats) + aide + '. Réponds uniquement en JSON : {"intention": "<nom>"}.'},
            {"role": "user", "content": question}], response_format={"type": "json_object"}, max_tokens=30, temperature=0)
        choix = json.loads(_json(r)).get("intention")
    except Exception:
        return None
    return choix if choix in candidats else None


def _json(r) -> str:
    t = re.sub(r"<think>.*?</think>", "", r.choices[0].message.content or "", flags=re.S)
    m = re.search(r"\{.*\}", t, re.S)
    return m.group(0) if m else "{}"


# ---------------------------------------------------------------- parameters
PROCEDURES = {"consultation": ["consultation", "استشاره", "estichara", "istichara"],
              "simplifiee": ["simplifi", "مبسطه", "mbassta", "mobassta"],
              "appel_offres": ["appel d'offres", "appel d offres", "طلب عروض", "طلب العروض", "ao ordinaire",
                               "call for tenders", "invitation to tender", "open tender", "tender procedure"]}
STATUTS = {"en_evaluation": ["evaluation", "تقييم", "ta9yim"],
           "attribue_non_signe": ["non signe", "pas encore signe", "pas signe", "غير ممضاه", "لم يتم امضاء", "ma tsaynech",
                                  "not signed", "not yet signed"],
           "infructueux": ["infructu", "غير مثمر", "غير المثمره", "unsuccessful"]}
NATURES_TEXTE = [  # FR / EN / arabizi words, and Arabic STEMS (matched on tokens without their proclitics)
    ("tic", ["informatique", "tic", "licence", "logiciel", "technologies de la communication", "اعلامي", "معلوماتي",
             "تكنولوجيا الاتصال", "informatik", "software", "license", "information technology", "ict", "ordinateur",
             "imprimante", "serveur", "حاسوب", "حواسيب", "كمبيوتر", "computer", "laptop", "printer", "=طابعة", "=طابعتين"]),
    ("etudes", ["etude", "etudes", "دراس", "dirasa", "supervision", "مهمه اداره", "مهمه مراقبه", "study", "studies"]),
    ("fournitures_services", ["fourniture", "services", "achat", "assurance", "formation", "اقتناء", "تزود", "خدمات",
                              "تامين", "تكوين", "supplies", "supply", "goods", "insurance", "training"]),
    ("travaux", ["travaux", "اشغال", "achghal", "تهيئ", "chantier", "works", "construction", "amenagement"]),
]
SERIES_TEXTE = {  # chart base asked for (first match); default: marchés launched
    "lots_infructueux": ["infructu", "غير مثمر", "غير المثمر", "unsuccessful"],
    "montants_attribues": ["montant", "مبلغ", "مبالغ", "amount", "valeur", "value", "flous", "فلوس"],
    "par_statut": ["statut", "status", "حاله", "وضعيه", "7ala", "wadh3ia"],
    "par_nature": ["nature", "طبيعه", "tabi3a"],
    "par_procedure": ["procedure", "اجراء", "طريقه الابرام", "طرق الابرام", "simplifi", "مبسط"],
}
ANNUEL = re.compile(r"\bpar an\b|par annee|annuel|chaque annee|سنويا|حسب السن|بالسنه|كل سنه|حسب العام|كل عام|\bper year\b|"
                    r"\bby year\b|yearly|annual|bel 3am|7sab el 3am|kol 3am")
PROCLITIQUES = ("وبال", "وال", "بال", "فال", "كال", "لل", "ال", "و", "ب", "ل", "ف", "ك")
SCHEMAS = {
    "seuil_procedure": {"montant": "nombre (DT) ou null"},
    "penalites": {"montant_ht": "nombre", "taux": "texte a/b ex. 1/1000", "jours_retard": "entier",
                  "montant_final_ht": "nombre ou null", "montant_partie_ht": "nombre ou null"},
    "avenant": {"montant_initial": "nombre ou null", "montant_nouveau": "nombre ou null",
                "variation_pct": "nombre ou null"},
}
REFERENCE = re.compile(r"\b(\d{2}/20\d{2})\b")
# a completion of these intents may carry the words of the listed ones (« taux de pénalité 1/1000 »)
COMPLEMENTS = {"analyse_avancement": ("penalites",)}
PCT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:%|٪|pour ?cent|percent|بالمائه|بالمئه|في المائه|في المئه)", re.I)
MOTS_REALISE = ["realis", "execut", "avancement", "avance", "acheve", "progress", "complet", "done", "انجاز", "منجز",
                "انجز", "تقدم", "كمل", "نفذ", "t9addem", "kmel", "wsel"]
MOTS_DELAI = ["delai", "temps", "duree", "ecoul", "consomm", "اجل", "اجال", "مده", "وقت", "مضي", "انقضي", "فات", "wa9t",
              "fet", "time", "elapsed", "period"]
SEPARATEURS = re.compile(r"[,;.:!?؛،]\s|\b(?:et|alors que|tandis que|mais|while|whereas|and|but|w)\b|في حين|بينما|\bاما\b|لكن")


def avancement(question: str) -> dict:
    """Progress and elapsed-time percentages, contractual period in days, amount excl. tax (>= 1000), rate a/b.
    Each percentage takes the kind (progress / time) of the words of its clause, else of the nearest word; two
    figures of the same kind: in the order progress, time. A lone figure without any such word is not used."""
    q = normaliser(norm_chiffres(question))
    pcts = [(float(m.group(1).replace(",", ".")), m.start(), m.end()) for m in PCT.finditer(q)][:2]
    bornes = [m.start() for m in SEPARATEURS.finditer(q)]

    def clause(x):
        return sum(b <= x for b in bornes)

    def occ(mots):
        return [m.start() for w in mots for m in re.finditer(re.escape(w), q)]
    r_, d_ = occ(MOTS_REALISE), occ(MOTS_DELAI)

    def genre(a, b):
        c = clause(a)
        dans_r, dans_d = any(clause(x) == c for x in r_), any(clause(x) == c for x in d_)
        if dans_r != dans_d:
            return "pct_realise" if dans_r else "pct_delai_ecoule"
        dist = lambda pos: min((min(abs(x - a), abs(x - b)) for x in pos), default=10 ** 6)  # noqa: E731
        if not r_ and not d_:
            return None
        return "pct_realise" if dist(r_) <= dist(d_) else "pct_delai_ecoule"
    classes = [genre(a, b) for _, a, b in pcts]
    if len(pcts) == 2 and (classes[0] == classes[1] or None in classes):
        classes = ["pct_realise", "pct_delai_ecoule"]
    p = {"pct_realise": None, "pct_delai_ecoule": None}
    for (v, _, _), c in zip(pcts, classes):
        if c:
            p[c] = int(v) if v == int(v) else v
    r = _regex("penalites", PCT.sub(" ", norm_chiffres(question)))
    p.update(delai_contractuel_jours=r["jours_retard"], montant_ht=r["montant_ht"], taux=r["taux"])
    return p


def premier(question: str, lexique: dict) -> str | None:
    q = normaliser(question)
    for cle, mots in lexique.items():
        if any(normaliser(m) in q for m in mots):
            return cle
    return None


def _formes(tok: str) -> set[str]:
    """Token and its forms without Arabic proclitics: "للدراسات" -> {"للدراسات", "لدراسات", "دراسات", ...}."""
    f = {tok}
    for p in PROCLITIQUES:
        if tok.startswith(p) and len(tok) - len(p) >= 3:
            f.add(tok[len(p):])
    return f


def nature_texte(question: str) -> str | None:
    q = normaliser(question)
    formes = set().union(*(_formes(t) for t in re.findall(r"\w+", q))) if q else set()
    def present(m):
        m = "=" + normaliser(m[1:]) if m.startswith("=") else normaliser(m)
        if " " in m:
            return m in q
        if re.match(r"[a-z]", m):  # Latin: whole word (optional plural), "tic" must not match "tickets"
            return re.search(rf"\b{re.escape(m)}s?\b", q) is not None
        if m.startswith("="):  # whole Arabic word (« طابعة » = printer, but « طابعها » = its character)
            return m[1:] in formes
        return any(f.startswith(m) for f in formes)  # Arabic stem after proclitics
    trouves = [n for n, mots in NATURES_TEXTE if any(present(m) for m in mots)]
    return trouves[0] if trouves else None  # first in priority order: TIC > études > fournitures > travaux


def ttc(question: str) -> bool | None:
    q = normaliser(question)
    if re.search(r"\bttc\b|toutes taxes|باعتبار (?:جميع |كل )?الاداءات|(?:بجميع|بكل|مع جميع|مع كل) الاداءات|(?<!دون )بالاداءات|(?<!دون )بالاداء(?![؀-ۿ])|"
                 r"including (?:all )?tax|incl\.? (?:vat|tax)|tax(?:es)? included|vat included", q):  # derja, English
        return True
    if re.search(r"\bht\b|\bhtva\b|hors taxe|دون اعتبار|دون (?:ال)?اداء|بلاش اداء|excluding (?:all )?tax|"
                 r"excl\.? (?:vat|tax)|before tax|net of tax|without tax", q):
        return False
    return None


def montant_contrat(question: str) -> bool:
    return bool(re.search(r"attribu|contrat|montant du marche|اسند|العقد|مبلغ الصفقه|awarded|contract amount|"
                          r"contract value", normaliser(question)))


# Industrial zones of the AFI data (objets are in Arabic): Latin / arabizi names -> the Arabic word of the objet
ZONES = {"كندار": ["kondar", "kandar", "كندار"], "السبيخه": ["sbikha", "sbikhа", "sebikha", "السبيخه", "سبيخه"],
         "الكاف": ["le kef", "el kef", "kef", "الكاف"], "المحرس": ["mahres", "mahrès", "المحرس"],
         "راس المرج": ["ras el merj", "ras el marj", "ras elmerj", "راس المرج"], "العقبه": ["agba", "aguba", "akba", "العقبه"],
         "القصرين": ["kasserine", "gasserine", "القصرين"], "منزل تميم": ["menzel temime", "menzel tmim", "منزل تميم"],
         "بني خلاد": ["beni khalled", "bni khalled", "بني خلاد"], "المغيره": ["mghira", "mghirа", "المغيره"],
         "قرمباليه": ["grombalia", "قرمباليه"], "قابس": ["gabes", "gabès", "قابس"], "الروماني": ["romani", "الروماني"],
         "القلعه": ["kalaa", "kalâa", "القلعه"], "القيروان": ["kairouan", "القيروان"], "سوسه": ["sousse", "سوسه"],
         "نابل": ["nabeul", "نابل"], "استفطيمي": ["stiftimi", "استفطيمي"]}
NON_LANCE = re.compile(r"pas (?:encore )?lance|non lance|ne sont pas lances|لم تنطلق|لم يتم اطلاق|ما تلانساتش|"
                       r"ma tlancech|not (?:yet )?launched")
TRI_DESC = re.compile(r"plus cher|plus gros|plus important|plus eleve|اغلى|اكبر صفقه|اكبر مبلغ|a4la|aghla|"
                      r"most expensive|largest|highest")
TRI_ASC = re.compile(r"moins cher|plus petit|ارخص|اصغر صفقه|cheapest|smallest|lowest")


def zone(question: str) -> str | None:
    """Arabic zone word to look for in the objets, when the question names a zone of the AFI data."""
    q = normaliser(question)
    for ar, formes in ZONES.items():
        if any(re.search(rf"(?<![a-z]){re.escape(normaliser(f))}(?![a-z])", q) for f in formes):
            return ar
    return None


def tri_montant(question: str) -> str | None:
    q = normaliser(question)
    return "montant_desc" if TRI_DESC.search(q) else "montant_asc" if TRI_ASC.search(q) else None


def _nombres_question(question: str) -> list[float]:
    return extraire(question)[1]


def _regex(intention: str, question: str) -> dict:
    """Fallback extractor (no LLM). Taux = a/b with b >= 100; days = number before jour/j/يوم; amounts >= 1000."""
    t = norm_chiffres(question)
    t_sans_ref = REFERENCE.sub(" ", t)
    taux = re.search(r"\b(\d{1,2})\s*/\s*(\d{3,4})\b", t_sans_ref)
    jours = re.search(r"(\d+)\s*(?:jours?|j\b|days?|يوم|ايام|أيام|nhar|jour)", t_sans_ref, re.I)
    pct = re.search(r"([+-]?\d+(?:[.,]\d+)?)\s*%", t_sans_ref)
    reste = t_sans_ref
    for m in (taux, jours, pct):
        if m:
            reste = reste.replace(m.group(0), " ")
    montants = [n for n in extraire(reste)[1] if n >= 1000 and not 2000 <= n <= 2100]
    p = {}
    if intention == "seuil_procedure" and montants:
        p["montant"] = montants[0]
    if intention == "penalites":
        p.update({"montant_ht": montants[0] if montants else None, "taux": f"{taux.group(1)}/{taux.group(2)}" if taux else None,
                  "jours_retard": int(jours.group(1)) if jours else None})
    if intention == "avenant":
        p.update({"montant_initial": montants[0] if montants else None,
                  "montant_nouveau": montants[1] if len(montants) > 1 else None,
                  "variation_pct": float(pct.group(1).replace(",", ".")) if pct else None})
    return p


def _valide(cle: str, v, question: str, nombres: list[float]):
    """A value extracted by the LLM is kept only if it literally appears in the question."""
    if v is None:
        return None
    if cle == "taux":
        v = str(v).replace(" ", "")
        return v if re.fullmatch(r"\d+/\d+", v) and v in norm_chiffres(question).replace(" ", "") else None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    if not any(abs(x - n) < 1e-6 for n in nombres):
        return None
    return int(x) if cle == "jours_retard" else x


def extraire_parametres(intention: str, question: str, llm=None) -> tuple[dict, str]:
    """-> (params, method). Numeric params: LLM (JSON) validated against the question, regex as fallback."""
    p = {"reference": (REFERENCE.search(norm_chiffres(question)) or [None, None])[1]}
    if intention in ("seuil_procedure", "commission", "etapes_procedure"):
        p["procedure"] = premier(question, PROCEDURES)
    if intention == "seuil_procedure":  # nature resolved here (lexicon, then classifier): the cache key carries it
        from app.marches.rules.seuils import classer_nature
        p.update(nature=nature_texte(question) or classer_nature(question).resultat["nature"], ttc=ttc(question),
                 valeur_estimee=not montant_contrat(question))
    if intention == "preparer_marche":  # regex only: « 50 ordinateurs » is a quantity, never an amount (>= 1000 DT)
        from app.marches.rules.preparation import classer_besoin, objet_court, quantite_designation
        p["quantite"], p["designation"] = quantite_designation(norm_chiffres(question))
        p.update(objet=objet_court(norm_chiffres(question)), demande=question, nature=classer_besoin(question).resultat["nature"], ttc=ttc(question),
                 montant=_regex("seuil_procedure", question).get("montant"))
    if intention == "analyse_avancement":  # regex only (as preparer_marche): each figure is assigned by its words
        p.update(avancement(question))
    if intention == "planifier":  # regex only, as preparer_marche; nature by the classifier, never the LLM
        from app.marches.rules.preparation import classer_besoin
        p.update(objet=objet_projet(question), nature=nature_texte(question) or classer_besoin(question).resultat["nature"],
                 ttc=ttc(question), montant=_regex("seuil_procedure", question).get("montant"),
                 mois_souhaite=mois_souhaite(question), duree_preparation_mois=duree_preparation(question))
    if intention == "alertes_delais":
        p["niveau"] = "rouge" if re.search(r"rouge|حمراء|احمر|7amra|urgent|\bred\b", normaliser(question)) else None
        p["nature"] = nature_texte(question)  # « les travaux eli fehom machekl »: only the marchés of that nature
    if intention == "statistique":
        q = normaliser(question)
        p["serie"] = premier(question, SERIES_TEXTE) or "lances"
        p["periode"] = "annee" if ANNUEL.search(q) else "mois"
    if intention == "planning_lecture":  # same data as GET /planning: year (2026 by default) and the month cited
        from app.marches import planning_chat
        p.update(annee=planning_chat.annee(question), mois=planning_chat.mois(question))
    if intention == "marches_statut":
        p["statut"] = premier(question, STATUTS)
        p["taux_infructuosite"] = bool(re.search(r"taux|نسبه|nesba", normaliser(question)))
        p.update(nature=nature_texte(question), texte=zone(question), tri=tri_montant(question))
    if intention == "alertes_delais" and NON_LANCE.search(normaliser(question)):
        p["code"] = "PLAN_NON_LANCE"
    if intention not in SCHEMAS:
        return p, "lexique"
    nombres = _nombres_question(question)
    regex = _regex(intention, question)
    methode = "regex"
    if llm is not None:
        try:
            r = llm.complete(messages=[
                {"role": "system", "content": "Extrais les paramètres de la question, sans rien calculer ni deviner. "
                 "Mets null si une valeur n'est pas écrite dans la question. Réponds uniquement en JSON avec les clés : "
                 + json.dumps(SCHEMAS[intention], ensure_ascii=False)},
                {"role": "user", "content": question}], response_format={"type": "json_object"}, max_tokens=150,
                temperature=0)
            brut = json.loads(_json(r))
            llm_p = {k: _valide(k, brut.get(k), question, nombres) for k in SCHEMAS[intention]}
            methode = "llm"
            for k in SCHEMAS[intention]:
                regex[k] = llm_p[k] if llm_p.get(k) is not None else regex.get(k)
        except Exception:
            pass
    p.update({k: regex.get(k) for k in SCHEMAS[intention]})
    if intention == "avenant":  # « avenant de 25 000 DT sur un marché de 200 000 DT »: the pair is fixed by Python
        p.update(avenant_sur_marche(question) or {})
    return p, methode


AVENANT_SUR = re.compile(r"(?:avenant|ملحق|amendment|addendum)\D{0,25}?(\d[\d\s.,]*)\s*(?:dt|dinars?|د|دينار)?\s*"
                         r"(?:sur|pour|a|à|على|لـ?|on|to|of)\s+(?:un|une|le|la|l'|the|a|an)?\s*"
                         r"(?:marche|contrat|صفقه|الصفقه|عقد|contract)\D{0,30}?(\d[\d\s.,]*)", re.I)


def avenant_sur_marche(question: str) -> dict | None:
    """An avenant AMOUNT on a marché amount: initial = the marché, new = marché + avenant (Python, never the LLM)."""
    m = AVENANT_SUR.search(normaliser(norm_chiffres(question)))
    if not m:
        return None
    try:
        x, y = (float(re.sub(r"\s", "", g).replace(",", ".")) for g in m.groups())
    except ValueError:
        return None
    if x <= 0 or y < 1000:
        return None
    return {"montant_initial": y, "montant_nouveau": y + x, "variation_pct": None}


MANQUANTS = {
    "penalites": ["montant_ht", "taux", "jours_retard"],
}
LIBELLES = {
    "fr": {"montant_ht": "le montant HT du marché", "taux": "le taux journalier (ex. 1/1000)",
           "jours_retard": "le nombre de jours de retard", "montant": "la valeur estimée (DT)",
           "nature": "la nature (travaux, études, fournitures/services, informatique/TIC)",
           "procedure": "la procédure (consultation, procédure simplifiée ou appel d'offres)",
           "montants": "le montant initial et le nouveau montant (ou la variation en %)",
           "pct_realise": "le taux d'avancement physique (%)",
           "pct_delai_ecoule": "la part du délai contractuel écoulée (%)",
           "delai_contractuel_jours": "le délai contractuel (en jours)"},
    "ar": {"montant_ht": "مبلغ الصفقة دون اعتبار الأداء", "taux": "النسبة اليومية (مثلا 1/1000)",
           "jours_retard": "عدد أيام التأخير", "montant": "القيمة التقديرية بالدينار",
           "nature": "طبيعة الصفقة (أشغال، دراسات، تزود بمواد وخدمات، إعلامية)",
           "procedure": "طريقة الإبرام (استشارة، إجراءات مبسطة، طلب عروض)",
           "montants": "المبلغ الأصلي والمبلغ الجديد (أو نسبة التغيير)",
           "pct_realise": "نسبة الإنجاز المادي (%)", "pct_delai_ecoule": "النسبة المنقضية من أجل التنفيذ التعاقدي (%)",
           "delai_contractuel_jours": "أجل التنفيذ التعاقدي (بالأيام)"},
}
LIBELLES["derja_ar"] = LIBELLES["ar"]
LIBELLES["arabizi"] = LIBELLES["fr"]
LIBELLES["en"] = {"montant_ht": "the contract amount excluding tax", "taux": "the daily rate (e.g. 1/1000)",
                  "jours_retard": "the number of days of delay", "montant": "the estimated value (DT)",
                  "nature": "the nature (works, studies, supplies/services, IT/ICT)",
                  "procedure": "the procedure (consultation, simplified procedure or call for tenders)",
                  "montants": "the initial and the new amount (or the variation in %)",
                  "reference": "the contract reference (e.g. 05/2026)",
                  "pct_realise": "the physical progress (%)",
                  "pct_delai_ecoule": "the share of the contractual time elapsed (%)",
                  "delai_contractuel_jours": "the contractual completion period (in days)"}
LIBELLES["fr"]["reference"] = LIBELLES["arabizi"]["reference"] = "la référence du marché (ex. 05/2026)"
LIBELLES["ar"]["reference"] = "مرجع الصفقة (مثلا 05/2026)"
LIBELLES["fr"]["document"] = "un document importé dans cette conversation (PDF, DOCX ou XLSX, bouton « Importer »)"
LIBELLES["ar"]["document"] = "وثيقة محمّلة في هذه المحادثة (PDF أو DOCX أو XLSX، زر « تحميل »)"
LIBELLES["en"]["document"] = "a document uploaded in this conversation (PDF, DOCX or XLSX, « Upload » button)"
QUESTION = {"fr": "Pour répondre sans deviner, il me manque : {}.", "ar": "للإجابة دون تخمين، ينقصني : {}.",
            "derja_ar": "باش نجاوبك من غير ما نخمّن، ناقصني : {}.", "arabizi": "Bech njewbek men ghir ma nkhammen, na9esni : {}.",
            "en": "To answer without guessing, I need: {}."}


def manquants(intention: str, p: dict) -> list[str]:
    if intention == "penalites":
        return [k for k in MANQUANTS["penalites"] if p.get(k) is None]
    if intention == "avenant" and p.get("variation_pct") is None and None in (p.get("montant_initial"), p.get("montant_nouveau")):
        return ["montants"]
    if intention in ("commission", "etapes_procedure") and not p.get("procedure"):
        return ["procedure"]
    if intention == "prochaines_etapes" and not p.get("reference") and not p.get("procedure"):
        return ["reference"]
    if intention == "analyse_avancement":
        return [k for k in ("pct_realise", "pct_delai_ecoule") if p.get(k) is None]
    if intention == "preparer_marche" and not p.get("nature"):
        return ["nature"]
    if intention == "planifier":
        return [k for k in ("montant", "nature") if not p.get(k)]
    if intention == "analyse_document" and not p.get("document"):
        return ["document"]
    if intention == "seuil_procedure" and not p.get("reference"):
        return [k for k in ("nature",) if not p.get(k)]
    return []


def demander(langue: str, cles: list[str]) -> str:
    return QUESTION[langue].format(" ; ".join(LIBELLES[langue][c] for c in cles))


# ---------------------------------------------------------------- planifier: requested month, preparation length
_MOIS_PLAN = {**{normaliser(k): v for k, v in __import__("app.marches.gardes", fromlist=["MOIS"]).MOIS.items()},
              **{m.lower(): i + 1 for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                                         "August", "September", "October", "November", "December"])}}
# a month needs a lead word (« en mars », « in May », « في مارس », « fi mars »): « may we launch » is no month
MOIS_SOUHAITE = re.compile(r"(?:\ben\b|\bin\b|mois d[e']|\bfi\b|\bfel\b|في|شهر)\s*(?:mois de\s+)?("
                           + "|".join(sorted(map(re.escape, _MOIS_PLAN), key=len, reverse=True)) + r")(?!\w)(?:\s+(20\d{2}))?")
PREPARATION = re.compile(r"(\d{1,2})\s*mois de pr[ée]paration|pr[ée]paration (?:minimale )?(?:de |d'environ )?(\d{1,2})\s*mois|"
                         r"(\d{1,2})\s*months? of preparation|preparation of (\d{1,2}) months|"
                         r"(?:تحضير|اعداد) (?:لمده )?(\d{1,2}) (?:اشهر|شهر)|(\d{1,2}) (?:اشهر|شهر) (?:تحضير|اعداد)")


OBJET_PROJET = re.compile(r"(?:projet|project|مشروع|machrou3)\s*(?:de |d'|d’|du |des |for |of |mta3 |متاع |:\s*)?(.+?)"
                          r"(?=\s+(?:de|d'un montant de|pour|a|à|estime\w*|of|for|worth|at|ب|بـ|بقيمة|بمبلغ|متاع|mta3|qui|che|b)\s+\d|\s+\d|[,;.?!؟،]|$)",
                          re.I)
OBJET_EXPLICITE = re.compile(r"(?:\bobjet|\bsubject|الموضوع|موضوع)\s*:\s*([^,;،؛\n«»\"]+)", re.I)


def objet_projet(question: str) -> str | None:
    """« Quand lancer le projet de travaux d'aménagement de 450 000 DT ? » -> « travaux d'aménagement »: quoted text,
    else « objet : … », else the words after « projet » (two words at least: « projet de travaux » alone is only a
    nature), else the short objet of the preparation (« 50 ordinateurs »). None when no objet is identifiable: the
    caller uses a neutral, localised objet (textes.objet_neutre), never the whole sentence."""
    from app.marches.rules.preparation import objet_court
    m = re.search(r"«\s*([^»]+?)\s*»|\"([^\"]+)\"|“([^”]+)”", question)
    if m:
        return next(g for g in m.groups() if g).strip()
    m = OBJET_EXPLICITE.search(question)
    if m and m.group(1).strip(" .?!؟"):
        return m.group(1).strip(" .?!؟")
    m = OBJET_PROJET.search(norm_chiffres(question))
    if m and len(m.group(1).split()) >= 2 and not m.group(1)[0].isdigit():
        return m.group(1).strip(" .")
    return objet_court(norm_chiffres(question), repli=False)


def mois_souhaite(question: str) -> str | None:
    """« en mars » -> "3" (next occurrence, resolved by the rule), « en mars 2028 » -> "2028-03"."""
    m = MOIS_SOUHAITE.search(normaliser(norm_chiffres(question)))
    if not m:
        return None
    n = _MOIS_PLAN[m.group(1)]
    return f"{m.group(2)}-{n:02d}" if m.group(2) else str(n)


def duree_preparation(question: str) -> int | None:
    m = PREPARATION.search(normaliser(norm_chiffres(question)))
    return int(next(g for g in m.groups() if g)) if m else None
