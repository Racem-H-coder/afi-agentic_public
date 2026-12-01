import os
import subprocess
import time
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.marches.api import router as marches_router, schemas_corps
from app.marches.ingest_excel import derniere_ingestion
from app.marches.llm import DEFAUTS, LLMIndisponible, charger_env, client
from app.securite import Securite, origines_cors

charger_env()  # .env feeds CORS_ORIGINS / RATE_LIMIT_* as well as the LLM settings
VERSION = "0.2.0"

app = FastAPI(title="AFI Agentic", version=VERSION)
# Order: the last one added is the outermost. CORS wraps Securite so that a 429 / 413 still carries the CORS headers.
app.add_middleware(Securite)
app.add_middleware(CORSMiddleware, allow_origins=origines_cors(), allow_methods=["GET", "POST", "OPTIONS"],
                   allow_headers=["Content-Type", "X-Role", "X-Admin-Pin"])


def _commit() -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=Path(__file__).parent, capture_output=True,
                           text=True, timeout=3)
        return r.stdout.strip() or os.environ.get("GIT_COMMIT", "inconnu")
    except (OSError, subprocess.SubprocessError):
        return os.environ.get("GIT_COMMIT", "inconnu")


COMMIT = _commit()
OLLAMA = {"t": 0.0, "ok": False}


class MoteurLLM(BaseModel):
    actif: bool
    provider: str | None = None
    modele: str | None = None
    usage: str | None = None


class BaseChargee(BaseModel):
    chargee: bool
    ingeree_le: str | None = None  # last ingestion of the Excel files (ISO); a changed file is re-ingested at the next data call


class Sante(BaseModel):
    status: str
    version: str
    commit: str
    llm: MoteurLLM
    confidentiel_disponible: bool
    base: BaseChargee


def _ollama_joignable() -> bool:
    """Local model server answers (cached 30 s: /health must stay cheap)."""
    if time.time() - OLLAMA["t"] > 30:
        try:
            OLLAMA.update(t=time.time(), ok=httpx.get(DEFAUTS["ollama"] + "/models", timeout=0.7).status_code == 200)
        except httpx.HTTPError:
            OLLAMA.update(t=time.time(), ok=False)
    return OLLAMA["ok"]


def _ingestion() -> str | None:
    return derniere_ingestion()


@app.get("/api/health", response_model=Sante)
def health():
    """Liveness and configuration summary. No key, no path, no business data."""
    try:
        c = client(None)  # built from the environment: no network call
        llm = {"actif": True, "provider": c.provider, "modele": c.modele, "usage": c.usage}
    except LLMIndisponible:
        llm = {"actif": False}
    date = _ingestion()
    return {"status": "ok", "version": VERSION, "commit": COMMIT, "llm": llm,
            "confidentiel_disponible": os.environ.get("AFI_LLM") != "off" and _ollama_joignable(),
            "base": {"chargee": date is not None, "ingeree_le": date}}


app.include_router(marches_router, prefix="/api/marches", tags=["AFI-Pilot"])


_openapi = app.openapi


def openapi_complet():
    """Adds the schemas of the request bodies read by hand (offres/comparer) so that the $ref in requestBody resolves."""
    if app.openapi_schema is None:
        _openapi()["components"]["schemas"].update(schemas_corps())
    return app.openapi_schema


app.openapi = openapi_complet
