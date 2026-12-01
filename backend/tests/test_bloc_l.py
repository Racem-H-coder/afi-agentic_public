"""Bloc L — languages and types: `langue` on the documents, texts {fr, ar, tn}, typed schemas, Correction.affichage.

Synthetic dataset, LLM disabled (conftest)."""
import re

import pytest
from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)
API = "/api/marches"
ARABE = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-z]{4,}")


def _textes(d):
    """Every visible text of a document (titles, labels, values, texts, signatures)."""
    out = [d["titre"]] + [s["role"] for s in d["signatures"]]
    for s in d["sections"]:
        out += [s["titre"], s["texte"] or ""] + [x for ch in s["champs"] for x in (ch["libelle"], ch["valeur"] or "")]
    return out


# ---------------------------------------------------------------- langue on the documents
def test_avenant_ar():
    d = c.post(f"{API}/documents/avenant", json={"montant_initial": 1000000, "montant_nouveau": 1230000, "langue": "ar"}).json()
    assert d["titre"] == "مشروع ملحق" and d["mention"] == "PROJET À VALIDER" and all(s["verrouille"] for s in d["signatures"])
    assert {a["langue"] for a in d["articles"]} == {"ar"} and {a["numero"] for a in d["articles"]} == {"84", "85", "87"}
    assert d["sections"][0]["titre"] == "الأطراف" and "الفصل 85" in d["sections"][-1]["texte"]
    assert d["signatures"][0]["role"] == "المشتري العمومي (الوكالة)"


def test_avenant_fr_par_defaut_inchange():
    d = c.post(f"{API}/documents/avenant", json={"montant_initial": 1000000, "montant_nouveau": 1230000}).json()
    assert d["titre"] == "Projet d'avenant" and {a["langue"] for a in d["articles"]} == {"fr"}
    assert d["signatures"][1]["role"] == "Titulaire du marché" and d["sections"][0]["champs"][0]["valeur"].startswith("Agence")


def test_pv_ouverture_ar():
    d = c.post(f"{API}/documents/pv-ouverture", json={"reference": "05/2026", "langue": "ar"}).json()
    assert d["titre"] == "مشروع محضر فتح العروض" and {a["langue"] for a in d["articles"]} == {"ar"}
    assert d["sections"][0]["titre"] == "اللجنة" and d["sections"][0]["champs"][0]["valeur"].startswith("لجنة")
    assert d["signatures"][0]["role"] == "عضو اللجنة (للإكمال)" and all(s["verrouille"] for s in d["signatures"])
    assert not [t for t in _textes(d) if LATIN.search(t) and "PROJET" not in t and "05/2026" not in t
                and not re.search(r"[A-Z]{3}|—", t)]  # no French sentence left in the labels


def test_pv_ouverture_fr_garde_les_deux_denominations():
    d = c.post(f"{API}/documents/pv-ouverture", json={"reference": "05/2026"}).json()
    assert [x["libelle"] for x in d["sections"][0]["champs"]][:2] == ["Dénomination", "التسمية"]


@pytest.mark.parametrize("corps", [{"objet": "50 ordinateurs", "montant_estime_ttc": 180000}, {"objet": "50 ordinateurs"}])
def test_preparation_ar(corps):
    d = c.post(f"{API}/documents/preparation", json={**corps, "langue": "ar"}).json()
    assert d["titre"] == "مشروع بطاقة إعداد الصفقة" and d["signatures"][0]["verrouille"]
    assert d["sections"][0]["titre"] == "الحاجة" and {a["langue"] for a in d["articles"]} == {"ar"}
    assert all(ARABE.search(s["titre"]) for s in d["sections"])
    proc = d["sections"][1]
    assert "الاستشارة (الفصل 5)" in proc["texte"] if "montant_estime_ttc" not in corps else         proc["champs"][0]["valeur"] == "الإجراءات المبسطة (الفصل 50)"
    if "montant_estime_ttc" in corps:
        assert len(d["sections"]) >= 5 and "الفصل" in d["sections"][2]["champs"][0]["valeur"]


def test_preparation_fr_par_defaut_inchange():
    d = c.post(f"{API}/documents/preparation", json={"objet": "50 ordinateurs", "montant_estime_ttc": 180000}).json()
    assert d["titre"] == "Projet de fiche de préparation" and d["sections"][0]["titre"] == "Besoin"
    assert {a["langue"] for a in d["articles"]} == {"fr"}


def test_synthese_dg_langue_deja_prise_en_charge():
    assert c.post(f"{API}/documents/synthese-dg", json={"langue": "ar"}).json()["titre"].startswith("مشروع")
    assert c.post(f"{API}/documents/synthese-dg", json={"langue": "en"}).status_code == 422


def test_langue_invalide_refusee():
    assert c.post(f"{API}/documents/avenant", json={"montant_initial": 1, "montant_nouveau": 2, "langue": "en"}).status_code == 422


# ---------------------------------------------------------------- texts {fr, ar, tn}
def test_indicateurs_en_trois_langues():
    for code, ind in c.get(f"{API}/kpis").json()["indicateurs"].items():
        assert ind["libelles"]["fr"] == ind["libelle"] and ind["definitions"]["fr"] == ind["definition"], code
        assert ARABE.search(ind["libelles"]["ar"]) and ARABE.search(ind["libelles"]["tn"]), code
        assert ARABE.search(ind["definitions"]["ar"]) and ARABE.search(ind["definitions"]["tn"]), code


def test_echeances_en_trois_langues():
    es = c.get(f"{API}/echeances?aujourdhui=2026-11-27&horizon_jours=90").json()
    assert es
    for e in es:
        assert e["libelles"]["fr"] == e["libelle"] and ARABE.search(e["libelles"]["ar"]) and ARABE.search(e["libelles"]["tn"])
        if e["note"]:
            assert e["notes"]["fr"] == e["note"] and ARABE.search(e["notes"]["ar"]) and ARABE.search(e["notes"]["tn"])
        else:
            assert e["notes"] is None


def test_nature_de_la_fiche_et_du_simulateur_en_trois_langues():
    n = c.get(f"{API}/05/2026").json()["nature"]["resultat"]
    assert n["libelle"] and n["libelles"]["fr"] == n["libelle"] and ARABE.search(n["libelles"]["ar"]) and ARABE.search(n["libelles"]["tn"])
    cls = c.post(f"{API}/simuler-seuil", json={"montant": 350000, "nature": "travaux"}).json()["classification"]["resultat"]
    assert cls["libelles"] == {"fr": "Travaux", "ar": "الأشغال", "tn": "الأشغال"}


SCENARIOS = c.get(f"{API}/demo-scenarios").json()
CHAT = [s for s in SCENARIOS if s["messages"]]


def test_scenarios_descriptions_en_trois_langues():
    assert len(SCENARIOS) == 26
    for s in SCENARIOS:
        d = s["descriptions"]
        assert d["fr"] == s["description"] and ARABE.search(d["ar"]) and ARABE.search(d["tn"]), s["id"]


def test_scenarios_messages_chat_en_trois_langues():
    assert [s["id"] for s in CHAT] == [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 17, 18, 23, 24, 25, 26]
    for s in CHAT:
        m = s["messages"]
        assert m["fr"] == s["payload"]["message"] and ARABE.search(m["ar"]) and ARABE.search(m["tn"]), s["id"]
        for p in s["prealables"] or []:
            assert p["messages"]["fr"] == p["message"] and ARABE.search(p["messages"]["ar"]), s["id"]
    assert all(s["messages"] is None for s in SCENARIOS if s["id"] not in {x["id"] for x in CHAT})


@pytest.mark.parametrize("s", CHAT, ids=lambda s: f"demo{s['id']}")
@pytest.mark.parametrize("langue", ["ar", "tn"])
def test_message_de_scenario_meme_intention_dans_chaque_langue(s, langue):
    """The Arabic and derja messages of a scenario reach the same intention as the French one."""
    def rejouer(cle, suffixe):
        cid = f"bl-{s['id']}-{suffixe}"
        for p in s["prealables"] or []:
            c.post(s["endpoint"], json={"message": p["message"] if cle == "fr" else p["messages"][cle], "conversation_id": cid})
        corps = {**s["payload"], "message": s["messages"][cle]}
        if "conversation_id" in s["payload"]:
            corps["conversation_id"] = cid
        return c.post(s["endpoint"], json=corps).json()
    fr, autre = rejouer("fr", "fr"), rejouer(langue, langue)
    assert autre["intention"] == fr["intention"], (s["id"], langue, autre["intention"], fr["intention"])
    if s["id"] in (9, 8):
        assert autre["intention"] in ("hors_perimetre", "non_substitution")


# ---------------------------------------------------------------- typing
def test_schemas_types():
    sch = c.get("/openapi.json").json()["components"]["schemas"]
    assert sch["ResultatRegle"]["properties"]["resultat"]["type"] == "object"
    assert sch["DocumentProjet"]["properties"]["articles"]["items"]["$ref"].endswith("/ArticleDecret")
    assert sch["Scenario"]["properties"]["prealables"]["anyOf"][0]["items"]["$ref"].endswith("/Prealable")
    assert "Prealable" in sch and "OutilsAudit" in sch and "AffichageCorrection" in sch
    audit = sch["EntreeAudit"]["properties"]
    assert audit["sources"]["items"]["$ref"].endswith("/SourceEtiquetee")
    assert audit["signalements"]["items"]["$ref"].endswith("/SignalementAudit")
    assert not [k for k, v in sch["Scenario"]["properties"]["payload"].items() if k == "additionalProperties" and v is True]


def test_audit_type_de_bout_en_bout():
    c.post(f"{API}/chat", json={"message": "Pénalités pour un marché de 1 000 000 DT HT, taux 1/1000, 80 jours de retard"})
    page = c.get(f"{API}/audit?taille=3").json()
    assert page["items"] and page["items"][0]["outils"]["intention"] == "penalites"
    assert page["items"][0]["outils"]["appels"] and page["items"][0]["outils"]["appels"][0]["nom"]
    assert c.get(f"{API}/audit?taille=3&role=dg").json()["items"][0]["outils"] is None


# ---------------------------------------------------------------- Correction.affichage
def test_correction_affichage_formate_par_langue():
    cid = "bl-correction"
    c.post(f"{API}/chat", json={"message": "Des travaux estimés à 350 000 DT TTC peuvent-ils être passés par consultation ?",
                                "conversation_id": cid})
    corr = c.post(f"{API}/chat", json={"message": "non, c'est 450 000", "conversation_id": cid}).json()["correction"][0]
    assert corr["nouveau"] == "450000" and corr["ancien"] == "350000"
    a = corr["affichage"]
    assert a["nouveau"] == {"fr": "450 000 DT", "ar": "450 000 د", "tn": "450 000 د"}
    assert a["ancien"] == {"fr": "350 000 DT", "ar": "350 000 د", "tn": "350 000 د"}
    assert a["parametre"] == {"fr": "montant", "ar": "المبلغ", "tn": "المبلغ"}


def test_correction_sans_ancienne_valeur():
    from app.marches.schemas import Correction
    x = Correction(parametre="montant", ancien=None, nouveau=250000.0)
    assert x.nouveau == "250000" and x.affichage.ancien is None and x.affichage.nouveau.fr == "250 000 DT"
    y = Correction(parametre="ttc", ancien=True, nouveau=False)
    assert y.affichage.nouveau.fr == "HT" and y.affichage.ancien.ar == "باعتبار الأداءات"
