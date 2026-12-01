"""Confidential mode (confidentiel=true) never leaves the machine: no call to Groq nor to any external service, even with
Groq keys present, an LLM_BASE_URL pointing at the cloud, or Ollama unreachable (deterministic fallback, never the cloud).
The instrument: every OpenAI client built by app.marches.llm is recorded (URL, key) and fails like an unreachable server;
any name resolution to a non-loopback host raises, which also catches a service that does not go through that client."""
import socket

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api, llm as llm_mod
from app.marches.llm import _boucle_locale

c = TestClient(app)
GROQ = "https://api.groq.com/openai/v1"
CLES = "gsk_cle_un,gsk_cle_deux"
CRITIQUE = "Quelle procédure pour des travaux à 350 000 DT ?"
LIBRE = "Qu'est-ce qu'un accord-cadre ?"  # no lexicon signal: the LLM is asked to classify, then to answer
LOCAL = ("localhost", "127.0.0.1", "::1")


class FauxOpenAI:
    """Records every client; a loopback one is an Ollama that is down, a remote one is the cloud (also down)."""
    crees: list = []

    def __init__(self, base_url, api_key, **kw):
        self.base_url, self.api_key = base_url, api_key
        FauxOpenAI.crees.append((base_url, api_key))
        self.models = self.chat = self.audio = self

    def _panne(self, *a, **kw):
        raise openai.APIConnectionError(request=httpx.Request("POST", self.base_url))

    list = create = _panne
    completions = transcriptions = property(lambda self: self)
    with_raw_response = property(lambda self: self)


@pytest.fixture
def reseau(monkeypatch):
    FauxOpenAI.crees = []
    hotes = []
    vrai = socket.getaddrinfo

    def getaddrinfo(host, *a, **kw):
        hotes.append(host)
        if host not in LOCAL and not str(host).startswith("127."):
            raise AssertionError(f"appel réseau externe : {host}")
        return vrai(host, *a, **kw)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(llm_mod, "OpenAI", FauxOpenAI)
    monkeypatch.setattr(llm_mod, "charger_env", lambda *a, **kw: None)  # neither the real keys nor the real .env
    monkeypatch.delenv("AFI_LLM")
    monkeypatch.setenv("LLM_API_KEYS", CLES)
    monkeypatch.setenv("LLM_ATTENTE_MAX", "0")
    for v in ("LLM_PROVIDER", "LLM_MODEL_LOCAL", "LLM_BASE_URL", "LLM_DEMO_KEY_INDEX"):
        monkeypatch.delenv(v, raising=False)
    llm_mod.client.cache_clear()
    api.CACHE_CHAT.update(empreinte=None, items={})
    yield FauxOpenAI
    llm_mod.client.cache_clear()
    api.CACHE_CHAT.update(empreinte=None, items={})


def rien_hors_du_poste():
    assert FauxOpenAI.crees, "l'instrument n'a vu aucun client : le test ne prouve rien"
    for base, cle in FauxOpenAI.crees:
        assert base.startswith("http://localhost") or base.startswith("http://127.0.0.1"), f"client hors poste : {base}"
        assert cle == "ollama", "une clé Groq a été utilisée"


@pytest.mark.parametrize("base", [None, GROQ, "https://api.openai.com/v1", "https://llm.exemple.test/v1"])
@pytest.mark.parametrize("modele_local", [None, "qwen2.5:latest"])
@pytest.mark.parametrize("question", [CRITIQUE, LIBRE])
def test_chat_confidentiel_ne_quitte_pas_le_poste(reseau, monkeypatch, base, modele_local, question):
    if base:
        monkeypatch.setenv("LLM_BASE_URL", base)
    if modele_local:
        monkeypatch.setenv("LLM_MODEL_LOCAL", modele_local)
    r = c.post("/api/marches/chat", json={"message": question, "confidentiel": True})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["reponse"] and not out["mode_llm"].startswith("groq") and out["mode_llm"] != "local-fallback"
    assert out["cles_llm"] == []
    rien_hors_du_poste()


def test_chat_confidentiel_avec_historique_et_conversation(reseau):
    h = [{"role": "user", "content": "bonjour"}, {"role": "assistant", "content": "Bonjour."}]
    for q in (LIBRE, CRITIQUE, "non, 450 000 DT"):
        r = c.post("/api/marches/chat", json={"message": q, "history": h, "confidentiel": True, "conversation_id": "k1"})
        assert r.status_code == 200 and r.json()["reponse"]
    rien_hors_du_poste()


def test_temoin_le_mode_normal_appelle_bien_le_cloud(reseau):
    """Control: without confidentiel the same instrument sees the Groq URL and the Groq keys (so the proofs above bite)."""
    r = c.post("/api/marches/chat", json={"message": LIBRE})
    assert r.status_code == 200
    assert any(base == GROQ and cle in CLES.split(",") for base, cle in reseau.crees)


@pytest.mark.parametrize("modele_local", [None, "qwen2.5:latest"])
def test_analyse_document_confidentiel_ne_quitte_pas_le_poste(reseau, monkeypatch, modele_local):
    monkeypatch.setenv("LLM_BASE_URL", GROQ)
    if modele_local:
        monkeypatch.setenv("LLM_MODEL_LOCAL", modele_local)
    r = c.post("/api/marches/documents/analyser?exemple=cdc_anomalies.pdf&confidentiel=true")
    assert r.status_code == 200, r.text
    assert r.json()["methode_extraction"]  # Ollama down: regular-expression extraction, never the cloud
    rien_hors_du_poste()


def test_voix_confidentiel_indisponible_et_audio_non_lu(reseau):
    r = c.post("/api/marches/voix/transcrire?confidentiel=true", content=b"AUDIO", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 503 and "confidentiel" in r.json()["detail"]
    assert reseau.crees == []  # no client was even built
    r = c.post("/api/marches/voix/transcrire?confidentiel=true", content=b"x", headers={"Content-Type": "text/plain"})
    assert r.status_code == 503  # refused before anything else


def test_voix_normale_inchangee(reseau):
    r = c.post("/api/marches/voix/transcrire", content=b"AUDIO", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 503 and "confidentiel" not in r.json()["detail"]  # cloud down here, not refused for privacy
    assert any(base == GROQ for base, _ in reseau.crees)


def test_openapi_expose_confidentiel_sur_la_voix():
    params = app.openapi()["paths"]["/api/marches/voix/transcrire"]["post"]["parameters"]
    assert "confidentiel" in {p["name"] for p in params}


@pytest.mark.parametrize("url,attendu", [("http://localhost:11434/v1", True), ("http://127.0.0.1:11434/v1", True),
                                         (GROQ, False), ("https://api.openai.com/v1", False), (None, False),
                                         ("http://localhost.evil.test/v1", False)])
def test_url_ollama_locale_seulement(url, attendu):
    assert _boucle_locale(url) is attendu


def test_agent_n_importe_pas_de_client_cloud_en_confidentiel(reseau):
    """_client_llm: confidential -> provider ollama, whatever LLM_PROVIDER says."""
    llm = agent._client_llm("auto", True, [])
    assert llm is None or llm.provider == "ollama"
