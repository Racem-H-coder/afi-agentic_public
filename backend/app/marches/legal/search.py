"""BM25 over the decree (FR + AR, one chunk per article) + AFI internal sources, with direct lookup
when the question cites « article N » / « Art. N » / « الفصل N »."""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from rank_bm25 import BM25Okapi

CORPUS = Path(__file__).resolve().parent / "corpus"
CHIFFRES_AR = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
STOP = set("""le la les de des du un une et ou a à au aux en dans par pour sur qui que quoi est sont ce cette
ces se sa son ses il elle ils on ne pas plus d l qu y the of
في من على إلى الى عن او أو و ما ماذا هل هو هي التي الذي الذين كل مع بعد قبل عند هذا هذه ذلك شكون كيفاش وقتاش قداش""".split())
ARTICLE = re.compile(r"(?:\bart(?:icle)?s?\.?|الفصل|فصل|el fasl|fasl)\s*(\d{1,3})\b", re.I)


INVISIBLES = re.compile("[" + "".join(chr(c) for c in (0xad, *range(0x200b, 0x2010), *range(0x202a, 0x202f), 0x2060, *range(0x2066, 0x206a), 0xfeff)) + "]")  # zero-width, bidi marks, soft hyphen
TYPO = str.maketrans({chr(c): "'" for c in (0x2019, 0x2018, 0x2bc, 0x60, 0xb4)} | {chr(c): "-" for c in (0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2212)})


def nettoyer(texte: str) -> str:
    """Typed text as the front sends it -> what the lexicons expect: typographic apostrophes and hyphens, invisible
    characters, runs of spaces / tabs / newlines (NBSP and narrow NBSP are folded by NFKD). Never changes the words."""
    return re.sub(r"\s+", " ", INVISIBLES.sub("", (texte or "").translate(TYPO))).strip()


def normaliser(texte: str) -> str:
    t = nettoyer(texte).translate(CHIFFRES_AR).lower()
    t = re.sub("[ً-ْٰـ]", "", t)  # Arabic diacritics + tatweel
    t = re.sub("[إأآٱ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c) or "؀" <= c <= "ۿ")
    return t


def _racine(tok: str) -> str:
    if re.match(r"[؀-ۿ]", tok):
        for p in ("وال", "بال", "فال", "كال", "لل", "ال"):  # light Arabic prefix stripping
            if tok.startswith(p) and len(tok) - len(p) >= 3:
                return tok[len(p):]
        return tok
    return tok[:7]  # ponytail: prefix stemming for French (fractionner ~ fractionnement); Snowball if it misfires


def tokens(texte: str) -> list[str]:
    return [_racine(t) for t in re.findall(r"\w+", normaliser(texte)) if t not in STOP and len(t) > 1]


@lru_cache
def _index():
    docs = []
    for f in sorted(CORPUS.glob("*.json")):
        for a in json.loads(f.read_text(encoding="utf-8")):
            docs.append({**a, "etiquette": a.get("etiquette", "Réglementaire"),
                         "texte_source": "Décret 2014-1039" if f.name.startswith("decret") else "Source interne AFI"})
    return docs, BM25Okapi([tokens(d["titre"] + " " + d["texte"]) for d in docs])


def _resultat(d, score, mode):
    return {"numero": d["numero"], "langue": d["langue"], "titre": d["titre"], "extrait": d["texte"][:400],
            "score": round(score, 3), "mode": mode, "etiquette": d["etiquette"],
            "source": {"texte": d["texte_source"], "article": d["numero"], "version": d["version"], "lien": d["lien"]}}


def articles_cites(question: str) -> list[str]:
    return list(dict.fromkeys(ARTICLE.findall(normaliser(question))))


def rechercher(question: str, k: int = 5, langue: str | None = None) -> list[dict]:
    docs, bm25 = _index()
    out = [_resultat(d, float("inf"), "lookup") for n in articles_cites(question)
           for d in docs if d["numero"] == n and d["texte_source"].startswith("Décret") and (not langue or d["langue"] == langue)]
    scores = bm25.get_scores(tokens(question))
    ordre = sorted(range(len(docs)), key=lambda i: -scores[i])
    for i in ordre:
        if len(out) >= k + len([o for o in out if o["mode"] == "lookup"]):
            break
        d = docs[i]
        if scores[i] <= 0 or (langue and d["langue"] != langue):
            continue
        if any(o["numero"] == d["numero"] and o["langue"] == d["langue"] for o in out):
            continue
        out.append(_resultat(d, float(scores[i]), "bm25"))
    return out


def lire_article(numero: str | int, langue: str = "fr") -> dict | None:
    numero = str(numero).translate(CHIFFRES_AR)
    docs, _ = _index()
    d = next((d for d in docs if d["numero"] == numero and d["langue"] == langue), None)
    return {**_resultat(d, float("inf"), "lookup"), "texte": d["texte"]} if d else None
