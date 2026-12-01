"""AFI Excel files -> SQLite (backend/data/afi.db).

    python -m app.marches.ingest_excel          (from backend/)
"""
import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import warnings
from datetime import date, datetime
from pathlib import Path

import openpyxl

from app.marches.models import LignePlan, LigneSuivi, Marche
from app.marches.rules.delais import ajouter_jours_ouvrables
from app.marches.rules.seuils import normaliser

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"
DB = ROOT / "backend" / "data" / "afi.db"
SUIVI_XLSX = RAW / "suivi_ao_2026.xlsx"
PLAN_XLSX = RAW / "plan_previsionnel_2026.xlsx"


def raw_dir() -> Path:  # AFI_RAW / AFI_DB point to another dataset (e.g. synthetic data for tests and eval)
    return Path(os.environ.get("AFI_RAW", RAW))


def db_path() -> Path:
    return Path(os.environ.get("AFI_DB", DB))

MOIS = {"جانفي": 1, "حانفي": 1, "فيفري": 2, "مارس": 3, "افريل": 4, "ماي": 5, "جوان": 6, "جويلية": 7,
        "اوت": 8, "سبتمبر": 9, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12}
DATES_AO = ["preparation_cdc", "annonce", "ouverture", "saisine_commission_achats",
            "transmission_commission_marches", "reponse_commission_marches", "publication_resultats",
            "notification", "debut_travaux"]
DATES_CS = ["preparation_cdc", "annonce", "ouverture", "saisine_commission_achats", "transmission_pdg",
            "avis_pdg", "publication_resultats", "notification", "debut_travaux"]
INFRUCTUEUX = "غير مثمر"


# ---------- cell parsers ----------
def texte(v) -> str | None:
    if v is None or (isinstance(v, str) and (not v.strip() or v.strip().startswith("#"))):
        return None
    s = str(v).strip()
    return None if s in ("0", "/") else s


def to_datetime(v) -> datetime | None:
    """datetime cell, or text 'dd/mm/yyyy[ hh:mm]'. Excel zero dates (1900) and #NUM! -> None."""
    if isinstance(v, datetime):
        return v if v.year >= 2000 else None
    s = texte(v)
    if not s:
        return None
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})(?:\s+(\d{1,2}):(\d{2}))?", s)
    if not m:
        return None
    d, mo, y, h, mi = m.groups()
    return datetime(int(y), int(mo), int(d), int(h or 0), int(mi or 0))


def to_date(v) -> date | None:
    dt_ = to_datetime(v)
    return dt_.date() if dt_ else None


def to_montant(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v) or None
    s = texte(v)
    if not s or INFRUCTUEUX in s:
        return None
    try:
        return float(s.replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def to_int(v) -> int | None:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def mois_arabe(v) -> str | None:
    """'فيفري 2026' -> '2026-02'; 'جويلية وأوت 2026' -> first month '2026-07'; unparsed -> raw text."""
    s = texte(v)
    if not s:
        return None
    t = normaliser(s)
    an = re.search(r"\d{4}", t)
    for mot in t.split():
        if mot in MOIS and an:
            return f"{an.group()}-{MOIS[mot]:02d}"
    return s


# ---------- suivi ----------
def lire_suivi(path: Path | None = None, qualite: list | None = None) -> list[LigneSuivi]:
    """`qualite`, if given, collects data-quality findings (served by GET /api/marches/qualite)."""
    qualite = qualite if qualite is not None else []
    path = path or raw_dir() / SUIVI_XLSX.name
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ws = openpyxl.load_workbook(path, data_only=True)["آجال الصفقات"]
    rows = list(ws.iter_rows(values_only=True))
    debut = next(i for i, r in enumerate(rows) if r[1] == "N°") + 1  # header row detected, not hardcoded
    entetes = rows[debut - 1]
    lignes, parent = [], None
    num_err, zero_dates, quinze = {}, 0, []
    for no_ligne, r in enumerate(rows[debut:], start=debut + 1):
        r = list(r) + [None] * (40 - len(r))
        objet = texte(r[3])
        if objet and "عدد طلبات" in objet:
            break  # recap lines at the bottom
        if r[1] is None and not texte(r[2]):
            continue
        for j, v in enumerate(r[:36]):
            if isinstance(v, str) and v.strip().startswith("#"):
                num_err.setdefault(str(entetes[j] or j).strip(), []).append(no_ligne)
            if isinstance(v, datetime) and v.year < 2000:
                zero_dates += 1
        d16, d17 = to_date(r[16]), to_date(r[17])
        if d16 and d17:
            quinze.append({"ligne": no_ligne, "envoi": d16.isoformat(), "excel_15j": d17.isoformat(),
                           "ecart_jours_calendaires": (d17 - d16).days,
                           "cdc_15j_ouvrables": ajouter_jours_ouvrables(d16, 15).isoformat()})
        ref_txt = texte(r[2]) or ""
        m = re.search(r"\d{2}/\d{4}", ref_txt)
        lot = ref_txt.replace(m.group(), "").strip() if m else None
        if r[1] is not None:
            parent = LigneSuivi(numero=int(r[1]))
        progression = texte(r[10]) or ""
        attributaire = texte(r[29])
        if not attributaire:
            pm = re.search(r"صاحب الصفقة:\s*(.*?)\s*في انتظار", progression)
            attributaire = pm.group(1).strip() if pm and pm.group(1).strip() else None
        infructueux = any(INFRUCTUEUX in (texte(x) or "") for x in (r[10], r[29], r[35]))
        if infructueux:
            attributaire = None
        plan_txt = texte(r[11]) if not isinstance(r[11], datetime) else None
        herite = parent if r[1] is None else None  # lot rows without N° inherit from the parent
        lignes.append(LigneSuivi(
            numero=parent.numero if parent else None,
            reference=m.group() if m else None,
            lot=lot or None,
            objet=objet or (herite and herite.objet),
            nature_ao={"عادية": "ordinaire", "وفق الإجراءات المبسطة": "simplifiee", "إطارية": "cadre"}.get(
                texte(r[5]) or "", herite.nature_ao if herite else None),
            delai_contractuel=to_int(r[6]) or (herite and herite.delai_contractuel),
            etat_texte=" | ".join(t for t in (texte(r[7]), texte(r[8]), texte(r[9])) if t) or None,
            progression=progression or None,
            attributaire=attributaire,
            infructueux=infructueux,
            non_programme=plan_txt is not None or (r[11] == "/"),
            date_insertion_plan=to_date(r[11]),
            date_insertion_tuneps=to_date(r[13]),
            date_ouverture=to_datetime(r[14]),
            date_envoi_evaluation=to_date(r[16]),
            date_reception_rapport=to_date(r[18]),
            autorisation_dg={"Oui": True, "Non": False}.get(texte(r[20]) or ""),
            date_limite_plus1=to_datetime(r[21]), j60=to_datetime(r[22]), j90=to_datetime(r[23]),
            j120=to_datetime(r[24]), j120_45=to_datetime(r[25]),
            num_cm=texte(r[26]), date_soumission_cm=to_date(r[27]), avis_cm=texte(r[28]),
            num_ca=texte(r[30]), date_ca=to_date(r[31]), observation_ca=texte(r[32]),
            date_signature_pdg=to_date(r[33]), date_enregistrement=to_date(r[34]),
            montant_contrat=to_montant(r[35]),
        ))
        if r[1] is not None:
            parent = lignes[-1]
    annees = [l.reference[-4:] for l in lignes if l.reference]
    courante = max(set(annees), key=annees.count)
    for l in lignes:
        if l.reference and l.reference[-4:] != courante and not l.lot:
            qualite.append({"code": "REFERENCE_ANNEE", "message": f"Référence « {l.reference} » (marché n° {l.numero}) : "
                            f"année différente de {courante}, coquille probable.", "details": {"numero": l.numero}})
    for col, ls in num_err.items():
        qualite.append({"code": "ERREUR_EXCEL", "message": f"{len(ls)} cellule(s) en erreur Excel (#NUM! …) dans la "
                        f"colonne « {col} », traitées comme vides.", "details": {"colonne": col, "lignes": ls}})
    if zero_dates:
        qualite.append({"code": "DATE_ZERO", "message": f"{zero_dates} date(s) Excel nulles (année 1900) traitées comme vides.",
                        "details": {}})
    if quinze:
        cal = sum(q["ecart_jours_calendaires"] == 15 for q in quinze)
        qualite.append({"code": "QUINZE_JOURS", "message": f"Colonne « 15 jours de dépouillement » : {cal}/{len(quinze)} lignes "
                        "= envoi + 15 jours calendaires, alors que le CDC prévoit 15 jours ouvrables (délai interne AFI).",
                        "details": {"lignes": quinze}})
    return lignes


def grouper(lignes: list[LigneSuivi]) -> list[Marche]:
    """Group lot rows under their parent N°. Parent fields come from the first row."""
    groupes: dict[int, list[LigneSuivi]] = {}
    for l in lignes:
        groupes.setdefault(l.numero, []).append(l)
    marches = []
    for numero, ls in groupes.items():
        tete = ls[0]
        m = Marche(**tete.model_dump())
        if len(ls) > 1 or tete.lot:
            m.lot = None
            m.lots = ls
            montants = [l.montant_contrat for l in ls if l.montant_contrat]
            m.montant_contrat = sum(montants) if montants else None
            m.infructueux = all(l.infructueux for l in ls)
            m.attributaire = ", ".join(dict.fromkeys(l.attributaire for l in ls if l.attributaire)) or None
            # lot-specific dates may be missing on the first row (e.g. 14/2026): take the first non-empty
            for champ in ("date_ca", "num_ca", "date_soumission_cm", "avis_cm", "date_signature_pdg"):
                if getattr(m, champ) is None:
                    setattr(m, champ, next((getattr(l, champ) for l in ls if getattr(l, champ)), None))
        marches.append(m)
    return marches


# ---------- plan ----------
def lire_plan(path: Path | None = None) -> list[LignePlan]:
    wb = openpyxl.load_workbook(path or raw_dir() / PLAN_XLSX.name, data_only=True)
    lignes = []
    for feuille, ws, cles in (("appel_offres", wb["طلبات العروض"], DATES_AO), ("consultation", wb["الإستشارات"], DATES_CS)):
        for r in ws.iter_rows(values_only=True):
            if not isinstance(r[0], int):
                continue
            if feuille == "appel_offres":
                proc_txt, fin, d0 = texte(r[5]), texte(r[6]), 7
                proc = "simplifiee" if proc_txt and "مبسطة" in proc_txt else "appel_offres"
            else:
                proc_txt, fin, d0, proc = None, texte(r[4]), 5, "consultation"
            lignes.append(LignePlan(
                feuille=feuille, numero=r[0], objet=texte(r[1]), cout_estime_dt=float(r[2]) * 1000,
                delai_jours=to_int(r[3]), procedure=proc, procedure_texte=proc_txt, financement=fin,
                dates_prevues={k: mois_arabe(r[d0 + i]) for i, k in enumerate(cles)}))
    return lignes


# ---------- SQLite ----------
def _ecrire(con, table: str, rows: list[dict]):
    cols = list(rows[0])
    con.execute(f"DROP TABLE IF EXISTS {table}")
    con.execute(f"CREATE TABLE {table} ({', '.join(cols)})")
    con.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * len(cols))})",
                    [[json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v for v in r.values()]
                     for r in rows])


def _sources(raw: Path | None = None) -> list[Path]:
    raw = raw or raw_dir()
    return [raw / PLAN_XLSX.name, raw / SUIVI_XLSX.name]


def sha_sources(raw: Path | None = None) -> str:
    """Hash of the two Excel files themselves (not of what was parsed): detects any change of the inputs."""
    h = hashlib.sha256()
    for f in _sources(raw):
        h.update(f.read_bytes())
    return h.hexdigest()


def ingerer(db: Path | None = None, declencheur: str = "manuel") -> tuple[int, int]:
    """Excel -> SQLite, in ONE transaction (a reader never sees a half-written base). The assistant's own tables
    (saisies_marches, corrections_marches, offres, audit_actions) and the audit are never touched."""
    db = db or db_path()
    qualite = []
    sources = sha_sources()
    suivi, plan = lire_suivi(qualite=qualite), lire_plan()
    db.parent.mkdir(parents=True, exist_ok=True)
    lignes_suivi, lignes_plan = [l.model_dump(mode="json") for l in suivi], [l.model_dump(mode="json") for l in plan]
    contenu = hashlib.sha256(json.dumps([lignes_suivi, lignes_plan], ensure_ascii=False, default=str).encode()).hexdigest()
    maintenant = datetime.now().isoformat()
    con = sqlite3.connect(db)
    try:
        con.execute("BEGIN IMMEDIATE")
        _ecrire(con, "suivi", lignes_suivi)
        _ecrire(con, "plan", lignes_plan)
        _ecrire(con, "qualite", qualite)
        # every ingestion gets a new fingerprint (time + content): /chat cache entries of the old data are dropped
        _ecrire(con, "ingestion", [{"horodatage": maintenant, "contenu": contenu, "sources": sources}])
        con.execute("CREATE TABLE IF NOT EXISTS ingestion_journal (horodatage, declencheur, sources, contenu, "
                    "lignes_suivi, lignes_plan)")
        con.execute("INSERT INTO ingestion_journal VALUES (?, ?, ?, ?, ?, ?)",
                    (maintenant, declencheur, sources, contenu, len(suivi), len(plan)))
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()
    LOG.info("ingestion %s : %d lignes de suivi, %d lignes de plan, sources %s", declencheur, len(suivi), len(plan), sources[:12])
    return len(suivi), len(plan)


# ---------- automatic re-ingestion ----------
LOG = logging.getLogger("afi.ingestion")
_SIGNATURES: dict[str, tuple] = {}  # database path -> (mtime_ns, size) of the sources at the last check
_VERROU = threading.Lock()


def _signature() -> tuple | None:
    try:
        return tuple((f.stat().st_mtime_ns, f.stat().st_size) for f in _sources())
    except OSError:
        return None  # a source is missing (or being replaced): nothing to compare


def reingerer_si_modifie(db: Path | None = None) -> bool:
    """Called before every read of the data: if an Excel source changed (mtime, then SHA-256 against the one stored at the
    last ingestion), re-ingest it. The `stat` of two files is all a call costs while nothing changed. Assistant entries are
    in their own tables and survive. A source that cannot be read (half-saved file) keeps the previous data and is retried
    at its next modification. AFI_AUTO_REINGEST=off disables it. -> True if a re-ingestion happened."""
    if os.environ.get("AFI_AUTO_REINGEST", "on").lower() == "off":
        return False
    db = db or db_path()
    sig = _signature()
    if sig is None or not db.exists() or _SIGNATURES.get(str(db)) == sig:
        return False
    with _VERROU:
        sig = _signature()
        if sig is None or _SIGNATURES.get(str(db)) == sig:
            return False
        _SIGNATURES[str(db)] = sig  # whatever happens next, this state is not retried until the files change again
        try:
            with sqlite3.connect(db) as con:
                ligne = con.execute("SELECT sources FROM ingestion").fetchone() if con.execute(
                    "SELECT 1 FROM pragma_table_info('ingestion') WHERE name='sources'").fetchone() else None
            if ligne and ligne[0] == sha_sources():
                return False  # touched, not changed
            ingerer(db, declencheur="auto")
            return True
        except Exception as e:  # noqa: BLE001 — never break a request over a file being saved
            LOG.warning("réingestion automatique impossible (%s) : données précédentes conservées", type(e).__name__)
            return False


def empreinte_donnees(db: Path | None = None) -> str | None:
    """Fingerprint of the last ingestion (None if the database or the table is absent)."""
    db = db or db_path()
    reingerer_si_modifie(db)
    if not db.exists():
        return None
    with sqlite3.connect(db) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='ingestion'").fetchone():
            return None
        r = con.execute("SELECT horodatage, contenu FROM ingestion").fetchone()
        from app.marches.actions import version
        saisies = version(con)  # a confirmed / undone assistant entry changes the data too
    return f"{r[0]}:{r[1][:16]}{saisies}" if r else None


def derniere_ingestion(db: Path | None = None) -> str | None:
    """ISO timestamp of the last ingestion (None if the base or the table is absent). Never triggers an ingestion."""
    db = db or db_path()
    if not db.exists():
        return None
    try:
        with sqlite3.connect(db) as con:
            r = con.execute("SELECT horodatage FROM ingestion").fetchone()
        return r[0] if r else None
    except sqlite3.Error:
        return None


def charger_qualite(db: Path | None = None) -> list[dict]:
    reingerer_si_modifie(db)
    with sqlite3.connect(db or db_path()) as con:
        return [{"code": c, "message": m, "details": json.loads(d)}
                for c, m, d in con.execute("SELECT code, message, details FROM qualite")]


def charger(db: Path | None = None) -> tuple[list[LignePlan], list[Marche]]:
    db = db or db_path()
    reingerer_si_modifie(db)
    if not db.exists():
        raise FileNotFoundError(f"{db} absent : lancer `python -m app.marches.ingest_excel`")
    with sqlite3.connect(db) as con:
        con.row_factory = sqlite3.Row
        suivi = [LigneSuivi(**dict(r)) for r in con.execute("SELECT * FROM suivi")]
        plan = [LignePlan(**{**dict(r), "dates_prevues": json.loads(r["dates_prevues"])})
                for r in con.execute("SELECT * FROM plan")]
        con.row_factory = None
        from app.marches.actions import surcouche, surcouche_plan
        return surcouche_plan(con, plan), surcouche(con, grouper(suivi))  # assistant entries (own tables, kept on re-ingestion)


if __name__ == "__main__":
    n_suivi, n_plan = ingerer()
    print(f"{db_path()}: {n_suivi} lignes de suivi, {n_plan} lignes de plan")
