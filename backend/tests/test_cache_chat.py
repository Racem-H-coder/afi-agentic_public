"""/chat response cache: key = normalised question + language + role + data fingerprint; flag in the answer and audit."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import api
from app.marches.ingest_excel import empreinte_donnees, ingerer

c = TestClient(app)
Q = "Combien de marchés sont en évaluation ?"


@pytest.fixture(autouse=True)
def cache_vide():
    api.CACHE_CHAT.update(empreinte=None, items={})


def chat(message=Q, **kw):
    return c.post("/api/marches/chat", json={"message": message, **kw}).json()


def test_deuxieme_question_identique_servie_depuis_le_cache():
    a, b = chat(), chat()
    assert a["from_cache"] is False and b["from_cache"] is True
    assert b["reponse"] == a["reponse"] and b["sources"] == a["sources"] and b["audit_id"] != a["audit_id"]
    items = {i["id"]: i for i in c.get("/api/marches/audit?taille=10").json()["items"]}
    assert items[a["audit_id"]]["from_cache"] is False and items[b["audit_id"]]["from_cache"] is True


def test_question_normalisee():
    chat()
    assert chat("  combien de marches   sont en EVALUATION").get("from_cache") is True


def test_cle_inclut_langue_et_role():
    chat()
    assert chat(role="dg")["from_cache"] is False and chat(role="dg")["from_cache"] is True
    assert chat("قداش من صفقة مازالت في التقييم؟")["from_cache"] is False


def test_reingestion_invalide_le_cache():
    chat()
    avant = empreinte_donnees()
    ingerer()
    assert empreinte_donnees() != avant
    assert chat()["from_cache"] is False and chat()["from_cache"] is True


def test_confidentiel_et_normal_ont_des_entrees_separees(monkeypatch):
    """A confidential (local) answer never overwrites nor serves the normal one, and vice versa."""
    from app.marches import agent
    vrai = agent.repondre

    def faux(message, history=None, confidentiel=False, **kw):
        out = vrai(message, history, confidentiel=confidentiel, **kw)
        return {**out, "reponse": "LOCALE" if confidentiel else "CLOUD",
                "mode_llm": "ollama:qwen2.5:latest (confidentiel, local)" if confidentiel else "groq:openai/gpt-oss-20b"}
    monkeypatch.setattr(agent, "repondre", faux)
    a = chat(confidentiel=True)
    b = chat()  # same question, not confidential: must not get the local answer
    assert (a["reponse"], a["from_cache"]) == ("LOCALE", False) and (b["reponse"], b["from_cache"]) == ("CLOUD", False)
    assert len(api.CACHE_CHAT["items"]) == 2
    assert chat()["reponse"] == "CLOUD" and chat(confidentiel=True)["reponse"] == "LOCALE"
    assert chat()["from_cache"] and chat(confidentiel=True)["from_cache"]


H = [{"role": "user", "content": "bonjour"}, {"role": "assistant", "content": "Bonjour."}]
LIBRE = "Qu'est-ce qu'un accord-cadre ?"


def test_intention_critique_cache_meme_avec_historique():
    """Critical intent: the answer never reads the history -> same key, cached and served inside a conversation."""
    a = chat(history=H)
    assert a["intention"] == "marches_statut" and a["from_cache"] is False
    assert chat()["from_cache"] is True and chat(history=H[:1])["from_cache"] is True


def test_question_libre_avec_historique_inchangee():
    a = chat(LIBRE)
    assert a["intention"] == "juridique_libre"
    assert chat(LIBRE, history=H)["from_cache"] is False  # never served with a history...
    api.CACHE_CHAT["items"].clear()
    chat(LIBRE, history=H)
    assert api.CACHE_CHAT["items"] == {}  # ...nor stored
    assert chat(LIBRE)["from_cache"] is False


def test_pas_de_cache_pour_le_repli_local(monkeypatch):
    from app.marches import agent
    vrai = agent.repondre
    monkeypatch.setattr(agent, "repondre", lambda *a, **k: {**vrai(*a, **k), "mode_llm": "local-fallback"})
    chat()
    assert api.CACHE_CHAT["items"] == {}
