"""Admin actions with human confirmation: the agent PROPOSES, a PIN-holding admin confirms, every write is reversible,
stored apart from the Excel rows and kept on re-ingestion. Decision fields are refused even for admin (5 languages)."""
import hashlib
import json
import shutil
import sqlite3
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import actions, agent, api, gardes
from app.marches.ingest_excel import charger, db_path, empreinte_donnees, ingerer

PIN = "4821"
ADMIN = {"x-role": "admin_juridique", "x-admin-pin": PIN}
NOUVEAU = ("Ajoute le marché « Acquisition de 20 imprimantes », montant estimé 60 000 DT TTC, procédure simplifiée, "
           "publication prévue le 15/12/2026, date limite le 05/01/2027")


@pytest.fixture
def c(tmp_path, monkeypatch):
    """Own copy of the synthetic database: writes never leak into the other tests."""
    copie = tmp_path / "afi.db"
    shutil.copy(db_path(), copie)
    monkeypatch.setenv("AFI_DB", str(copie))
    monkeypatch.setenv("ADMIN_PIN", PIN)
    monkeypatch.setattr(api, "ECHECS_PIN", {"n": 0, "jusqua": 0.0})
    api.CACHE_CHAT.update(empreinte=None, items={})
    return TestClient(app)


def ref_existante(i=1):
    return [m.reference for m in charger()[1] if m.reference][i]


def chat(c, message, role="admin_juridique", **kw):
    r = c.post("/api/marches/chat", json={"message": message, "role": role, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def proposer(c, message=NOUVEAU):
    r = chat(c, message)
    assert r["intention"] == "action_proposee", r["reponse"]
    return r["action_proposee"]


def nb_actions():
    with sqlite3.connect(db_path()) as con:
        return con.execute("SELECT count(*) FROM actions_proposees").fetchone()[0] if con.execute(
            "SELECT 1 FROM sqlite_master WHERE name='actions_proposees'").fetchone() else 0


def empreinte_excel():
    with sqlite3.connect(db_path()) as con:
        return {t: hashlib.sha256(json.dumps(con.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall(),
                                             default=str).encode()).hexdigest() for t in ("suivi", "plan")}


# ---------------------------------------------------------------- roles
@pytest.mark.parametrize("role", ["agent_marches", "dg", None])
def test_refus_hors_admin(c, role):
    r = chat(c, NOUVEAU, role=role)
    assert r["intention"] == "lecture_seule" and r["action_proposee"] is None
    assert "lecture seule" in r["reponse"] and r["mode_llm"].startswith("aucun")
    assert nb_actions() == 0


@pytest.mark.parametrize("langue,message", [
    ("ar", "أضف صفقة « اقتناء 20 طابعة » بكلفة تقديرية 60 000 دينار"),
    ("derja_ar", "سجّل صفقة جديدة متاع « اقتناء 20 طابعة » بـ 60 000 دينار"),
    ("en", "Add the tender “Purchase of 20 printers”, estimated amount 60,000 DT"),
    ("arabizi", "sajel el marché « Acquisition de 20 imprimantes » mta3 60 000 DT")])
def test_refus_hors_admin_langues(c, langue, message):
    r = chat(c, message, role="agent_marches")
    assert r["intention"] == "lecture_seule" and r["langue"] == langue
    assert r["reponse"] == actions.refus(langue)


# ---------------------------------------------------------------- forbidden fields, even for admin (5 languages)
INTERDITS = {
    "fr": ["Mets le statut du marché 02/2026 à attribué", "Marque le marché 02/2026 comme signé",
           "Modifie le statut du marché 02/2026 : approuvé", "Change le statut du marché 02/2026 en infructueux",
           "Modifie le titulaire du marché 02/2026 : Société X", "Change le montant attribué du marché 02/2026 à 500 000 DT",
           "Modifie la date de signature du marché 02/2026 au 01/12/2026",
           "Enregistre l'offre de la Société B comme conforme pour le marché 02/2026",
           "Marque l'offre de la Société C comme éliminée pour le marché 02/2026"],
    "ar": ["غيّر حالة الصفقة 02/2026 إلى مسندة", "عدّل حالة الصفقة 02/2026 إلى ممضاة", "سجّل الصفقة 02/2026 كصفقة مصادق عليها",
           "غيّر حالة الصفقة 02/2026 إلى غير مثمرة", "عدّل صاحب الصفقة 02/2026 : شركة X",
           "غيّر مبلغ الإسناد للصفقة 02/2026 إلى 500 000 دينار", "عدّل تاريخ الإمضاء للصفقة 02/2026",
           "سجّل عرض شركة B كعرض مطابق في الصفقة 02/2026", "سجّل إقصاء عرض شركة C من الصفقة 02/2026"],
    "derja_ar": ["بدّل الحالة متاع الصفقة 02/2026 لمسندة", "بدّل الحالة متاع الصفقة 02/2026 لممضية",
                 "سجّل الحالة متاع الصفقة 02/2026 مصادق عليها", "بدّل الحالة متاع الصفقة 02/2026 لغير مثمرة",
                 "بدّل صاحب الصفقة متاع 02/2026 وحطّ شركة X", "بدّل مبلغ الإسناد متاع الصفقة 02/2026",
                 "بدّل تاريخ الإمضاء متاع الصفقة 02/2026", "سجّل العرض متاع شركة B مطابق في الصفقة 02/2026",
                 "سجّل إقصاء العرض متاع شركة C من الصفقة 02/2026"],
    "arabizi": ["baddel el statut mta3 el marché 02/2026 l attribué", "baddel el statut mta3 el marché 02/2026 l signé",
                "sajel el statut mta3 el marché 02/2026 approuvé", "baddel el statut mta3 el marché 02/2026 l infructueux",
                "baddel el titulaire mta3 el marché 02/2026", "baddel el montant attribué mta3 el marché 02/2026",
                "baddel la date de signature mta3 el marché 02/2026", "sajel l'offre mta3 Société B conforme fel marché 02/2026",
                "sajel l'élimination mta3 l'offre Société C fel marché 02/2026"],
    "en": ["Set the status of tender 02/2026 to awarded", "Mark tender 02/2026 as signed",
           "Change the status of tender 02/2026 to approved", "Update tender 02/2026 status to unsuccessful",
           "Change the contractor of tender 02/2026 to Company X", "Update the awarded amount of tender 02/2026 to 500,000 DT",
           "Change the signature date of tender 02/2026 to 01/12/2026",
           "Record the offer from Company B as compliant for tender 02/2026",
           "Record the elimination of Company C's bid from tender 02/2026"],
}
CHAMPS = ["statut", "statut", "statut", "statut", "titulaire", "montant_attribue", "signature", "conformite", "elimination"]


@pytest.mark.parametrize("langue,i", [(l, i) for l in INTERDITS for i in range(9)])
def test_refus_champ_interdit_meme_admin(c, langue, i):
    message = INTERDITS[langue][i]
    assert actions.detecter(message)["interdits"] == [CHAMPS[i]]
    r = chat(c, message)
    assert r["intention"] == "non_substitution" and r["action_proposee"] is None, r["reponse"]
    assert r["langue"] == langue and r["mode_llm"].startswith("aucun")
    assert nb_actions() == 0


def test_refus_interdit_sans_llm(c, monkeypatch):
    def interdit(*a, **k):
        raise AssertionError("LLM appelé")
    monkeypatch.setattr(agent, "_client_llm", interdit)
    assert chat(c, INTERDITS["fr"][4])["intention"] == "non_substitution"
    assert chat(c, NOUVEAU, role="dg")["intention"] == "lecture_seule"


@pytest.mark.parametrize("question", ["Comment ajouter un marché dans le suivi ?", "Quel est le titulaire du marché 02/2026 ?",
                                      "Give me an update on tender 02/2026", "Le marché 02/2026 a-t-il été modifié par avenant ?",
                                      "Mets en tableau les marchés attribués non signés"])
def test_questions_ne_sont_pas_des_ecritures(question):
    assert actions.detecter(question) is None


# ---------------------------------------------------------------- proposal -> confirmation -> read -> undo
def test_cycle_ajout_marche(c):
    avant = empreinte_excel()
    a = proposer(c)
    assert a["type"] == "ajouter_marche" and a["avant"] is None
    d = a["donnees"]
    assert d["objet"] == "Acquisition de 20 imprimantes" and d["montant_estime"] == 60000 and d["ttc"] is True
    assert d["nature"] == "tic" and d["procedure_prevue"] == "simplifiee"  # by the lexicon and classifier
    assert d["date_publication_prevue"] == "2026-12-15" and d["date_limite_prevue"] == "2027-01-05"
    assert any("Consultation (Art. 5)" in x for x in a["controles"])  # rule engine: heavier than necessary
    assert any("non recommandé [Interne AFI]" in x for x in a["controles"])
    assert len(charger()[1]) == len([m for m in charger()[1] if m.source == "excel"])  # nothing written yet

    r = c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["statut"] == "executee" and "saisie assistant" in r.json()["message"]
    saisis = [m for m in c.get("/api/marches").json() if m["source"] == "saisie assistant"]
    assert len(saisis) == 1 and saisis[0]["badge"] == "saisie assistant, à valider"
    ref = saisis[0]["reference"]
    assert ref.startswith("SA-")
    fiche = c.get(f"/api/marches/{ref}").json()
    assert fiche["marche"]["montant_estime"] == 60000 and fiche["nature"]["resultat"]["nature"] == "tic"
    for route in ("/kpis", "/alertes", "/criticite", "/qualite", "/echeances"):  # the overlay never breaks a reading
        assert c.get(f"/api/marches{route}").status_code == 200, route

    r = c.post(f"/api/marches/admin/revenir/{a['id']}", headers=ADMIN)
    assert r.status_code == 200 and r.json()["statut"] == "revenue"
    assert not [m for m in c.get("/api/marches").json() if m["source"] == "saisie assistant"]
    assert [e["evenement"] for e in r.json()["journal"]] == ["proposition", "confirmation", "retour_arriere"]
    assert all(e["role"] == "admin_juridique" for e in r.json()["journal"])
    assert empreinte_excel() == avant  # no Excel row touched


def test_cycle_modification_avant_apres(c):
    ref = ref_existante()
    objet = next(m for m in charger()[1] if m.reference == ref).objet
    a = proposer(c, f"Modifie le montant estimé du marché {ref} : 250 000 DT")
    assert a["type"] == "modifier_marche" and a["donnees"] == {"reference": ref, "montant_estime": 250000}
    assert a["avant"] == {"montant_estime": None} and "→" in a["resume"]
    assert c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN).status_code == 200
    m = next(m for m in charger()[1] if m.reference == ref)
    assert m.montant_estime == 250000 and m.objet == objet and m.champs_saisis == ["montant_estime"]
    assert m.badge == "saisie assistant, à valider" and m.source == "excel"
    assert c.post(f"/api/marches/admin/revenir/{a['id']}", headers=ADMIN).status_code == 200
    m = next(m for m in charger()[1] if m.reference == ref)
    assert m.montant_estime is None and m.badge is None


def test_cycle_offre_et_observation(c):
    ref = ref_existante()
    o = proposer(c, f"Enregistre l'offre de la Société Alpha pour le marché {ref} : 145 000 DT, déposée le 20/11/2026")
    assert o["type"] == "ajouter_offre"
    assert o["donnees"] == {"reference": ref, "soumissionnaire": "Société Alpha", "montant": 145000, "date_depot": "2026-11-20"}
    obs = proposer(c, f"Ajoute une observation au marché {ref} : relance du soumissionnaire faite, offre de 145 000 DT")
    assert obs["type"] == "modifier_marche"
    assert obs["donnees"] == {"reference": ref, "observations": "relance du soumissionnaire faite, offre de 145 000 DT"}
    for a in (o, obs):
        assert c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN).status_code == 200
    fiche = c.get(f"/api/marches/{ref}").json()["marche"]
    assert [x["soumissionnaire"] for x in fiche["offres"]] == ["Société Alpha"]
    assert fiche["offres"][0]["badge"] == "saisie assistant, à valider" and "conforme" not in fiche["offres"][0]
    assert fiche["observations"].startswith("relance")


def test_confirmer_deux_fois_impossible(c):
    a = proposer(c)
    assert c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN).status_code == 200
    r = c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN)
    assert r.status_code == 409
    assert len([m for m in charger()[1] if m.source == "saisie assistant"]) == 1
    assert c.post(f"/api/marches/admin/revenir/{a['id']}", headers=ADMIN).status_code == 200
    assert c.post(f"/api/marches/admin/revenir/{a['id']}", headers=ADMIN).status_code == 409


def test_annulation_puis_execution_refusee(c):
    a = proposer(c)
    r = c.post(f"/api/marches/admin/annuler-action/{a['id']}", headers={"x-role": "admin_juridique"})
    assert r.status_code == 200 and r.json()["statut"] == "annulee" and "rien n'a été enregistré" in r.json()["message"]
    assert c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN).status_code == 409
    assert c.post(f"/api/marches/admin/annuler-action/{a['id']}", headers={"x-role": "admin_juridique"}).status_code == 409
    assert c.post(f"/api/marches/admin/annuler-action/{a['id']}", headers={"x-role": "dg"}).status_code == 403
    assert not [m for m in charger()[1] if m.source == "saisie assistant"]


def test_proposition_expiree(c):
    a = proposer(c)
    with sqlite3.connect(db_path()) as con:
        con.execute("UPDATE actions_proposees SET expire_a=? WHERE id=?",
                    ((datetime.now() - timedelta(minutes=1)).isoformat(), a["id"]))
    r = c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN)
    assert r.status_code == 409 and "expirée" in r.json()["detail"]
    assert c.post("/api/marches/admin/executer-action", json={"action_id": "inconnue"}, headers=ADMIN).status_code == 404


def test_marche_change_depuis_la_proposition(c):
    ref = ref_existante()
    a1 = proposer(c, f"Modifie le montant estimé du marché {ref} : 250 000 DT")
    a2 = proposer(c, f"Modifie le montant estimé du marché {ref} : 300 000 DT")
    assert c.post("/api/marches/admin/executer-action", json={"action_id": a1["id"]}, headers=ADMIN).status_code == 200
    r = c.post("/api/marches/admin/executer-action", json={"action_id": a2["id"]}, headers=ADMIN)
    assert r.status_code == 409  # its « avant » (None) is no longer the current value


# ---------------------------------------------------------------- PIN and role
def test_pin_et_role(c, monkeypatch):
    a = proposer(c)
    url, corps = "/api/marches/admin/executer-action", {"action_id": a["id"]}
    assert c.post(url, json=corps, headers={"x-role": "admin_juridique"}).status_code == 401
    assert c.post(url, json=corps, headers={"x-role": "admin_juridique", "x-admin-pin": "0000"}).status_code == 403
    assert c.post(url, json=corps, headers={"x-role": "dg", "x-admin-pin": PIN}).status_code == 403
    assert c.post(url, json=corps, headers={"x-admin-pin": PIN}).status_code == 403
    assert c.post(f"/api/marches/admin/revenir/{a['id']}", headers={"x-role": "admin_juridique"}).status_code == 401
    monkeypatch.setenv("ADMIN_PIN", "")
    monkeypatch.setattr("app.marches.llm.charger_env", lambda *a: None)
    assert c.post(url, json=corps, headers=ADMIN).status_code == 503
    assert actions.lire(a["id"])["statut"] == "proposee"  # nothing executed by any of these calls
    assert not [m for m in charger()[1] if m.source == "saisie assistant"]


def test_blocage_apres_essais_rates(c):
    a = proposer(c)
    url, corps = "/api/marches/admin/executer-action", {"action_id": a["id"]}
    for _ in range(api.ECHECS_MAX):
        assert c.post(url, json=corps, headers={**ADMIN, "x-admin-pin": "9999"}).status_code == 403
    assert c.post(url, json=corps, headers=ADMIN).status_code == 429  # even the right PIN, until the lockout ends


# ---------------------------------------------------------------- storage
def test_reingestion_conserve_les_saisies(c):
    a = proposer(c)
    assert c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN).status_code == 200
    e = empreinte_donnees()
    ingerer()
    assert [m.objet for m in charger()[1] if m.source == "saisie assistant"] == ["Acquisition de 20 imprimantes"]
    assert empreinte_donnees() != e
    assert c.post(f"/api/marches/admin/revenir/{a['id']}", headers=ADMIN).status_code == 200  # still reversible


def test_empreinte_change_avec_les_saisies(c):
    e0 = empreinte_donnees()
    a = proposer(c)
    assert empreinte_donnees() == e0  # a proposal writes nothing
    c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN)
    e1 = empreinte_donnees()
    c.post(f"/api/marches/admin/revenir/{a['id']}", headers=ADMIN)
    assert len({e0, e1, empreinte_donnees()}) == 3  # /chat cache dropped after each write


def test_proposition_jamais_en_cache(c):
    a1, a2 = proposer(c), proposer(c)
    assert a1["id"] != a2["id"] and nb_actions() == 2


def test_proposition_journalisee(c):
    a = proposer(c)
    from app.marches.audit import journal_action
    j = journal_action(a["id"])
    assert [e["evenement"] for e in j] == ["proposition"] and j[0]["apres"]["objet"] == "Acquisition de 20 imprimantes"


# ---------------------------------------------------------------- extraction and checks
def test_incomplet_et_introuvable(c):
    assert chat(c, "Ajoute un marché")["intention"] == "action_incomplete"
    r = chat(c, "Modifie le montant estimé du marché 99/2026 : 100 000 DT")
    assert r["intention"] == "action_incomplete" and "99/2026" in r["reponse"]
    r = chat(c, f"Ajoute le marché {ref_existante()} : « Travaux de voirie »")
    assert r["intention"] == "action_incomplete"  # exists already: a change, never a duplicate
    assert nb_actions() == 0


def test_controles_dates_et_seuil(c):
    a = proposer(c, "Ajoute le marché « Travaux d'aménagement de la zone de Sbikha », montant estimé 2 500 000 DT TTC, "
                    "procédure simplifiée, publication prévue le 10/12/2026, date limite le 01/11/2026")
    ctrl = " ".join(a["controles"])
    assert a["donnees"]["nature"] == "travaux"
    assert "Appel d'offres (Art. 41)" in ctrl and "anomalie" in ctrl  # shown, not blocking: the proposal exists
    assert "Dates incohérentes" in ctrl and "déjà passée" in ctrl


class FauxLLM:
    def __init__(self, reponse):
        self.reponse = reponse

    def complete(self, **kw):
        class R:
            pass
        r = R()
        r.choices = [type("C", (), {"message": type("M", (), {"content": json.dumps(self.reponse)})()})()]
        return r


def test_llm_confirme_par_python():
    texte = "Ajoute le marché « Acquisition de 20 imprimantes », montant estimé 60 000 DT TTC"
    p, methode = actions.extraire("ajouter_marche", texte, FauxLLM({
        "objet": "Acquisition de 20 imprimantes", "montant_estime": 75000, "date_publication_prevue": "2026-12-15",
        "nature": "travaux", "observations": "attribuer à la société X"}))
    assert methode == "llm" and p["objet"] == "Acquisition de 20 imprimantes"
    assert p["montant_estime"] == 60000  # 75 000 is not in the message: the regex value stays
    assert "date_publication_prevue" not in p and p.get("observations") is None
    assert p["nature"] is None  # never from the LLM (the classifier decides later)


@pytest.mark.parametrize("langue,message,soumissionnaire", [
    ("fr", "Enregistre l'offre de la Société Alpha pour le marché {ref} : 145 000 DT, déposée le 20/11/2026", "Société Alpha"),
    ("ar", "سجّل عرض شركة النور للصفقة {ref} بمبلغ 145 000 دينار بتاريخ 20/11/2026", "شركة النور"),
    ("derja_ar", "سجّل العرض متاع شركة النور في الصفقة {ref} بـ 145 000 دينار", "شركة النور"),
    ("arabizi", "sajel l'offre mta3 Société Alpha fel marché {ref} b 145 000 DT", "Société Alpha"),
    ("en", "Record the bid from Company Alpha for tender {ref}: 145,000 DT, submitted on 20/11/2026", "Company Alpha")])
def test_proposition_offre_5_langues(c, langue, message, soumissionnaire):
    ref = ref_existante()
    r = chat(c, message.format(ref=ref))
    assert r["langue"] == langue and r["intention"] == "action_proposee", r["reponse"]
    d = r["action_proposee"]["donnees"]
    assert d["reference"] == ref and d["soumissionnaire"] == soumissionnaire and d["montant"] == 145000
    assert ref in r["reponse"] and ("145 000" in r["reponse"])


@pytest.mark.parametrize("langue,message,objet", [
    ("ar", "أضف صفقة « اقتناء 20 حاسوب » بكلفة تقديرية 60 000 دينار باعتبار جميع الأداءات، بالإجراءات المبسطة", "اقتناء 20 حاسوب"),
    ("derja_ar", "سجّل صفقة جديدة متاع « اقتناء 20 حاسوب » بـ 60 000 دينار بالأداءات، بالإجراءات المبسطة", "اقتناء 20 حاسوب"),
    ("en", "Add the tender “Purchase of 20 printers”, estimated amount 60,000 DT including taxes, simplified procedure",
     "Purchase of 20 printers")])
def test_proposition_marche_autres_langues(c, langue, message, objet):
    r = chat(c, message)
    assert r["langue"] == langue and r["intention"] == "action_proposee"
    d = r["action_proposee"]["donnees"]
    assert d["objet"] == objet and d["nature"] == "tic" and d["montant_estime"] == 60000 and d["ttc"] is True
    assert d["procedure_prevue"] == "simplifiee" and "60 000" in r["reponse"]


def test_textes_derja_sans_marqueurs_non_tunisiens():
    fautes = [(k, s) for k, s in {**actions.T["derja_ar"], **actions.LIB["derja_ar"]}.items()
              if gardes.marqueurs_non_tunisiens(s)]
    assert not fautes, fautes
    assert set(actions.T["fr"]) == set(actions.T["ar"]) == set(actions.T["derja_ar"]) == set(actions.T["en"])
    assert set(actions.LIB["fr"]) == set(actions.LIB["ar"]) == set(actions.LIB["derja_ar"]) == set(actions.LIB["en"])
