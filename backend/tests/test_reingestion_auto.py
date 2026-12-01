"""Automatic re-ingestion: an Excel file of data/raw that changes (mtime, then SHA-256) is re-ingested at the next data call,
the assistant's entries survive, the date of the last ingestion is exposed (/api/health, /kpis), a half-saved file never
breaks a request. Own temporary raw folder + database: the shared synthetic data are never touched."""
import os
import sqlite3
import time

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.marches import api, ingest_excel as ie
from scripts.donnees_synthetiques import ecrire

PIN = "4821"
ADMIN = {"x-role": "admin_juridique", "x-admin-pin": PIN}
c = TestClient(app)


@pytest.fixture
def source(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    ecrire(raw)
    monkeypatch.setenv("AFI_RAW", str(raw))
    monkeypatch.setenv("AFI_DB", str(tmp_path / "afi.db"))
    monkeypatch.setenv("ADMIN_PIN", PIN)
    monkeypatch.delenv("AFI_AUTO_REINGEST", raising=False)
    monkeypatch.setattr(api, "ECHECS_PIN", {"n": 0, "jusqua": 0.0})
    api.CACHE_CHAT.update(empreinte=None, items={})
    ie.ingerer()
    return raw


def modifier_plan(raw, cout_milliers=12345):
    f = raw / ie.PLAN_XLSX.name
    wb = openpyxl.load_workbook(f)
    for row in wb["طلبات العروض"].iter_rows():
        if isinstance(row[0].value, int):
            row[2].value = cout_milliers
            break
    wb.save(f)
    os.utime(f, ns=(time.time_ns() + 5_000_000_000, time.time_ns() + 5_000_000_000))  # mtime surely different


def journal():
    with sqlite3.connect(ie.db_path()) as con:
        return con.execute("SELECT declencheur FROM ingestion_journal ORDER BY rowid").fetchall()


def test_rien_ne_change_rien_ne_se_passe(source):
    avant = ie.derniere_ingestion()
    assert ie.charger() and ie.reingerer_si_modifie() is False and ie.derniere_ingestion() == avant
    assert journal() == [("manuel",)]


def test_fichier_modifie_reingere_au_prochain_appel(source):
    avant, empreinte = ie.derniere_ingestion(), ie.empreinte_donnees()
    assert ie.charger()[0][0].cout_estime_dt != 12_345_000
    modifier_plan(source)
    plan, _ = ie.charger()  # the next data call
    assert plan[0].cout_estime_dt == 12_345_000
    assert ie.derniere_ingestion() != avant and ie.empreinte_donnees() != empreinte
    assert journal() == [("manuel",), ("auto",)]
    assert ie.reingerer_si_modifie() is False  # no second ingestion for the same file


def test_empreinte_donnees_declenche_aussi_la_reingestion(source):
    e = ie.empreinte_donnees()
    modifier_plan(source, 777)
    assert ie.empreinte_donnees() != e and ie.charger()[0][0].cout_estime_dt == 777_000


def test_touche_sans_changement_pas_de_reingestion(source):
    ie.charger()
    f = source / ie.SUIVI_XLSX.name
    os.utime(f, ns=(time.time_ns() + 9_000_000_000,) * 2)
    avant = ie.derniere_ingestion()
    assert ie.reingerer_si_modifie() is False and ie.derniere_ingestion() == avant and journal() == [("manuel",)]


def test_desactivable(source, monkeypatch):
    monkeypatch.setenv("AFI_AUTO_REINGEST", "off")
    modifier_plan(source)
    assert ie.charger()[0][0].cout_estime_dt != 12_345_000 and ie.reingerer_si_modifie() is False


def test_fichier_illisible_donnees_precedentes_conservees_puis_reprise(source):
    ie.charger()
    f = source / ie.PLAN_XLSX.name
    bon = f.read_bytes()
    f.write_bytes(b"PK\x03\x04 pas un classeur")  # half-saved
    os.utime(f, ns=(time.time_ns() + 6_000_000_000,) * 2)
    plan, marches = ie.charger()  # no exception
    assert plan and marches and journal() == [("manuel",)]
    assert c.get("/api/marches/kpis").status_code == 200
    f.write_bytes(bon)  # saved again
    modifier_plan(source, 4242)
    assert ie.charger()[0][0].cout_estime_dt == 4_242_000 and journal()[-1] == ("auto",)


def test_saisies_de_l_assistant_conservees(source):
    msg = ("Ajoute le marché « Acquisition de 20 imprimantes », montant estimé 60 000 DT TTC, procédure simplifiée, "
           "publication prévue le 15/12/2026, date limite le 05/01/2027")
    a = c.post("/api/marches/chat", json={"message": msg, "role": "admin_juridique"}).json()["action_proposee"]
    r = c.post("/api/marches/admin/executer-action", json={"action_id": a["id"]}, headers=ADMIN)
    assert r.status_code == 200, r.text
    assert any(m.source == "saisie assistant" for m in ie.charger()[1])
    modifier_plan(source)
    plan, marches = ie.charger()
    assert plan[0].cout_estime_dt == 12_345_000  # the Excel change is taken...
    saisis = [m for m in marches if m.source == "saisie assistant"]
    assert len(saisis) == 1 and saisis[0].objet == "Acquisition de 20 imprimantes"  # ...and the entry survived
    with sqlite3.connect(ie.db_path()) as con:  # the audit of the actions too
        assert con.execute("SELECT count(*) FROM audit_actions").fetchone()[0] >= 2


def test_date_de_derniere_ingestion_dans_health_et_kpis(source):
    h0, k0 = c.get("/api/health").json()["base"]["ingeree_le"], c.get("/api/marches/kpis").json()["ingeree_le"]
    assert h0 == k0 == ie.derniere_ingestion()
    modifier_plan(source)
    k1 = c.get("/api/marches/kpis").json()["ingeree_le"]  # a data route re-ingests
    assert k1 != k0 and c.get("/api/health").json()["base"]["ingeree_le"] == k1


def test_cache_du_chat_vide_apres_reingestion(source):
    q = {"message": "Quelle procédure pour des travaux à 350 000 DT TTC ?"}
    assert c.post("/api/marches/chat", json=q).json()["from_cache"] is False
    assert c.post("/api/marches/chat", json=q).json()["from_cache"] is True
    modifier_plan(source)
    assert c.post("/api/marches/chat", json=q).json()["from_cache"] is False


def test_base_absente_pas_de_creation_automatique(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    ecrire(raw)
    monkeypatch.setenv("AFI_RAW", str(raw))
    monkeypatch.setenv("AFI_DB", str(tmp_path / "absente.db"))
    assert ie.reingerer_si_modifie() is False and not (tmp_path / "absente.db").exists()
    with pytest.raises(FileNotFoundError):
        ie.charger()


def test_base_ancienne_sans_empreinte_des_sources_reingeree_une_fois(source):
    with sqlite3.connect(ie.db_path()) as con:  # a base built before this feature: no `sources` column
        h, ct = con.execute("SELECT horodatage, contenu FROM ingestion").fetchone()
        con.execute("DROP TABLE ingestion")
        con.execute("CREATE TABLE ingestion (horodatage, contenu)")
        con.execute("INSERT INTO ingestion VALUES (?, ?)", (h, ct))
    assert ie.charger() and journal()[-1] == ("auto",)
    ie._SIGNATURES.clear()
    assert ie.charger() and journal().count(("auto",)) == 1  # the new base carries the hash: not again
