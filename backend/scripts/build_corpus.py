"""Build the legal corpus (one JSON entry per article, FR + AR) from legislation-securite.tn (DCAF),
consolidated text including decree 2018-416. Also builds the internal AFI penalty rule from
data/raw (output git-ignored: confidential source).

    python scripts/build_corpus.py            (from backend/)
"""
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BACKEND = Path(__file__).resolve().parents[1]
CORPUS = BACKEND / "app" / "marches" / "legal" / "corpus"
URL = ("https://legislation-securite.tn/latest-laws/"
       "decret-n-2014-1039-du-13-mars-2014-portant-reglementation-des-marches-publics/")
VERSION = "consolidée 2018-416 (texte DCAF / legislation-securite.tn)"
MODIFIES = {"53": "Paragraphes 1 à 3 modifiés par le décret gouvernemental n° 2018-416 du 11 mai 2018",
            "77": "Deuxième paragraphe ajouté par le décret gouvernemental n° 2018-416 du 11 mai 2018"}
AR_ORDINAUX = {"الأول": "1"}


def telecharger() -> list[str]:
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    s = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", errors="replace")
    s = re.sub(r"<script.*?</script>|<style.*?</style>", "", s, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", s))
    return [l.strip() for l in t.split("\n") if l.strip()]


def decouper(lignes, debut, fin, motif_art, motifs_titres, langue):
    articles, titres, courant = [], {}, None
    for l in lignes[debut:fin]:
        m = re.match(motif_art, l)
        if m:
            num = AR_ORDINAUX.get(m.group(1), m.group(1)).replace("premier", "1")
            courant = {"numero": num, "titre": " / ".join(v for v in titres.values() if v),
                       "texte": [m.group(2).strip(" –-")] if m.group(2).strip(" –-") else [],
                       "version": VERSION, "date_effet": "2014-06-01", "lien": URL, "langue": langue}
            if num in MODIFIES:
                courant["modification"] = MODIFIES[num]
            articles.append(courant)
            continue
        niveau = next((i for i, p in enumerate(motifs_titres) if re.match(p, l)), None)
        if niveau is not None:
            for k in list(titres):
                if k > niveau:
                    del titres[k]
            titres[niveau] = l
            courant = None
            continue
        if l.startswith("-") and titres and courant is None:  # AR heading continued on next line
            k = max(titres)
            titres[k] += " " + l
            continue
        if courant is not None and l not in ("–", "-"):
            courant["texte"].append(l)
    for a in articles:
        a["texte"] = "\n".join(a["texte"]).strip()
    return articles


def verifier(articles, langue):
    nums = [int(a["numero"]) for a in articles if a["numero"].isdigit()]
    manquants = sorted(set(range(1, 195)) - set(nums))
    doublons = sorted({n for n in nums if nums.count(n) > 1})
    print(f"{langue}: {len(articles)} articles, max {max(nums)}, manquants {manquants}, doublons {doublons}")
    for n in ("5", "41", "50", "51", "58", "72", "84", "85", "87", "101", "102", "103", "104", "163"):
        assert any(a["numero"] == n and a["texte"] for a in articles), f"{langue}: article {n} absent"


def main():
    lignes = telecharger()
    i_fr = next(i for i, l in enumerate(lignes) if l.startswith("Article premier"))
    i_fr_fin = next(i for i, l in enumerate(lignes) if i > i_fr and l.startswith("Tunis, le 13 mars 2014"))
    i_ar = next(i for i, l in enumerate(lignes) if l.startswith("الفصل الأول"))
    i_ar_fin = next(i for i, l in enumerate(lignes) if i > i_ar and l.startswith("تونس في 13 مارس 2014"))
    fr = decouper(lignes, i_fr - 2, i_fr_fin, r"^(?:Art\.|Article)\s+(\d+|premier)\b\s*(.*)$",
                  [r"^TITRE", r"^Chapitre", r"^Section", r"^Sous\s*[-–]\s*[Ss]ection"], "fr")
    ar = decouper(lignes, i_ar - 4, i_ar_fin, r"^الفصل\s+(\d+|الأول)\s*(-.*|$)",
                  [r"^العنوان", r"^الباب", r"^القسم", r"^الفرع"], "ar")
    verifier(fr, "fr"); verifier(ar, "ar")
    CORPUS.mkdir(parents=True, exist_ok=True)
    for langue, arts in (("fr", fr), ("ar", ar)):
        (CORPUS / f"decret_2014_1039_{langue}.json").write_text(
            json.dumps(arts, ensure_ascii=False, indent=1), encoding="utf-8")
    construire_interne()


def construire_interne():
    """AFI internal penalty rule from data/raw/penalites_retard.docx -> corpus/afi_interne.json (git-ignored)."""
    src = BACKEND.parent / "data" / "raw" / "penalites_retard.docx"
    if not src.exists():
        print("penalites_retard.docx absent : source interne non construite")
        return
    import docx
    texte = "\n".join(p.text.strip() for p in docx.Document(src).paragraphs if p.text.strip())
    entree = [{"numero": "AFI-PEN-1", "titre": "غرامات التأخير — Pénalités de retard (note interne AFI)",
               "texte": texte, "version": "note AFI (non datée)", "date_effet": None,
               "lien": "data/raw/penalites_retard.docx", "langue": "ar", "etiquette": "Interne AFI"}]
    (CORPUS / "afi_interne.json").write_text(json.dumps(entree, ensure_ascii=False, indent=1), encoding="utf-8")
    print("afi_interne.json : 1 entrée")


if __name__ == "__main__":
    main()
