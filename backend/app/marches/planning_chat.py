"""Reading the planning in the chat (« planning du mois d'août », « charge des commissions en octobre »): the SAME
function as GET /api/marches/planning (rules/ordonnancement.planning), answered by Python in the user's language."""
import re

from app.marches import emplacements, gabarits
from app.marches.gardes import MOIS
from app.marches.legal.search import normaliser

LECTURE = re.compile(r"planning|calendrier|embouteillage|\bcharge\b|workload|schedule of|رزنامه|الرزنامه|اكتظاظ|"
                     r"في التقييم في|fel ta9yim fi|fel evaluation fi")
MOIS_N = {normaliser(k): v for k, v in MOIS.items()} | {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8, "september": 9,
    "october": 10, "november": 11, "december": 12, "aou": 8}
NUM_MOIS = re.compile(r"(?:mois|chhar|month|شهر)\s*(?:de\s+|n°\s*)?(\d{1,2})\b")
ANNEE = re.compile(r"\b(20\d{2})\b")
TRANCHES = ("consultation", "simplifiee", "appel_offres")
NOMS_MOIS = {"fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
                    "novembre", "décembre"],
             "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                    "November", "December"],
             "ar": emplacements.MOIS_AR}
T = {
    "fr": {"titre": "Planning {a} — {m} [Indicatif] (charge des commissions = marchés en évaluation dans le mois) :",
           "titre_an": "Planning {a} [Indicatif] — marchés en évaluation par mois et par tranche :",
           "tr": {"consultation": "Consultation", "simplifiee": "Procédure simplifiée", "appel_offres": "Appel d'offres"},
           "ligne": "- {t} : {n} marché(s) (référence de charge {r}){d}{l}", "dela": " — au-delà de la référence",
           "baisse": "- Période de baisse : {b} [Interne AFI].", "ca": "- Séance de CA : {d} [Interne AFI].",
           "exclu": "- Mois exclu des lancements (janvier) [Interne AFI].", "lien": "[Voir dans le planning](/planning)",
           "an": "- {m} : consultation {c}, simplifiée {s}, AO {o}{d}", "b": {"ramadan": "Ramadan", "aout": "août"}},
    "en": {"titre": "Planning {a} — {m} [Indicative] (committee workload = tenders under evaluation in the month):",
           "titre_an": "Planning {a} [Indicative] — tenders under evaluation per month and tranche:",
           "tr": {"consultation": "Consultation", "simplifiee": "Simplified procedure", "appel_offres": "Call for tenders"},
           "ligne": "- {t}: {n} tender(s) (reference workload {r}){d}{l}", "dela": " — above the reference",
           "baisse": "- Slow-down period: {b} [AFI internal].", "ca": "- Board meeting: {d} [AFI internal].",
           "exclu": "- Month excluded from launches (January) [AFI internal].", "lien": "[See in the planning](/planning)",
           "an": "- {m}: consultation {c}, simplified {s}, call for tenders {o}{d}", "b": {"ramadan": "Ramadan", "aout": "August"}},
    "ar": {"titre": "رزنامة {a} — {m} [استرشادي] (عبء اللجان = الصفقات بصدد التقييم خلال الشهر) :",
           "titre_an": "رزنامة {a} [استرشادي] — الصفقات بصدد التقييم حسب الشهر والشريحة :",
           "tr": {"consultation": "الاستشارة", "simplifiee": "الإجراءات المبسطة", "appel_offres": "طلب العروض"},
           "ligne": "- {t} : {n} صفقة (العبء المرجعي {r}){d}{l}", "dela": " — يتجاوز المرجع",
           "baisse": "- فترة تباطؤ : {b} [داخلي].", "ca": "- جلسة مجلس الإدارة : {d} [داخلي].",
           "exclu": "- شهر مستثنى من الإطلاق (جانفي) [داخلي].", "lien": "[عرض في الرزنامة](/planning)",
           "an": "- {m} : استشارة {c}، مبسطة {s}، طلب عروض {o}{d}", "b": {"ramadan": "رمضان", "aout": "أوت"}},
    "derja_ar": {"titre": "الرزنامة متاع {a} — {m} [استرشادي] (الضغط على اللجان = الصفقات اللي في التقييم في الشهر) :",
                 "titre_an": "الرزنامة متاع {a} [استرشادي] — الصفقات اللي في التقييم حسب الشهر والشريحة :",
                 "tr": {"consultation": "الاستشارة", "simplifiee": "الإجراءات المبسطة", "appel_offres": "طلب العروض"},
                 "ligne": "- {t} : {n} صفقة (المرجع {r}){d}{l}", "dela": " — فات المرجع",
                 "baisse": "- فترة تباطؤ : {b} [داخلي].", "ca": "- جلسة مجلس الإدارة : {d} [داخلي].",
                 "exclu": "- شهر ما فيهوش إطلاق (جانفي) [داخلي].", "lien": "[شوف في الرزنامة](/planning)",
                 "an": "- {m} : استشارة {c}، مبسطة {s}، طلب عروض {o}{d}", "b": {"ramadan": "رمضان", "aout": "أوت"}},
    "arabizi": {"titre": "El planning mta3 {a} — {m} [Indicatif] (charge mta3 el commissions = el marchés elli fel évaluation fel chhar) :",
                "titre_an": "El planning mta3 {a} [Indicatif] — el marchés fel évaluation 7sab el chhar w el tranche :",
                "tr": {"consultation": "Consultation", "simplifiee": "Procédure simplifiée", "appel_offres": "Appel d'offres"},
                "ligne": "- {t} : {n} marché(s) (référence {r}){d}{l}", "dela": " — fet el référence",
                "baisse": "- Période de baisse : {b} [Interne AFI].", "ca": "- Séance mta3 el CA : {d} [Interne AFI].",
                "exclu": "- Chhar ma fihech lancement (janvier) [Interne AFI].", "lien": "[Chouf fel planning](/planning)",
                "an": "- {m} : consultation {c}, simplifiée {s}, AO {o}{d}", "b": {"ramadan": "Ramadan", "aout": "août"}},
}


def lecture(question: str) -> bool:
    """A question that READS the planning (no amount: « Planifie un projet … 450 000 DT » stays `planifier`)."""
    q = normaliser(question)
    return bool(LECTURE.search(q)) and (mois(question) is not None or ANNEE.search(q) is not None
                                         or re.search(r"planning|calendrier|charge|workload|رزنامه|اكتظاظ|embouteillage", q))


def mois(question: str) -> int | None:
    q = normaliser(question)
    n = NUM_MOIS.search(q)
    if n and 1 <= int(n.group(1)) <= 12:
        return int(n.group(1))
    for nom, v in sorted(MOIS_N.items(), key=lambda x: -len(x[0])):
        if re.search(rf"(?<![\w]){re.escape(nom)}(?![\w])", q) or (re.match(r"[؀-ۿ]", nom) and nom in q):
            return v
    return None


def annee(question: str, defaut: int = 2026) -> int:
    m = ANNEE.search(normaliser(question))
    return int(m.group(1)) if m else defaut


def _nom_mois(m: int, langue: str) -> str:
    return NOMS_MOIS["en" if langue == "en" else "ar" if langue in ("ar", "derja_ar") else "fr"][m - 1]


def rendre(sortie: dict, langue: str, m: int | None) -> str:
    t = T.get(langue, T["fr"])
    a, refs = sortie["annee"], sortie["charge_max_commission"]
    lignes = []
    if m:
        x = sortie["mois"][m - 1]
        lignes.append(t["titre"].format(a=a, m=_nom_mois(m, langue)))
        for tr in TRANCHES:
            ids = x["marches"][tr]
            d = (" : " + ", ".join(ids[:6]) + (" …" if len(ids) > 6 else "")) if ids else ""
            lignes.append(t["ligne"].format(t=t["tr"][tr], n=x["charge"][tr], d=d,
                                            r=emplacements.formater(refs[tr], "nombre", "en" if langue == "en" else "fr"),
                                            l=t["dela"] if tr in x["au_dela_du_maximum"] else ""))
        if x["baisse"]:
            lignes.append(t["baisse"].format(b=", ".join(t["b"].get(b, b) for b in x["baisse"])))
        ca = [d for d in sortie["ca"] if d[:7] == x["mois"]]
        if ca:
            lignes.append(t["ca"].format(d=", ".join(emplacements.formater(d, "date", "fr" if langue == "arabizi" else langue)
                                                     for d in ca)))
        if x["exclu"]:
            lignes.append(t["exclu"])
    else:
        lignes.append(t["titre_an"].format(a=a))
        for i, x in enumerate(sortie["mois"], 1):
            c = x["charge"]
            d = (t["dela"] + " (" + ", ".join(t["tr"][tr] for tr in x["au_dela_du_maximum"]) + ")") if x["au_dela_du_maximum"] else ""
            lignes.append(t["an"].format(m=_nom_mois(i, langue), c=c["consultation"], s=c["simplifiee"], o=c["appel_offres"], d=d))
    return "\n".join(lignes + ["", t["lien"]])


def graphique(sortie: dict, langue: str, explication: str) -> dict:
    """Load bars per tranche for the year (same series as the planning view)."""
    lg = gabarits.ECRITURE.get(langue, langue)
    t = T.get(lg, T["fr"])
    titre = {"fr": "Charge des commissions par mois", "en": "Committee workload per month",
             "ar": "عبء اللجان حسب الشهر", "derja_ar": "الضغط على اللجان حسب الشهر"}.get(lg, "Charge des commissions par mois")
    return {"type": "bar", "titre": f"{titre} — {sortie['annee']}", "sous_titre": None,
            "axe_x": {"en": "Month", "ar": "الشهر", "derja_ar": "الشهر"}.get(lg, "Mois"),
            "axe_y": {"en": "Tenders under evaluation", "ar": "صفقات بصدد التقييم", "derja_ar": "صفقات في التقييم"}.get(
                lg, "Marchés en évaluation"),
            "series": [{"cle": tr, "libelle": t["tr"][tr]} for tr in TRANCHES],
            "donnees": [{"x": _nom_mois(i, lg), **x["charge"]} for i, x in enumerate(sortie["mois"], 1)],
            "unite": None, "source": {"en": "AFI 2026 plan and tender tracking (planning view)"}.get(
                lg, "Plan prévisionnel et suivi des AO AFI (vue planning)" if lg in ("fr", "arabizi") else "المخطط التقديري ومتابعة طلبات العروض"),
            "etiquette": emplacements.LIBELLE_ETIQUETTE.get(lg, {}).get("Indicatif", "Indicatif"),
            "explication": explication}
