"""Derja / arabizi bridge: domain words -> the French terms the router and the decree search know.

Used ONLY when the normal lexicon finds nothing (agent._preparer): the words are appended to the question, never
replaced, so a question that is already routed is never touched. Guards (non-substitution, refusals) run before, on the
user's own words."""
import re

from app.marches.legal.search import normaliser

# (pattern on the normalised question, French terms appended)
PONT = [
    (r"\btal[ae]b (?:el )?[3a']?o?roudh?\b|التندر|\bel tender\b", "appel d'offres"),
    (r"\b3o?rou(?:dh|d|th)\b|\b3rodh\b", "offres"),
    (r"ghir (?:el )?m[ou]th?mer|\bghir mo?uthmer\b", "infructueux"),
    (r"ما تمضا(?:ش)?|ما تمضاوش|ma tmdh?[ae]w?(?:ch|sh)|ma tsaynew(?:ch)?", "non signé"),
    (r"يوفاو|توفا صلوحيه|\by[ou]+f[ae]w\b|\btoufa\b", "validité des offres expire"),
    (r"واحل[هي]?(?:ن)?\b|\bwa7(?:el|la|lin|lin)\b|\bwa7lin\b", "alertes"),
    (r"(?:el )?dh?aman (?:el )?wa9ti|كوسيون|\bcosyon\b", "caution provisoire"),
    (r"\b(?:el )?khla[sç]\b|الخلاص|\byetkhall?es\b", "paiement délai"),
    (r"\bkh(?:a)?t(?:a|i)ya\b|الخطي[هة]|الخطايا", "pénalités"),
    (r"\bta5ir\b|\bta2khir\b|التاخير|يتاخر|\byetwakh?[ae]r\b", "retard"),
    (r"\b(?:el )?lajna\b|اللجنه", "commission"),
    (r"nfas5|nfasakh|nfaskh|نفسخ", "résilier marché"),
    (r"\bsfa9(?:a|at)\b|\bsaf9a\b", "marché"),
]
PONT_N = [(re.compile(normaliser(m)), t) for m, t in PONT]


def enrichir(question: str) -> str:
    """The question followed by the French terms of the derja / arabizi words it contains; unchanged when none."""
    q = normaliser(question)
    termes = list(dict.fromkeys(t for motif, t in PONT_N if motif.search(q)))
    return f"{question} ({', '.join(termes)})" if termes else question
