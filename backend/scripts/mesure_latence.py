"""Latency (p50 / p95) of the main routes, measured in process (FastAPI TestClient: middleware, validation, rules,
serialisation; no network hop). Two parts:

  python scripts/mesure_latence.py                 # AFI_LLM=off: every route, 20 calls each, chat cache cleared per call
  python scripts/mesure_latence.py --llm           # + chat with the LLM, LLM_MODE=dev (small model), 10 requests at most
  python scripts/mesure_latence.py --llm --docs    # + rewrite the section "Latence de l'API" of docs/MESURES.md

The database is a copy of backend/data/afi.db (audit rows never land in the real one). The demo key
(LLM_DEMO_KEY_INDEX) is removed from the key list before any call: it is never used here. Keys are never printed.
"""
import argparse
import os
import re
import shutil
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.stdout.reconfigure(encoding="utf-8")

ap = argparse.ArgumentParser()
ap.add_argument("--llm", action="store_true", help="also time /chat with the LLM (LLM_MODE=dev, 10 requests max)")
ap.add_argument("--docs", action="store_true", help="write the table into docs/MESURES.md")
ap.add_argument("--n", type=int, default=20, help="calls per route without LLM")
args = ap.parse_args()

tmp = Path(tempfile.mkdtemp(prefix="afi_latence_"))
src = Path(os.environ.get("AFI_DB") or BACKEND / "data" / "afi.db")
if not src.exists():
    sys.exit(f"base absente ({src.name}) : lancez d'abord  python -m app.marches.ingest_excel")
shutil.copy(src, tmp / "afi.db")
os.environ["AFI_DB"] = str(tmp / "afi.db")
os.environ["RATE_LIMIT"] = "off"
os.environ["AFI_LLM"] = "off"
os.environ["LLM_MODE"] = "dev"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.marches import api, llm as llm_mod  # noqa: E402

P = "/api/marches"
c = TestClient(app)
AUJ = "2026-11-27"


def pct(v: list[float], p: int) -> float:
    return statistics.quantiles(v, n=100, method="inclusive")[p - 1] if len(v) > 1 else v[0]


def mesurer(nom: str, appel, n: int, avant=None) -> dict:
    t = []
    for _ in range(n):
        if avant:
            avant()
        d = time.perf_counter()
        r = appel()
        t.append((time.perf_counter() - d) * 1000)
        assert r.status_code == 200, f"{nom} : HTTP {r.status_code} {r.text[:120]}"
    return {"route": nom, "n": n, "p50": pct(t, 50), "p95": pct(t, 95), "max": max(t)}


def vider():
    api.CACHE_CHAT.update(empreinte=None, items={})


def lignes_off() -> list[dict]:
    sc = {s["id"]: s for s in c.get(f"{P}/demo-scenarios").json()}
    post = lambda i: (lambda: c.post(sc[i]["endpoint"], json=sc[i]["payload"]))  # noqa: E731
    get = lambda chemin: (lambda: c.get(P + chemin))  # noqa: E731
    out = [mesurer(f"GET {chemin or '/'}", get(chemin), args.n) for chemin in
           ("", f"/alertes?aujourdhui={AUJ}", f"/kpis?aujourdhui={AUJ}", f"/echeances?aujourdhui={AUJ}",
            f"/criticite?aujourdhui={AUJ}", "/qualite", "/articles/51", "/llm-status", "/demo-scenarios")]
    out.append(mesurer("GET /api/health", lambda: c.get("/api/health"), args.n))
    ref = c.get(P).json()[0]["reference"]
    out.append(mesurer("GET /{ref} (fiche marché)", get(f"/{ref}?aujourdhui={AUJ}"), args.n))
    for i, nom in ((1, "POST /simuler-seuil"), (3, "POST /penalites"), (4, "POST /avenant")):
        if i in sc and sc[i]["endpoint"].endswith(nom.split("/")[-1]):
            out.append(mesurer(nom, post(i), args.n))
    vus = set()
    for s in sc.values():  # document and offer routes, replayed from the demo scenarios
        chemin = s["endpoint"].split("?")[0].removeprefix(P)
        if s["methode"] == "POST" and chemin.startswith(("/documents/", "/offres/")) and chemin not in vus:
            vus.add(chemin)
            out.append(mesurer(f"POST {chemin}", post(s["id"]), args.n))
    for q in ("Quelle procédure pour des travaux à 350 000 DT ?", "Quels marchés sont en alerte rouge ?",
              "Calcule les pénalités : 1 000 000 DT, taux 1/1000, 80 jours de retard"):
        out.append(mesurer(f"POST /chat (sans LLM) « {q[:34]}… »",
                           lambda q=q: c.post(f"{P}/chat", json={"message": q}), args.n, avant=vider))
    c.post(f"{P}/chat", json={"message": "Quelle procédure pour des travaux à 350 000 DT ?"})
    out.append(mesurer("POST /chat (sans LLM, cache chaud)",
                       lambda: c.post(f"{P}/chat", json={"message": "Quelle procédure pour des travaux à 350 000 DT ?"}), args.n))
    return out


QUESTIONS_LLM = [
    "Quelle procédure pour des travaux à 350 000 DT ?",
    "Calcule les pénalités : marché de 1 000 000 DT, taux 1/1000, 80 jours de retard",
    "Quels marchés ont une alerte rouge ?",
    "Un avenant de 25 % sur un marché de 400 000 DT est-il possible ?",
    "Qui compose la commission d'ouverture des plis ?",
    "Qu'est-ce qu'un accord-cadre ?",
    "Quel est le délai de paiement d'un acompte ?",
    "Peut-on fractionner une commande pour rester sous le seuil ?",
    "Quelle est la durée de validité des offres ?",
    "Quelle commission pour une consultation de 150 000 DT en TIC ?",
]


def ligne_llm() -> dict | None:
    del os.environ["AFI_LLM"]
    llm_mod.charger_env()
    cles = [k.strip() for k in (os.environ.get("LLM_API_KEYS") or os.environ.get("LLM_API_KEY") or "").split(",") if k.strip()]
    demo = os.environ.get("LLM_DEMO_KEY_INDEX", "").strip()
    if demo.isdigit() and 1 <= int(demo) <= len(cles):
        del cles[int(demo) - 1]  # the pitch key is never used by a measurement
    if not demo:
        print("ATTENTE : LLM_DEMO_KEY_INDEX absent, aucune clé exclue ; posez-le pour réserver la clé du pitch.")
    os.environ.pop("LLM_DEMO_KEY_INDEX", None)
    os.environ.pop("LLM_API_KEY", None)
    os.environ["LLM_API_KEYS"] = ",".join(cles)
    os.environ["LLM_MODE"] = "dev"
    os.environ.setdefault("LLM_ATTENTE_MAX", "70")  # the real latency includes the free-tier waits: do not hide them
    llm_mod.client.cache_clear()
    if not cles:
        print("LLM : aucune clé hors clé de démo, partie LLM sautée.")
        return None
    modele = llm_mod.client(None).modele
    vider()
    t, modes = [], []
    for q in QUESTIONS_LLM[:10]:
        d = time.perf_counter()
        rep = c.post(f"{P}/chat", json={"message": q})
        t.append((time.perf_counter() - d) * 1000)
        assert rep.status_code == 200, rep.text[:120]
        modes.append(rep.json().get("mode_llm"))
    print(f"   modes : {sorted(set(map(str, modes)))}")
    return {"route": f"POST /chat (LLM `{modele}`, LLM_MODE=dev, questions distinctes)", "n": len(t),
            "p50": pct(t, 50), "p95": pct(t, 95), "max": max(t)}


def tableau(lignes: list[dict]) -> str:
    f = lambda ms: f"{ms:,.0f} ms".replace(",", " ") if ms >= 100 else f"{ms:.1f} ms"  # noqa: E731
    out = ["| Route | n | p50 | p95 | max |", "|---|---|---|---|---|"]
    out += [f"| {x['route']} | {x['n']} | {f(x['p50'])} | {f(x['p95'])} | {f(x['max'])} |" for x in lignes]
    return "\n".join(out)


lignes = lignes_off()
if args.llm:
    llm_l = ligne_llm()
    lignes += [llm_l] if llm_l else []
t = tableau(lignes)
print(t)

if args.docs:
    section = (f"## Latence de l'API (`scripts/mesure_latence.py`, {date.today().strftime('%d/%m/%Y')})\n\n"
               "Mesure **en processus** (TestClient FastAPI : middleware de sécurité, validation, règles, sérialisation ; "
               "pas de réseau ni de TLS). Machine de développement Windows, une base copiée des vraies données AFI, date de "
               "référence 27/11/2026. Sans LLM (`AFI_LLM=off`) : 20 appels par route, cache du chat vidé avant chaque appel "
               "sauf la ligne « cache chaud ». Avec LLM : `LLM_MODE=dev`, 10 questions distinctes (jamais la clé de démo, "
               "attentes du free tier incluses). Relancer : `python scripts\\mesure_latence.py --llm --docs`.\n\n"
               f"{t}\n\n")
    p = BACKEND.parent / "docs" / "MESURES.md"
    s = p.read_text(encoding="utf-8")
    if "## Latence de l'API" in s:
        s = re.sub(r"## Latence de l'API.*?(?=\n## |\Z)", lambda m: section.rstrip() + "\n", s, count=1, flags=re.S)
    else:
        s = s.replace("## Tests automatisés", section + "## Tests automatisés", 1)
    p.write_text(s, encoding="utf-8")
    print(f"→ {p}")
shutil.rmtree(tmp, ignore_errors=True)
