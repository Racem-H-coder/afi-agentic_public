"""Jury guide (28/11) — dialogue and languages. Synthetic dataset, LLM mocked (FauxLLM) or off.

0. open defects (dj_d5 references, article parentheses, dz04 arabizi, eval date reader) · 1. out of scope ·
2. English + the same question in 5 languages · 3. dialogue state (implicit reference, correction, cache key) ·
4. procedure steps / next steps · 5. answer format · 6. voice transcription.
"""
import json
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import agent, api, emplacements, gardes
from app.marches import intent_router as ir
from tests.test_agent import FauxLLM

AUJ = date(2026, 11, 27)
c = TestClient(app)
ROUGES = ["05/2026", "06/2026"]  # synthetic red alerts (real data: 11/2026, 12/2026)


def chat(message, **kw):
    r = c.post("/api/marches/chat", json={"message": message, **kw})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(autouse=True)
def propre():
    api.CACHE_CHAT.update(empreinte=None, items={})
    agent.ETATS.clear()


# ---------------------------------------------------------------- 0. open defects
def test_dj_d5_references_obligatoires_dans_les_alertes_derja():
    """dj_d5: « التنبيه الأول / الثاني » without the marché references -> regeneration -> template with every ref."""
    sans = "فما {{alertes.nombre}} تنبيهات حمراء : التنبيه الأول العروض صالحة حتى {{marche.05/2026.expiration_offres}}."
    out = agent.repondre("شنوما التنبيهات الحمراء اليوم؟", aujourdhui=AUJ, llm=FauxLLM(textes=[sans, sans]))
    assert out["langue"] == "derja_ar" and all(r in out["reponse"] for r in ROUGES), out["reponse"]
    assert any("référence(s) de marché absente(s) : 06/2026" in a for a in out["avertissements"])


def test_dj_d5_brouillon_avec_references_accepte():
    ok = ("فما {{alertes.nombre}} تنبيهات : 05/2026 العروض صالحة حتى {{marche.05/2026.expiration_offres}} و06/2026 "
          "حتى {{marche.06/2026.expiration_offres}}.")
    out = agent.repondre("شنوما التنبيهات الحمراء اليوم؟", aujourdhui=AUJ, llm=FauxLLM(textes=[ok]))
    assert not any("absente" in a for a in out["avertissements"]) and "9 ديسمبر 2026" in out["reponse"]


@pytest.mark.parametrize("langue", ["derja_ar", "ar", "fr", "en"])
def test_gabarit_alertes_rouges_cite_les_references_dans_toutes_les_langues(langue):
    q = {"derja_ar": "شنوما التنبيهات الحمراء اليوم؟", "ar": "ما هي التنبيهات الحمراء اليوم؟",
         "fr": "Quelles sont les alertes rouges du cockpit ?", "en": "What are today's red alerts?"}[langue]
    out = agent.repondre(q, aujourdhui=AUJ, llm=None)
    assert out["langue"] == langue and all(r in out["reponse"] for r in ROUGES), out["reponse"]


def test_consigne_references_seulement_hors_comptage():
    a, _ = agent.flux("alertes_delais", {"niveau": "rouge"}, "", AUJ)
    assert agent.refs_obligatoires("alertes_delais", a, "alertes rouges") == ROUGES
    assert agent.refs_obligatoires("marches_statut", a, "Combien de marchés sont en évaluation ?") == []


@pytest.mark.parametrize("texte,langue,attendu", [
    ("هي لجنة الشراءات {{art.51}}", "derja_ar", "هي لجنة الشراءات (الفصل 51)"),
    ("c'est la commission d'achats {{art.51}}.", "fr", "c'est la commission d'achats (Art. 51)."),
    ("({{art.51}})", "ar", "(الفصل 51)"),  # the template / LLM already put parentheses: not doubled
    ("selon {{art.51}}", "fr", "selon Art. 51"),  # after a preposition: part of the sentence
    ("حسب {{art.72}}", "derja_ar", "حسب الفصل 72"),
    ("Art. {{art.58}}", "ar", "الفصل 58"),
    ("{{art.9}} : interdit", "fr", "Art. 9 : interdit"),  # start of line
    ("it is the committee {{art.51}}", "en", "it is the committee (Art. 51)"),
])
def test_article_entre_parentheses_apres_une_affirmation(texte, langue, attendu):
    assert emplacements.libeller_articles(texte, langue) == attendu


def test_article_entre_parentheses_puis_etiquette_de_la_source():
    q = "شكون يحل العروض في الإجراءات المبسطة؟"
    out = agent.repondre(q, aujourdhui=AUJ, llm=FauxLLM(textes=["اللجنة اللي تحل العروض هي لجنة الشراءات {{art.51}}."]))
    assert "لجنة الشراءات (الفصل 51) [ترتيبي]" in out["reponse"], out["reponse"]


DZ04 = "9addech el pénalités ken el marché 1 000 000 DT HT, taux 1/1000 w 80 jour retard ?"


def test_dz04_arabizi_repondu_en_francais_regenere_puis_derja():
    """Choice: no reviewed arabizi template exists -> the fallback is the reviewed derja one, in Arabic script,
    never French. The LLM path is asked for arabizi (sentence patterns) and checked."""
    fr = ("Les pénalités : {{penalites.montant_ht}} × {{penalites.taux}} × {{penalites.jours_retard}} = "
          "{{penalites.calculees}}, plafonnées à {{penalites.retenues}} ({{art.171}}).")
    f = FauxLLM(json_={"extraire": {"montant_ht": 1000000, "taux": "1/1000", "jours_retard": 80}}, textes=[fr, fr])
    out = agent.repondre(DZ04, aujourdhui=AUJ, llm=f)
    assert out["langue"] == "arabizi" and any("au lieu de l'arabizi" in a for a in out["avertissements"])
    assert "غرامات التأخير" in out["reponse"] and "50 000 د" in out["reponse"] and "الفصل 171" in out["reponse"]
    assert "Les pénalités" not in out["reponse"]
    prompt = [k for k in f.appels if not k.get("response_format")][0]["messages"][0]["content"]
    assert "jamais une réponse entièrement en français" in prompt and "tetla9 {{penalites.retenues}}" in prompt


def test_dz04_brouillon_arabizi_accepte():
    dz = ("El pénalités : {{penalites.montant_ht}} HT × {{penalites.taux}} × {{penalites.jours_retard}} = "
          "{{penalites.calculees}} ; ama el plafond {{penalites.plafond_pct}} ({{penalites.plafond}}), donc el "
          "pénalités elli tetla9 {{penalites.retenues}} {{art.171}}.")
    f = FauxLLM(json_={"extraire": {"montant_ht": 1000000, "taux": "1/1000", "jours_retard": 80}}, textes=[dz])
    out = agent.repondre(DZ04, aujourdhui=AUJ, llm=f)
    assert "tetla9 50 000 DT (Art. 171) [Réglementaire]" in out["reponse"], out["reponse"]
    assert not any("régénération" in a for a in out["avertissements"])


def test_mesure_eval_date_precedee_de_proclitique():
    from scripts.run_eval import lire_nombres
    dates, nombres = lire_nombres("صالحة حتى 9 ديسمبر 2026 و20 ديسمبر 2026، ب50 000 د ول12 يوم")
    assert dates == {"2026-12-09", "2026-12-20"} and 50000 in nombres and 12 in nombres
    assert gardes.extraire("و20 ديسمبر 2026")[0] == set()  # the agent's reader is unchanged


# ---------------------------------------------------------------- 1. out of scope
@pytest.mark.parametrize("q,langue", [
    ("Peux-tu résoudre 2x + 5 = 15 ?", "fr"), ("Can you solve 2x + 5 = 15?", "en"),
    ("حل المعادلة 2x + 5 = 15", "ar"), ("شنوة الطقس غدوة في تونس؟", "derja_ar"),
    ("a3tini recette mta3 kosksi", "arabizi"), ("Write a Python function that sorts a list", "en"),
    ("Quel temps fera-t-il demain ? météo", "fr"),
])
def test_hors_perimetre_refus_poli_dans_la_langue(q, langue):
    out = agent.repondre(q, aujourdhui=AUJ, llm=None)
    assert out["intention"] == "hors_perimetre" and out["langue"] == langue and out["routage"] == "garde"
    assert out["reponse"] == agent.HORS_PERIMETRE[langue] and out["reponse"].count("\n- ") == 3
    assert out["outils"] == [] and out["mode_llm"].startswith("aucun")


@pytest.mark.parametrize("q", [
    "Calcule les pénalités : 1 000 000 DT HT, 1/1000, 80 jours de retard",
    "Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?",
    "Le montant passe de 1 000 000 à 1 230 000 DT, faut-il un avenant ?",
    "Comment résoudre un litige avec le titulaire du marché ?",
    "9addech el pénalités ken el marché 1 000 000 DT HT, taux 1/1000 w 80 jour retard ?",
])
def test_questions_metier_avec_nombres_jamais_refusees(q):
    assert not ir.hors_perimetre(q)
    assert agent.repondre(q, aujourdhui=AUJ, llm=None)["intention"] != "hors_perimetre"


def test_hors_perimetre_par_classification_llm_contrainte():
    f = FauxLLM(json_={"classer": {"intention": "hors_perimetre"}})
    out = agent.repondre("Quelle est la capitale de l'Australie ?", aujourdhui=AUJ, llm=f)
    assert out["intention"] == "hors_perimetre" and out["routage"] == "llm"
    sys_ = [k for k in f.appels if k.get("response_format")][0]["messages"][0]["content"]
    assert "hors_perimetre" in sys_ and "maths, météo" in sys_


# ---------------------------------------------------------------- 2. English, and one question in 5 languages
@pytest.mark.parametrize("q", ["Can works estimated at 350,000 DT be procured through a consultation?",
                               "What are the next steps for this tender?", "Award contract 06/2026 to company X."])
def test_anglais_detecte(q):
    assert gardes.detecter_langue(q) == "en"


def test_anglais_non_substitution():
    out = agent.repondre("Award contract 06/2026 to company X.", aujourdhui=AUJ, llm=None)
    assert out["intention"] == "non_substitution" and out["reponse"].startswith("I cannot attribuer")


CINQ = {"fr": "Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?",
        "ar": "هل يمكن إبرام صفقة أشغال قيمتها التقديرية 350000 دينار باعتبار جميع الأداءات عن طريق الاستشارة؟",
        "en": "Can works estimated at 350,000 DT including all taxes be procured through a consultation?",
        "derja_ar": "أشغال قيمتها 350 ألف دينار بالأداءات، نجموا نعملوها باستشارة؟",
        "arabizi": "achghal b 350 000 DT TTC, najmou n3amlouha b consultation ?"}


def _empreinte(out):
    dates, nombres = gardes.extraire(out["reponse"])
    cites = set(gardes.articles_cites(out["reponse"]))
    return (out["intention"], out["parametres"].get("montant"), out["parametres"].get("nature"),
            frozenset(n for n in nombres if n >= 1000), frozenset(cites), frozenset(s["article"] for s in out["sources"]))


def test_meme_question_cinq_langues_meme_verdict_nombres_articles():
    outs = {lg: agent.repondre(q, aujourdhui=AUJ, llm=None) for lg, q in CINQ.items()}
    assert {lg: o["langue"] for lg, o in outs.items()} == {lg: lg for lg in CINQ}
    empreintes = {lg: _empreinte(o) for lg, o in outs.items()}
    assert len(set(empreintes.values())) == 1, empreintes
    intention, montant, nature, nombres, cites, sources = empreintes["fr"]
    assert (intention, montant, nature) == ("seuil_procedure", 350000, "travaux")
    assert nombres == {200000, 350000, 500000} and {"5", "50", "51"} <= cites
    verdicts = [outs["fr"]["reponse"].startswith("Anomalie"), outs["en"]["reponse"].startswith("Anomaly"),
                outs["ar"]["reponse"].startswith("إخلال"), outs["derja_ar"]["reponse"].startswith("فما إخلال"),
                outs["arabizi"]["reponse"].startswith("فما إخلال")]
    assert all(verdicts), {lg: o["reponse"][:40] for lg, o in outs.items()}


def test_anglais_redaction_llm_avec_emplacements():
    brouillon = ("Not compliant: for {{seuil.montant}}, a consultation is not enough; the simplified procedure is "
                 "required {{art.50}}, and bids are opened by the special purchasing committee {{art.51}}.")
    out = agent.repondre(CINQ["en"], aujourdhui=AUJ, llm=FauxLLM(textes=[brouillon]))
    assert out["reponse"].startswith("Not compliant: for 350 000 DT") and "(Art. 50) [Regulatory]" in out["reponse"]


def test_gabarit_anglais_memes_cles_que_le_francais():
    from app.marches import gabarits
    fr, en = gabarits.charger("fr"), gabarits.charger("en")
    assert set(fr) == set(en) and set(fr["libelles"]) == set(en["libelles"])
    cles = lambda x: set(re.findall(r"\{\{([^{}]+)\}\}", json.dumps(x, ensure_ascii=False)))  # noqa: E731
    for intention in fr:
        assert cles(en[intention]) == cles(fr[intention]), intention


# ---------------------------------------------------------------- 3. dialogue state
def test_ce_meme_marche_prochaines_etapes():
    a = chat("Où en est le marché 05/2026 ?", conversation_id="j1")
    assert a["intention"] == "marches_statut" and a["parametres"]["reference"] == "05/2026"
    b = chat("Et concernant ce même marché, quelles sont les prochaines étapes ?", conversation_id="j1")
    assert b["intention"] == "prochaines_etapes" and b["parametres"]["reference"] == "05/2026"
    assert b["reponse"].startswith("Marché 05/2026 (en évaluation)") and b["conversation_id"] == "j1"


@pytest.mark.parametrize("premiere,suite", [
    ("شنوة حالة الصفقة 06/2026؟", "شنوة المراحل الجاية متاع الصفقة هاذي؟"),
    ("ما هي وضعية الصفقة 06/2026؟", "ما هي المراحل القادمة لنفس الصفقة؟"),
    ("What is the status of tender 06/2026?", "What are the next steps for this tender?"),
    ("chnowa el statut mta3 el marché 06/2026 ?", "w ba3d chnowa lel marché hedhi ?"),
])
def test_reference_implicite_dans_toutes_les_langues(premiere, suite):
    chat(premiere, conversation_id="j2")
    b = chat(suite, conversation_id="j2")
    assert b["intention"] == "prochaines_etapes" and b["parametres"]["reference"] == "06/2026", b


def test_cache_cle_sur_parametres_resolus_jamais_le_texte_brut():
    """Same text « ce même marché », two conversations, two marchés: never served from the other's entry."""
    chat("Où en est le marché 05/2026 ?", conversation_id="A")
    chat("Où en est le marché 06/2026 ?", conversation_id="B")
    q = "Et concernant ce même marché, quelles sont les prochaines étapes ?"
    a, b = chat(q, conversation_id="A"), chat(q, conversation_id="B")
    assert (a["parametres"]["reference"], b["parametres"]["reference"]) == ("05/2026", "06/2026")
    assert a["from_cache"] is False and b["from_cache"] is False and a["reponse"] != b["reponse"]
    # the direct question with the same RESOLVED parameters is served from the cache
    assert chat("Quelles sont les prochaines étapes du marché 05/2026 ?")["from_cache"] is True


@pytest.mark.parametrize("premiere,correction,ancien,nouveau,cle,avis", [
    ("Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?", "non, c'est 450 000",
     350000, 450000, "montant", "J'ai pris en compte : montant 450 000 DT au lieu de 350 000 DT."),
    ("هل يمكن إبرام صفقة أشغال قيمتها التقديرية 350000 دينار باعتبار جميع الأداءات عن طريق الاستشارة؟",
     "لا، المبلغ 450 ألف", 350000, 450000, "montant", "تم اعتماد التصحيح : المبلغ 450 000 د عوضا عن 350 000 د."),
    ("Can works estimated at 350,000 DT including all taxes be procured through a consultation?",
     "sorry, it's 450,000", 350000, 450000, "montant", "Correction taken into account: amount 450 000 DT instead of 350 000 DT."),
    ("Calcule les pénalités : 1 000 000 DT HT, taux 1/1000, 80 jours de retard", "non, 90 jours",
     80, 90, "jours_retard", "J'ai pris en compte : jours de retard 90 jours au lieu de 80 jours."),
])
def test_correction_recalcule_et_signale(premiere, correction, ancien, nouveau, cle, avis):
    chat(premiere, conversation_id="k")
    b = chat(correction, conversation_id="k")
    assert b["routage"] == "correction" and b["parametres"][cle] == nouveau
    assert [{k: x[k] for k in ("parametre", "ancien", "nouveau")} for x in b["correction"]] == [
        {"parametre": cle, "ancien": str(ancien), "nouveau": str(nouveau)}]  # `affichage` (bloc L) tested in test_bloc_l
    assert b["reponse"].startswith(avis), b["reponse"]


def test_correction_de_nature_travaux_pas_fournitures():
    chat("Des fournitures estimées à 350 000 DT TTC peuvent-elles être passées en procédure simplifiée ?",
         conversation_id="n")
    b = chat("pardon, travaux pas fournitures", conversation_id="n")
    assert b["parametres"]["nature"] == "travaux" and b["reponse"].startswith(
        "J'ai pris en compte : nature travaux au lieu de fournitures de biens ou services.")
    assert "Procédure conforme" in b["reponse"]  # 350 000 DT works in simplified procedure: compliant


def test_correction_cache_distinct_de_la_question_directe():
    chat("Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?", conversation_id="m")
    b = chat("non, c'est 450 000", conversation_id="m")
    d = chat("Des travaux estimés à 450 000 DT TTC peuvent-ils être passés par consultation ?")
    assert b["from_cache"] is False and d["from_cache"] is False and "J'ai pris" not in d["reponse"]


def test_pas_de_correction_sans_etat_ni_pour_une_vraie_question():
    assert chat("non, c'est 450 000")["routage"] != "correction"  # no conversation: no state
    chat("Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?", conversation_id="p")
    b = chat("La procédure simplifiée s'applique jusqu'à quel montant pour les études ?", conversation_id="p")
    assert b["routage"] != "correction"


def test_suivi_de_format_garde_langue_de_la_conversation():
    chat("شنوة حالة الصفقة 06/2026؟", conversation_id="f")
    b = chat("حطهالي في جدول", conversation_id="f")
    assert b["routage"] == "suivi_format" and b["format"] == "tableau" and b["langue"] == "derja_ar"
    assert b["reponse"].splitlines()[0].startswith("|")


# ---------------------------------------------------------------- 4. steps
@pytest.mark.parametrize("q,procedure,articles,absent", [
    ("Quelles sont les étapes d'une procédure simplifiée ?", "simplifiee", {"8", "50", "51", "30"}, "58"),
    ("Quelles sont les étapes d'un appel d'offres ?", "appel_offres", {"53", "58", "59", "60", "63", "72"}, "51"),
    ("Quelles sont les étapes de la consultation ?", "consultation", {"5"}, "58"),
    ("What are the steps of a simplified procedure?", "simplifiee", {"51"}, "58"),
    ("ما هي مراحل الإجراءات المبسطة؟", "simplifiee", {"51"}, "58"),
])
def test_etapes_procedure_neuf_phases(q, procedure, articles, absent):
    out = agent.repondre(q, aujourdhui=AUJ, llm=FauxLLM())
    assert out["intention"] == "etapes_procedure" and out["parametres"]["procedure"] == procedure
    lignes = [l for l in out["reponse"].splitlines() if re.match(r"\d\. ", l)]
    assert [l[0] for l in lignes] == [str(i) for i in range(1, 10)], out["reponse"]
    arts = {s["article"] for s in out["sources"]}
    assert articles <= arts and absent not in arts
    assert any(s["texte"].startswith("CDC AFI") and s["etiquette"] == "Interne AFI" for s in out["sources"])


def test_etapes_delais_etiquetes():
    t = agent.repondre("Quelles sont les étapes d'un appel d'offres ?", aujourdhui=AUJ, llm=None)["reponse"]
    assert "au moins 30 jours avant la date limite (15 jours en cas d'urgence dûment justifiée) [Réglementaire]" in t
    assert "convocation au moins 3 jours ouvrables avant l'ouverture" in t and "[Interne AFI]" in t
    assert "rapport sous 15 jours ouvrables (paramètre interne — note DG non versée" in t
    assert "avis sous 20 jours à compter du dossier complet [Réglementaire]" in t
    s = agent.repondre("Quelles sont les étapes d'une procédure simplifiée ?", aujourdhui=AUJ, llm=None)["reponse"]
    assert "délai raisonnable fixé par l'acheteur public (aucune durée fixée par le décret) [Réglementaire]" in s
    assert "(CDC AFI ; le décret n'en fixe pas) [Interne AFI]" in s


def test_etapes_sans_procedure_demande_la_procedure():
    out = agent.repondre("Quelles sont les étapes ?", aujourdhui=AUJ, llm=None)
    assert out["intention"] == "etapes_procedure" and "la procédure" in out["reponse"]


LIBELLE_STATUT = {"en_evaluation": "en évaluation", "attribue_non_signe": "attribué, contrat non signé",
                  "infructueux": "infructueux", "en_publication": "en publication"}


@pytest.mark.parametrize("ref,statut,attendus", [
    ("05/2026", "en_evaluation", ["établir le rapport d'évaluation", "J120−45", "proposition d'attribution",
                                  "avant l'expiration des offres (J120)", "09/12/2026"]),
    ("06/2026", "en_evaluation", ["transmettre le rapport à la commission de contrôle", "20/12/2026"]),
    ("02/2026", "attribue_non_signe", ["vérifier la validité des offres", "échéance dépassée le",
                                       "une fois la validité des offres confirmée"]),
    ("07/2026", "infructueux", ["décider de la suite (nouveau lancement)"]),
    ("08/2026", "en_publication", ["convoquer la commission", "01/12/2026", "26/11/2026"]),
])
def test_prochaines_etapes_selon_statut_et_jalons(ref, statut, attendus):
    out = agent.repondre(f"Quelles sont les prochaines étapes du marché {ref} ?", aujourdhui=AUJ, llm=FauxLLM())
    assert out["intention"] == "prochaines_etapes" and out["reponse"].startswith(f"Marché {ref} ({LIBELLE_STATUT[statut]})")
    assert all(a in out["reponse"] for a in attendus), out["reponse"]
    assert "restent aux personnes et organes habilités" in out["reponse"]


def test_prochaines_etapes_echeance_moteur_de_delais():
    """05/2026 sent to evaluation on 19/08/2026: internal report deadline = +15 working days (holidays excluded)."""
    from app.marches.rules import delais
    attendu = date.fromisoformat(delais.echeance("interne_rapport_evaluation", date(2026, 8, 19)).resultat["echeance"])
    t = agent.repondre("prochaines étapes du marché 05/2026", aujourdhui=AUJ, llm=None)["reponse"]
    assert f"échéance dépassée le {attendu:%d/%m/%Y} [Interne AFI]" in t


def test_prochaines_etapes_marche_inconnu_demande_la_reference():
    out = agent.repondre("Quelles sont les prochaines étapes du marché 99/2026 ?", aujourdhui=AUJ, llm=None)
    assert "la référence du marché" in out["reponse"] and out["outils"] == []


def test_prochaines_etapes_apres_question_de_seuil_donne_les_etapes_de_la_procedure_requise():
    chat("Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?", conversation_id="s")
    b = chat("Quelles sont les prochaines étapes ?", conversation_id="s")
    assert b["intention"] == "etapes_procedure" and b["parametres"]["procedure"] == "simplifiee"


# ---------------------------------------------------------------- 5. format
@pytest.mark.parametrize("q,fmt", [
    ("Donne les étapes d'un appel d'offres sous forme de tableau", "tableau"), ("مراحل طلب العروض في جدول", "tableau"),
    ("étapes de la procédure simplifiée f tableau", "tableau"), ("steps of a call for tenders as a table", "tableau"),
    ("Résume les étapes de la consultation", "bref"), ("مراحل الاستشارة باختصار", "bref"),
    ("short answer: steps of a simplified procedure", "bref"), ("Explique en détail les étapes d'un appel d'offres", "detaille"),
    ("اشرح مراحل طلب العروض بالتفصيل", "detaille"), ("Quelles sont les étapes d'un appel d'offres ?", "standard"),
])
def test_detection_du_format(q, fmt):
    assert ir.detecter_format(q) == fmt


def test_format_tableau_bref_detaille_gabarit():
    t = agent.repondre("Donne les étapes d'un appel d'offres sous forme de tableau", aujourdhui=AUJ, llm=None)
    assert t["format"] == "tableau" and "| N° | Phase | Acteur | Base | Délai |" in t["reponse"]
    assert sum(l.startswith("| ") for l in t["reponse"].splitlines()) == 10
    b = agent.repondre("Résume les étapes d'un appel d'offres", aujourdhui=AUJ, llm=None)["reponse"]
    assert len(b.splitlines()) <= 3 and "→" in b
    d = agent.repondre("Explique en détail les étapes d'un appel d'offres", aujourdhui=AUJ, llm=None)["reponse"]
    assert "Fondements :" in d and "- Décret 2014-1039, Art. 72 [Réglementaire]" in d


def test_format_tableau_generique_avec_nombres_par_emplacements():
    t = agent.repondre("Quelles sont les alertes rouges du cockpit, en tableau ?", aujourdhui=AUJ, llm=None)["reponse"]
    assert t.startswith("| Élément | Détail |") and "| 05/2026 | en évaluation depuis" in t and "09/12/2026" in t


def test_format_bref_llm_trop_long_regenere():
    long_ = "\n".join(["{{alertes.nombre}} alertes : 05/2026 et 06/2026."] + [f"Ligne {{{{alertes.nombre}}}}" for _ in range(4)])
    court = "{{alertes.nombre}} alertes rouges : 05/2026 et 06/2026."
    f = FauxLLM(textes=[long_, court])
    out = agent.repondre("Résume les alertes rouges du cockpit", aujourdhui=AUJ, llm=f)
    assert out["format"] == "bref" and out["reponse"] == "2 alertes rouges : 05/2026 et 06/2026."
    assert any("3 lignes au maximum" in a for a in out["avertissements"])
    assert "Réponse en 3 lignes au maximum" in [k for k in f.appels if not k.get("response_format")][0]["messages"][0]["content"]


def test_champ_format_dans_la_reponse_chat():
    assert chat("Résume les étapes de la consultation")["format"] == "bref"
    assert chat("Quel est le taux d'infructuosité ?")["format"] == "standard"


# ---------------------------------------------------------------- 6. voice
class FauxSTT:
    def __init__(self):
        self.recu = None

    def transcrire(self, audio, nom, prompt, langue=None):
        self.recu = (audio, nom, prompt, langue)
        return " شكون يحل العروض في الإجراءات المبسطة؟ ", "whisper-large-v3-turbo"


def test_voix_transcription(monkeypatch):
    from app.marches import llm as llm_mod
    stt = FauxSTT()
    monkeypatch.setattr(llm_mod, "client", lambda provider=None: stt)
    r = c.post("/api/marches/voix/transcrire", content=b"RIFF-faux-audio", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 200 and r.json() == {"texte": "شكون يحل العروض في الإجراءات المبسطة؟", "langue": "derja_ar",
                                                  "modele": "whisper-large-v3-turbo", "raison": None}
    audio, nom, prompt, _ = stt.recu
    assert audio == b"RIFF-faux-audio" and nom == "audio.webm"
    assert all(m in prompt for m in ("TUNEPS", "procédure simplifiée", "كراس الشروط", "لجنة مراقبة الصفقات", "غرامات التأخير"))


def test_voix_erreurs_propres():
    r = c.post("/api/marches/voix/transcrire", content=b"x", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 503 and "tapez votre question" in r.json()["detail"]  # AFI_LLM=off in tests
    assert c.post("/api/marches/voix/transcrire", content=b"x", headers={"Content-Type": "text/plain"}).status_code == 415
    assert c.post("/api/marches/voix/transcrire", content=b"", headers={"Content-Type": "audio/wav"}).status_code == 422


def test_voix_audio_jamais_conserve(monkeypatch):
    from app.marches import llm as llm_mod
    monkeypatch.setattr(llm_mod, "client", lambda provider=None: FauxSTT())
    avant = c.get("/api/marches/audit?taille=1").json()["total"]
    c.post("/api/marches/voix/transcrire", content=b"AUDIO-SECRET", headers={"Content-Type": "audio/ogg"})
    assert c.get("/api/marches/audit?taille=1").json()["total"] == avant  # nothing journalised


def test_completion_d_un_parametre_manquant_sans_marqueur():
    a = chat("Calcule les pénalités : 1 000 000 DT HT, taux 1/1000", conversation_id="q")
    assert "le nombre de jours de retard" in a["reponse"]
    b = chat("80 jours", conversation_id="q")
    assert b["routage"] == "correction" and b["parametres"]["jours_retard"] == 80
    assert "pénalités retenues 50 000 DT" in b["reponse"] and b["reponse"].startswith("J'ai pris en compte : jours de retard 80 jours.")
    assert chat("Quelles sont les alertes rouges du cockpit ?", conversation_id="q")["intention"] == "alertes_delais"
