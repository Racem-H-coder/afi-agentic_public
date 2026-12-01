"""Block 5 — offers comparison: arithmetic, ranking among compliant offers only, abnormally low offers.
Never an elimination, never an award."""
import io

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import comparatif
from app.marches.rules import offres

c = TestClient(app)
URL = "/api/marches/offres/comparer"


def offre(nom, ttc, conforme=True, **kw):
    return {"soumissionnaire": nom, "montant_ttc": ttc, "conforme": conforme, **kw}


def test_classement_seulement_parmi_les_conformes_et_ordre_de_depot_conserve():
    r = offres.comparer_offres([offre("A", 150), offre("B", 100, conforme=False), offre("C", 120), offre("D", 90, None)]).resultat
    assert [o["ordre"] for o in r["offres"]] == [1, 2, 3, 4]  # deposit order kept
    assert r["classement"] == [3, 1] and [o["rang"] for o in r["offres"]] == [2, None, 1, None]
    assert r["conformes"] == 2 and r["non_conformes"] == 1 and r["non_renseignees"] == 1
    assert r["mention"] == "la décision revient à la commission"


def test_sans_decision_de_la_commission_pas_de_classement():
    r = offres.comparer_offres([offre("A", 150, None), offre("B", 100, None)]).resultat
    assert not r["classement_possible"] and r["classement"] == [] and r["raison_sans_classement"] == "decision_non_renseignee"
    assert all(o["rang"] is None for o in r["offres"])
    r = offres.comparer_offres([offre("A", 150, False), offre("B", 100, False)]).resultat
    assert r["raison_sans_classement"] == "aucune_offre_conforme"


def test_egalite_de_prix_signalee_et_non_departagee():
    r = offres.comparer_offres([offre("A", 100), offre("B", 100), offre("C", 120)]).resultat
    assert [o["rang"] for o in r["offres"]] == [1, 1, 3] and [o["egalite"] for o in r["offres"]] == [True, True, False]


def ok_lignes():
    return [{"quantite": 10, "prix_unitaire": 50, "montant": 500}, {"quantite": 5, "prix_unitaire": 100, "montant": 500}]


def test_controle_arithmetique_lignes_total_et_tva():
    o = {"soumissionnaire": "X", "tva_pct": 19, "montant_ht": 1000, "montant_ttc": 1200, "conforme": True,
         "lignes": [{"designation": "a", "quantite": 10, "prix_unitaire": 50, "montant": 450},
                    {"designation": "b", "quantite": 5, "prix_unitaire": 100, "montant": 500}]}
    r = offres.comparer_offres([o]).resultat["offres"][0]
    codes = [(e["code"], e.get("ligne")) for e in r["erreurs_calcul"]]
    assert codes == [("ligne", 1), ("ttc", None)]  # lines recomputed: 500 + 500 = the declared HT
    assert r["erreurs_calcul"][0]["attendu"] == 500 and r["erreurs_calcul"][1]["attendu"] == 1190
    assert r["montant_declare"] == 1200 and r["montant_recalcule"] == 1190 and r["montant_retenu"] == 1190  # 1000 × 1,19
    ok = offres.comparer_offres([{**o, "lignes": [{"quantite": 10, "prix_unitaire": 50, "montant": 500},
                                                  {"quantite": 5, "prix_unitaire": 100, "montant": 500}],
                                  "montant_ttc": 1190}]).resultat["offres"][0]
    assert ok["erreurs_calcul"] == [] and ok["montant_retenu"] == 1190
    total = offres.comparer_offres([{**o, "montant_ht": 1100, "lignes": ok_lignes(), "montant_ttc": 1309}]).resultat["offres"][0]
    assert [e["code"] for e in total["erreurs_calcul"]] == ["total_ht", "ttc"] and total["montant_retenu"] == 1190  # all recomputed from the lines


def test_offre_anormalement_basse_repere_indicatif():
    res = offres.comparer_offres([offre("A", 100), offre("B", 105), offre("C", 70), offre("D", 98)])
    r = res.resultat
    assert r["anormalement_basses"] == [3] and r["offres"][2]["ecart_moyenne_pct"] == -30.7  # 70 / mean(100, 105, 98) - 1
    assert res.etiquette == "Indicatif"
    # a benchmark, not a rule: raising it above the gap clears the flag; < 3 priced offers: not evaluable
    assert offres.comparer_offres([offre("A", 100), offre("B", 105), offre("C", 70)], seuil_bas_pct=40).resultat["anormalement_basses"] == []
    deux = offres.comparer_offres([offre("A", 100), offre("B", 10)]).resultat
    assert not deux["comparaison_moyenne_evaluable"] and deux["anormalement_basses"] == []


def test_bases_melangees_et_entrees_invalides():
    with pytest.raises(ValueError):
        offres.comparer_offres([offre("A", 100), {"soumissionnaire": "B", "montant_ht": 80}])
    assert offres.comparer_offres([offre("A", 100), {"soumissionnaire": "B", "montant_ht": 80}], base="ttc").resultat["base"] == "ttc"
    with pytest.raises(ValueError):
        offres.comparer_offres([])
    with pytest.raises(ValueError):
        offres.comparer_offres([offre("A", 1, ordre=1), offre("B", 2, ordre=1)])


# ---------------------------------------------------------------- the API
def _json(offres_, **kw):
    return c.post(URL, json={"offres": offres_, **kw})


def test_api_json_document_projet_a_valider_trois_langues():
    d = _json([offre("A", 148750), offre("B", 154700), offre("C", 107100), offre("D", 160650, None)]).json()
    assert d["type"] == "comparatif_offres" and d["mention"] == "PROJET À VALIDER" and all(s["verrouille"] for s in d["signatures"])
    assert [s["titre"] for s in d["sections"]][2] == "Classement par prix"
    texte = " ".join(s["texte"] for s in d["sections"])
    assert "la décision revient à la commission" in texte and "potentiellement anormalement basse" in texte
    assert {a["numero"] for a in d["articles"]} == {"63", "65"}
    assert {f["etiquette"] for f in d["fondements"]} == {"Réglementaire", "Indicatif"}
    m = d["analyse"]["message"]
    assert all(m[k] for k in ("fr", "ar", "tn")) and "{{" not in str(m)
    assert "اللجنة" in m["ar"] and "اللجنة" in m["tn"]
    ar = _json([offre("A", 100), offre("B", 120)], langue="ar").json()
    assert ar["sections"][0]["titre"] == "العروض الواردة (حسب ترتيب الإيداع)" and "القرار يعود إلى اللجنة" in ar["sections"][2]["texte"]


def test_api_sans_conformite_le_dit_et_ne_classe_pas():
    d = _json([offre("A", 100, None), offre("B", 90, None)]).json()
    classement = d["sections"][2]["texte"]
    assert "Aucun classement" in classement and "|" not in classement
    assert d["analyse"]["resultat"]["classement"] == []


def test_api_aucune_elimination_ni_attribution():
    d = _json([offre("A", 100), offre("B", 50, False), offre("C", 60), offre("D", 200)]).json()
    texte = " ".join(s["texte"] for s in d["sections"]).lower()
    assert "n'élimine et n'attribue aucune offre" in texte
    for interdit in ("attribué à", "attribuée à", "adjudicataire", "éliminée", "est retenue"):
        assert interdit not in texte
    # a declared-non-compliant offer is displayed as declared by the commission, never ranked
    assert d["analyse"]["resultat"]["offres"][1]["rang"] is None and "Déclarée non conforme" in d["sections"][0]["texte"]


def test_api_csv_et_xlsx():
    csv = "Soumissionnaire;Ordre;Montant TTC;Conforme\nA;;148 750,000;oui\nB;;154700;oui\nC;;107100;non\nD;;160650;\n"
    r = c.post(URL + "?langue=fr", content=csv.encode("utf-8"), headers={"content-type": "text/csv"})
    assert r.status_code == 200, r.text
    res = r.json()["analyse"]["resultat"]
    assert res["classement"] == [1, 2] and res["offres"][0]["montant_retenu"] == 148750 and res["non_renseignees"] == 1
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Fournisseur", "TTC", "Conformité"])
    ws.append(["A", 100, "oui"])
    ws.append(["B", 90, "non"])
    buf = io.BytesIO()
    wb.save(buf)
    r = c.post(URL, content=buf.getvalue(), headers={"content-type": "application/octet-stream"})
    assert r.status_code == 200 and r.json()["analyse"]["resultat"]["classement"] == [1]


@pytest.mark.parametrize("corps,type_", [
    (b"", "text/csv"),
    (b"Soumissionnaire;TTC\n", "text/csv"),
    (b"Prix;TTC\nA;1\n", "text/csv"),
    (b"Soumissionnaire;TTC;Conforme\nA;1;peut-etre\n", "text/csv"),
    (b'{"offres": []}', "application/json"),
    (b'{"offres": [{"soumissionnaire": "A", "montant_ttc": -5}]}', "application/json"),
    (b'{"offres": [{"soumissionnaire": "A", "montant_ht": 5}, {"soumissionnaire": "B", "montant_ttc": 5}]}', "application/json"),
])
def test_api_entrees_invalides_422(corps, type_):
    assert c.post(URL, content=corps, headers={"content-type": type_}).status_code == 422


def test_textes_trois_langues_memes_chiffres():
    res = offres.comparer_offres([offre("A", 148750), offre("B", 154700), offre("C", 107100)]).resultat
    chiffres = lambda t: sorted(set(__import__("re").findall(r"\d[\d ]*\d|\d", t.replace(" ", " "))))
    fr, ar, tn = (comparatif.message(res, x) for x in ("fr", "ar", "tn"))
    assert "148 750" in fr and "148 750" in ar and "148 750" in tn
    assert "{" not in fr + ar + tn


def test_openapi_publie_le_schema_de_la_demande():
    """npm run gen:api needs the request schema in components, not only a dangling $ref."""
    from app.main import app
    o = app.openapi()
    corps = o["paths"]["/api/marches/offres/comparer"]["post"]["requestBody"]["content"]
    assert corps["application/json"]["schema"] == {"$ref": "#/components/schemas/DemandeComparaison"}
    assert "text/csv" in corps and any("spreadsheetml" in t for t in corps)
    sc = o["components"]["schemas"]
    assert {"DemandeComparaison", "Offre", "LigneOffre"} <= set(sc)
    assert sc["DemandeComparaison"]["properties"]["offres"]["items"] == {"$ref": "#/components/schemas/Offre"}
    conforme = sc["Offre"]["properties"]["conforme"]
    assert {"type": "boolean"} in conforme["anyOf"] and {"type": "null"} in conforme["anyOf"]  # bool | None
    assert sc["Offre"]["properties"]["lignes"]["items"] == {"$ref": "#/components/schemas/LigneOffre"}
    assert set(sc["DemandeComparaison"]["required"]) == {"offres"}
    # every $ref of the document resolves
    import json, re
    for ref in set(re.findall(r'"\$ref": "#/components/schemas/([^"]+)"', json.dumps(o))):
        assert ref in sc, ref
