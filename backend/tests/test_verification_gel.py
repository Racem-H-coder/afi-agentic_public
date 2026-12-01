"""Regressions found by the end-to-end HTTP check before the code freeze (28/11)."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api

c = TestClient(app)


@pytest.fixture(autouse=True)
def _cache_vide():
    api.CACHE_CHAT.update(empreinte=None, items={})
    agent.ETATS.clear()


def chat(message, **kw):
    r = c.post("/api/marches/chat", json={"message": message, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_etapes_du_marche_courant_en_tableau_puis_plus_court():
    chat("Où en est le marché 05/2026 ?", conversation_id="gel-d")
    chat("Et concernant ce même marché, quelles sont les prochaines étapes ?", conversation_id="gel-d")
    t = chat("Résume-moi les étapes sous forme de tableau", conversation_id="gel-d")
    assert t["intention"] == "prochaines_etapes" and t["parametres"]["reference"] == "05/2026"
    assert t["format"] == "tableau" and "|---" in t["reponse"] and "05/2026" in t["reponse"]
    b = chat("plus court", conversation_id="gel-d")
    assert b["intention"] == "prochaines_etapes" and b["format"] == "bref" and "05/2026" in b["reponse"]
    assert "il me manque" not in t["reponse"] + b["reponse"]


def test_alertes_groupees_par_marche_en_texte_et_en_tableau():
    """Each continuation line (J120 exceeded, launch n°) right under its own marché, never after all of them."""
    lignes = chat("Quelles sont les alertes du cockpit ?")["reponse"].splitlines()
    suites = [i for i, l in enumerate(lignes) if l.startswith("  J120")]
    assert len(suites) >= 2 and all("contrat non signé" in lignes[i - 1] for i in suites)
    t = chat("Quelles sont les alertes du cockpit ?", format="tableau")["reponse"]
    assert "|---" in t and not any(l.startswith("| J120") for l in t.splitlines())
    assert "contrat non signé. J120 (indicatif) dépassé le" in t


def test_valeur_masquee_recopiee_par_le_llm_refusee():
    from datetime import date
    from tests.test_agent import FauxLLM
    masque = "| Référence | Message |\n|---|---|\n| 05/2026 | J… dépassé depuis le …/…/… : vérifier la validité. |"
    out = agent.repondre("Quelles sont les alertes du cockpit ?", aujourdhui=date(2026, 11, 27),
                         llm=FauxLLM(textes=[masque, masque]))
    assert out["intention"] == "alertes_delais" and "…/" not in out["reponse"] and "J…" not in out["reponse"]
    assert any("valeur masquée" in a for a in out["avertissements"])


def test_code_interne_recopie_par_le_llm_refuse():
    from datetime import date
    from tests.test_agent import FauxLLM
    code = "| Référence | Code | Niveau |\n|---|---|---|\n| 05/2026 | ATTENTE_SIGNATURE | rouge |"
    out = agent.repondre("Quelles sont les alertes du cockpit ?", aujourdhui=date(2026, 11, 27),
                         llm=FauxLLM(textes=[code, code]))
    assert "ATTENTE_SIGNATURE" not in out["reponse"] and any("code interne" in a for a in out["avertissements"])


def test_scenario_10_derja_ttc_meme_verdict():
    fr = agent.preparer("Des travaux estimés à 350 000 DT TTC peuvent-ils passer par une consultation ?")["params"]
    tn = agent.preparer("الأشغال المقدرة بـ 350 000 دينار بجميع الأداءات تنجم تتعدى بالاستشارة ؟")["params"]
    assert tn["ttc"] is True and tn == fr


def test_arabizi_istichara_route_vers_les_seuils():
    fr = agent.preparer("Des travaux estimés à 350 000 DT TTC peuvent-ils passer par une consultation ?")
    z = agent.preparer("achghal b 350 000 dinar ttc najmou na3mlouha b istichara ?")
    assert z["intention"] == "seuil_procedure" and z["params"] == fr["params"]
