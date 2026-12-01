"""Print the demo audit on real AFI data.  Run from backend/:  python scripts/audit_demo.py [YYYY-MM-DD]"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from app.marches import kpis  # noqa: E402
from app.marches.ingest_excel import charger  # noqa: E402
from app.marches.models import dt  # noqa: E402

AUJ = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date(2026, 11, 27)
plan, marches = charger()

print(f"=== 1. Contrôle de procédure du plan (Art. 5 / 50 / 41, valeur estimée, HT/TTC inconnu) ===")
ctrl = kpis.controle_plan(plan)
for c in ctrl:
    if c["statut"] != "conforme":
        print(f"  [{c['statut']}] {c['feuille']} n° {c['numero']} — {dt(c['montant_estime'])} DT, "
              f"{c['procedure']}, nature {c['nature']} ({c['confiance']})")
        for nat, v in c["alternatives"].items():
            print(f"      si {nat}: {v.resultat['statut']} — {v.resultat['message']}")
k = kpis.kpis(plan, marches, AUJ)
cp = k["controle_plan"]
print(f"  → {cp['lignes']} lignes contrôlées, {cp['anomalies']} anomalie, "
      f"{len(cp['natures_a_confirmer'])} nature à confirmer ({', '.join(cp['natures_a_confirmer'])})")

print("\n=== 2. Rapprochement plan ↔ suivi ===")
for r in kpis.rapprochement(plan, marches):
    if r["plan_numero"]:
        ecart = f"{r['ecart_pct']:+.0f} %" if r.get("ecart_pct") is not None else "—"
        print(f"  suivi {r['numero']:>2} ({r['reference'] or 'sans réf.'}) ↔ plan {r['plan_numero']:>2}  "
              f"score {r['score']:.2f}  écart {ecart}")
print("  Écarts estimation / attribution :")
for e in k["ecarts_estimation_attribution"]:
    print(f"    {e['reference']}: {e['message']}")
print(f"  ({k['reserve_ecarts']})")
print("  Non rapprochés du plan fourni (à vérifier) :")
for n in k["non_programmes_a_verifier"]:
    print(f"    {n['numero']:>2} {n['reference'] or 'sans réf.'} — {n['objet']}")

print(f"\n=== 3. Alertes au {AUJ:%d/%m/%Y} ===")
for a in kpis.alertes(marches, AUJ):
    print(f"  [{a.niveau.upper():6}] {a.code:28} {a.reference}: {a.message}")

print("\n=== 4. Infructuosité ===")
t = k["taux_infructuosite"]
print(f"  Taux : {t['valeur_pct']} % ({t['formule']}) [{t['etiquette']}]")
for r in k["relances_multiples"]:
    print(f"  {r['reference']}: lancement n° {r['lancement']}{' — infructueux' if r['infructueux'] else ''}")

print(f"\nEn évaluation : {k['en_evaluation']} ; attribués non signés : {len(k['attribues_non_signes'])}")
