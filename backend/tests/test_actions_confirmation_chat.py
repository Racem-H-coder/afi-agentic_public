"""« oui, confirme » typed in the chat executes nothing: the answer says that only the button + PIN confirm (5 languages)."""
import sqlite3

import pytest

from app.marches import actions
from app.marches.ingest_excel import db_path

from tests.test_actions_admin import c, chat, proposer  # noqa: F401  (fixtures)

PHRASES = [("fr", "oui, confirme"), ("ar", "نعم، أكّد"), ("arabizi", "ey, akked"), ("en", "yes, confirm"),
           ("derja_ar", "إي، أكّد"), ("fr", "Confirme !"), ("en", "Confirm it"), ("fr", "ok, confirme")]


@pytest.mark.parametrize("role", ["admin_juridique", "dg", "agent_marches", None])
@pytest.mark.parametrize("langue,message", PHRASES)
def test_confirmation_tapee_n_execute_rien(c, langue, message, role):  # noqa: F811
    r = chat(c, message, role=role)
    assert r["intention"] == "confirmation_chat" and r["action_proposee"] is None
    assert langue == "derja_ar" or r["langue"] == langue
    assert actions.T[actions._l(r["langue"])]["confirmation_chat"] == r["reponse"]
    assert "PIN" in r["reponse"] or "السري" in r["reponse"]


def test_langue_de_la_reponse(c):  # noqa: F811
    assert "bouton" in chat(c, "oui, confirme")["reponse"]
    assert "button" in chat(c, "yes, confirm")["reponse"]
    assert "زر" in chat(c, "نعم، أكّد")["reponse"]


def test_une_proposition_en_attente_reste_en_attente(c):  # noqa: F811
    a = proposer(c)
    chat(c, "oui, confirme")
    with sqlite3.connect(db_path()) as con:
        assert con.execute("SELECT statut FROM actions_proposees WHERE id=?", (a["id"],)).fetchone()[0] == "proposee"
        assert con.execute("SELECT count(*) FROM saisies_marches").fetchone()[0] == 0


@pytest.mark.parametrize("question", ["Peux-tu confirmer le délai de l'article 72 ?",
                                      "confirme-moi le délai de la commission de contrôle",
                                      "Valide le marché 05/2026"])
def test_autres_phrases_ne_sont_pas_la_confirmation(c, question):  # noqa: F811
    assert chat(c, question)["intention"] != "confirmation_chat"
