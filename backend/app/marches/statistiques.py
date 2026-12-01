"""Chart series for the chat (intent `statistique`): computed in Python from the tracking table (SQLite), never by the
LLM. The data cover 2026 only: an « annual » question gets that single year, said so, never an extrapolation.
A marché without the date a series needs is excluded and counted (« N excluded »), never placed in a month."""
from collections import Counter
from datetime import date

from app.marches import gabarits, kpis
from app.marches.emplacements import LIBELLE_ETIQUETTE
from app.marches.models import Marche, ResultatRegle, Source
from app.marches.rules import preparation

ANNEE = 2026
# base -> (measure key in the chart rows, chart type, temporal)
BASES = {"lances": ("marches", "bar", True), "montants_attribues": ("montant", "line", True),
         "lots_infructueux": ("lots", "bar", True), "par_statut": ("marches", "bar", False),
         "par_nature": ("marches", "pie", False), "par_procedure": ("marches", "pie", False)}
FORMULES = {
    "lances": "marchés lancés, au mois de l'insertion TUNEPS (sinon de l'ouverture des plis)",
    "montants_attribues": "somme des montants des contrats attribués, au mois de la délibération du CA",
    "lots_infructueux": "lots infructueux (un marché sans lots compte pour un), au mois de l'ouverture des plis",
    "par_statut": "marchés suivis par statut (même calcul que le cockpit)",
    "par_nature": "marchés suivis par nature (classifieur des objets)",
    "par_procedure": "marchés suivis par procédure (colonne « nature d'AO » du suivi)",
}
STATUTS = ["non_lance", "en_publication", "ouvert", "en_evaluation", "attribue", "attribue_non_signe", "signe", "infructueux"]
NATURES = ["travaux", "fournitures_services", "tic", "etudes"]
PROCEDURES = ["ordinaire", "simplifiee", "cadre"]


def _points(base: str, marches: list[Marche], auj: date) -> list[tuple]:
    """-> [(date or None, value)] for a temporal base, [(category or None, 1)] otherwise."""
    if base == "lances":
        return [(m.date_insertion_tuneps or m.date_ouverture, 1) for m in marches]
    if base == "montants_attribues":
        return [(m.date_ca if m.montant_contrat else None, m.montant_contrat or 0) for m in marches
                if m.attributaire or m.montant_contrat]
    if base == "lots_infructueux":
        return [(u.date_ouverture or m.date_ouverture, 1) for m in marches for u in (m.lots or [m]) if u.infructueux]
    if base == "par_statut":
        return [(kpis.statut_marche(m, auj), 1) for m in marches]
    if base == "par_nature":
        return [(preparation.classer_besoin(m.objet or "").resultat["nature"], 1) for m in marches]
    return [(m.nature_ao, 1) for m in marches]


def serie(base: str, periode: str, marches: list[Marche], auj: date) -> ResultatRegle:
    mesure, type_, temporel = BASES[base]
    pts = _points(base, marches, auj)
    if temporel:
        garde = [(d, v) for d, v in pts if d is not None and d.year == ANNEE]
        if periode == "annee":
            cles = [str(ANNEE)]
            somme = {str(ANNEE): sum(v for _, v in garde)}
        else:
            fin = max([d.month for d, _ in garde] + [auj.month if auj.year == ANNEE else 12 if auj.year > ANNEE else 1])
            cles = [f"stat_mois_{i:02d}" for i in range(1, fin + 1)]
            somme = Counter()
            for d, v in garde:
                somme[f"stat_mois_{d.month:02d}"] += v
    else:
        ordre = {"par_statut": STATUTS, "par_nature": NATURES, "par_procedure": PROCEDURES}[base]
        prefixe = {"par_statut": "", "par_nature": "stat_nature_", "par_procedure": "stat_proc_"}[base]
        garde = [(c, v) for c, v in pts if c in ordre]
        n = Counter(c for c, _ in garde)
        cles = [prefixe + c for c in ordre if n[c]]  # empty categories are not drawn
        somme = {prefixe + c: n[c] for c in ordre}
    donnees = [{"x": c, "valeur": round(somme[c], 3)} for c in cles]
    total = round(sum(d["valeur"] for d in donnees), 3)
    haut = max((d["valeur"] for d in donnees), default=0)
    return ResultatRegle(
        resultat={"base": base, "serie": f"{base}_par_{'annee' if periode == 'annee' else 'mois'}" if temporel else base,
                  "mesure": mesure, "type": type_, "temporel": temporel, "periode": periode if temporel else None,
                  "annee": ANNEE, "donnees": donnees, "total": total, "exclus": len(pts) - len(garde),
                  "max_valeur": haut if total else None,
                  "max_x": [d["x"] for d in donnees if d["valeur"] == haut] if total else []},
        formule=FORMULES[base] + f" ; données {ANNEE} seulement, sans extrapolation",
        entrees={"base": base, "periode": periode, "aujourdhui": auj.isoformat()},
        source=Source(texte=kpis.SOURCE_SUIVI), etiquette="Indicatif")


def graphique(r: dict, langue: str, explication: str) -> dict:
    """Chart for the front (Recharts, wide format: one row per x value, one key per series), texts in `langue`."""
    lg = gabarits.ECRITURE.get(langue, langue)
    lib = gabarits.charger(lg)["libelles"]
    base, mesure = r["base"], r["mesure"]
    axe_x = ("annee" if r["periode"] == "annee" else "mois") if r["temporel"] else base.removeprefix("par_")
    montant = mesure == "montant"
    return {"type": r["type"], "titre": lib[f"stat_titre_{r['serie']}"], "sous_titre": lib.get(f"stat_sous_titre_{base}"),
            "axe_x": lib[f"stat_axe_{axe_x}"], "axe_y": lib[f"stat_axe_{mesure}"],
            "series": [{"cle": mesure, "libelle": lib[f"stat_serie_{base}"]}],
            "donnees": [{"x": str(lib.get(d["x"], d["x"])), mesure: d["valeur"]} for d in r["donnees"]],
            "unite": ("د" if lg in ("ar", "derja_ar") else "DT") if montant else None, "source": lib["stat_source"],
            "etiquette": LIBELLE_ETIQUETTE.get(lg, {}).get("Indicatif", "Indicatif"), "explication": explication}
