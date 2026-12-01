"""Scheduling a new project (ordonnancement): the 3 best launch months of a new marché under the AFI's constraints.

Pure functions, injectable `aujourdhui`, no LLM. Every slot is [Indicatif]: the tool proposes, the buyer decides.
Constraints (config.yaml, section `ordonnancement`, each one a parameter with its label):
- no launch in January [Interne AFI] (expert's instruction). Basis looked for in the decree: Art. 8 has the annual plan
  drawn up « at the beginning of each year » and published at least 30 days before any procedure starts; it does not
  forbid January, so the rule stays an AFI instruction, with Art. 8 as its support;
- minimum preparation before launch (4 months) [Interne AFI]; plan published >= 30 days before the launch (Art. 8);
- publicity: Art. 53 (30 days) for an appel d'offres; « délai raisonnable » (Art. 51) = AFI parameter for the
  simplified procedure; consultation: AFI parameter (the decree sets none);
- offers valid 120 days (J120 of the AFI tracking table, from opening + 1 day) [Interne AFI]: report (15 working days,
  internal), opinion of the control commission (Art. 72, 20 days, appel d'offres only) and board deliberation must
  fall before J120; J120−45 = comfort threshold of the AFI;
- board meetings (CA): one per quarter by default [Indicatif], dates to be fixed by the AFI;
- one commission per tranche [Interne AFI]: load = marchés of the same tranche (plan + tracking + assistant entries)
  whose evaluation window (opening -> J120) overlaps the new one, compared with a reference load per tranche = median
  monthly load observed in 2026, active months only [Indicatif] (`charge_reference`), unless config.yaml sets `charge_max_commission`;
- slow-down periods: Ramadan and Eid al-Fitr (dates estimated) and August [Indicatif];
- critical zone of the estimate (as in the threshold check) [Interne AFI].
"""
import math
import re
from calendar import monthrange
from statistics import median
from datetime import date, datetime, timedelta

import holidays
import yaml

from app.marches import kpis
from app.marches.models import LignePlan, Marche, ResultatRegle, Source
from app.marches.textes import libelle_id_plan
from app.marches.rules import delais, seuils

DEFAUTS = {"mois_exclus": [1], "duree_preparation_mois": 4, "dates_ca": ["03-25", "06-25", "09-25", "12-25"],
           "mois_baisse": [8], "ramadan": {}, "delai_publicite_simplifiee_jours": 21,
           "delai_publicite_consultation_jours": 15, "charge_max_commission": None, "annee_reference_charge": 2026,
           "horizon_mois": 12}
# Score = 100 minus these points [Indicatif]: weights of the tool, to be validated by the AFI
POIDS = {"decision_apres_j120": 50, "marge_j120_45": 10, "charge_par_marche": 5, "baisse_max": 20,
         "eloignement_par_mois": 3, "attente_par_mois": 1}
TRANCHES = ["consultation", "simplifiee", "appel_offres"]
PROC_SUIVI = {"ordinaire": "appel_offres", "simplifiee": "simplifiee"}  # « cadre »: tranche from the plan line, else unplaced
ETIQUETTES = {"mois_exclu": "Interne AFI", "preparation": "Interne AFI", "plan_art8": "Réglementaire",
              "publicite": "Réglementaire", "avis_controle": "Réglementaire", "validite_j120": "Interne AFI",
              "marge_j120_45": "Interne AFI", "ca": "Indicatif", "charge": "Interne AFI", "baisse": "Indicatif"}
ARTICLES = {"mois_exclu": "8", "plan_art8": "8", "publicite": "53", "avis_controle": "72"}
SOURCE = Source(texte="Ordonnancement AFI-Pilot : contraintes de l'expert AFI (config.yaml, section ordonnancement)",
                article="paramètres internes, à fixer par l'AFI")


def parametres(surcharges: dict | None = None) -> dict:
    conf = (yaml.safe_load(seuils.CONFIG.read_text(encoding="utf-8")) or {}).get("ordonnancement") or {}
    p = {**DEFAUTS, **{k: v for k, v in conf.items() if k in DEFAUTS and v is not None}}
    p.update({k: v for k, v in (surcharges or {}).items() if k in DEFAUTS and v is not None})
    return p


def _j(d):
    return d.date() if isinstance(d, datetime) else d


def _plus_mois(a: int, m: int, n: int) -> tuple[int, int]:
    k = a * 12 + m - 1 + n
    return k // 12, k % 12 + 1


def _ecart_mois(x: tuple[int, int], y: tuple[int, int]) -> int:
    return (y[0] - x[0]) * 12 + y[1] - x[1]


def _premier_ouvrable(d: date) -> date:
    while not delais.est_ouvrable(d):
        d += timedelta(days=1)
    return d


def _j120(ouverture: date) -> date:
    return date.fromisoformat(delais.jalons_validite(ouverture, ouverture).resultat["j120"])


# ---------------------------------------------------------------- slow-down periods, board meetings
def periodes_baisse(annees, p: dict) -> list[dict]:
    out = []
    for a in annees:
        r = (p["ramadan"] or {}).get(a) or (p["ramadan"] or {}).get(str(a))
        if r:
            debut, fin, estimee = date.fromisoformat(r[0]), date.fromisoformat(r[1]), False
        else:  # Ramadan ≈ 30 days before Eid al-Fitr, Eid holidays included; Eid dates are estimates (« تقديري »)
            # inclusion, not startswith: two holidays on one day come as « عيد الاستقلال; عيد الفطر (تقديري) » (20/03/2026)
            eid = min((d for d, n in holidays.country_holidays("TN", years=a).items()
                       if any("عيد الفطر" in x for x in n.split(";"))), default=None)
            debut, fin, estimee = (eid - timedelta(days=30), eid + timedelta(days=2), True) if eid else (None, None, None)
        if debut:
            out.append({"code": "ramadan", "debut": debut.isoformat(), "fin": fin.isoformat(), "estimee": estimee,
                        "etiquette": "Indicatif"})
        for m in p["mois_baisse"]:  # outside the Ramadan branch: a missing Eid date must not drop August
            out.append({"code": "aout" if m == 8 else f"mois_{m:02d}", "debut": date(a, m, 1).isoformat(),
                        "fin": date(a, m, monthrange(a, m)[1]).isoformat(), "estimee": False, "etiquette": "Indicatif"})
    return sorted(out, key=lambda x: x["debut"])


def dates_ca(annees, p: dict) -> list[date]:
    """« MM-DD » repeated each year, or full « YYYY-MM-DD » dates."""
    out = set()
    for x in p["dates_ca"]:
        x = str(x)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x):
            out.add(date.fromisoformat(x))
        elif re.fullmatch(r"\d{2}-\d{2}", x):
            out.update(_premier_ouvrable(date(a, int(x[:2]), int(x[3:]))) for a in annees)  # a weekend date moves on
    return sorted(out)


# ---------------------------------------------------------------- load of the commissions (plan + tracking + entries)
def _ouverture_plan(lp: LignePlan) -> date | None:
    """Plan months only: the opening is placed mid-month (estimate); « ouverture » column, else launch month + 1."""
    mm = kpis._mois(lp.dates_prevues.get("ouverture"))
    if not mm:
        a = kpis._mois(lp.dates_prevues.get("annonce"))
        mm = _plus_mois(*a, 1) if a else None
    return date(mm[0], mm[1], 15) if mm else None


def _occ(id_, objet, source, tranche, ouv: date, estimee: bool) -> dict:
    return {"id": id_, "objet": (objet or "")[:90], "source": source, "tranche": tranche, "ouverture": ouv.isoformat(),
            "fin": _j120(ouv).isoformat(), "estimee": estimee}


def occupations(plan: list[LignePlan], marches: list[Marche]) -> tuple[list[dict], int]:
    """Evaluation window (opening -> J120) of every marché, by tranche. A tracked marché matched to a plan line is
    counted once (its own opening date, else the plan month). -> (windows, number of marchés that cannot be placed)."""
    rap = kpis.rapprochement(plan, marches)
    par_num = {p.numero: p for p in plan if p.feuille == "appel_offres"}
    out, pris, non_places = [], set(), 0
    for m, r in zip(marches, rap):
        lp = par_num.get(r.get("plan_numero"))
        if lp:
            pris.add(lp.numero)
        tranche = PROC_SUIVI.get(m.nature_ao) or m.procedure_prevue or (lp.procedure if lp else None)
        ouv, estimee = _j(m.date_ouverture), False
        if ouv is None and m.date_ouverture_prevue:
            ouv, estimee = m.date_ouverture_prevue, True
        if ouv is None and lp:
            ouv, estimee = _ouverture_plan(lp), True
        if tranche is None or ouv is None:
            non_places += 1
            continue
        out.append(_occ(m.reference or f"n° {m.numero}", m.objet, "saisie" if m.source != "excel" else "suivi",
                        tranche, ouv, estimee))
    for lp in plan:
        if lp.feuille == "appel_offres" and lp.numero in pris:
            continue
        ouv = _ouverture_plan(lp)
        if ouv is None:
            non_places += 1
            continue
        feuille = "AO" if lp.feuille == "appel_offres" else "consultations"
        # assistant entry: its procedure from the thresholds engine (Art. 5 / 50 / 41), not the sheet it is filed in
        # (procedure_prevue of the proposal = planifier_marche tranche = seuils.recommander_procedure)
        id_ = f"Plan n° {lp.numero} — {seuils.PROCEDURES[lp.procedure]}" if lp.source != "excel" and \
            lp.procedure in seuils.PROCEDURES else f"Plan n° {lp.numero} ({feuille})"
        out.append(_occ(id_, lp.objet, "saisie" if lp.source != "excel" else "plan",
                        "consultation" if lp.feuille == "consultation" else lp.procedure, ouv, True))
    return out, non_places


def _chevauche(o: dict, debut: date, fin: date) -> bool:
    return o["ouverture"] <= fin.isoformat() and o["fin"] >= debut.isoformat()


def _dans_mois(occ: list[dict], a: int, m: int) -> list[dict]:
    return [o for o in occ if _chevauche(o, date(a, m, 1), date(a, m, monthrange(a, m)[1]))]


def charge_reference(occ: list[dict], p: dict) -> dict:
    """Reference load per tranche = median, over the months of the reference year with activity (at least one evaluation
    window of the tranche), of the windows touching the month [Indicatif] (« repère calculé sur le suivi 2026, à fixer par l'AFI »). `charge_max_commission`
    in config.yaml (one number, or {tranche: number}) wins when set [Interne AFI]."""
    a, fixe = int(p["annee_reference_charge"]), p["charge_max_commission"]
    mois = [_dans_mois(occ, a, m) for m in range(1, 13)]
    out = {}
    for t in TRANCHES:
        serie = [sum(o["tranche"] == t for o in x) for x in mois]
        med = median([x for x in serie if x > 0] or [0])  # months with activity only
        med = int(med) if med == int(med) else med
        f = fixe.get(t) if isinstance(fixe, dict) else fixe
        ref = med if f is None else f
        out[t] = {"valeur": ref, "origine": "mediane_suivi" if f is None else "config", "mediane": med, "annee": a,
                  "mois_au_dessus": sum(x > ref for x in serie), "etiquette": "Indicatif" if f is None else "Interne AFI"}
    return out


# ---------------------------------------------------------------- one launch month
def creneau(mois: tuple[int, int], tranche: str, p: dict, occ: list[dict], baisses: list[dict], cas: list[date],
            auj: date, debut_min: tuple[int, int], souhait: tuple[int, int] | None, reference: dict | None = None) -> dict:
    r_ = (reference or charge_reference(occ, p))[tranche]
    ref = r_["valeur"]
    pub =_premier_ouvrable(date(mois[0], mois[1], 1))
    jours_pub = {"appel_offres": 30, "simplifiee": p["delai_publicite_simplifiee_jours"],
                 "consultation": p["delai_publicite_consultation_jours"]}[tranche]
    ouv = _premier_ouvrable(pub + timedelta(days=int(jours_pub)))  # opening session on the deadline (working day)
    jal = delais.jalons_validite(ouv, auj).resultat
    j120, j120_45 = date.fromisoformat(jal["j120"]), date.fromisoformat(jal["j120_45"])
    rapport = delais.ajouter_jours_ouvrables(ouv, delais.DELAIS["interne_rapport_evaluation"][0])
    avis = rapport + timedelta(days=delais.DELAIS["art72_avis_controle"][0]) if tranche == "appel_offres" else None
    pret = avis or rapport
    ca = next((d for d in cas if d >= pret), None) if tranche != "consultation" else None
    decision = rapport if tranche == "consultation" else ca  # consultation: purchasing commission + opinion of the PDG
    charge = [o for o in occ if o["tranche"] == tranche and _chevauche(o, ouv, j120)]
    baisse = []
    for b in baisses:  # publication -> ready for decision: the period when the commission works
        d0, d1 = max(pub, date.fromisoformat(b["debut"])), min(pret, date.fromisoformat(b["fin"]))
        if d1 >= d0:
            baisse.append({**b, "jours": (d1 - d0).days + 1})
    jours_baisse = sum(b["jours"] for b in baisse)
    # same definition as the calendar cell (`planning`): windows of the tranche that touch the opening month
    charge_mois = sum(o["tranche"] == tranche for o in _dans_mois(occ, ouv.year, ouv.month))

    detail = []
    if decision is None or decision > j120:
        detail.append({"code": "decision_apres_j120", "points": -POIDS["decision_apres_j120"]})
    elif decision > j120_45:
        detail.append({"code": "marge_j120_45", "points": -POIDS["marge_j120_45"]})
    au_dela = math.ceil(len(charge) - ref) if len(charge) > ref else 0  # marchés beyond the reference load
    if au_dela:
        detail.append({"code": "charge", "points": -POIDS["charge_par_marche"] * au_dela, "nombre": len(charge)})
    if jours_baisse:
        detail.append({"code": "baisse", "points": -min(POIDS["baisse_max"], (jours_baisse + 1) // 2), "jours": jours_baisse})
    if souhait and _ecart_mois(souhait, mois):
        n = abs(_ecart_mois(souhait, mois))
        detail.append({"code": "eloignement_souhait", "points": -POIDS["eloignement_par_mois"] * n, "mois": n})
    if _ecart_mois(debut_min, mois):
        n = _ecart_mois(debut_min, mois)
        detail.append({"code": "attente", "points": -POIDS["attente_par_mois"] * n, "mois": n})

    def c(code, ok, **valeurs):
        return {"code": code, "statut": "satisfaite" if ok else "tension", "etiquette": ETIQUETTES[code],
                "article": ARTICLES.get(code), **valeurs}
    contraintes = [
        c("mois_exclu", mois[1] not in p["mois_exclus"]),
        c("preparation", _ecart_mois(debut_min, mois) >= 0, mois=int(p["duree_preparation_mois"])),
        c("plan_art8", pub >= auj + timedelta(days=30)),
        {**c("publicite", True, jours=int(jours_pub)), "etiquette": "Réglementaire" if tranche == "appel_offres" else "Interne AFI",
         "article": "53" if tranche == "appel_offres" else ("51" if tranche == "simplifiee" else None)},
    ]
    if avis:
        contraintes.append(c("avis_controle", True, jours=delais.DELAIS["art72_avis_controle"][0]))
    contraintes += [c("validite_j120", decision is not None and decision <= j120),
                    c("marge_j120_45", decision is not None and decision <= j120_45)]
    if tranche != "consultation":
        contraintes.append(c("ca", ca is not None and ca <= j120))
    contraintes += [{**c("charge", len(charge) <= ref, nombre=len(charge), maximum=ref), "etiquette": r_["etiquette"]},
                    c("baisse", not jours_baisse, jours=jours_baisse)]
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {"mois": f"{mois[0]}-{mois[1]:02d}", "publication": iso(pub), "ouverture": iso(ouv),
            "fenetre_evaluation": {"debut": iso(ouv), "fin": iso(j120)}, "j120": iso(j120), "j120_45": iso(j120_45),
            "rapport": iso(rapport), "avis_controle": iso(avis), "ca_vise": iso(ca), "decision": iso(decision),
            "marge_j120_jours": (j120 - decision).days if decision else None,
            "charge_fenetre": len(charge), "charge_mois_ouverture": charge_mois,
            "charge": {"nombre": len(charge), "maximum": ref, "au_dela": au_dela, "tranche": tranche, "marches": charge},
            "baisse": baisse, "contraintes": contraintes, "en_tension": any(x["statut"] == "tension" for x in contraintes),
            "tensions": [x["code"] for x in contraintes if x["statut"] == "tension"],
            "score": 100 + sum(d["points"] for d in detail), "score_detail": detail}


def _souhait(v, auj: date) -> tuple[int, int] | None:
    """« YYYY-MM », or a month number (next occurrence from the current month)."""
    if v in (None, ""):
        return None
    s = str(v).strip()
    if re.fullmatch(r"\d{4}-\d{1,2}", s):
        a, m = int(s[:4]), int(s[5:])
    elif re.fullmatch(r"\d{1,2}", s):
        m = int(s)
        a = auj.year if m >= auj.month else auj.year + 1
    else:
        raise ValueError("mois_souhaite : AAAA-MM ou numéro du mois")
    if not 1 <= m <= 12:
        raise ValueError("mois_souhaite : mois entre 1 et 12")
    return a, m


def debut_au_plus_tot(auj: date, mois_prep: int) -> tuple[int, int]:
    """First month whose 1st day is at least `mois_prep` months after today."""
    a, m = _plus_mois(auj.year, auj.month, int(mois_prep))
    return (a, m) if auj.day == 1 else _plus_mois(a, m, 1)


def planifier_marche(plan: list[LignePlan], marches: list[Marche], objet: str, montant_estime_ttc: float,
                     nature: str | None = None, ttc: bool | None = None, duree_preparation_mois: int | None = None,
                     mois_souhaite=None, aujourdhui: date | None = None, surcharges: dict | None = None) -> ResultatRegle:
    auj = aujourdhui or date.today()
    if not montant_estime_ttc or montant_estime_ttc <= 0:
        raise ValueError("montant_estime_ttc")
    if nature is None:
        from app.marches.rules.preparation import classer_besoin
        nature = classer_besoin(objet or "").resultat["nature"]
    if nature not in seuils.LIBELLES:
        raise ValueError("nature")
    p = parametres({**(surcharges or {}), "duree_preparation_mois": duree_preparation_mois})
    reco = seuils.recommander_procedure(nature, montant_estime_ttc)
    tranche = reco.resultat["procedure"]
    debut = debut_au_plus_tot(auj, p["duree_preparation_mois"])
    souhait = _souhait(mois_souhaite, auj)
    candidats = [_plus_mois(*debut, i) for i in range(int(p["horizon_mois"]))]
    ecarte = None
    if souhait:
        if souhait[1] in p["mois_exclus"]:
            ecarte = "mois_exclu"
        elif _ecart_mois(debut, souhait) < 0:
            ecarte = "preparation"
        elif souhait not in candidats:
            candidats.append(souhait)  # beyond the horizon: still examined
    candidats = [x for x in candidats if x[1] not in p["mois_exclus"]]
    annees = range(auj.year, candidats[-1][0] + 2)
    baisses, cas = periodes_baisse(annees, p), [d for d in dates_ca(annees, p) if d >= auj]
    occ, non_places = occupations(plan, marches)
    refs = charge_reference(occ, p)
    tous = [creneau(x, tranche, p, occ, baisses, cas, auj, debut, souhait, refs) for x in candidats]
    top = sorted(tous, key=lambda x: (-x["score"], x["publication"]))[:3]
    for i, x in enumerate(top, 1):
        x["rang"] = i
    zone = {k: v for k, v in reco.resultat.items() if k.startswith("zone_critique")}
    return ResultatRegle(
        resultat={"objet": objet, "nature": nature, "montant_estime_ttc": montant_estime_ttc, "ttc": ttc,
                  "reserve_ttc": ttc is not True, "tranche": tranche, "article_tranche": reco.source.article,
                  **zone, "lancement_au_plus_tot": f"{debut[0]}-{debut[1]:02d}",
                  "mois_souhaite": f"{souhait[0]}-{souhait[1]:02d}" if souhait else None, "mois_souhaite_ecarte": ecarte,
                  "creneaux": top, "examines": len(tous), "tous_en_tension": bool(top) and all(x["en_tension"] for x in top),
                  "non_places": non_places, "charge_max_commission": refs[tranche]["valeur"], "charge_reference": refs,
                  "parametres": {k: p[k] for k in DEFAUTS}, "poids": POIDS,
                  "fondement_janvier": {"article": "8", "etiquette": "Interne AFI", "interdiction_dans_le_decret": False}},
        formule="créneau = 1er jour ouvrable du mois ; ouverture = publication + délai de publicité ; J120 = ouverture + 1 j "
                "+ 120 j ; rapport = ouverture + 15 j ouvrables (interne) ; avis de la commission de contrôle + 20 j (Art. 72, "
                "appel d'offres) ; CA = première séance après ; score = 100 − points [Indicatif]",
        entrees={"objet": objet, "montant_estime_ttc": montant_estime_ttc, "nature": nature, "ttc": ttc,
                 "duree_preparation_mois": p["duree_preparation_mois"], "mois_souhaite": mois_souhaite,
                 "aujourdhui": auj.isoformat()},
        source=SOURCE, etiquette="Indicatif")


def localiser(r: dict, langue: str, message: str) -> dict:
    """Result -> `Planification` (schemas.py): labels in `langue` (fr | ar | derja_ar | arabizi | en) from the templates."""
    from app.marches import gabarits
    lg = gabarits.ECRITURE.get(langue, langue)
    lib = gabarits.charger(lg)["libelles"]
    fr = lg == "fr"
    baisse = lambda b: {**b, "libelle": lib.get(f"plan_b_{b['code']}", b["code"])}  # noqa: E731
    crs = [{**c, "contraintes": [{**x, "libelle": lib[f"plan_c_{x['code']}"]} for x in c["contraintes"]],
            "charge": {**c["charge"], "marches": _avec_libelles(c["charge"]["marches"], lg)},
            "score_detail": [{**x, "libelle": lib[f"plan_s_{x['code']}"]} for x in c["score_detail"]],
            "baisse": [baisse(b) for b in c["baisse"]]} for c in r["creneaux"]]
    return {**r, "creneaux": crs, "nature_libelle": seuils.LIBELLES[r["nature"]] if fr else lib[r["nature"]],
            "tranche_libelle": seuils.PROCEDURES[r["tranche"]] if fr else lib[r["tranche"]],
            "zone_critique_message": seuils.message_zone_critique(lg) if r["zone_critique"] else None,
            "zone_critique_etiquette": "Interne AFI" if r["zone_critique"] else None,
            "tous_en_tension_message": lib["plan_tous_en_tension"] if r["tous_en_tension"] else None, "message": message}


def _avec_libelles(occ: list[dict], langue: str) -> list[dict]:
    """Copies of the occupations with `id_libelle` in `langue`; `id` stays the key used by the calendar cells."""
    return [{**o, "id_libelle": libelle_id_plan(o["id"], langue)} for o in occ]


def localiser_planning(r: dict, langue: str) -> dict:
    from app.marches import gabarits
    lib = gabarits.charger(gabarits.ECRITURE.get(langue, langue))["libelles"]
    return {**r, "occupations": _avec_libelles(r["occupations"], langue),
            "periodes_baisse": [{**b, "libelle": lib.get(f"plan_b_{b['code']}", b["code"])} for b in r["periodes_baisse"]]}


def planning(plan: list[LignePlan], marches: list[Marche], annee: int, surcharges: dict | None = None) -> dict:
    """Calendar view: load per tranche and month (windows overlapping the month), slow-down periods, board meetings."""
    p = parametres(surcharges)
    occ, non_places = occupations(plan, marches)
    refs = charge_reference(occ, p)
    baisses = periodes_baisse([annee], p)
    mois = []
    for m in range(1, 13):
        d0, d1 = date(annee, m, 1), date(annee, m, monthrange(annee, m)[1])
        dedans = _dans_mois(occ, annee, m)
        mois.append({"mois": f"{annee}-{m:02d}", "exclu": m in p["mois_exclus"],
                     "etiquette": ETIQUETTES["mois_exclu"] if m in p["mois_exclus"] else "Indicatif",
                     "baisse": [b["code"] for b in baisses if b["debut"] <= d1.isoformat() and b["fin"] >= d0.isoformat()],
                     "charge": {t: sum(o["tranche"] == t for o in dedans) for t in TRANCHES},
                     "marches": {t: [o["id"] for o in dedans if o["tranche"] == t] for t in TRANCHES},
                     "au_dela_du_maximum": [t for t in TRANCHES
                                            if sum(o["tranche"] == t for o in dedans) > refs[t]["valeur"]]})
    return {"annee": annee, "mois": mois, "periodes_baisse": baisses,
            "ca": [d.isoformat() for d in dates_ca([annee], p)], "mois_exclus": p["mois_exclus"],
            "mois_exclus_etiquette": ETIQUETTES["mois_exclu"],
            "charge_max_commission": {t: refs[t]["valeur"] for t in TRANCHES}, "charge_reference": refs,
            "non_places": non_places,
            "occupations": [o for o in occ if o["ouverture"][:4] <= str(annee) <= o["fin"][:4]],
            "parametres": {k: p[k] for k in DEFAUTS}, "etiquette": "Indicatif"}
