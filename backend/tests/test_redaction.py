"""Labels and units outside the LLM, expected-article correction, reasoning effort, quality templates."""
import re
from types import SimpleNamespace as NS

import pytest
import yaml

from app.marches import agent, emplacements, gabarits, gardes
from app.marches import llm as llm_mod
from tests.test_agent import AUJ, ClientFaux, run


# ---------------------------------------------------------------- 1. labels and units
def test_unite_apres_emplacement_supprimee():
    cat = {"m": {"valeur": 50000, "type": "montant"}, "p": {"valeur": 23, "type": "pct_signe"},
           "j": {"valeur": 80, "type": "jours"}, "n": {"valeur": 2, "type": "entier"}}
    t, _ = emplacements.remplir("{{m}} DT, {{p}} %, {{j}} jours de retard, {{n}} marchés", cat, "fr")
    assert t == "50 000 DT, +23 %, 80 jours de retard, 2 marchés"
    t, _ = emplacements.remplir("{{m}} دينار و{{j}} يوما", cat, "ar")
    assert t == "50 000 د و80 يوماً"
    assert emplacements.remplir("{{j}} يوماً", cat, "ar")[0] == "80 يوماً"  # unit written by the LLM: not doubled
    assert emplacements.formater(3, "jours", "ar") == "3 أيام" and emplacements.formater(1, "jours", "fr") == "1 jour"


@pytest.mark.parametrize("n,derja,arabe", [(1, "يوم واحد", "يوم واحد"), (2, "يومين", "يومين"), (3, "3 أيام", "3 أيام"),
                                           (10, "10 أيام", "10 أيام"), (11, "11 يوم", "11 يوماً"), (15, "15 يوم", "15 يوماً"),
                                           (99, "99 يوم", "99 يوماً"), (100, "100 يوم", "100 يوم"), (120, "120 يوم", "120 يوم")])
def test_accord_jours_derja_et_arabe_classique(n, derja, arabe):
    assert emplacements.formater(n, "jours", "derja_ar") == derja and emplacements.formater(n, "jours", "ar") == arabe


def test_etiquettes_en_dur_des_gabarits_conservees():
    """The LLM-label stripping applies to LLM text only: labels written in the templates survive."""
    for q, lg, labels in [("شكون يحل العروض في الإجراءات المبسطة؟", "derja_ar", ["[داخلي]", "[ترتيبي]"]),
                          ("نحب نعرف الغرامات: صفقة ب 1000000 دينار دون أداء، 1/1000 في النهار، 80 يوم تأخير", "derja_ar",
                           ["[تعاقدي]", "[داخلي]", "[ترتيبي]"]),
                          ("قداش من صفقة مازالت في التقييم؟", "derja_ar", ["[داخلي]"]),
                          ("ما هي الصفقات التي تمت مقارنة كلفتها التقديرية بالمبلغ المسند؟ الفارق بين التقدير والإسناد", "ar",
                           ["[استرشادي]"]),
                          ("Qui ouvre et évalue les offres dans la procédure simplifiée ?", "fr", ["[Interne AFI]"])]:
        out = agent.repondre(q, aujourdhui=AUJ, llm=None)
        assert out["langue"] == lg and all(x in out["reponse"] for x in labels), (q, out["reponse"])


def test_etiquettes_du_llm_supprimees_et_reprises_des_sources():
    sources = [{"texte": "Décret 2014-1039", "article": "51", "etiquette": "Réglementaire"}]
    t = emplacements.finaliser("Commission d'achats (Art. 51) [رéglementaire] (Interne AFI), 3 DT DT.", sources, "fr")
    assert t == "Commission d'achats (Art. 51) [Réglementaire], 3 DT."
    assert emplacements.finaliser("اللجنة (الفصل 51) [Réglementaire].", sources, "ar") == "اللجنة (الفصل 51) [ترتيبي]."


def test_chat_unite_doublee_et_etiquette_inventee():
    out, _ = run("Calcule les pénalités : 1 000 000 DT HT, taux 1/1000, 80 jours de retard.",
                 textes=["Calculées {{penalites.calculees}} DT, retenues : {{penalites.retenues}} DT pour "
                         "{{penalites.jours_retard}} jours (Art. 171) [Indicatif]."])
    assert out["reponse"] == "Calculées 80 000 DT, retenues : 50 000 DT pour 80 jours (Art. 171) [Réglementaire]."


# ---------------------------------------------------------------- 2. expected article
def test_dj05_article_71_remplace_par_72_non_regression():
    """Regression dj05 (eval 27/11): the control commission's 20-day opinion is Art. 72, the LLM cited Art. 71
    (present in the sources through a search hit). Theme controle_avis -> Art. 72 expected -> replaced."""
    out, _ = run("قداش عندها لجنة المراقبة باش تعطي رأيها في تقرير التقييم؟",
                 outils=[[("lire_article", {"numero": "71", "langue": "ar"})]],
                 textes=["", "لجنة مراقبة الصفقات تعطي رأيها في أجل أقصاه 20 يوما (الفصل 71)."])
    assert out["intention"] == "juridique_libre"
    assert "الفصل 72" in out["reponse"] and "71" not in out["reponse"]
    assert any("Art. 71 → Art. 72" in a for a in out["avertissements"])


def test_article_de_l_outil_conserve():
    """Art. 72 / 163 come from the appel d'offres organs of the tool: kept, not 'corrected' to 58."""
    att = agent.articles_attendus("commission", [], agent.flux("commission", {"procedure": "appel_offres"}, "", AUJ)[0], "")
    assert {"58", "72", "163", "63", "71"} <= att
    assert gardes.corriger_articles("Avis (Art. 72), CA (Art. 163).", att) == ("Avis (Art. 72), CA (Art. 163).", [])
    assert gardes.corriger_articles("Art. 12", {"9"}) == ("Art. 9", ["Art. 12 → Art. 9"])


@pytest.mark.parametrize("q,brouillon,bon,faux", [
    # fr07 / dz02 / dj01 (eval 27/11): the simplified-procedure commission is Art. 51; 63 and 58 came from themes
    ("Qui ouvre et évalue les offres dans la procédure simplifiée ?",
     "La Commission d'achats spécifique ({{commission.membres_min_commission_achats}} membres au moins) ouvre et évalue "
     "les offres (Art. 63).", "Art. 51", "63"),
    ("chkoun y7ell w y9ayyem les offres fel procédure simplifiée ?",
     "Lajnet el chira2at (Art. 58) t7ell w t9ayyem el offres, fiha {{commission.membres_min_commission_achats}} a3dha.",
     "Art. 51", "58"),
    ("شكون يحل العروض في الإجراءات المبسطة؟",
     "لجنة الشراءات الخاصة بالإجراءات المبسطة (الفصل 58) هي اللي تحل العروض، فيها {{commission.membres_min_commission_achats}}.",
     "الفصل 51", "58"),
])
def test_commission_simplifiee_article_51_non_regression(q, brouillon, bon, faux):
    out, _ = run(q, textes=[brouillon])
    assert out["intention"] == "commission" and bon in out["reponse"] and faux not in out["reponse"], out["reponse"]
    assert any("→ Art. 51" in a for a in out["avertissements"])
    assert {s.get("article") for s in out["sources"]} & {"58", "63"} == set()  # no theme articles in the sources


def test_commission_ouverture_appel_offres_garde_58():
    out, _ = run("Qui ouvre les offres dans un appel d'offres ?",
                 textes=["La Commission d'ouverture des offres est convoquée {{commission.convocation_jours_ouvrables}} "
                         "avant l'ouverture (Art. 58) ; avis de la commission de contrôle (Art. 72)."])
    assert out["parametres"].get("procedure") == "appel_offres"
    assert "(Art. 58) [Réglementaire]" in out["reponse"] and "Art. 72" in out["reponse"]
    assert not any("remplacé" in a for a in out["avertissements"])


def test_articles_cites_dans_le_texte_de_l_outil_sont_des_sources():
    """Art. 84 / 87 come from the avenant rule's own text: expected, and sourced (labelled), not replaced by 85."""
    out, _ = run("Le montant passe de 1 000 000 à 1 230 000 DT : faut-il un avenant ?",
                 textes=["Variation {{avenant.variation_pct}} : avis préalable (Art. 85) ; résiliation possible (Art. 84) ; "
                         "avenant écrit (Art. 87)."])
    assert "(Art. 84) [Réglementaire]" in out["reponse"] and "(Art. 87) [Réglementaire]" in out["reponse"]


@pytest.mark.parametrize("texte,valeurs", [
    ("ثلاثة أعضاء", [3]), ("الأربعة", [4]), ("وخمسة", [5]), ("تلاثة و ربعة", [3, 4]), ("زوز", [2]), ("اثنين", [2]),
    ("خمسة وعشرين يوما", [25]), ("ثلاثة عشر", [13]), ("أحد عشر عضوا", [11]), ("عشرين", [20]), ("ستة", [6]),
    ("trois membres", [3]), ("dix-sept jours", [17]), ("quatre-vingt-dix", [90]), ("vingt et un", [21]),
    ("soixante-dix", [70]), ("thletha w arb3a", [3, 4]),
    ("une commission", []), ("ما فما حتى واحد", []), ("Art. 51", []),
])
def test_nombres_en_lettres(texte, valeurs):
    assert [v for _, v in gardes.nombres_en_lettres(texte)] == valeurs


def test_dj01_nombre_en_lettres_bloque_non_regression():
    """Regression dj01 (eval 27/11, real data): « ثلاثة أعضاء » instead of 4 passed the 'no hard-coded figure' guard."""
    faux = "لجنة الشراءات الخاصة بالإجراءات المبسطة (الفصل 51) هي اللي تحل العروض، فيها ثلاثة أعضاء."
    out, _ = run("شكون يحل العروض في الإجراءات المبسطة؟", textes=[faux, faux])
    assert "ثلاثة أعضاء" not in out["reponse"] and "4 أعضاء" in out["reponse"]
    assert any("ثلاثه (3)" in a and "régénération" in a for a in out["avertissements"])
    assert any("réponse-gabarit" in a for a in out["avertissements"])


def test_nombre_en_lettres_question_libre_verifie_contre_les_sorties():
    q, outils = "قداش عندها لجنة المراقبة باش تعطي رأيها في تقرير التقييم؟", [[("lire_article", {"numero": "72", "langue": "ar"})]]
    out, _ = run(q, outils=list(outils), textes=["", "تبدي اللجنة رأيها في أجل أقصاه عشرين يوما (الفصل 72)."])
    assert "عشرين" in out["reponse"] and not any("régénération" in a for a in out["avertissements"])  # 20 is in Art. 72
    out, _ = run(q, outils=list(outils), textes=["", "تبدي اللجنة رأيها في أجل أقصاه ثلاثين يوما (الفصل 72).", "x"])
    assert any("nombres absents" in a and "30" in a for a in out["avertissements"])


def test_question_libre_sans_theme_non_corrigee():
    assert agent.articles_attendus("juridique_libre", [], [], "Que dit le texte ?") is None


# ---------------------------------------------------------------- 3. reasoning effort, one regeneration
def test_reasoning_effort_low_pour_gpt_oss(monkeypatch):
    vus = []

    class C(ClientFaux):
        def create(self, **kw):
            vus.append(kw)
            return super().create(**kw)
    for modele, attendu in (("openai/gpt-oss-120b", "low"), ("qwen/qwen3.8-27b", None)):
        l = llm_mod.LLM("groq", "http://x", ["k1"], modele=modele)
        monkeypatch.setattr(l, "_client", lambda c: C([]))
        l.complete(messages=[{"role": "user", "content": "x"}])
        assert vus[-1].get("reasoning_effort") == attendu


def test_une_seule_regeneration_puis_gabarit():
    out, f = run("Pénalités 1 000 000 DT HT, 1/1000, 80 jours de retard ?",
                 textes=["42 000 DT (Art. 171).", "Toujours 42 000 DT (Art. 171).", "jamais lu"])
    redactions = [k for k in f.appels if not k.get("response_format")]
    assert len(redactions) == 2 and f.textes == ["jamais lu"]
    assert sum("régénération" in a for a in out["avertissements"]) == 1


# ---------------------------------------------------------------- 4. quality templates
QUESTIONS = {
    "seuil_procedure": ("Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?", ["350 000"]),
    "commission": ("Qui ouvre et évalue les offres dans la procédure simplifiée ?", ["4 "]),
    "penalites": ("Calcule les pénalités : 1 000 000 DT HT, 1/1000, 80 jours de retard", ["80 000", "50 000"]),
    "avenant": ("Le montant passe de 1 000 000 à 1 230 000 DT : faut-il un avenant ?", ["+23 %", "20 %"]),
    "alertes_delais": ("Quelles sont les alertes rouges du cockpit ?", ["05/2026"]),
    "marches_statut": ("Combien de marchés en évaluation ?", ["05/2026", "06/2026"]),
    "ecart_estimation": ("Quel est l'écart entre estimation et attribution ?", []),
    "fractionnement": ("Peut-on fractionner les commandes ?", ["Art. 9"]),
}


@pytest.mark.parametrize("intention", QUESTIONS)
def test_gabarit_qualite_sans_llm(intention):
    q, attendus = QUESTIONS[intention]
    out = agent.repondre(q, aujourdhui=AUJ, llm=None)
    assert out["intention"] == intention and "{{" not in out["reponse"] and "Réponse établie" not in out["reponse"]
    assert all(a in out["reponse"] for a in attendus), out["reponse"]


def test_gabarit_seuil_anomalie_et_organe():
    t = agent.repondre(QUESTIONS["seuil_procedure"][0], aujourdhui=AUJ, llm=None)["reponse"]
    assert t.startswith("Anomalie") and "procédure simplifiée (Art. 50)" in t and "Commission d'achats" in t


@pytest.mark.parametrize("q", ["احسب غرامات التأخير لصفقة مبلغها 1000000 دينار، بنسبة 1/1000، مع 80 يوم تأخير",
                               "شكون يحل العروض في الإجراءات المبسطة؟", "قداش من صفقة مازالت في التقييم؟",
                               "9addech men marché mazel fel évaluation w waqtech tetsakker les offres ?"])
def test_gabarits_ar_derja_arabizi(q):
    out = agent.repondre(q, aujourdhui=AUJ, llm=None)
    assert "{{" not in out["reponse"] and "إجابة مبنية" not in out["reponse"] and not gardes.marqueurs_non_tunisiens(out["reponse"])


def _cles(x):
    return set(re.findall(r"\{\{([^{}]+)\}\}", yaml.safe_dump(x, allow_unicode=True)))


def test_gabarits_coherents_entre_langues():
    """Guard for hand rewrites (derja): same intents, no placeholder or fact unknown to the French file."""
    fr = gabarits.charger("fr")
    for lg in ("ar", "derja_ar"):
        t = gabarits.charger(lg)
        assert set(t) == set(fr) and set(t["libelles"]) == set(fr["libelles"])
        for intention in fr:
            if intention != "libelles":
                assert _cles(t[intention]) <= _cles(fr[intention]), (lg, intention, _cles(t[intention]) - _cles(fr[intention]))


def test_outil_invente_400_ne_plante_pas():
    """Live run 27/11: gpt-oss called 'leer_article'; Groq answered 400 and the chat crashed."""
    import openai
    from tests.test_agent import FauxLLM

    class F(FauxLLM):
        def complete(self, **kw):
            if kw.get("tools"):
                e = openai.BadRequestError.__new__(openai.BadRequestError)
                Exception.__init__(e, "Tool call validation failed: attempted to call tool 'leer_article'")
                raise e
            return super().complete(**kw)
    out = agent.repondre("قداش عندها لجنة المراقبة باش تعطي رأيها في تقرير التقييم؟", aujourdhui=AUJ,
                         llm=F(textes=["تبدي اللجنة رأيها في أجل أقصاه 20 يوما (الفصل 72)."]))
    assert "الفصل 72" in out["reponse"] and any("outil inexistant" in a for a in out["avertissements"])


# ---------------------------------------------------------------- 5. complete answers
PENALITES = {"fr": "Calcule les pénalités de retard : marché de 1 000 000 DT HT, taux 1/1000 par jour, 80 jours de retard.",
             "ar": "احسب غرامات التأخير لصفقة مبلغها 1000000 دينار دون اعتبار الأداء على القيمة المضافة، بنسبة 1/1000 عن كل يوم، مع 80 يوم تأخير.",
             "derja_ar": "نحب نعرف الغرامات: صفقة ب 1000000 دينار دون أداء، 1/1000 في النهار، 80 يوم تأخير"}


@pytest.mark.parametrize("langue", PENALITES)
def test_fr03_penalites_plafonnees_calcule_et_retenu(langue):
    """Regression fr03: when capped, the answer always gives the calculated (80 000) AND the retained (50 000) amount."""
    q = PENALITES[langue]
    t = agent.repondre(q, aujourdhui=AUJ, llm=None)["reponse"]  # quality template
    assert "80 000" in t and "50 000" in t, t
    seul = "{{penalites.retenues}} (Art. 171)." if langue == "fr" else "{{penalites.retenues}} (الفصل 171)."
    out, f = run(q, textes=[seul, seul])  # LLM omits the calculated amount twice -> template
    assert "80 000" in out["reponse"] and "50 000" in out["reponse"]
    assert any("{{penalites.calculees}}" in a for a in out["avertissements"])
    systeme = [k for k in f.appels if not k.get("response_format")][0]["messages"][0]["content"]
    assert "{{penalites.calculees}} ET le montant retenu" in systeme


def test_penalites_non_plafonnees_sans_consigne_ni_obligation():
    out, f = run("Calcule les pénalités : 1 000 000 DT HT, taux 1/1000, 30 jours de retard.",
                 textes=["Pénalités : {{penalites.retenues}} (Art. 171)."])
    assert out["reponse"].startswith("Pénalités : 30 000 DT") and not any("régénération" in a for a in out["avertissements"])
    assert "Pénalités plafonnées" not in [k for k in f.appels if not k.get("response_format")][0]["messages"][0]["content"]


def test_fr06_consigne_a_verifier_seulement_si_un_outil_le_dit():
    """fr06 (real data): 'à vérifier par l'acheteur' instead of the count. The « a_verifier » rule was in every prompt;
    it is now added only when a tool returns that status. Attributed markets no longer get 'days in evaluation'."""
    out, f = run("Combien de marchés sont attribués mais pas encore signés ?", textes=["{{marches.nombre}} marchés."])
    redaction = [k for k in f.appels if not k.get("response_format")][0]["messages"]
    assert "a_verifier" not in redaction[0]["content"] and out["reponse"].startswith("4 marchés")
    assert "jours_en_evaluation" not in redaction[1]["content"] and "statut=attribue_non_signe" in redaction[1]["content"]
    _, f = run("Le marché 06/2026 (TIC) en procédure simplifiée pour 239 829 DT : est-ce conforme ?", textes=["x", "y"])
    systemes = [k["messages"][0]["content"] for k in f.appels if not k.get("response_format")]
    assert systemes and "a_verifier" in systemes[0]  # status present in the tool output -> rule kept


def test_repli_local_sans_reasoning_effort(monkeypatch):
    """Keys exhausted -> Ollama: the gpt-oss-only reasoning_effort made qwen answer 400 'does not support thinking'."""
    vus = []
    l = llm_mod.LLM("groq", "http://x", ["k1"], modele="openai/gpt-oss-120b")
    l._local = NS(modele="qwen2.5:latest", complete=lambda **kw: vus.append(kw) or NS(usage=None))
    monkeypatch.setattr(l, "_choisir_cle", lambda e: None)
    monkeypatch.setenv("LLM_ATTENTE_MAX", "0")
    l.cles[0].epuisee_jour = True
    l.complete(messages=[{"role": "user", "content": "x"}])
    assert vus and "reasoning_effort" not in vus[0] and vus[0]["model"] == "qwen2.5:latest"


@pytest.mark.parametrize("q,attendu", [("أشغال قيمتها 350000 دينار بالأداءات", True), ("صفقة ب 1000000 دينار دون أداء", False),
                                       ("350 000 DT TTC", True), ("قيمتها 350000 دينار", None)])
def test_ttc_derja(q, attendu):
    from app.marches import intent_router as ir
    assert ir.ttc(q) is attendu


def test_demo1_derja_anomalie():
    t = agent.repondre("نحب نعرف: أشغال قيمتها 350000 دينار بالأداءات، تنجم تتعمل باستشارة؟", aujourdhui=AUJ, llm=None)["reponse"]
    assert t.startswith("فما إخلال") and "الفصل 50" in t, t


def test_routage_conformite_aux_seuils_en_arabe():
    from app.marches import intent_router as ir
    q = "أسندت الصفقة 06/2026 بمبلغ 239829,030 دينار بالإجراءات المبسطة. هل هذا مطابق للعتبات؟"
    assert ir.router(q)["intention"] == "seuil_procedure"
