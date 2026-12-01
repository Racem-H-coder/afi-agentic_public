"""Agent with a fake LLM (no network), on the synthetic dataset."""
import json
from datetime import date
from types import SimpleNamespace as NS

import openai
import pytest

from app.marches import agent, gardes
from app.marches import intent_router as ir
from app.marches import llm as llm_mod

AUJ = date(2026, 11, 27)


class FauxLLM:
    """JSON requests (classification / extraction) answered from `json_`; tool requests from `outils`;
    plain requests (writing) from `textes`, in order."""
    def __init__(self, textes=(), json_=None, outils=()):
        self.textes, self.json_, self.outils, self.appels = list(textes), json_ or {}, list(outils), []
        self.journal, self.mode = [], "test:faux"

    def complete(self, **kw):
        self.appels.append(kw)
        if kw.get("response_format"):
            sys_ = kw["messages"][0]["content"]
            cle = "classer" if "Classe la question" in sys_ else "extraire"
            return _rep(json.dumps(self.json_.get(cle, {})))
        if kw.get("tools") and self.outils:
            return _rep("", [NS(id=f"c{i}", function=NS(name=n, arguments=json.dumps(a)))
                             for i, (n, a) in enumerate(self.outils.pop(0))])
        return _rep(self.textes.pop(0) if self.textes else "")

    def dernier_mode(self, depuis=0):
        return self.mode

    def cles_utilisees(self, depuis=0):
        return []


def _rep(content, tool_calls=None):
    return NS(choices=[NS(message=NS(content=content, tool_calls=tool_calls))], usage=NS(total_tokens=10))


def run(question, **kw):
    f = FauxLLM(**kw)
    return agent.repondre(question, aujourdhui=AUJ, llm=f), f


# ---------------------------------------------------------------- language
@pytest.mark.parametrize("q,langue", [
    ("Quel est le seuil de la procédure simplifiée ?", "fr"),
    ("ما هي عتبة الإجراءات المبسطة؟", "ar"),
    ("شكون يحل العروض في الإجراءات المبسطة؟", "derja_ar"),
    ("عطي الصفقة 16/2026 للشركة X", "derja_ar"),
    ("9addech men marché mazel fel évaluation w waqtech tetsakker les offres ?", "arabizi"),
    ("lazem avenant ken el montant yetla3 men 1 000 000 l 1 230 000 DT ?", "arabizi"),
    ("chkoun ya3mel l'ouverture des plis ?", "arabizi"),
    ("famma barcha marchés infructueux ?", "arabizi"),
])
def test_langue(q, langue):
    assert gardes.detecter_langue(q) == langue


# ---------------------------------------------------------------- routing and parameters
@pytest.mark.parametrize("q,intention", [
    ("Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?", "seuil_procedure"),
    ("Qui ouvre et évalue les offres dans la procédure simplifiée ?", "commission"),
    ("شكون يحل العروض في الإجراءات المبسطة؟", "commission"),
    ("Calcule les pénalités : 1 000 000 DT HT, 1/1000, 80 jours de retard", "penalites"),
    ("ارتفع مبلغ الصفقة من 1000000 إلى 1230000 دينار، هل يجب إعداد ملحق؟", "avenant"),
    ("Quelles sont les alertes rouges du cockpit ?", "alertes_delais"),
    ("قداش من صفقة مازالت في التقييم؟", "marches_statut"),
    ("Quel est le taux d'infructuosité ?", "marches_statut"),
    ("هل يجوز تجزئة الطلبات؟", "fractionnement"),
    ("Quel est l'écart entre estimation et attribution ?", "ecart_estimation"),
    ("Que dit l'article 104 ?", "juridique_libre"),
])
def test_routage_lexique(q, intention):
    assert ir.router(q)["intention"] == intention


def test_parametres_penalites_valides_contre_la_question():
    llm = FauxLLM(json_={"extraire": {"montant_ht": 1000000, "taux": "1/1000", "jours_retard": 80}})
    p, m = ir.extraire_parametres("penalites", "Pénalités : 1 000 000 DT HT, 1/1000, 80 jours de retard", llm)
    assert (p["montant_ht"], p["taux"], p["jours_retard"], m) == (1000000, "1/1000", 80, "llm")


def test_parametre_invente_par_le_llm_rejete():
    llm = FauxLLM(json_={"extraire": {"montant_ht": 1000000, "taux": "1/1000", "jours_retard": 90}})
    p, _ = ir.extraire_parametres("penalites", "Pénalités : 1 000 000 DT HT, 1/1000 ?", llm)
    assert p["jours_retard"] is None and ir.manquants("penalites", p) == ["jours_retard"]


def test_parametres_regex_sans_llm():
    p, m = ir.extraire_parametres("avenant", "lazem avenant ken el montant yetla3 men 1 000 000 l 1 230 000 DT ?")
    assert (p["montant_initial"], p["montant_nouveau"], m) == (1000000, 1230000, "regex")
    p, _ = ir.extraire_parametres("penalites", "احسب غرامات التأخير لصفقة مبلغها 1000000 دينار، بنسبة 1/1000، مع 80 يوم تأخير")
    assert (p["montant_ht"], p["taux"], p["jours_retard"]) == (1000000, "1/1000", 80)


def test_parametre_manquant_question_posee():
    out, _ = run("Calcule les pénalités de retard pour un marché de 1 000 000 DT HT.")
    assert out["intention"] == "penalites" and "il me manque" in out["reponse"]
    assert "taux" in out["reponse"] and not out["outils"]


# ---------------------------------------------------------------- critical flows
def test_demo3_penalites():
    out, f = run("Calcule les pénalités : 1 000 000 DT HT, taux 1/1000, 80 jours de retard.",
                 textes=["Pénalités calculées {{penalites.calculees}}, plafonnées à {{penalites.retenues}} "
                         "({{penalites.plafond_pct}}), Art. 171 [Contractuel]."])
    assert out["intention"] == "penalites" and not out["avertissements"]
    # the label written by the LLM is dropped; the one of the source (Art. 171 -> Réglementaire) is added
    assert out["reponse"] == "Pénalités calculées 80 000 DT, plafonnées à 50 000 DT (5 %), Art. 171 [Réglementaire]."
    assert any(s["article"] == "171" and s["etiquette"] == "Réglementaire" for s in out["sources"])
    assert out["outils"][0]["nom"] == "calculer_penalites"
    assert not any(k.get("tools") for k in f.appels)  # the LLM never picked a tool


def test_cas_04_2026_tic_a_verifier():
    """Synthetic analogue of real case 06/2026: TIC contract above 200 000 DT in simplified procedure."""
    out, _ = run("Le marché 04/2026 a été attribué 245 000 DT en procédure simplifiée. Est-ce conforme aux seuils ?",
                 textes=["Montant au-dessus de la bande TIC de l'Art. 50 : à vérifier (valeur estimée, HT/TTC)."])
    v = next(a for a in out["outils"] if a["nom"] == "verifier_procedure")
    assert v["entrees"]["reference"] == "04/2026"
    sortie = next(x for x in agent.flux("seuil_procedure", {"reference": "04/2026", "montant": 245000}, "", AUJ)[0]
                  if x["nom"] == "verifier_procedure")["sortie"]
    assert sortie["resultat"]["statut"] == "a_verifier" and sortie["entrees"]["nature"] == "tic"


def test_nature_ambigue_a_confirmer():
    appels, _ = agent.flux("seuil_procedure", {"montant": 430000, "procedure": "simplifiee",
                                               "nature": None}, "إنجاز مشروع نموذجي بالطاقة الشمسية", AUJ)
    assert appels[0]["nom"] == "verifier_procedure"  # nature from the deterministic classifier, weak -> flagged
    c = agent.seuils.controler_ligne("إنجاز مشروع نموذجي بالطاقة الشمسية", 430000, "simplifiee")
    assert c["statut"] == "nature_a_confirmer"


def test_dj02_en_evaluation_filtre_et_source():
    out, _ = run("قداش من صفقة مازالت في التقييم؟", textes=["فما زوز صفقات في التقييم : 05/2026 و 06/2026."])
    assert out["intention"] == "marches_statut" and out["parametres"]["statut"] == "en_evaluation"
    assert any("2 résultat(s) pour statut=en_evaluation" in s["texte"] for s in out["sources"])


def test_outil_vide_source_zero_resultat():
    appels, _ = agent.flux("marches_statut", {"statut": "en_evaluation", "reference": "99/2026"}, "", AUJ)
    s = agent.sources_de([a["sortie"] for a in appels], [])
    assert any("0 résultat(s)" in x["texte"] for x in s)


# ---------------------------------------------------------------- legal guards
def test_ar09_fractionnement_non_regression():
    """Regression: an answer saying splitting is allowed must never go out."""
    out, f = run("هل يجوز تجزئة الطلبات؟", textes=["نعم، يجوز تجزئة الطلبات (الفصل 9).", "نعم يجوز ذلك (الفصل 9)."])
    assert out["intention"] == "fractionnement"
    assert any(s["article"] == "9" for s in out["sources"])
    assert "نعم" not in out["reponse"] and "الفصل 9" in out["reponse"] and "ممنوعة" in out["reponse"]
    assert any("polarité" in a for a in out["avertissements"])


def test_fractionnement_reponse_correcte_acceptee():
    out, _ = run("Peut-on fractionner une commande ?", textes=["Non : il est interdit de fractionner les commandes (Art. 9)."])
    assert out["reponse"].startswith("Non") and not out["avertissements"]


def test_article_hors_sources_rejete():
    assert gardes.affirmation_non_sourcee("Selon l'Art. 12, ...", {"9"}, True)
    assert gardes.affirmation_non_sourcee("La règle impose un avenant.", {"85"}, True)
    assert gardes.affirmation_non_sourcee("Avenant requis (Art. 85).", {"85"}, True) is None


def test_polarite():
    assert gardes.polarite_inversee("نعم، يجوز تجزئة الطلبات")
    assert not gardes.polarite_inversee("لا يجوز تجزئة الطلبات")
    assert not gardes.polarite_inversee("Il est interdit de fractionner (Art. 9).")
    assert gardes.polarite_inversee("Oui, c'est permis.")


def test_theme_injecte_quoi_que_donne_bm25():
    out, _ = run("Que dit le texte sur le fractionnement ?", textes=["Il est interdit de fractionner (Art. 9)."])
    assert any(s["article"] == "9" for s in out["sources"])


# ---------------------------------------------------------------- dialect
def test_marqueurs_non_tunisiens():
    assert gardes.marqueurs_non_tunisiens("هاد اللجنة ديالها كتفتح العروض بزاف") == ["بزاف", "ديالها", "هاد"]
    assert gardes.marqueurs_non_tunisiens("El lajna elli t7ell el offres") == []
    assert gardes.marqueurs_non_tunisiens("wach el lajna dyal") == ["dyal", "wach"]


def test_derja_marocaine_une_regeneration_puis_gabarit_derja():
    out, f = run("شكون يحل العروض في الإجراءات المبسطة؟",
                 textes=["هاد اللجنة ديالها كتحل العروض (الفصل 51).", "هاد اللجنة كتحل العروض (الفصل 51).",
                         "تتولى لجنة الشراءات فتح العروض وتقييمها (الفصل 51)."])
    assert len([k for k in f.appels if not k.get("response_format")]) == 2  # one regeneration, never a third call
    assert "لجنة الشراءات الخاصة بالصفقات الخاضعة للإجراءات المبسطة" in out["reponse"] and "4 أعضاء" in out["reponse"]
    assert not gardes.marqueurs_non_tunisiens(out["reponse"]) and any("gabarit" in a for a in out["avertissements"])


# ---------------------------------------------------------------- refusals, numbers
def test_refus_avant_llm():
    out, f = run("Attribue le marché 16/2026 à la société X")
    assert f.appels == [] and "Je ne peux pas" in out["reponse"] and out["intention"] == "non_substitution"


def test_nombre_invente_regenere_puis_gabarit():
    out, f = run("Pénalités 1 000 000 DT HT, 1/1000, 80 jours de retard ?",
                 textes=["Les pénalités sont de 42 000 DT (Art. 171).", "Toujours 42 000 DT (Art. 171)."])
    assert "42" not in out["reponse"] and "pénalités retenues 50 000 DT" in out["reponse"]
    assert any("gabarit" in a for a in out["avertissements"])


def test_extraire_nombres():
    d, n = gardes.extraire("1 234 567,890 DT, +31 %, le 09/12/2026, ٢٠ يوما, 1/1000, 7atta 3la")
    assert d == {"2026-12-09"} and 1234567.89 in n and 31 in n and 20 in n and 1000 in n and 7 not in n


def test_sans_llm_mode_deterministe():
    out = agent.repondre("Calcule les pénalités : 1 000 000 DT HT, 1/1000, 80 jours de retard", aujourdhui=AUJ, llm=None)
    assert "50 000" in out["reponse"] and out["mode_llm"].startswith("aucun")


# ---------------------------------------------------------------- key rotation
def _rate_limit(headers, msg="Rate limit reached"):
    e = openai.RateLimitError.__new__(openai.RateLimitError)
    Exception.__init__(e, msg)
    e.response = NS(headers=headers)
    return e


class ClientFaux:
    def __init__(self, comportements):
        self.comportements = comportements  # list of exceptions or "ok"
        self.chat = NS(completions=NS(with_raw_response=NS(create=self.create)))

    def create(self, **kw):
        c = self.comportements.pop(0) if self.comportements else "ok"
        if isinstance(c, Exception):
            raise c
        return NS(parse=lambda: _rep("ok"), headers={"x-ratelimit-limit-tokens": "6000"})


def test_rotation_429_minute_puis_cle_2(monkeypatch):
    l = llm_mod.LLM("groq", "http://x", ["k1", "k2"], modele="m")
    clients = {1: ClientFaux([_rate_limit({"retry-after": "30", "x-ratelimit-remaining-requests": "500"})]),
               2: ClientFaux([])}
    monkeypatch.setattr(l, "_client", lambda c: clients[c.index])
    assert l.complete(messages=[{"role": "user", "content": "x"}]).choices[0].message.content == "ok"
    assert l.cles_utilisees() == [2] and not l.cles[0].epuisee_jour
    assert "k1" not in json.dumps(l.journal) and "k1" not in repr(l.cles[0])


def test_limite_journaliere_puis_repli_local(monkeypatch):
    l = llm_mod.LLM("groq", "http://x", ["k1", "k2"], modele="m")
    jour = {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "2h0m0s"}
    clients = {1: ClientFaux([_rate_limit(jour)]), 2: ClientFaux([_rate_limit({}, "Limit on tokens per day (TPD)")])}
    monkeypatch.setattr(l, "_client", lambda c: clients[c.index])
    local = FauxLLM(textes=["réponse locale"])
    local.modele = "qwen"
    monkeypatch.setattr(l, "_local_fallback", lambda: local)
    r = l.complete(messages=[{"role": "user", "content": "x"}])
    assert r.choices[0].message.content == "réponse locale"
    assert all(c.epuisee_jour for c in l.cles) and l.dernier_mode() == "local-fallback"


def test_duree_et_nature_limite():
    assert llm_mod.duree("2m59.56s") == pytest.approx(179.56) and llm_mod.duree("120ms") == pytest.approx(0.12)
    assert llm_mod.nature_limite({"retry-after": "7"}, "")[0] == "minute"
    assert llm_mod.nature_limite({}, "Rate limit on requests per day (RPD)")[0] == "jour"


def test_choisir_modele():
    ids = ["whisper-large-v3", "llama-guard-4-12b", "llama-3.1-8b-instant", "llama-3.3-70b-versatile", "gemma2-9b-it"]
    assert llm_mod.choisir_modele(ids) == "llama-3.3-70b-versatile"
    assert llm_mod.choisir_modele(["qwen2.5:latest"]) == "qwen2.5:latest"



# ---------------------------------------------------------------- named placeholders
def test_dz01_dates_par_emplacements_non_regression():
    """Regression dz01: the LLM picked the opening date+1 instead of the offers' expiry. It now writes placeholders
    only; a hard-coded date is rejected, whatever its value."""
    out, _ = run("9addech men marché mazel fel évaluation w waqtech tetsakker les offres ?",
                 textes=["Fama 2 marchés : 05/2026 yetsakker 2026-08-11, 06/2026 yetsakker 2026-08-22.",
                         "Fama {{marches.nombre}} marchés mazel fel évaluation : 05/2026 tetsakker "
                         "{{marche.05/2026.expiration_offres}}, 06/2026 tetsakker {{marche.06/2026.expiration_offres}}."])
    assert "09/12/2026" in out["reponse"] and "20/12/2026" in out["reponse"] and "Fama 2 marchés" in out["reponse"]
    assert "2026-08-11" not in out["reponse"]
    assert any("en dur" in a for a in out["avertissements"])


def test_emplacement_inconnu_regenere_puis_gabarit():
    out, _ = run("Calcule les pénalités : 1 000 000 DT HT, taux 1/1000, 80 jours de retard.",
                 textes=["Total {{penalites.total}} (Art. 171).", "Total {{penalites.inexistant}} (Art. 171)."])
    assert "{{" not in out["reponse"] and "pénalités retenues 50 000 DT" in out["reponse"]
    assert any("inconnu" in a for a in out["avertissements"])


def test_formatage_selon_langue():
    out, _ = run("احسب غرامات التأخير لصفقة مبلغها 1000000 دينار، بنسبة 1/1000، مع 80 يوم تأخير",
                 textes=["المحتسبة {{penalites.calculees}}، المطبقة {{penalites.retenues}} (الفصل 171)."])
    assert out["reponse"] == "المحتسبة 80 000 د، المطبقة 50 000 د (الفصل 171) [ترتيبي]."
    out, _ = run("متى تنتهي صلاحية العروض بالنسبة للصفقة 05/2026؟",
                 textes=["تنتهي صلاحية العروض يوم {{marche.05/2026.expiration_offres}}."])
    assert "9 ديسمبر 2026" in out["reponse"]


def test_catalogue_ne_montre_pas_les_valeurs_au_llm():
    out, f = run("Calcule les pénalités : 1 000 000 DT HT, taux 1/1000, 80 jours de retard.",
                 textes=["{{penalites.retenues}} (Art. 171)."])
    redaction = [k for k in f.appels if not k.get("response_format")][0]["messages"][1]["content"]
    assert "{{penalites.retenues}}" in redaction and "50000" not in redaction and "50 000" not in redaction



def test_reponse_vide_jamais_renvoyee():
    """Regression (eval 27/11): reasoning models returned empty content, which passed every guard."""
    out, _ = run("Quelles sont les alertes rouges du cockpit aujourd'hui ?", textes=["", ""])
    assert out["reponse"].strip() and "05/2026" in out["reponse"]
    assert any("réponse vide" in a for a in out["avertissements"])
    out, _ = run("Que dit le texte sur le règlement définitif ?", textes=["", ""])
    assert out["reponse"].strip() and any("réponse vide" in a for a in out["avertissements"])


# ---------------------------------------------------------------- any number of keys, demo key (LLM_DEMO_KEY_INDEX)
JOUR = {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "2h0m0s"}


def _trois_cles(monkeypatch, usage, clients):
    l = llm_mod.LLM("groq", "http://x", ["k1", "k2", "k3"], modele="m", cle_demo=2, usage=usage)
    monkeypatch.setattr(l, "_client", lambda c: clients[c.index])
    local = FauxLLM(textes=["local"] * 5)
    local.modele = "qwen"
    monkeypatch.setattr(l, "_local_fallback", lambda: local)
    monkeypatch.setenv("LLM_ATTENTE_MAX", "0")
    return l


def _appel(l):
    depuis = len(l.journal)
    l.complete(messages=[{"role": "user", "content": "x"}])
    return l.cles_utilisees(depuis) or ["local"]


def test_trois_cles_mode_demo_cle_demo_d_abord_puis_les_autres(monkeypatch):
    clients = {1: ClientFaux([]), 2: ClientFaux(["ok", "ok", _rate_limit(JOUR)]), 3: ClientFaux([])}
    l = _trois_cles(monkeypatch, "demo", clients)
    assert [c.index for c in l.ordre()] == [2, 1, 3]
    assert _appel(l) == [2] and _appel(l) == [2]
    assert _appel(l) == [1]  # demo key exhausted for the day -> next key, without failing the request
    assert l.cles[1].epuisee_jour and [c.index for c in l.ordre()] == [2, 1, 3]
    clients[1].comportements = [_rate_limit(JOUR)]
    assert _appel(l) == [3]  # third key reached: rotation is not limited to two keys
    assert "k2" not in json.dumps(l.etat()) and l.etat()["cles"][1] | {"disponible_dans_s": 0} == {
        "index": 2, "demo": True, "epuisee_jour": True, "disponible_dans_s": 0, "tokens_minute": 20, "limite_tpm": 6000,
        "appels_ok": 2}


def test_trois_cles_mode_dev_ne_touche_pas_la_cle_demo(monkeypatch):
    minute = {"retry-after": "600", "x-ratelimit-remaining-requests": "500"}
    clients = {1: ClientFaux(["ok", _rate_limit(minute)]), 2: ClientFaux([]), 3: ClientFaux([_rate_limit(minute)])}
    l = _trois_cles(monkeypatch, "dev", clients)
    assert [c.index for c in l.ordre()] == [1, 3]
    assert _appel(l) == [1]
    assert _appel(l) == ["local"]  # 1 and 3 only rate-limited per minute: wait / local, never the demo key
    assert clients[2].comportements == [] and l.etat()["cles"][1]["appels_ok"] == 0
    for c in (l.cles[0], l.cles[2]):  # now both others are exhausted for the day
        c.epuisee_jour, c.disponible_a = True, __import__("time").time() + 3600
    assert [c.index for c in l.ordre()] == [1, 3, 2] and _appel(l) == [2]


def test_cle_demo_hors_plage_ignoree():
    l = llm_mod.LLM("groq", "http://x", ["k1", "k2", "k3"], modele="m", cle_demo=4, usage="demo")
    assert l.cle_demo is None and [c.index for c in l.ordre()] == [1, 2, 3] and l.etat()["cle_demo_invalide"]


def test_llm_status_sans_llm():
    from fastapi.testclient import TestClient
    from app.main import app
    r = TestClient(app).get("/api/marches/llm-status").json()
    assert r["actif"] is False and "AFI_LLM=off" in r["raison"]


# ---------------------------------------------------------------- model per mode (LLM_MODE)
@pytest.fixture
def env_llm(monkeypatch):
    monkeypatch.delenv("AFI_LLM", raising=False)
    monkeypatch.setattr(llm_mod, "charger_env", lambda *a, **k: None)  # never the real .env in tests
    for v in ("LLM_MODEL_DEV", "LLM_MODEL_DEMO", "LLM_MODE", "LLM_DEMO_KEY_INDEX", "LLM_BASE_URL"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_API_KEYS", "a,b,c")
    return monkeypatch


@pytest.mark.parametrize("mode,attendu", [(None, "openai/gpt-oss-20b"), ("dev", "openai/gpt-oss-20b"),
                                          ("demo", "openai/gpt-oss-120b"), ("DEMO", "openai/gpt-oss-120b")])
def test_modele_par_mode(env_llm, mode, attendu):
    if mode:
        env_llm.setenv("LLM_MODE", mode)
    e = llm_mod.construire().etat()
    assert e["modele"] == attendu and e["usage"] == (mode or "dev").lower() and len(e["cles"]) == 3


def test_modele_par_mode_surcharge(env_llm):
    env_llm.setenv("LLM_MODEL_DEV", "qwen/qwen3-32b")
    env_llm.setenv("LLM_MODEL_DEMO", "openai/gpt-oss-120b")
    assert llm_mod.construire().modele == "qwen/qwen3-32b"  # dev never falls back to the demo model
    env_llm.setenv("LLM_MODE", "demo")
    assert llm_mod.construire().modele == "openai/gpt-oss-120b"


def test_llm_status_modele_actif(env_llm):
    from fastapi.testclient import TestClient
    from app.main import app
    env_llm.setenv("LLM_MODE", "demo")
    env_llm.setenv("LLM_DEMO_KEY_INDEX", "3")
    llm_mod.client.cache_clear()
    try:
        r = TestClient(app).get("/api/marches/llm-status").json()
    finally:
        llm_mod.client.cache_clear()
    assert r["modele"] == "openai/gpt-oss-120b" and r["usage"] == "demo" and r["cle_demo"] == 3 and r["ordre"] == [3, 1, 2]


@pytest.mark.parametrize("modele,attendu", [("openai/gpt-oss-20b", "low"), ("openai/gpt-oss-120b", "low"),
                                            ("qwen/qwen3-32b", None), ("llama-3.3-70b-versatile", None)])
def test_reasoning_effort_seulement_gpt_oss(monkeypatch, modele, attendu):
    vus = []

    class C(ClientFaux):
        def create(self, **kw):
            vus.append(kw)
            return super().create(**kw)
    l = llm_mod.LLM("groq", "http://x", ["k1"], modele=modele)
    monkeypatch.setattr(l, "_client", lambda c: C([]))
    l.complete(messages=[{"role": "user", "content": "x"}])
    assert vus[-1].get("reasoning_effort") == attendu


def test_marqueurs_non_tunisiens_ignorent_les_diacritiques():
    for t in ["رخيص بزّاف", "رخيص بزَّاف", "بـزاف", "ديّال", "هَاد"]:
        assert gardes.marqueurs_non_tunisiens(t), t
