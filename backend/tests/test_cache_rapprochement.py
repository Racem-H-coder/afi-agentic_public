"""Plan <-> suivi matching is memoised on the data content: same result, no stale entry after a change, caller-safe."""
import time

from app.marches import kpis
from app.marches.ingest_excel import charger


def test_cache_meme_resultat_et_plus_rapide():
    plan, marches = charger()
    kpis._RAPPROCHEMENTS.clear()
    t = time.perf_counter(); a = kpis.rapprochement(plan, marches); froid = time.perf_counter() - t
    t = time.perf_counter(); b = kpis.rapprochement(plan, marches); chaud = time.perf_counter() - t
    assert a == b and chaud < froid


def test_modifier_une_valeur_invalide_l_entree():
    plan, marches = charger()
    avant = kpis.rapprochement(plan, marches)
    marches[0] = marches[0].model_copy(update={"montant_contrat": 123456.789})
    apres = kpis.rapprochement(plan, marches)
    assert avant[0]["attribue_dt"] != apres[0]["attribue_dt"] or avant[0].get("attribue_dt") is None


def test_l_appelant_ne_peut_pas_corrompre_le_cache():
    plan, marches = charger()
    a = kpis.rapprochement(plan, marches)
    a.clear()
    assert len(kpis.rapprochement(plan, marches)) == len(marches)
