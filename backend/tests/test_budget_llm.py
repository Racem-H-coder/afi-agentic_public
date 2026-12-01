"""LLM time budget (LLM_TIMEOUT_S): beyond it the deterministic template answers (same figures, same sources), flagged in
`avertissements`; never a wait past the budget, key rotation and retries included. The LLM is a real `LLM` object whose
OpenAI client is simulated slow (it honours the `timeout` it is given, like the SDK)."""
import time

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api, llm as llm_mod
from app.marches.llm import LLM, LLMDelai

REQ = httpx.Request("POST", "http://faux")
CRITIQUE = "Quelle procédure pour des travaux à 350 000 DT TTC ?"
LIBRE = "Qu'est-ce qu'un accord-cadre ?"


class Lent:
    """create() takes DUREE seconds; a SDK timeout shorter than that raises APITimeoutError after `timeout` seconds."""
    DUREE = 5.0
    reponses_429: dict = {}  # api_key -> retry-after (s)
    appels: list = []

    def __init__(self, base_url, api_key, **kw):
        self.cle = api_key
        self.chat = self.completions = self.with_raw_response = self

    def create(self, timeout=None, **kw):
        Lent.appels.append((self.cle, timeout))
        if self.cle in Lent.reponses_429:
            raise openai.RateLimitError("rate limit (TPM)", response=httpx.Response(
                429, headers={"retry-after": str(Lent.reponses_429[self.cle])}, request=REQ), body=None)
        if timeout is not None and Lent.DUREE >= timeout:
            time.sleep(timeout)
            raise openai.APITimeoutError(request=REQ)
        time.sleep(Lent.DUREE)
        raise AssertionError("réponse simulée non prévue")


@pytest.fixture
def lent(monkeypatch):
    Lent.DUREE, Lent.reponses_429, Lent.appels = 5.0, {}, []
    monkeypatch.setattr(llm_mod, "OpenAI", Lent)
    monkeypatch.setenv("LLM_TIMEOUT_S", "0.6")
    monkeypatch.delenv("LLM_ATTENTE_MAX", raising=False)
    api.CACHE_CHAT.update(empreinte=None, items={})
    yield lambda cles=("k1", "k2"): LLM("groq", "http://faux", list(cles), "openai/gpt-oss-20b")
    api.CACHE_CHAT.update(empreinte=None, items={})


def test_complete_ne_depasse_pas_le_budget(lent):
    t = time.time()
    with pytest.raises(LLMDelai):
        lent().complete(messages=[{"role": "user", "content": "x"}])
    assert time.time() - t < 1.5
    assert all(timeout <= 0.6 for _, timeout in Lent.appels)  # each HTTP call gets the REMAINING time


def test_rotation_et_attente_comprises_dans_le_budget(lent):
    Lent.reponses_429 = {"k1": 12}  # k1: per-minute limit, 12 s: waiting for it does not fit in the budget
    t = time.time()
    with pytest.raises(LLMDelai):
        lent().complete(messages=[{"role": "user", "content": "x"}])
    assert time.time() - t < 1.5  # k2 tried (slow), no 12 s sleep


def test_budget_partage_par_toutes_les_etapes(lent):
    llm = lent()
    with llm_mod.budget():
        t = time.time()
        for _ in range(3):  # three calls in a row share ONE deadline
            with pytest.raises(LLMDelai):
                llm.complete(messages=[{"role": "user", "content": "x"}])
        assert time.time() - t < 1.5


@pytest.mark.parametrize("question", [CRITIQUE, LIBRE])
def test_chat_repond_par_gabarit_quand_le_llm_est_trop_lent(lent, question):
    t = time.time()
    out = agent.repondre(question, llm=lent())
    assert time.time() - t < 2.5
    assert any(a.startswith(agent.AVERT_BUDGET) for a in out["avertissements"]), out["avertissements"]
    assert out["mode_llm"] == "aucun (déterministe)" and out["reponse"] and out["sources"]


def test_memes_chiffres_et_sources_que_sans_llm(lent):
    lente, sans = agent.repondre(CRITIQUE, llm=lent()), agent.repondre(CRITIQUE, llm=None)
    assert lente["reponse"] == sans["reponse"] and lente["sources"] == sans["sources"]
    assert not any(a.startswith(agent.AVERT_BUDGET) for a in sans["avertissements"])


def test_reponse_degradee_jamais_mise_en_cache(lent, monkeypatch):
    llm = lent()
    monkeypatch.setattr(agent, "_client_llm", lambda *a, **kw: llm)
    c = TestClient(app)
    corps = {"message": CRITIQUE, "history": [], "confidentiel": False}
    a = c.post("/api/marches/chat", json=corps).json()
    b = c.post("/api/marches/chat", json=corps).json()
    assert any(x.startswith(agent.AVERT_BUDGET) for x in a["avertissements"])
    assert a["from_cache"] is False and b["from_cache"] is False


def test_budget_local_distinct_et_variable(monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT_S", "3")
    monkeypatch.delenv("LLM_TIMEOUT_LOCAL_S", raising=False)
    assert llm_mod.duree_budget() == 3 and llm_mod.duree_budget(local=True) == 60
    monkeypatch.setenv("LLM_TIMEOUT_S", "abc")
    assert llm_mod.duree_budget() == 8


@pytest.mark.parametrize("question,mot", [
    (CRITIQUE, "Budget de temps LLM"),
    ("أشغال بـ 350 ألف دينار بجميع الأداءات بطلب عروض : هل هو مطابق للعتبات ؟", "تجاوز الوقت المخصص"),
    ("أشغال بـ 350 ألف دينار بجميع الأداءات بطلب عروض : تنجم تعدي ؟ مطابقة للعتبات ؟", "الوقت المخصص للنموذج تعدّى"),
    ("Works estimated at 350,000 DT including taxes through a call for tenders: compliant with the thresholds?",
     "LLM time budget"),
])
def test_avertissement_du_budget_dans_la_langue_de_la_reponse(lent, question, mot):
    out = agent.repondre(question, llm=lent())
    assert out["intention"] == "seuil_procedure", out["intention"]
    av = [a for a in out["avertissements"] if mot in a]
    assert av and "0.6" in av[0], out["avertissements"]
    assert out["repli"] == "budget_llm"
