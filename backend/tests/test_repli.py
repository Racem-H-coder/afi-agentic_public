"""ReponseChat.repli: why the answer is a deterministic template instead of the LLM's text (null = normal answer)."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api
from app.marches import llm as llm_mod
from app.marches.llm import LLMDelai, LLMIndisponible
from tests.test_agent import AUJ, run

c = TestClient(app)
SEUIL = "Quelle procédure pour des travaux à 350 000 DT TTC ?"
LIBRE = "قداش عندها لجنة المراقبة باش تعطي رأيها في تقرير التقييم؟"
OUTILS = [[("lire_article", {"numero": "72", "langue": "ar"})]]


class LLMKO:
    """Every call fails like an unreachable (or too slow) provider."""
    mode = "test:ko"

    def __init__(self, erreur):
        self.erreur = erreur

    def complete(self, **kw):
        raise self.erreur

    def dernier_mode(self, depuis=0):
        return self.mode

    def cles_utilisees(self, depuis=0):
        return []


@pytest.fixture(autouse=True)
def propre():
    api.CACHE_CHAT.update(empreinte=None, items={})
    agent.ETATS.clear()


def test_repli_nul_reponse_normale_du_llm():
    bon = "تبدي اللجنة رأيها في أجل أقصاه عشرين يوما (الفصل 72)."
    out, _ = run(LIBRE, outils=list(OUTILS), textes=["", bon])  # 1st text: consumed by the tool loop
    assert out["repli"] is None and not any("gabarit" in a for a in out["avertissements"])
    out, _ = run(LIBRE, outils=list(OUTILS), textes=["", bon.replace("عشرين", "ثلاثين"), bon])
    assert out["repli"] is None and any("régénération" in a for a in out["avertissements"])  # a regeneration is no fallback


def test_repli_nul_sans_llm_voulu_et_gabarit_direct():
    assert agent.repondre(SEUIL, aujourdhui=AUJ, llm=None)["repli"] is None  # AFI_LLM=off: intended mode
    out, _ = run("Quelles sont les prochaines étapes d'une procédure simplifiée ?")
    assert out["intention"] == "prochaines_etapes" and out["repli"] is None
    assert agent.repondre("Salut", aujourdhui=AUJ, llm=None)["repli"] is None  # refusal / greeting


def test_repli_garde_fou():
    faux = "لجنة الشراءات الخاصة بالإجراءات المبسطة (الفصل 51) هي اللي تحل العروض، فيها ثلاثة أعضاء."
    out, _ = run("شكون يحل العروض في الإجراءات المبسطة؟", textes=[faux, faux])
    assert out["repli"] == "garde_fou" and any("réponse-gabarit" in a for a in out["avertissements"])


@pytest.mark.parametrize("question,outils", [(SEUIL, ()), (LIBRE, OUTILS)])
def test_repli_llm_indisponible(question, outils):
    out = agent.repondre(question, aujourdhui=AUJ, llm=LLMKO(LLMIndisponible("serveur injoignable")))
    assert out["repli"] == "llm_indisponible" and out["reponse"] and out["sources"]
    assert out["mode_llm"] == "aucun (déterministe)"


def test_repli_budget_llm():
    out = agent.repondre(SEUIL, aujourdhui=AUJ, llm=LLMKO(LLMDelai("budget de temps LLM dépassé")))
    assert out["repli"] == "budget_llm" and any(a.startswith(agent.AVERT_BUDGET) for a in out["avertissements"])


def test_repli_confidentiel_local_indisponible():
    out = agent.repondre(SEUIL, aujourdhui=AUJ, llm=LLMKO(LLMIndisponible("ollama injoignable")), confidentiel=True)
    assert out["repli"] == "confidentiel_local_indisponible" and out["reponse"]
    # a time-out of the local model is still the time budget, not « unavailable »
    out = agent.repondre(SEUIL, aujourdhui=AUJ, llm=LLMKO(LLMDelai("lent")), confidentiel=True)
    assert out["repli"] == "budget_llm"


@pytest.mark.parametrize("confidentiel,attendu", [(False, "llm_indisponible"), (True, "confidentiel_local_indisponible")])
def test_repli_client_injoignable_des_la_preparation(monkeypatch, confidentiel, attendu):
    def echec(provider=None):
        raise LLMIndisponible("aucun fournisseur")
    monkeypatch.setattr(llm_mod, "client", echec)
    out = agent.repondre(SEUIL, aujourdhui=AUJ, confidentiel=confidentiel)  # llm="auto"
    assert out["repli"] == attendu and out["reponse"]


def test_repli_expose_par_l_api_et_budget_jamais_en_cache(monkeypatch):
    monkeypatch.setattr(agent, "_client_llm", lambda *a, **kw: LLMKO(LLMDelai("lent")))
    corps = {"message": SEUIL, "history": [], "confidentiel": False}
    a = c.post("/api/marches/chat", json=corps).json()
    b = c.post("/api/marches/chat", json=corps).json()
    assert a["repli"] == b["repli"] == "budget_llm" and not b["from_cache"]
    monkeypatch.setattr(agent, "_client_llm", lambda *a, **kw: None)
    n = c.post("/api/marches/chat", json={**corps, "role": "dg"}).json()
    assert "repli" in n and n["repli"] is None
    assert c.get("/openapi.json").json()["components"]["schemas"]["ReponseChat"]["properties"]["repli"]["anyOf"][0]["enum"] == [
        "budget_llm", "llm_indisponible", "garde_fou", "confidentiel_local_indisponible"]
