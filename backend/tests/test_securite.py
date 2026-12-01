"""API hardening: CORS, security headers, body size caps (413), per-IP rate limit (429), no secret anywhere, /health."""
import logging
import sqlite3
import uuid

import httpx
import openai
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app import main as main_mod
from app.main import app
from app.marches import api, llm as llm_mod
from app.marches.ingest_excel import db_path
from app.securite import KO, LIMITES_CORPS, PREFIXE, Securite, origines_cors

c = TestClient(app)


def mini() -> TestClient:
    """A fresh app with only the middleware: its own counters, a route per rate-limited prefix."""
    a = FastAPI()
    a.add_middleware(Securite)

    @a.post("/{chemin:path}")
    async def echo(chemin: str, request: Request):
        return {"octets": len(await request.body())}

    return TestClient(a)


# ---------------------------------------------------------------- CORS
def test_cors_joker_refuse(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test,*")
    with pytest.raises(ValueError):
        origines_cors()


def test_cors_origine_inconnue_sans_autorisation():
    ok = c.options("/api/marches/chat", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
                                                  "Access-Control-Request-Headers": "content-type,x-role"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "*" not in ok.headers["access-control-allow-origin"] + ok.headers["access-control-allow-methods"]
    mal = c.options("/api/marches/chat", headers={"Origin": "http://evil.test", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in mal.headers
    delete = c.options("/api/marches/chat", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE"})
    assert delete.status_code == 400  # methods are GET / POST / OPTIONS only


# ---------------------------------------------------------------- headers
def test_en_tetes_de_securite():
    for r in (c.get("/api/health"), c.get("/api/marches/alertes"), c.get("/api/marches/inexistant/2026")):
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert "default-src 'none'" in r.headers["content-security-policy"]
    assert "content-security-policy" not in c.get("/docs").headers  # Swagger UI loads its assets from a CDN
    assert c.get("/docs").headers["x-content-type-options"] == "nosniff"


# ---------------------------------------------------------------- sizes
def test_taille_max_chat_413_sans_lire_le_corps():
    r = c.post("/api/marches/chat", content=b"x" * (600 * KO), headers={"content-type": "application/json"})
    assert r.status_code == 413 and "trop volumineux" in r.json()["detail"]
    assert r.headers["x-frame-options"] == "DENY"  # the early answers carry the security headers too


@pytest.mark.parametrize("chemin,taille", [("/voix/transcrire", 25 * 1024 * KO), ("/documents/analyser", 15 * 1024 * KO),
                                           ("/offres/comparer", 5 * 1024 * KO)])
def test_taille_max_par_route(chemin, taille):
    assert LIMITES_CORPS[PREFIXE + chemin] >= taille  # never below what the route itself accepts
    assert LIMITES_CORPS[PREFIXE + chemin] <= taille + 128 * KO
    r = c.post(PREFIXE + chemin, content=b"x" * (LIMITES_CORPS[PREFIXE + chemin] + 1),
               headers={"content-type": "audio/wav" if "voix" in chemin else "application/octet-stream"})
    assert r.status_code == 413


def test_taille_corps_sans_content_length():
    """Chunked body (no Content-Length): the cap applies while the body is received."""
    m = mini()
    r = m.post("/api/marches/chat", content=(b"x" * 64 * KO for _ in range(10)))  # 640 kB > 512 kB
    assert r.status_code == 413
    assert m.post("/api/marches/chat", content=(b"x" * 64 * KO for _ in range(4))).json() == {"octets": 256 * KO}


# ---------------------------------------------------------------- rate limit
@pytest.fixture
def debit(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT", "on")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_S", "60")
    for g in ("CHAT", "VOIX", "DOCS", "OFFRES", "ADMIN"):
        monkeypatch.setenv(f"RATE_LIMIT_{g}", "3")


@pytest.mark.parametrize("chemin", ["/chat", "/voix/transcrire", "/documents/analyser", "/offres/comparer",
                                    "/admin/executer-action", "/admin/revenir/x"])
def test_limite_de_debit_429(debit, chemin):
    m = mini()
    assert [m.post(PREFIXE + chemin, content=b"{}").status_code for _ in range(3)] == [200] * 3
    r = m.post(PREFIXE + chemin, content=b"{}")
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1
    assert m.post("/ailleurs", content=b"{}").status_code == 200  # other routes are not limited
    assert m.options(PREFIXE + chemin).status_code in (200, 405)  # nor preflight


def test_limite_par_ip_et_par_groupe(debit, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "true")
    monkeypatch.setenv("TRUSTED_PROXIES", "testclient")  # the test client is the proxy
    m = mini()
    ip = lambda n: {"X-Forwarded-For": f"203.0.113.9, 10.0.0.{n}"}  # noqa: E731 (our proxy appends the real client last)
    for _ in range(3):
        assert m.post(PREFIXE + "/chat", content=b"{}", headers=ip(1)).status_code == 200
    assert m.post(PREFIXE + "/chat", content=b"{}", headers=ip(1)).status_code == 429
    assert m.post(PREFIXE + "/chat", content=b"{}", headers=ip(2)).status_code == 200  # another client
    assert m.post(PREFIXE + "/voix/transcrire", content=b"{}", headers=ip(1)).status_code == 200  # another group
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "false")  # header ignored: a spoofed one does not buy a fresh quota
    assert m.post(PREFIXE + "/chat", content=b"{}", headers=ip(3)).status_code == 200  # real peer ("testclient"): first calls
    for _ in range(2):
        m.post(PREFIXE + "/chat", content=b"{}", headers=ip(4))
    assert m.post(PREFIXE + "/chat", content=b"{}", headers=ip(5)).status_code == 429


def test_limite_desactivee_et_reelle_sur_l_application(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT", "on")
    monkeypatch.setenv("RATE_LIMIT_ADMIN", "2")
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "true")
    monkeypatch.setenv("TRUSTED_PROXIES", "testclient")  # the test client is the proxy
    h = {"X-Forwarded-For": uuid.uuid4().hex[:8]}  # own client: the shared app keeps its counters between tests
    codes = [c.post("/api/marches/admin/revenir/x", headers={**h, "X-Role": "agent_marches"}).status_code for _ in range(3)]
    assert codes == [403, 403, 429]
    monkeypatch.setenv("RATE_LIMIT", "off")
    assert c.post("/api/marches/admin/revenir/x", headers={**h, "X-Role": "agent_marches"}).status_code == 403


def test_cors_sur_les_reponses_429(debit, monkeypatch):
    """CORS wraps the middleware: the browser sees the 429, not an opaque CORS error."""
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "true")
    monkeypatch.setenv("TRUSTED_PROXIES", "testclient")  # the test client is the proxy
    monkeypatch.setenv("RATE_LIMIT_ADMIN", "0")
    r = c.post("/api/marches/admin/revenir/x", headers={"Origin": "http://localhost:5173", "X-Forwarded-For": uuid.uuid4().hex[:8]})
    assert r.status_code == 429 and r.headers["access-control-allow-origin"] == "http://localhost:5173"


# ---------------------------------------------------------------- secrets
CLE = "gsk_CANARI_cle_secrete_0123456789"
PIN = "PIN-CANARI-987654"


class FauxGroq:
    """A provider that rejects the key and echoes it in the error text (worst case) or is down."""
    def __init__(self, base_url, api_key, **kw):
        self.base_url = base_url
        self.models = self.chat = self.audio = self

    def _refus(self, *a, **kw):
        req = httpx.Request("POST", self.base_url)
        if "localhost" in self.base_url:
            raise openai.APIConnectionError(request=req)
        raise openai.AuthenticationError(f"Invalid API key {CLE} / {PIN}", response=httpx.Response(401, request=req), body=None)

    list = create = _refus
    completions = transcriptions = with_raw_response = property(lambda self: self)


@pytest.fixture
def faux_groq(monkeypatch):
    monkeypatch.setattr(llm_mod, "OpenAI", FauxGroq)
    monkeypatch.setattr(llm_mod, "charger_env", lambda *a, **kw: None)
    monkeypatch.delenv("AFI_LLM")
    monkeypatch.setenv("LLM_API_KEYS", CLE)
    monkeypatch.setenv("ADMIN_PIN", PIN)
    monkeypatch.setenv("LLM_ATTENTE_MAX", "0")
    for v in ("LLM_PROVIDER", "LLM_MODEL_LOCAL", "LLM_BASE_URL", "LLM_DEMO_KEY_INDEX"):
        monkeypatch.delenv(v, raising=False)
    llm_mod.client.cache_clear()
    api.CACHE_CHAT.update(empreinte=None, items={})
    yield
    llm_mod.client.cache_clear()
    api.CACHE_CHAT.update(empreinte=None, items={})


def test_aucun_secret_dans_reponses_logs_et_audit(faux_groq, caplog, monkeypatch):
    monkeypatch.setattr(main_mod, "OLLAMA", {"t": 10 ** 12, "ok": False})
    caplog.set_level(logging.DEBUG)
    reponses = [
        c.post("/api/marches/chat", json={"message": "Quelle procédure pour des travaux à 350 000 DT ?"}),
        c.post("/api/marches/chat", json={"message": "Qu'est-ce qu'un accord-cadre ?"}),  # free question: LLM called
        c.post("/api/marches/chat", json={"message": "Qu'est-ce qu'un accord-cadre ?", "confidentiel": True}),
        c.post("/api/marches/voix/transcrire", content=b"RIFF....", headers={"content-type": "audio/wav"}),
        c.post("/api/marches/admin/executer-action", json={"action_id": "x"},
               headers={"X-Role": "admin_juridique", "X-Admin-Pin": "mauvais"}),
        c.post("/api/marches/admin/executer-action", json={"action_id": "inconnue"},
               headers={"X-Role": "admin_juridique", "X-Admin-Pin": PIN}),
        c.get("/api/marches/llm-status"),
        c.get("/api/health"),
        c.get("/api/marches/audit?role=admin_juridique&taille=200"),
    ]
    assert all(r.status_code != 500 for r in reponses)  # 503 = transcription unavailable, expected, [(r.status_code, r.text[:200]) for r in reponses]
    texte = " ".join(r.text + str(dict(r.headers)) for r in reponses) + caplog.text
    for secret in (CLE, PIN, "CANARI"):
        assert secret not in texte
    with sqlite3.connect(db_path()) as con:  # the whole audit database, every table
        for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            for ligne in con.execute(f'SELECT * FROM "{t}"'):
                assert "CANARI" not in str(ligne), t


def test_cle_refusee_ne_donne_pas_500(faux_groq):
    llm = llm_mod.client(None)
    with pytest.raises(llm_mod.LLMIndisponible) as e:  # no Ollama in the test: the message names no secret
        llm.complete(messages=[{"role": "user", "content": "x"}], max_tokens=5)
    assert "CANARI" not in str(e.value)
    assert llm.journal[0]["erreur"] == "401" and "CANARI" not in str(llm.journal)


def test_le_code_n_ecrit_aucune_cle_dans_un_journal():
    """Static guard: no print / logging call near the key variables of the LLM and admin modules."""
    import re
    from pathlib import Path
    for f in ("llm.py", "api.py", "agent.py", "audit.py"):
        src = (Path(api.__file__).parent / f).read_text(encoding="utf-8")
        for m in re.finditer(r"(print|logging\.\w+|logger\.\w+)\(([^)]*)\)", src):
            assert not re.search(r"api_key|_valeur|ADMIN_PIN|x_admin_pin|\bpin\b", m.group(2)), (f, m.group(0))


# ---------------------------------------------------------------- /health
def test_health_sans_donnee_sensible(monkeypatch):
    monkeypatch.setattr(main_mod, "OLLAMA", {"t": 10 ** 12, "ok": True})  # cache: no network from the test
    r = c.get("/api/health").json()
    assert r["status"] == "ok" and r["version"] and r["commit"]
    assert r["llm"] == {"actif": False, "provider": None, "modele": None, "usage": None}  # AFI_LLM=off
    assert r["confidentiel_disponible"] is False  # no LLM at all in deterministic mode
    assert r["base"]["chargee"] is True and r["base"]["ingeree_le"][:4].isdigit()
    assert set(r) == {"status", "version", "commit", "llm", "confidentiel_disponible", "base"}


def test_health_moteur_actif_et_confidentiel(faux_groq, monkeypatch):
    monkeypatch.setattr(main_mod, "OLLAMA", {"t": 10 ** 12, "ok": True})
    r = c.get("/api/health")
    j = r.json()
    assert j["llm"]["actif"] and j["llm"]["provider"] == "groq" and j["llm"]["modele"] and j["confidentiel_disponible"] is True
    assert "CANARI" not in r.text
    monkeypatch.setattr(main_mod, "OLLAMA", {"t": 10 ** 12, "ok": False})
    assert c.get("/api/health").json()["confidentiel_disponible"] is False


def test_health_base_absente(monkeypatch, tmp_path):
    monkeypatch.setenv("AFI_DB", str(tmp_path / "absente.db"))
    assert c.get("/api/health").json()["base"] == {"chargee": False, "ingeree_le": None}


# ---------------------------------------------------------------- X-Forwarded-For: trusted proxies only
def _scope(pair, xff=()):
    return {"client": (pair, 5000), "headers": [(b"x-forwarded-for", x.encode()) for x in xff]}


def test_ip_sans_en_tete_ou_sans_confiance(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "true")
    monkeypatch.delenv("TRUSTED_PROXIES", raising=False)  # default: 127.0.0.1
    assert Securite._ip(_scope("127.0.0.1")) == "127.0.0.1"  # no header: the peer
    assert Securite._ip({"headers": []}) == "inconnue"
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "false")
    assert Securite._ip(_scope("127.0.0.1", ["203.0.113.7"])) == "127.0.0.1"  # trust switched off: header ignored


def test_ip_via_proxy_de_confiance(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "true")
    monkeypatch.delenv("TRUSTED_PROXIES", raising=False)
    assert Securite._ip(_scope("127.0.0.1", ["203.0.113.7"])) == "203.0.113.7"
    # hops added by the client on the left are never used: the rightmost non-trusted hop is what our proxy saw
    assert Securite._ip(_scope("127.0.0.1", ["1.1.1.1, 2.2.2.2, 203.0.113.7"])) == "203.0.113.7"
    assert Securite._ip(_scope("127.0.0.1", ["1.1.1.1", "203.0.113.7"])) == "203.0.113.7"  # several header lines
    monkeypatch.setenv("TRUSTED_PROXIES", "127.0.0.1, 10.0.0.0/8")
    assert Securite._ip(_scope("10.1.2.3", ["203.0.113.7, 10.9.9.9, 127.0.0.1"])) == "203.0.113.7"  # chain of our proxies
    assert Securite._ip(_scope("127.0.0.1", ["127.0.0.1"])) == "127.0.0.1"  # every hop is ours: leftmost


def test_ip_en_tete_forge_par_un_client_direct(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "true")
    monkeypatch.delenv("TRUSTED_PROXIES", raising=False)
    # a client that is not our proxy cannot choose its address, whatever it writes
    assert Securite._ip(_scope("198.51.100.4", ["9.9.9.9"])) == "198.51.100.4"
    assert Securite._ip(_scope("198.51.100.4", ["127.0.0.1"])) == "198.51.100.4"
    assert Securite._ip(_scope("::1", ["9.9.9.9"])) == "::1"  # only 127.0.0.1 by default


def test_limite_ignore_l_en_tete_d_un_client_non_fiable(debit, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "true")
    monkeypatch.setenv("TRUSTED_PROXIES", "127.0.0.1")  # the test client ("testclient") is not a trusted proxy
    m = mini()
    codes = [m.post(PREFIXE + "/chat", content=b"{}", headers={"X-Forwarded-For": f"203.0.113.{n}"}).status_code
             for n in range(4)]
    assert codes == [200, 200, 200, 429]  # a new forged address each time buys no fresh quota


def test_message_trop_long_422_et_compte_dans_la_limite(debit, monkeypatch):
    """A chat message over 4 000 characters is a validation error (422), not a 413 (the body is under 512 KB); the limiter
    counts every request, 422 included (wanted: invalid requests must not be a free way to hammer the API)."""
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "true")
    monkeypatch.setenv("TRUSTED_PROXIES", "testclient")
    h = {"X-Forwarded-For": uuid.uuid4().hex[:8]}
    trop_long = {"message": "x" * 4001}
    codes = [c.post(PREFIXE + "/chat", json=trop_long, headers=h).status_code for _ in range(4)]
    assert codes == [422, 422, 422, 429]
