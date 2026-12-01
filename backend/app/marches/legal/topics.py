"""Thematic index: detected themes force their key articles into the sources, whatever BM25 returns."""
from functools import lru_cache
from pathlib import Path

import yaml

from app.marches.legal.search import lire_article, normaliser


@lru_cache
def themes() -> dict:
    t = yaml.safe_load((Path(__file__).with_name("topics.yaml")).read_text(encoding="utf-8"))
    for v in t.values():
        v["_syn"] = [normaliser(s) for s in v["synonymes"]]
    return t


def detecter_themes(question: str) -> list[str]:
    q = normaliser(question)
    return [nom for nom, v in themes().items() if any(s in q for s in v["_syn"])]


def articles_themes(noms: list[str]) -> list[str]:
    return list(dict.fromkeys(a for n in noms for a in themes()[n]["articles"]))


def interdits(noms: list[str]) -> list[str]:
    return [n for n in noms if themes()[n].get("polarite") == "interdit"]


def injecter(noms: list[str], langue: str) -> list[dict]:
    """Article records (with text) for the detected themes, in the user's script (AR for Arabic script)."""
    lg = "ar" if langue in ("ar", "derja_ar") else "fr"
    return [a for a in (lire_article(n, lg) for n in articles_themes(noms)) if a]
