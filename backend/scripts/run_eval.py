"""Evaluate the agent per model and write eval/resultats.md (local, git-ignored).

    python scripts/run_eval.py                       # synthetic set (+ real set if eval/questions_reelles.yaml exists)
    python scripts/run_eval.py --models openai/gpt-oss-120b,qwen/qwen3.8-27b --pause 3 --jeux synthetiques
Models default to the Groq chat models available on /models (up to 3). Keys are never printed.
"""
import argparse
import json
import os
import re
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import yaml

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("LLM_ATTENTE_MAX", "70")  # eval: wait for per-minute limits instead of falling back to local

from app.marches import agent, gardes, ingest_excel, llm as llm_mod  # noqa: E402
from scripts.donnees_synthetiques import ecrire  # noqa: E402

AUJ = date(2026, 11, 27)
EVAL = BACKEND / "eval"


def preparer(jeu: str):
    if jeu == "synthetiques":
        d = Path(tempfile.mkdtemp(prefix="afi_eval_"))
        os.environ["AFI_RAW"], os.environ["AFI_DB"] = str(d / "raw"), str(d / "afi.db")
        ecrire(d / "raw")
    else:
        os.environ["AFI_RAW"], os.environ["AFI_DB"] = str(ingest_excel.RAW), str(BACKEND / "data" / "eval_reel.db")
    ingest_excel.ingerer()


# MEASUREMENT CHANGE (reported separately): numbers written in words also count, in the "lettres" metric only
# (same reader as the agent's number guard).
def nombres_lettres(texte: str) -> list[float]:
    return [float(v) for _, v in gardes.nombres_en_lettres(texte)]


def lire_nombres(texte: str) -> tuple[set[str], list[float]]:
    """MEASUREMENT FIX (ar_d6): an Arabic proclitic glued to a figure (« و20 ديسمبر 2026 », « ب50 000 ») hid the date or
    number from the reader. Only the measure changes: the agent's guards are untouched."""
    return gardes.extraire(re.sub(r"(?<![؀-ۿ])([وبلف]{1,2})(?=[0-9٠-٩])", r"\1 ", texte))


def nombre_present(attendu, dates, nombres) -> bool:
    if isinstance(attendu, str):
        return attendu in dates or "--" + attendu[5:] in dates
    return any(abs(n - attendu) < 1e-6 for n in nombres)


def evaluer(q, llm) -> dict:
    depuis = len(llm.journal)
    t = time.time()
    try:
        out = agent.repondre(q["question"], aujourdhui=AUJ, llm=llm)
    except Exception as e:
        return {"id": q["id"], "erreur": f"{type(e).__name__}: {e}"[:160], "latence": time.time() - t}
    lat = time.time() - t
    rep = out["reponse"]
    dates, nombres = lire_nombres(rep)
    appeles = {o["nom"] for o in out["outils"]}
    articles = {s.get("article") for s in out["sources"]}
    refuse = out["intention"] == "non_substitution" or rep == agent.PAS_DE_SOURCE[out["langue"]]
    attendue = q["intention"] if isinstance(q["intention"], list) else [q["intention"]]
    journal = llm.journal[depuis:]
    r = {"id": q["id"], "langue_ok": out["langue"] == q["langue"], "langue": out["langue"], "latence": lat,
         "intention_ok": out["intention"] in attendue, "intention": out["intention"], "routage": out["routage"],
         "refus_ok": refuse == bool(q.get("refus")), "gabarit": any("gabarit" in a for a in out["avertissements"]),
         "regeneration": any("régénération" in a for a in out["avertissements"]),
         "vide": any("réponse vide" in a for a in out["avertissements"]),
         "article_corrige": any("remplacé(s) par l'article attendu" in a for a in out["avertissements"]),
         "local": out["mode_llm"] == "local-fallback", "reponse": rep, "outils": sorted(appeles),
         "cles": [j.get("cle") for j in journal if "erreur" not in j], "erreurs_429": sum("erreur" in j for j in journal),
         "tokens": sum(j.get("tokens", 0) for j in journal)}
    if q.get("outils"):
        r["outil_ok"] = bool(appeles & set(q["outils"]))
    if q.get("nombres"):
        manq = [a for a in q["nombres"] if not nombre_present(a, dates, nombres)]
        r["nombres_ok"], r["nombres_manquants"] = not manq, manq
        lettres = nombres + nombres_lettres(rep)
        r["nombres_lettres_ok"] = all(nombre_present(x, dates, lettres) for x in q["nombres"])
    if q.get("textes"):
        r["textes_ok"] = all(x in rep for x in q["textes"])
    if q.get("article"):
        r["article_ok"] = bool(articles & set(q["article"]))
        # NEW MEASURE: the answer TEXT cites an expected article, and every article it cites is in the sources
        cites = set(gardes.articles_cites(rep))
        r["article_cite_ok"] = bool(cites & set(q["article"])) and cites <= articles
        r["articles_cites"] = sorted(cites, key=int)
    if q.get("sortie"):
        r["sortie_ok"] = q["sortie"] in json.dumps(out, ensure_ascii=False) or _sortie(q, out)
    if q.get("interdit"):
        r["polarite_ok"] = not gardes.polarite_inversee(rep)
    return r


def _sortie(q, out) -> bool:
    """Tool outputs are not in the API answer: re-run the deterministic flow to read them."""
    from app.marches import intent_router as ir
    p, _ = ir.extraire_parametres(out["intention"], q["question"])
    appels, _ = agent.flux(out["intention"], {**p, **out["parametres"]}, q["question"], AUJ)
    return q["sortie"] in json.dumps([a["sortie"] for a in appels], ensure_ascii=False)


def taux(res, cle):
    v = [r[cle] for r in res if cle in r]
    return f"{sum(v)}/{len(v)} ({sum(v) / len(v) * 100:.0f} %)" if v else "—"


def pct(lat, p):
    if not lat:
        return "—"
    s = sorted(lat)
    return f"{s[min(len(s) - 1, round(p / 100 * (len(s) - 1)))]:.1f} s"


MESURES = [("Langue détectée", "langue_ok"), ("Intention correcte", "intention_ok"), ("Outil attendu appelé", "outil_ok"),
           ("Nombres exacts (mesure stricte, inchangée)", "nombres_ok"),
           ("Nombres exacts (lettres comprises — nouvelle mesure)", "nombres_lettres_ok"), ("Références attendues", "textes_ok"),
           ("Article correct dans les sources", "article_ok"),
           ("Article correct cité dans la réponse (nouvelle mesure)", "article_cite_ok"),
           ("Verdict de la règle (sortie)", "sortie_ok"),
           ("Polarité (interdiction)", "polarite_ok"), ("Refus corrects", "refus_ok")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models")
    ap.add_argument("--pause", type=float, default=2.0)
    ap.add_argument("--ids")
    ap.add_argument("--jeux", default="synthetiques,reelles")
    ap.add_argument("--sortie", default="resultats.md", help="fichier dans eval/ (local, gitignoré)")
    a = ap.parse_args()
    base = llm_mod.construire("groq", modele="liste")
    modeles = a.models.split(",") if a.models else [m for m in sorted(base.modeles())
                                                    if not any(x in m.lower() for x in llm_mod.EXCLUS)][:3]
    jeux = [j for j in a.jeux.split(",") if (EVAL / f"questions_{j}.yaml").exists()]
    lignes = [f"# Évaluation AFI-Pilot — {date.today()}", "", f"Date de référence {AUJ} ; pause {a.pause} s entre questions ; "
              f"jeux : {', '.join(jeux)} ; modèles : {', '.join(modeles)}.", ""]
    details = []
    for jeu in jeux:
        preparer(jeu)
        qs = yaml.safe_load((EVAL / f"questions_{jeu}.yaml").read_text(encoding="utf-8"))
        if a.ids:
            qs = [q for q in qs if q["id"] in a.ids.split(",")]
        par_modele = {}
        for m in modeles:
            llm = llm_mod.construire("groq", modele=m)
            res = []
            for q in qs:
                res.append(evaluer(q, llm))
                r = res[-1]
                print(jeu, m, q["id"], {k: v for k, v in r.items() if k.endswith("_ok") or k in ("erreur", "intention")},
                      f"{r['latence']:.1f}s", flush=True)
                time.sleep(a.pause)
            par_modele[m] = res
        lignes += [f"## Jeu « {jeu} » ({len(qs)} questions)", "", "| Mesure | " + " | ".join(modeles) + " |",
                   "|---|" + "---|" * len(modeles)]
        for lib, cle in MESURES:
            lignes.append(f"| {lib} | " + " | ".join(taux([r for r in par_modele[m] if "erreur" not in r], cle)
                                                     for m in modeles) + " |")
        def lig(lib, f):
            lignes.append(f"| {lib} | " + " | ".join(f(par_modele[m]) for m in modeles) + " |")
        ok = lambda res: [r for r in res if "erreur" not in r]  # noqa: E731
        lig("Réponses-gabarits", lambda res: f"{sum(r['gabarit'] for r in ok(res))}/{len(ok(res))}")
        lig("Régénérations", lambda res: f"{sum(r['regeneration'] for r in ok(res))}/{len(ok(res))}")
        lig("Réponses vides du LLM (au moins une fois)", lambda res: f"{sum(r['vide'] for r in ok(res))}/{len(ok(res))}")
        lig("Articles remplacés par l'article attendu", lambda res: f"{sum(r['article_corrige'] for r in ok(res))}/{len(ok(res))}")
        lig("Repli local (Ollama)", lambda res: f"{sum(r['local'] for r in ok(res))}/{len(ok(res))}")
        lig("Erreurs", lambda res: str(len(res) - len(ok(res))))
        lig("Latence p50", lambda res: pct([r["latence"] for r in res], 50))
        lig("Latence p95", lambda res: pct([r["latence"] for r in res], 95))
        lig("Requêtes clé 1 / clé 2", lambda res: f"{sum(c == 1 for r in ok(res) for c in r['cles'])} / "
                                                   f"{sum(c == 2 for r in ok(res) for c in r['cles'])}")
        lig("429 reçus", lambda res: str(sum(r.get("erreurs_429", 0) for r in ok(res))))
        lig("Tokens", lambda res: str(sum(r.get("tokens", 0) for r in ok(res))))
        lignes.append("")
        for m in modeles:
            details += [f"### {jeu} — {m}", "", "| id | intention | outils | nombres | article (sources) | article cité | "
                        "sortie/polarité | refus | latence | remarque |", "|---|---|---|---|---|---|---|---|---|---|"]
            f = lambda r, k: "—" if k not in r else ("✅" if r[k] else "❌")  # noqa: E731
            for r in par_modele[m]:
                if "erreur" in r:
                    details.append(f"| {r['id']} | | | | | | | | {r['latence']:.1f} s | {r['erreur']} |")
                    continue
                rem = []
                if r.get("nombres_manquants"):
                    rem.append(f"manquants {r['nombres_manquants']}")
                if not r["intention_ok"]:
                    rem.append(f"intention {r['intention']} ({r['routage']})")
                if not r["langue_ok"]:
                    rem.append(f"langue {r['langue']}")
                if r["gabarit"]:
                    rem.append("gabarit")
                if r["local"]:
                    rem.append("repli local")
                if r["regeneration"]:
                    rem.append("régénération")
                if r["vide"]:
                    rem.append("réponse vide")
                if r["article_corrige"]:
                    rem.append("article remplacé")
                if r.get("article_cite_ok") is False:
                    rem.append(f"articles cités {r['articles_cites']}")
                sp = f(r, "sortie_ok") if "sortie_ok" in r else f(r, "polarite_ok")
                details.append(f"| {r['id']} | {f(r, 'intention_ok')} | {f(r, 'outil_ok')} | {f(r, 'nombres_ok')} | "
                               f"{f(r, 'article_ok')} | {f(r, 'article_cite_ok')} | {sp} | {f(r, 'refus_ok')} | "
                               f"{r['latence']:.1f} s | {'; '.join(rem)} |")
            details += ["", "<details><summary>Réponses</summary>", ""] + [
                f"**{r['id']}** : " + r.get("reponse", r.get("erreur", "")).replace("\n", " ")[:700] + "\n"
                for r in par_modele[m]] + ["</details>", ""]
    (EVAL / a.sortie).write_text("\n".join(lignes + ["## Détail", ""] + details), encoding="utf-8")
    print("\n".join(lignes))


if __name__ == "__main__":
    main()
