"""Timestamped audit log (questions, tools, sources, answers) in SQLite, with user reports on answers."""
import json
import sqlite3
from datetime import datetime

from app.marches.ingest_excel import db_path

COLONNES = "horodatage, question, langue, outils, sources, reponse, avertissements, mode_llm, from_cache"


def journaliser(question, langue, outils, sources, reponse, avertissements, mode_llm, db=None, from_cache=False) -> int:
    """-> audit id (rowid), returned to the client so that an answer can be reported."""
    db = db or db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as con:
        con.execute(f"CREATE TABLE IF NOT EXISTS audit ({COLONNES})")
        if "from_cache" not in {r[1] for r in con.execute("PRAGMA table_info(audit)")}:  # audit tables from before
            con.execute("ALTER TABLE audit ADD COLUMN from_cache")
        cur = con.execute(f"INSERT INTO audit ({COLONNES}) VALUES (?,?,?,?,?,?,?,?,?)",
                          (datetime.now().isoformat(timespec="seconds"), question, langue,
                           json.dumps(outils, ensure_ascii=False, default=str),
                           json.dumps(sources, ensure_ascii=False, default=str), reponse,
                           json.dumps(avertissements, ensure_ascii=False), mode_llm, int(from_cache)))
        return cur.lastrowid


def signaler(audit_id: int, motif: str, db=None) -> dict | None:
    """Report on an answer, stored next to its audit entry. None if the audit entry does not exist."""
    db = db or db_path()
    if not db.exists():
        return None
    with sqlite3.connect(db) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='audit'").fetchone() or \
                not con.execute("SELECT 1 FROM audit WHERE rowid = ?", (audit_id,)).fetchone():
            return None
        con.execute("CREATE TABLE IF NOT EXISTS signalement (audit_id INTEGER, horodatage, motif)")
        h = datetime.now().isoformat(timespec="seconds")
        cur = con.execute("INSERT INTO signalement VALUES (?,?,?)", (audit_id, h, motif))
        return {"id": cur.lastrowid, "audit_id": audit_id, "horodatage": h, "motif": motif}


def journaliser_action(evenement: str, action_id: str, role: str | None, avant, apres, db=None):
    """Proposal, confirmation, cancellation, undo of an assistant entry: who (role), when, before, after."""
    db = db or db_path()
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE IF NOT EXISTS audit_actions (horodatage, action_id, evenement, role, avant, apres)")
        con.execute("INSERT INTO audit_actions VALUES (?,?,?,?,?,?)",
                    (datetime.now().isoformat(timespec="seconds"), action_id, evenement, role,
                     json.dumps(avant, ensure_ascii=False, default=str), json.dumps(apres, ensure_ascii=False, default=str)))


def journal_action(action_id: str, db=None) -> list[dict]:
    with sqlite3.connect(db or db_path()) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='audit_actions'").fetchone():
            return []
        return [{"horodatage": h, "evenement": e, "role": r, "avant": json.loads(a), "apres": json.loads(p)}
                for h, e, r, a, p in con.execute("SELECT horodatage, evenement, role, avant, apres FROM audit_actions "
                                                 "WHERE action_id = ? ORDER BY rowid", (action_id,))]


def signalements(con, ids: list[int]) -> dict[int, list[dict]]:
    if not ids or not con.execute("SELECT 1 FROM sqlite_master WHERE name='signalement'").fetchone():
        return {}
    out: dict[int, list[dict]] = {}
    q = f"SELECT audit_id, horodatage, motif FROM signalement WHERE audit_id IN ({','.join('?' * len(ids))}) ORDER BY rowid"
    for a, h, m in con.execute(q, ids):
        out.setdefault(a, []).append({"horodatage": h, "motif": m})
    return out
