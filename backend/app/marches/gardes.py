"""Deterministic guards on the LLM's text: language, numbers, legal claims, polarity, dialect."""
import json
import re
from datetime import date

from app.marches.legal.search import normaliser

# ---------------------------------------------------------------- language
DERJA_AR = {"شكون", "شنوه", "شنو", "قداش", "وقتاش", "كيفاش", "علاش", "باش", "مازال", "مازالو", "مازالت", "برشا",
            "توا", "فما", "ياسر", "نحب", "متاع", "متع", "بش", "زاده", "هاذي", "هاذا", "موش", "يحل", "يحلو", "نعمل",
            "اش", "عطي", "اعطي", "لازم", "كان", "يعطيك", "تنجم", "نجم", "برك", "هكا", "علاه", "وينو", "فاش",
            "شنوما", "شنية", "شنيا", "غدوة", "نجموا", "نعملوها", "حطهالي", "حطهولي", "وريني", "فسرلي", "عطيني", "الجاية",
            "برمجلي", "برمجلنا", "سجللي", "سجللنا", "زيد", "زيدلي"}
DERJA_LAT = {"chkoun", "chnowa", "chnou", "chniya", "9addech", "qaddech", "kaddech", "waqtech", "wa9tech", "wakteh",
             "kifech", "kifach", "3lech", "mazel", "mazelou", "barcha", "famma", "fama", "bech", "tawa", "fel", "mte3",
             "nheb", "n7eb", "3andi", "yezzi", "behi", "bahi", "chkoune", "chbi", "kifeh", "9adech", "lazem", "lezem",
             "ken", "yetla3", "ya3tik", "a3ti", "na3mel", "ya3mel", "najjem", "tnajjem", "bark", "hakka", "chneya",
             "y7ell", "y9ayyem", "nheb", "9bal", "ba3d", "3la", "w9tech", "wa9t", "mta3", "a3tini", "aatini", "kdech", "kadech", "dakhalt", "elli", "hedhi",
             "hedha", "najmou", "n3amlouha", "achghal", "chnouma", "chnowa", "nejmou", "lel", "kifeh", "3lech",
             # one strong marker beats the French words around it (« aamali tableau fih el les travaux eli fehom machekl »)
             "aamali", "3amali", "aamel", "fih", "fihom", "eli", "fehom", "machekl", "mechekl", "machakel", "mochkla",
             "mouchkla", "mochkel"}
FAIBLES_LAT = {"ken", "w", "fel", "3la"}  # alone they are not enough (French "ken" is rare, but "w" / "3la"...)


# English vs French: vote on function words (ponytail: stopword vote; a language-id model if it misfires).
EN_MOTS = {"the", "what", "which", "is", "are", "can", "could", "how", "many", "much", "does", "do", "should", "who",
           "when", "where", "why", "of", "for", "with", "this", "it", "be", "by", "under", "above", "need", "will",
           "would", "there", "from", "and", "or", "an", "to", "my", "me", "please", "sorry", "actually", "same", "next",
           "steps", "contract", "contracts", "tender", "tenders", "works", "supplies", "penalties", "amendment",
           "threshold", "committee", "awarded", "bids", "table", "short", "including", "through", "i", "you", "your",
           "solve", "give", "show", "list", "calculate", "explain", "weather", "recipe", "write", "tell"}
FR_MOTS = {"le", "la", "les", "des", "du", "de", "est", "et", "un", "une", "pour", "par", "quel", "quelle", "quels",
           "quelles", "qui", "quand", "combien", "peut", "peuvent", "sont", "dans", "avec", "sur", "au", "aux", "ce",
           "cette", "faut", "il", "elle", "non", "pas", "c", "en", "à", "ou", "marché", "marchés", "travaux", "je",
           "tu", "vous", "mon", "même", "étapes", "pénalités", "l", "d", "qu"}


def detecter_langue(texte: str) -> str:
    arabe = len(re.findall(r"[؀-ۿ]", texte))
    latin = len(re.findall(r"[a-zA-Zàâçéèêëîïôûùüÿ]", texte))
    if arabe > latin:
        mots = set(re.findall(r"[؀-ۿ]+", normaliser(texte)))
        return "derja_ar" if mots & {normaliser(m) for m in DERJA_AR} else "ar"
    mots = set(re.findall(r"[\w']+", texte.lower()))
    forts = mots & (DERJA_LAT - FAIBLES_LAT)
    chiffres_lettres = re.findall(r"\b[a-z]*[2-9][a-z]+\w*\b|\b[a-z]+[2-9]\b", texte.lower())
    if forts or (chiffres_lettres and mots & DERJA_LAT):
        return "arabizi"
    simples = set(re.findall(r"\w+", texte.lower()))  # "c'est" -> c, est
    return "en" if len(simples & EN_MOTS) > len(simples & FR_MOTS) else "fr"


def ecrit_en_arabizi(texte: str) -> bool:
    """Arabizi answer check (dz04 was answered in French): derja markers or letter-digits (3, 7, 9) outside
    placeholders, market references and J120-style labels."""
    t = re.sub(r"\{\{[^{}]*\}\}|\b\d{2}/20\d{2}\b|\bJ\d+\S*", " ", texte)
    return detecter_langue(t) == "arabizi" or bool(re.search(r"[a-z][2-9]|[2-9][a-z]", t, re.I))


# Amounts with a multiplier, or English thousands separators, rewritten before any extraction (deterministic):
# « 450 ألف » -> 450 000 ; « 1,2 مليون » -> 1 200 000 ; English « 350,000 » -> 350 000.
MULTIPLICATEURS = [(r"ملايين|مليون|malyoun|millions?", 1_000_000), (r"آلاف|ألف|الف|alf|mille|k|thousand", 1000)]


def normaliser_montants(texte: str, langue: str) -> str:
    t = norm_chiffres(texte)
    if langue == "en":
        t = re.sub(r"(?<![\d,.])\d{1,3}(?:,\d{3})+(?![\d,])", lambda m: m.group(0).replace(",", " "), t)

    def rep(mult):
        def f(m):
            n = round(float(m.group(1).replace(",", ".")) * mult, 3)
            return f"{int(n):,}".replace(",", " ") if n == int(n) else f"{n}"
        return f
    for motif, mult in MULTIPLICATEURS:
        t = re.sub(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:" + motif + r")(?![A-Za-zÀ-ÿ؀-ۿ])", rep(mult), t, flags=re.I)
    return t


# ---------------------------------------------------------------- numbers
DATE = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b|\b(\d{4})-(\d{2})-(\d{2})\b")
JOUR_MOIS = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])")  # "19/08" without year
LETTRE = "A-Za-zÀ-ÿ؀-ۿ"
# Digits glued to letters are arabizi letters ("7atta", "3la") or labels ("J120"), not figures.
NOMBRE = re.compile(r"(?<![" + LETTRE + r"\d])(?:\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?![" + LETTRE + r"\d])")


def norm_chiffres(t: str) -> str:
    return t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789, "))


MOIS = {m: i + 1 for i, noms in enumerate([
    ("جانفي", "janvier"), ("فيفري", "février", "fevrier"), ("مارس", "mars"), ("أفريل", "افريل", "avril"), ("ماي", "mai"),
    ("جوان", "juin"), ("جويلية", "juillet"), ("أوت", "اوت", "août", "aout"), ("سبتمبر", "septembre"),
    ("أكتوبر", "اكتوبر", "octobre"), ("نوفمبر", "novembre"), ("ديسمبر", "décembre", "decembre")]) for m in noms}
DATE_MOIS = re.compile(r"\b(\d{1,2})\s+(" + "|".join(sorted(MOIS, key=len, reverse=True)) + r")\s+(\d{4})\b", re.I)


def extraire(texte: str) -> tuple[set[str], list[float]]:
    """-> (dates, other numbers). '1 234 567,890' -> 1234567.89 ; '1/1000' -> 1, 1000 ; '9 ديسمبر 2026' -> date."""
    t = norm_chiffres(texte)
    dates = set()
    for m in DATE_MOIS.finditer(t):
        dates.add(f"{m.group(3)}-{MOIS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}")
    t = DATE_MOIS.sub(" ", t)
    for m in DATE.finditer(t):
        dates.add(f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m.group(3) else m.group(0))
    t = DATE.sub(" ", t)
    for m in JOUR_MOIS.finditer(t):
        dates.add(f"--{int(m.group(2)):02d}-{int(m.group(1)):02d}")
    t = JOUR_MOIS.sub(" ", t)
    nombres = []
    for m in NOMBRE.finditer(t):
        s = re.sub(r"[   ]", "", m.group(0))
        if re.fullmatch(r"\d{1,3}(,\d{3}){2,}(\.\d+)?", s):
            s = s.replace(",", "")
        nombres.append(float(s.replace(",", ".")))
    return dates, nombres


# Numbers in words, normalised forms (normaliser: ة→ه, أ→ا, accents removed). French "un/une" are left out: they
# are mostly articles ("une commission"). ponytail: "الاثنين" (Monday) / "neuf" (new) can still read as numbers.
FORMES_LETTRES = {
    1: "واحد واحده wa7ed", 2: "deux اثنان اثنين اثنتان اثنتين زوز zouz zouj", 3: "trois ثلاث ثلاثه تلاث تلاثه thletha tletha",
    4: "quatre اربع اربعه ربعه arb3a reb3a", 5: "cinq خمس خمسه khamsa 5amsa", 6: "six سته setta", 7: "sept سبع سبعه sab3a seb3a",
    8: "huit ثمان ثماني ثمانيه ثمنيه تمنيه thmenya thmanya", 9: "neuf تسع تسعه tes3a tis3a", 10: "dix عشر عشره 3achra 3ochra",
    11: "onze حداش", 12: "douze طناش اطناش", 13: "treize تلطاش", 14: "quatorze اربعطاش", 15: "quinze خمسطاش", 16: "seize سطاش",
    17: "سبعطاش", 18: "ثمنطاش", 19: "تسعطاش", 20: "vingt vingts عشرون عشرين 3ochrin 3echrin", 30: "trente ثلاثون ثلاثين",
    40: "quarante اربعون اربعين", 50: "cinquante خمسون خمسين", 60: "soixante ستون ستين"}
for _n, _en in enumerate("two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                         "seventeen eighteen nineteen twenty".split(), start=2):  # English ("one" left out: pronoun)
    FORMES_LETTRES[_n] = FORMES_LETTRES.get(_n, "") + " " + _en
for _n, _en in ((30, "thirty"), (40, "forty"), (50, "fifty"), (60, "sixty")):
    FORMES_LETTRES[_n] += " " + _en
VAL_LETTRES = {f: n for n, fs in FORMES_LETTRES.items() for f in fs.split()}
TETES_AR = {"احد": 1, "احدي": 1, "اثنا": 2, "اثني": 2, "اثنتا": 2}  # only before عشر: أحد عشر = 11, اثنا عشر = 12
MOT = re.compile(r"[a-z0-9]+|[؀-ۿ]+")


def _val(mot: str) -> int | None:
    if mot in VAL_LETTRES:
        return VAL_LETTRES[mot]
    p = re.match(r"(?:وال|بال|لل|ال|و|ب)(.+)", mot)  # Arabic proclitics: الثلاثة، وأربعة، بخمسة
    return VAL_LETTRES.get(p.group(1)) if p and re.match(r"[؀-ۿ]", mot) else None


def nombres_en_lettres(texte: str) -> list[tuple[str, int]]:
    """-> [(words, value)]: 'ثلاثة أعضاء' -> 3, 'خمسة وعشرين' -> 25, 'ثلاثة عشر' -> 13, 'dix-sept' -> 17,
    'quatre-vingt-dix' -> 90, 'vingt et un' -> 21, 'zouz' -> 2."""
    t = normaliser(texte)
    mots = [(m.group(0), m.start(), m.end()) for m in MOT.finditer(t)]
    out, i = [], 0
    while i < len(mots):
        w = mots[i][0]
        suivant = mots[i + 1][0] if i + 1 < len(mots) else ""
        v = _val(w) if w not in TETES_AR or suivant not in ("عشر", "عشره") else TETES_AR[w]
        if v is None or (v == 1 and i and mots[i - 1][0] in ("حتي", "كل", "اي")):  # حتى واحد = none, كل واحد = each
            i += 1
            continue
        j = i + 1
        while j < len(mots) and re.fullmatch(r"[\s-]*", t[mots[j - 1][2]:mots[j][1]]):
            nx, n2 = mots[j][0], _val(mots[j][0])
            if v < 10 and nx in ("عشر", "عشره"):
                v += 10  # ثلاثة عشر
            elif v < 10 and nx.startswith("و") and _val(nx) in (20, 30, 40, 50, 60):
                v += _val(nx)  # خمسة وعشرين
            elif v == 4 and nx in ("vingt", "vingts"):
                v = 80  # quatre-vingt(s)
            elif v >= 10 and v % 10 == 0 and n2 and n2 < 20 and (n2 < 10 or v in (60, 80)) and re.match(r"[a-z]", nx):
                v += n2  # dix-sept, vingt-deux, soixante-dix, quatre-vingt-dix
            elif nx == "et" and v >= 20 and j + 1 < len(mots) and mots[j + 1][0] in ("un", "une", "onze"):
                v, j = v + (11 if mots[j + 1][0] == "onze" else 1), j + 1  # vingt et un, soixante et onze
            else:
                break
            j += 1
        out.append((" ".join(m[0] for m in mots[i:j]), v))
        i = j
    return out


def nombres_non_verifies(reponse: str, sorties, question: str, aujourdhui: date) -> list[str]:
    """Figures of the answer (digits AND words) that are not in the tool outputs / question."""
    blob = json.dumps(sorties, ensure_ascii=False, default=str)
    ok_dates, ok = extraire(blob + " " + question)
    ok += [float(v) for _, v in nombres_en_lettres(blob + " " + question)]
    ok += [round(x * 100, 2) for x in ok]  # ratios shown as percentages
    ok_dates.add(aujourdhui.isoformat())
    jours_mois = {"--" + x[5:] for x in ok_dates if len(x) == 10}
    d, n = extraire(reponse)
    n += [float(v) for _, v in nombres_en_lettres(reponse)]
    manquants = [x for x in d if x not in ok_dates and x not in jours_mois]
    for a in n:
        dec = len(str(a).split(".")[1].rstrip("0")) if "." in str(a) else 0
        if not any(abs(a - v) < 1e-6 or round(v, dec) == a or round(abs(v), dec) == a for v in ok):
            manquants.append(f"{a:g}")
    return manquants


# ---------------------------------------------------------------- legal claims
CITATION = re.compile(r"(?:\bart(?:icle)?s?\.?|الفصل|فصل|\bfasl|\bel fasl)\s*(\d{1,3})\b", re.I)
NORMATIF = re.compile(r"\b(doit|doivent|interdit|obligatoire|peut|peuvent|ne peut|est tenu|autoris|permis|requis|"
                      r"lazem|ynajem|najjem|mamnou3|ممنوع|must|shall|may|prohibited|forbidden|required|cannot)\b|يجب|يمنع|يجوز|لا يمكن|يمكن|يتعين|وجوبا|لازم|ينجم", re.I)


def articles_cites(texte: str) -> list[str]:
    return list(dict.fromkeys(CITATION.findall(norm_chiffres(texte))))


def affirmation_non_sourcee(reponse: str, articles_sources: set[str], juridique: bool) -> str | None:
    """A rule must cite an article that is in the sources; a cited article must be in the sources."""
    cites = articles_cites(reponse)
    hors = [a for a in cites if a not in articles_sources]
    if hors:
        return f"article(s) cité(s) absent(s) des sources : {', '.join(hors)}"
    if (juridique or NORMATIF.search(reponse)) and articles_sources and not cites:
        return "règle affirmée sans citer d'article des sources"
    return None


def corriger_articles(texte: str, attendus: set[str], cibles: set[str] | None = None) -> tuple[str, list[str]]:
    """Cited article outside the expected set -> replaced by the nearest of `cibles` (critical intents: the tools'
    source articles, fr07: 63 -> 51), else of the expected set (dj05: 71 -> 72).
    ponytail: nearest number is a heuristic for off-by-a-few citations; map per theme if it misfires."""
    att = sorted((a for a in attendus if a.isdigit()), key=int)
    choix = sorted((a for a in (cibles or ()) if a.isdigit()), key=int) or att
    faits = []

    def rep(m):
        n = m.group(1)
        if not att or n in att:
            return m.group(0)
        bon = min(choix, key=lambda a: abs(int(a) - int(n)))
        faits.append(f"Art. {n} → Art. {bon}")
        return m.group(0)[:m.start(1) - m.start(0)] + bon
    return CITATION.sub(rep, texte), faits


NEGATIONS = re.compile(r"interdit|n'est pas (?:permis|autoris|possible)|ne (?:peut|doit) pas|pas le droit|prohib|"
                       r"لا يجوز|يمنع|ممنوع|يحجر|لا يمكن|ما ينجمش|ما تنجمش|موش مسموح|mamnou3|ma ynajjamch|ma tnajjamch|"
                       r"mech mesmou7|prohibited|forbidden|not (?:allowed|permitted)|may not|must not|cannot", re.I)
PERMISSIFS = re.compile(r"\bpermis\b|\bautoris|\best possible\b|\bpeut (?:être )?fractionn|\bon peut\b|يجوز|يمكن|مسموح|"
                        r"ينجم|تنجم|ynajem|tnajjem|najjem|mesmou7|\bmomken\b|\ballowed\b|\bpermitted\b", re.I)


def polarite_inversee(reponse: str) -> bool:
    """For a prohibition theme: the answer says "allowed" without any negation."""
    return not NEGATIONS.search(reponse) and bool(PERMISSIFS.search(reponse))


# ---------------------------------------------------------------- dialect
MAROC_EGYPTE_AR = {"بزاف", "ديال", "ديالها", "ديالو", "ديالي", "واش", "شحال", "دابا", "هاد", "كاين", "كاينه", "غادي",
                   "كده", "كدا", "ازاي", "عايز", "اوي", "دلوقتي", "بتاع", "بتاعه", "ايه", "مش عارف"}
MAROC_EGYPTE_LAT = {"bzaf", "bezzaf", "dyal", "dial", "wach", "chhal", "daba", "kayn", "ghadi", "keda", "kda", "ezzay",
                    "ezay", "3ayez", "awi", "delwa2ti", "betaa", "bta3"}


def marqueurs_non_tunisiens(texte: str) -> list[str]:
    ar = set(re.findall(r"[؀-ۿ]+", normaliser(texte)))
    lat = set(re.findall(r"[\w']+", texte.lower()))
    return sorted((ar & {normaliser(m) for m in MAROC_EGYPTE_AR}) | (lat & MAROC_EGYPTE_LAT))


# ---------------------------------------------------------------- convocation of the purchasing commission
# The 3 working days to convene the simplified-procedure purchasing commission are an AFI CDC rule [Interne AFI];
# Art. 51 sets no deadline. A draft that gives that delay must label it internal and never credit the decree.
SEP_CLAUSE = r"(?:(?<!\bArt)(?<!\bArts)\.(?=\s|$)|[;؛\n])"
DELAI_CONV = re.compile(
    r"convocation_jours_ouvrables_cdc|(?<![\d.,])(?:[3٣]|trois|three|ثلاثة|ثلاث|تلاثة|تلات|thletha|thlatha|tlatha|tlata)"
    r"(?![\d.,])\W+(?:\w+\W+){0,2}?(?:ouvrables?|working|business|عمل|العمل)", re.I)
COMMISSION_ACHATS = re.compile(r"commission\s+(?:d['’]\s*|des\s+)?achats|purchas\w+\s+committee|لجنة\s+(?:ال)?شر\w{0,3}ات"
                               r"|lajn\w*\s+\w*\s*(?:ch|sh)ra", re.I)
ETIQUETTE_INTERNE = re.compile(r"\s?\[\s*(?:Interne(?:\s+AFI)?|AFI\s+internal|internal|داخلي)\s*\]", re.I)
ATTRIBUE_AU_DECRET = re.compile(r"d[ée]cret|decree|الأمر|الامر|\bamr\b", re.I)
ART_51 = re.compile(r"\bArt\.?\s*51\b|\barticle\s*51\b|الفصل\s*51\b", re.I)
NEGATION = re.compile(r"ne fixe|ne pr[ée]voit|n['’]impose|ne pr[ée]cise|aucun|pas de|sans\b|لا يضبط|لا ينص|لا يحدد|لا يفرض|"
                      r"لا يوجد|ما فماش|مافماش|ما يحددش|ما ينصش|ما يضبطش|not (?:set|fix|specif)|does not|doesn['’]t|"
                      r"no (?:deadline|period|delay|time)|ma (?:famech|yehdedch)", re.I)
SENTINELLE_INTERNE = ""


def _convocation_achats(clause: str):
    """Match of the commission's convocation delay in a clause (the CDC placeholder, or « 3 jours ouvrables »
    next to the purchasing commission), else None. ponytail: AO commission d'ouverture (Art. 58) is left alone."""
    m = DELAI_CONV.search(clause)
    return m if m and ("convocation_jours_ouvrables_cdc" in clause or COMMISSION_ACHATS.search(clause)) else None


def convocation_achats_non_interne(texte: str) -> str | None:
    """Problem found in a draft that gives the commission's convocation delay without the internal label, or that
    credits it to the decree (« le décret impose… », Art. 51 cited after the delay) without negating it."""
    for clause in re.split(SEP_CLAUSE, texte):
        m = _convocation_achats(clause)
        if not m:
            continue
        if not ETIQUETTE_INTERNE.search(clause):
            return "délai de convocation de la commission d'achats sans l'étiquette [Interne AFI] (règle du CDC AFI)"
        if not NEGATION.search(clause) and (ATTRIBUE_AU_DECRET.search(clause) or ART_51.search(clause[m.start():])):
            return "délai de convocation de la commission d'achats attribué au décret (l'Art. 51 n'en fixe aucun)"
    return None


def proteger_interne(texte: str) -> str:
    """The internal label of that delay is replaced by a sentinel so that finaliser (which drops every label the LLM
    wrote) keeps it; `restituer_interne` puts the label of the answer language back."""
    parts = re.split("(" + SEP_CLAUSE + ")", texte)
    for i in range(0, len(parts), 2):
        if _convocation_achats(parts[i]):
            parts[i] = ETIQUETTE_INTERNE.sub(SENTINELLE_INTERNE, parts[i])
    return "".join(parts)


def restituer_interne(texte: str, libelle: str) -> str:
    return texte.replace(SENTINELLE_INTERNE, f" [{libelle}]")
