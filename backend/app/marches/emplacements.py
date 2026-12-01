"""Named placeholders for critical intents: the LLM writes {{key}} for every figure, Python fills in the value.

The LLM never sees the values: it gets the keys with their meaning, and the tool facts with digits masked.
"""
import re
from datetime import date

from app.marches.models import dt
from app.marches import gardes, kpis as k
from app.marches.rules import avenants, delais

MOIS_AR = ["جانفي", "فيفري", "مارس", "أفريل", "ماي", "جوان", "جويلية", "أوت", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
EMPLACEMENT = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
REFERENCE = re.compile(r"(?<![\d/])\d{2}/20\d{2}(?![\d/])")  # market reference, not the tail of a date
CITATION = re.compile(r"(?:\bart(?:icle)?s?\.?|الفصل|فصل|\bfasl)\s*\d{1,3}\b", re.I)


def _e(cat, cle, valeur, type_, description):
    if valeur is not None and valeur != "":
        cat[cle] = {"valeur": valeur, "type": type_, "description": description}


def _date(v):
    return v[:10] if isinstance(v, str) else v


def catalogue(appels: list[dict], auj: date, marche_par_ref=None) -> dict:
    cat: dict = {}
    for a in appels:
        nom, s, e = a["nom"], a["sortie"] or {}, a["entrees"] or {}
        r = s.get("resultat") if isinstance(s, dict) else None
        if nom == "calculer_penalites":
            _penalites(cat, e, r)
        elif nom == "analyse_avancement":
            _e(cat, "avancement.pct_realise", r["pct_realise"], "pct", "avancement physique")
            _e(cat, "avancement.pct_delai", r["pct_delai_ecoule"], "pct", "part du délai contractuel écoulée")
            _e(cat, "avancement.ecart_points", r["ecart_points"], "nombre", "écart en points (délai écoulé − avancement)")
            _e(cat, "avancement.indice", r["indice"], "nombre", "indice de performance (avancement / délai écoulé)")
            _e(cat, "avancement.duree_projetee_pct", r["duree_projetee_pct"], "pct", "durée projetée en % du délai")
            for k_, d in (("delai_contractuel_jours", "délai contractuel"), ("jours_ecoules", "jours écoulés"),
                          ("duree_projetee_jours", "durée projetée"), ("retard_projete_jours", "retard projeté")):
                _e(cat, f"avancement.{k_}", r.get(k_), "jours", d)
            _e(cat, "avancement.seuil_faible", r["seuils_risque"]["faible_si_indice_au_moins"], "nombre", "repère : risque faible")
            _e(cat, "avancement.seuil_modere", r["seuils_risque"]["modere_si_indice_au_moins"], "nombre", "repère : risque modéré")
            if r.get("penalites"):  # projected penalties on the projected delay (Art. 171 cap)
                _penalites(cat, r["penalites"]["entrees"], r["penalites"]["resultat"])
        elif nom == "verifier_avenant":
            _e(cat, "avenant.montant_initial", e.get("montant_initial"), "montant", "montant initial")
            _e(cat, "avenant.montant_nouveau", e.get("montant_nouveau"), "montant", "nouveau montant total du marché (pas le montant de l'avenant)")
            _e(cat, "avenant.variation_pct", r["variation_pct"], "pct_signe", "variation de la masse")
            _e(cat, "avenant.seuil_art85_pct", avenants.SEUIL_ART85_PCT, "pct", "seuil de l'Art. 85")
            _e(cat, "avenant.limite_cdc_pct", s["entrees"].get("limite_cdc_pct"), "pct", "limite du cahier des charges (Art. 84)")
            _e(cat, "avenant.delai_resiliation_jours", 45, "jours", "délai de la demande de résiliation (Art. 84)")
        elif nom in ("verifier_procedure", "recommander_procedure"):
            _e(cat, "seuil.montant", e.get("montant") or e.get("montant_ttc"), "montant", "montant examiné")
            if r and r.get("bande_art50"):
                _e(cat, "seuil.bande_min", r["bande_art50"][0], "montant", "borne basse de la procédure simplifiée (Art. 50)")
                _e(cat, "seuil.bande_max", r["bande_art50"][1], "montant", "borne haute de la procédure simplifiée (Art. 50)")
            if r and r.get("zone_critique"):
                _e(cat, "seuil.zone_borne", r["zone_critique_borne"], "montant", "borne haute de la tranche (zone critique)")
                _e(cat, "seuil.zone_pct", r["zone_critique_pct"], "pct", "largeur de la zone critique sous la borne haute")
        elif nom == "bandes_art50":
            _e(cat, "seuil.consultation_en_dessous_de", r["consultation_en_dessous_de"], "montant", "consultation en dessous de (Art. 5)")
            _e(cat, "seuil.simplifiee_de", r["procedure_simplifiee_de"], "montant", "procédure simplifiée à partir de (Art. 50)")
            _e(cat, "seuil.simplifiee_a", r["procedure_simplifiee_a"], "montant", "procédure simplifiée jusqu'à (Art. 50)")
            _e(cat, "seuil.appel_offres_au_dela_de", r["appel_offres_au_dela_de"], "montant", "appel d'offres au-delà de (Art. 41)")
        elif nom == "commission_competente":
            for k, (v, d) in (r.get("chiffres") or {}).items():
                _e(cat, f"commission.{k}", v, "jours" if "jours" in k else "entier", d)
        elif nom == "alertes":
            _e(cat, "alertes.nombre", s.get("nombre"), "entier", "nombre d'alertes")
            for al in s.get("alertes", []):
                ref, reg = al.get("reference"), (al.get("regle") or {}).get("resultat") or {}
                if al.get("code") == "PLAN_NON_LANCE":
                    cle = f"plan.P{al['plan_numero']}"
                    _e(cat, f"{cle}.numero", al["plan_numero"], "entier", "numéro de la ligne du plan")
                    _e(cat, f"{cle}.objet", (al.get("objet") or "")[:90], "texte", "objet de la ligne du plan")
                    _e(cat, f"{cle}.mois_lancement", reg.get("mois_lancement_prevu"), "mois", "mois de lancement prévu au plan")
                    _e(cat, f"{cle}.mois_cdc", reg.get("mois_cdc_prevu"), "mois", "mois prévu pour le cahier des charges")
                if ref and reg.get("j120"):
                    _marche_cles(cat, ref, reg)
                if ref and al.get("code") == "RAPPORT_EVALUATION_INTERNE":
                    _e(cat, f"marche.{ref}.echeance_rapport_interne", reg.get("echeance"), "date",
                       f"échéance du délai interne AFI du rapport d'évaluation {ref}")
                    _e(cat, "delai.rapport_interne_jours", delais.DELAIS["interne_rapport_evaluation"][0], "jours",
                       "délai interne AFI du rapport d'évaluation, en jours ouvrables (note DG, non légal)")
                if ref and marche_par_ref:
                    _marche_donnees(cat, ref, marche_par_ref(ref), auj)
        elif nom == "rechercher_marches":
            _e(cat, "marches.nombre", s.get("nombre"), "entier", f"nombre de marchés trouvés ({s.get('filtre')})")
            for m in s.get("marches", []):
                ref = m.get("reference")
                if not ref:
                    continue
                if m.get("validite_offres"):
                    _marche_cles(cat, ref, m["validite_offres"]["resultat"])
                _e(cat, f"marche.{ref}.montant_contrat", m.get("montant_contrat"), "montant", f"montant du contrat {ref}")
                _e(cat, f"marche.{ref}.date_envoi_evaluation", _date(m.get("date_envoi_evaluation")), "date", f"envoi en évaluation {ref}")
                if m.get("date_envoi_evaluation") and m.get("statut") == "en_evaluation":  # not once attributed
                    _e(cat, f"marche.{ref}.jours_en_evaluation",
                       (auj - date.fromisoformat(_date(m["date_envoi_evaluation"]))).days, "jours", f"jours en évaluation {ref}")
                _e(cat, f"marche.{ref}.lots", m.get("lots") or None, "entier", f"nombre de lots {ref}")
                _e(cat, f"marche.{ref}.lots_infructueux", m.get("lots_infructueux") or None, "entier", f"lots infructueux {ref}")
        elif nom == "kpis":
            _e(cat, "kpis.date_reference", s.get("date_reference"), "date", "date de référence des indicateurs")
            _e(cat, "kpis.marches_suivis", s.get("marches_suivis"), "entier", "marchés suivis")
            _e(cat, "kpis.nombre_en_evaluation", s.get("nombre_en_evaluation"), "entier", "marchés en évaluation")
            _e(cat, "kpis.nombre_attribues_non_signes", s.get("nombre_attribues_non_signes"), "entier", "attribués non signés")
            _e(cat, "kpis.taux_infructuosite", (s.get("taux_infructuosite") or {}).get("valeur_pct"), "pct", "taux d'infructuosité")
        elif nom in ("etapes_procedure", "prochaines_etapes"):
            for k_, (v, d) in (r.get("chiffres") or {}).items():
                _e(cat, f"delai.{k_}", v, "jours", d)
            for et in r.get("etapes", []):
                _e(cat, f"etape.{et['id']}.echeance", et.get("echeance"), "date", f"échéance de l'étape {et['id']}")
            if r.get("reference") and marche_par_ref:
                _marche_donnees(cat, r["reference"], marche_par_ref(r["reference"]), auj)
        elif nom == "besoin":
            _e(cat, "prep.quantite", s.get("quantite"), "entier", "quantité demandée")
        elif nom == "calendrier_indicatif":
            for j in r["jalons"]:
                _e(cat, f"cal.{j['id']}.date", j["date"], "date", f"date indicative : {j['jalon']}")
        elif nom == "rapprocher_besoin":
            _e(cat, "rapp.nombre_meme_nature", len(r["meme_nature"]) + sum(x["source"] == "suivi" for x in r["rapproches"])
               or None, "entier", "autres achats de même nature en 2026 (plan et suivi)")
            for x in r["rapproches"] + r["meme_nature"]:
                _e(cat, f"rapp.{x['id']}.cout", x.get("cout_estime_dt"), "montant", f"coût estimé au plan {x['id']}")
                _e(cat, f"rapp.{x['id']}.montant", x.get("montant_contrat"), "montant", f"montant du contrat {x['id']}")
        elif nom == "criticite_marches":
            _critiques(cat, r)
        elif nom == "synthese_dg":
            _critiques(cat, r["critiques"])
            kp = r["kpis"]
            _e(cat, "synth.date", r["date_reference"], "date", "date de référence")
            for cle, type_, d in (("marches_suivis", "entier", "marchés suivis"), ("en_evaluation", "entier", "marchés en évaluation"),
                                  ("attribues_non_signes", "entier", "attribués non signés"),
                                  ("taux_infructuosite_pct", "pct", "taux d'infructuosité"),
                                  ("infructueux", "entier", "marchés entièrement infructueux"),
                                  ("montant_attribue_dt", "montant", "montant attribué"),
                                  ("programmes", "entier", "appels d'offres programmés"), ("realises", "entier", "lancés"),
                                  ("taux_realises_pct", "pct", "taux de réalisation du plan"),
                                  ("non_programmes_a_verifier", "entier", "marchés sans ligne de plan, à vérifier")):
                _e(cat, f"synth.{cle}", kp[cle], type_, d)
            for x in r["risques"]:
                _e(cat, f"risque.{x['code']}.nombre", x["nombre"], "entier", f"marchés concernés : risque {x['code']}")
        elif nom == "analyser_document":
            for k_, v in r["synthese"].items():
                _e(cat, f"doc.{k_}", v, "entier", f"contrôles du document : {k_}")
            _e(cat, "doc.suspects", len(r["contenu_suspect"]) or None, "entier", "passages suspects du document")
            for c in r["controles"]:
                for k_, (v, type_) in c["chiffres"].items():
                    _e(cat, f"ctl.{c['id']}.{k_}", v, type_, f"{k_} du contrôle {c['id']} ({c['code']})")
        elif nom == "planifier":
            prm = r["parametres"]
            _e(cat, "plan.montant", r["montant_estime_ttc"], "montant", "valeur estimée du projet")
            _e(cat, "plan.debut", r["lancement_au_plus_tot"], "mois", "lancement au plus tôt")
            _e(cat, "plan.preparation_mois", prm["duree_preparation_mois"], "entier", "préparation minimale, en mois")
            _e(cat, "plan.charge_max", r["charge_max_commission"], "nombre", "charge de référence de la commission de la tranche")
            _e(cat, "plan.ref_mois_au_dessus", r["charge_reference"][r["tranche"]]["mois_au_dessus"], "entier",
               "mois de l'année de référence au-dessus de la charge de référence")
            _e(cat, "plan.souhait", r["mois_souhaite"], "mois", "mois souhaité")
            _e(cat, "plan.art8_jours", 30, "jours", "publication du plan avant tout début de procédure (Art. 8)")
            _e(cat, "plan.publicite_jours", {"appel_offres": 30, "simplifiee": prm["delai_publicite_simplifiee_jours"],
                                             "consultation": prm["delai_publicite_consultation_jours"]}[r["tranche"]],
               "jours", "délai de publicité retenu")
            _e(cat, "plan.rapport_jours", delais.DELAIS["interne_rapport_evaluation"][0], "jours", "rapport d'évaluation, jours ouvrables (interne)")
            _e(cat, "plan.avis_jours", delais.DELAIS["art72_avis_controle"][0], "jours", "avis de la commission de contrôle (Art. 72)")
            if r.get("zone_critique"):
                _e(cat, "plan.zone_borne", r["zone_critique_borne"], "montant", "borne haute de la tranche (zone critique)")
                _e(cat, "plan.zone_pct", r["zone_critique_pct"], "pct", "largeur de la zone critique")
            for c in r["creneaux"]:
                i = f"cr.S{c['rang']}"
                for cle in ("publication", "ouverture", "j120", "j120_45", "rapport", "avis_controle", "ca_vise", "decision"):
                    _e(cat, f"{i}.{cle}", c[cle], "date", f"{cle} du créneau {c['rang']}")
                _e(cat, f"{i}.rang", c["rang"], "entier", "rang du créneau")
                _e(cat, f"{i}.mois", c["mois"], "mois", f"mois de lancement du créneau {c['rang']}")
                _e(cat, f"{i}.charge", c["charge"]["nombre"], "entier", f"charge de la commission, créneau {c['rang']}")
                _e(cat, f"{i}.charge_fenetre", c["charge_fenetre"], "entier", f"charge de la fenêtre du créneau {c['rang']}")
                _e(cat, f"{i}.charge_mois", c["charge_mois_ouverture"], "entier", f"charge de la case du mois d'ouverture, créneau {c['rang']}")
                _e(cat, f"{i}.charge_au_dela", c["charge"]["au_dela"], "entier", f"marchés au-delà de la référence, créneau {c['rang']}")
                _e(cat, f"{i}.score", c["score"], "entier", f"score du créneau {c['rang']}")
                _e(cat, f"{i}.marge", c["marge_j120_jours"], "jours", f"marge avant J120, créneau {c['rang']}")
                for d in c["score_detail"]:
                    _e(cat, f"{i}.pts.{d['code']}", d["points"], "entier", f"points {d['code']}, créneau {c['rang']}")
                    for k_ in ("jours", "mois", "nombre"):
                        _e(cat, f"{i}.{d['code']}_{k_}", d.get(k_), "jours" if k_ == "jours" else "entier", f"{k_} {d['code']}")
        elif nom == "statistique":
            t = "montant" if r["mesure"] == "montant" else "entier"
            _e(cat, "stat.total", r["total"], t, "total de la série")
            _e(cat, "stat.max_valeur", r["max_valeur"], t, "valeur la plus haute de la série")
            _e(cat, "stat.exclus", r["exclus"], "entier", "éléments exclus faute de date ou de catégorie")
        elif nom == "ecart_estimation":
            _e(cat, "ecarts.nombre", s.get("nombre"), "entier", "nombre d'écarts")
            for x in s.get("ecarts", []):
                ref = x.get("reference")
                _e(cat, f"ecart.{ref}.estime", x.get("estime_dt"), "montant", f"estimation du plan {ref}")
                _e(cat, f"ecart.{ref}.attribue", x.get("attribue_dt"), "montant", f"montant attribué {ref}")
                _e(cat, f"ecart.{ref}.pct", x.get("ecart_pct"), "pct_signe", f"écart {ref}")
    return cat


DETAILS_CRITERES = (("expiration", "date"), ("jours_restants", "jours"), ("jours_depasses", "jours"), ("lancement", "entier"),
                    ("ecart_pct", "pct_signe"), ("echeance", "date"), ("lots_infructueux", "entier"), ("lots", "entier"))


def _critiques(cat, c):
    """Top critical marchés: score, points per criterion and the figures behind each one."""
    _e(cat, "crit.date", c["date_reference"], "date", "date de référence")
    _e(cat, "crit.seuil_ecart", c["seuil_ecart_pct"], "pct", "seuil de l'écart estimation / attribution")
    for cle, v in (("nombre", len(c["classement"])), ("evalues", c["evalues"]), ("critiques", c["critiques"])):
        _e(cat, f"crit.{cle}", v, "entier", f"criticité : {cle}")
    for x in c["classement"]:
        ref = x["reference"]
        _e(cat, f"crit.{ref}.score", x["score"], "entier", f"score de criticité {ref}")
        _e(cat, f"crit.{ref}.rang", x["rang"], "entier", f"rang de {ref}")
        for cr in x["criteres"]:
            _e(cat, f"crit.{ref}.pts.{cr['code']}", cr["points"], "entier", f"points du critère {cr['code']} {ref}")
            for cle, type_ in DETAILS_CRITERES:
                _e(cat, f"crit.{ref}.{cle}", cr["detail"].get(cle), type_, f"{cle} {ref}")


def _penalites(cat, e, r):
    _e(cat, "penalites.montant_ht", e.get("montant_ht"), "montant", "montant HT du marché")
    _e(cat, "penalites.taux", e.get("taux"), "texte", "taux journalier contractuel")
    _e(cat, "penalites.jours_retard", e.get("jours_retard"), "jours", "jours de retard")
    _e(cat, "penalites.calculees", r["penalites_calculees"], "montant", "pénalités calculées avant plafond")
    _e(cat, "penalites.plafond_pct", r["plafond_pct"], "pct", "plafond en % du montant définitif (Art. 171)")
    _e(cat, "penalites.plafond", r["plafond"], "montant", "montant du plafond")
    _e(cat, "penalites.retenues", r["penalites_retenues"], "montant", "pénalités retenues après plafond")


def _marche_cles(cat, ref, v):
    _e(cat, f"marche.{ref}.expiration_offres", _date(v.get("j120")), "date",
       f"date d'expiration de la validité des offres (J120) {ref}")
    _e(cat, f"marche.{ref}.j120_moins_45", _date(v.get("j120_45")), "date", f"seuil de pilotage J120−45 {ref}")
    _e(cat, f"marche.{ref}.jours_avant_expiration", v.get("jours_avant_j120"), "jours", f"jours restants avant J120 {ref}")


def _marche_donnees(cat, ref, m, auj):
    if m is None:
        return
    if m.date_envoi_evaluation:
        _e(cat, f"marche.{ref}.date_envoi_evaluation", m.date_envoi_evaluation.isoformat(), "date", f"envoi en évaluation {ref}")
    if m.date_envoi_evaluation and k.statut_marche(m, auj) == "en_evaluation":
        _e(cat, f"marche.{ref}.jours_en_evaluation", (auj - m.date_envoi_evaluation).days, "jours", f"jours en évaluation {ref}")
    if m.date_ca:
        _e(cat, f"marche.{ref}.date_ca", m.date_ca.isoformat(), "date", f"date du conseil d'administration {ref}")
    _e(cat, f"marche.{ref}.montant_contrat", m.montant_contrat, "montant", f"montant du contrat {ref}")
    _e(cat, f"marche.{ref}.num_ca", m.num_ca, "texte", f"numéro de la délibération du conseil d'administration {ref}")
    _e(cat, f"marche.{ref}.lots", len(m.lots) or None, "entier", f"nombre de lots {ref}")
    _e(cat, f"marche.{ref}.lots_infructueux", sum(l.infructueux for l in m.lots) or None, "entier", f"lots infructueux {ref}")
    if k.numero_relance(m.objet) > 1:
        _e(cat, f"marche.{ref}.lancement", k.numero_relance(m.objet), "entier", f"numéro du lancement (relance) {ref}")


def formater(v, type_: str, langue: str) -> str:
    """The rendered value carries its unit (DT / د, %, jours / أيام): the LLM never writes one."""
    arabe = langue in ("ar", "derja_ar")
    if type_ == "montant":
        x = float(v)
        s = dt(x)[:-4] if x == int(x) else dt(x)  # "50 000" or "1 250 000,500"
        return f"{s} {'د' if arabe else 'DT'}"
    if type_ in ("pct", "pct_signe"):
        x = float(v)
        s = f"{x:+g}" if type_ == "pct_signe" else f"{x:g}"
        s = s if langue == "en" else s.replace(".", ",")
        return f"{s} %"
    if type_ == "nombre":  # decimal comma except in English: « 0,62 »
        s = f"{float(v):g}"
        return s if langue == "en" else s.replace(".", ",")
    if type_ == "jours":
        n = int(v)
        if arabe:  # 1 -> يوم واحد, 2 -> يومين, 3..10 -> أيام ; 11+: derja يوم, standard Arabic 11..99 يوماً, 100+ يوم
            if n in (1, 2):
                return {1: "يوم واحد", 2: "يومين"}[n]
            m = abs(n)
            return f"{n} {'أيام' if 3 <= m <= 10 else 'يوماً' if langue == 'ar' and 11 <= m <= 99 else 'يوم'}"
        if langue == "en":
            return f"{n} {'day' if abs(n) == 1 else 'days'}"
        return f"{n} {'jour' if abs(n) <= 1 else 'jours'}"
    if type_ == "duree":  # a period read in a document (« 90 jours », « 12 mois »): same number, unit of the answer
        m = re.fullmatch(r"\s*(\d+)\s*(jours?|days?|يوماً|يوما|يوم|أيام|ايام|mois|months?|أشهر|اشهر|شهرا|شهر)\s*", str(v), re.I)
        if not m:
            return str(v)
        n, u = int(m.group(1)), m.group(2).lower()
        if re.match(r"jour|day|يوم|أيام|ايام", u):
            return formater(n, "jours", langue)
        if arabe:
            return f"{n} {'شهر' if n == 1 else 'أشهر' if 2 <= n <= 10 else 'شهرا' if langue == 'ar' and n <= 99 else 'شهر'}"
        return f"{n} {('month' if n == 1 else 'months') if langue == 'en' else 'mois'}"
    if type_ == "mois":  # "2026-10" -> octobre 2026 / أكتوبر 2026 / October 2026
        a, m = str(v).split("-")[:2]
        return f"{(k.MOIS_FR, k.MOIS_EN, MOIS_AR)[0 if langue in ('fr', 'arabizi') else 1 if langue == 'en' else 2][int(m) - 1]} {a}"
    if type_ == "date":
        d = date.fromisoformat(str(v)[:10])
        return f"{d.day} {MOIS_AR[d.month - 1]} {d.year}" if arabe else d.strftime("%d/%m/%Y")
    return str(v)


UNITES = {"montant": r"DT|TND|dinars?|د\.?\s?ت|دينارا?|دنانير|د",
          "pct": r"%|pour\s?cent|بالمائة|بالمئة|في المائة|في المئة",
          "jours": r"jours?|j|days?|يوماً|يوما|يومين|يوم|أيام|ايام|nhar|jour"}
UNITE_APRES = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}(?:(\s*)(" + "|".join(UNITES.values()) + r")(?!\w))?")


def remplir(texte: str, cat: dict, langue: str) -> tuple[str, list[str]]:
    """{{key}} -> formatted value with its unit; a unit the LLM wrote right after a placeholder is dropped."""
    inconnus = []

    def rep(m):
        k, unite = m.group(1), m.group(3)
        if k not in cat:
            inconnus.append(k)
            return m.group(0)
        t = cat[k]["type"].replace("pct_signe", "pct")
        doublon = unite and t in UNITES and re.fullmatch(UNITES[t], unite)
        return formater(cat[k]["valeur"], cat[k]["type"], langue) + ("" if doublon or not unite else m.group(2) + unite)
    return UNITE_APRES.sub(rep, texte), inconnus


# ---------------------------------------------------------------- labels: from the sources only, never from the LLM
ETIQUETTE_LLM = re.compile(r"\s?\[[^\[\]\n]{0,20}?(?:glementaire|contractuel|interne|indicatif|regulatory|contractual|indicative|ترتيبي|تنظيمي|تعاقدي|داخلي|"
                           r"استرشادي|ارشادي|للتوجيه)[^\[\]\n]{0,20}\](?!\()|\s?\((?:Réglementaire|Contractuel|Interne AFI|Indicatif)\)",
                           re.I)
LIBELLE_ETIQUETTE = {"ar": {"Réglementaire": "ترتيبي", "Contractuel": "تعاقدي", "Interne AFI": "داخلي", "Indicatif": "استرشادي"}}
# derja: « Indicatif » = « للتوجيه », the label of the front badge in tn (frontend/src/i18n/locales/tn.json)
LIBELLE_ETIQUETTE["derja_ar"] = {**LIBELLE_ETIQUETTE["ar"], "Indicatif": "للتوجيه"}
LIBELLE_ETIQUETTE["en"] = {"Réglementaire": "Regulatory", "Contractuel": "Contractual", "Interne AFI": "AFI internal",
                           "Indicatif": "Indicative"}
# label after ")" or a range ("Art. 63-67 [Réglementaire]"), never when a label already follows (templates)
# The range is possessive: the label goes after « 63 à 71 », never between the bounds (backtracking would split it).
CITATION_N = re.compile(r"(?:\bart(?:icle)?s?\.?|الفصول(?:\s*من)?|الفصل|فصل|\bfasl)\s*(\d{1,3})"
                        r"(?:\s*(?:-|–|à|to|إلى|الى)\s*\d{1,3})?+\b(?!\)?\s*\[)\)?", re.I)


# A bracket whose word mixes Arabic and Latin letters (« [رéglementaire] ») is a label the LLM garbled: never kept.
MOT_MIXTE = re.compile(r"[؀-ۿ][A-Za-zÀ-ÿ]|[A-Za-zÀ-ÿ][؀-ۿ]")
CROCHETS_COURTS = re.compile(r"\s?\[([^\[\]\n]{1,25})\](?!\()")


PARENTS_ETIQUETTE = {"Réglementaire": ("réglementaire", "reglementaire", "regulatory", "ترتيبي", "تنظيمي"),
                     "Contractuel": ("contractuel", "contractual", "تعاقدي"),
                     "Interne AFI": ("interne afi", "afi internal", "داخلي"),
                     "Indicatif": ("indicatif", "indicative", "استرشادي", "ارشادي", "للتوجيه")}


def _etiquette_proche(garbled: str) -> str | None:
    """Closest correct label (canonical key) of a garbled one, or None."""
    from difflib import SequenceMatcher
    g = garbled.lower()
    score, cle = max((SequenceMatcher(None, g, v).ratio(), k) for k, vs in PARENTS_ETIQUETTE.items() for v in vs)
    return cle if score >= 0.6 else None


def sans_etiquettes(texte: str, langue: str | None = None) -> str:
    """Labels written by the LLM are removed (finaliser re-adds the sources'). A garbled one that mixes Arabic and
    Latin letters (« [رéglementaire] ») is replaced by the closest correct label, taken from the answer language's
    templates (removed when none is close enough or no language is given)."""
    t = ETIQUETTE_LLM.sub(lambda m: m.group(0) if MOT_MIXTE.search(m.group(0)) and langue else "", texte)

    def rep(m):
        if not MOT_MIXTE.search(m.group(1)):
            return m.group(0)
        cle = _etiquette_proche(m.group(1)) if langue else None
        if not cle:
            return ""
        from app.marches import gabarits
        return " " + gabarits.charger(langue if langue in gabarits.FICHIERS else "fr")["libelles"][cle]
    return CROCHETS_COURTS.sub(rep, t)


# Article label: rendered by the code in the answer's language, never written by the LLM ({{art.N}}).
LIBELLE_ARTICLE = {"fr": ("Art.", "Art."), "arabizi": ("Art.", "Art."), "en": ("Art.", "Art."),
                   "ar": ("الفصل", "الفصول"), "derja_ar": ("الفصل", "الفصول")}
# {{art.N}} right after an affirmation goes in parentheses (« … (الفصل 51) [ترتيبي] »); never after "(", a label the
# LLM wrote, a preposition (« selon {{art.51}} », « حسب {{art.51}} ») or at the start of a line.
SANS_PARENTHESES = re.compile(r"(?:(?:^|[\s(:,;'’])(?:selon|par|de|du|des|à|au|aux|l|d|conformément à|en vertu de|under|of|"
                              r"by|in|per|see|في|حسب|طبق|طبقا ل|بمقتضى|من|متاع|mta3|7asb|fel|fi|men|b)\s*|[(\[:\n\-–—•'’]\s*|^\s*)$",
                              re.I)
_LABEL = (r"(?:(?P<pl>\barticles\b|\barts\b\.?|الفصول|المواد)|\barticle\b|\bart\b\.?|الفصل|(?<![؀-ۿ])فصل|المادة"
          r"|\b(?:el\s+|l-)?fasl\b)")
MARQUE_ARTICLE = re.compile(r"(?:" + _LABEL + r"\s*)?\{\{\s*art(?:icle)?s?\s*[.:]?\s*(\d{1,3})\s*\}\}", re.I)
LABEL_ARTICLE = re.compile(_LABEL + r"\s*(?=\d)", re.I)


def libeller_articles(texte: str, langue: str) -> str:
    """{{art.51}} -> « Art. 51 » (fr, arabizi) / « الفصل 51 » (ar, derja); a label the LLM wrote anyway
    (Article, art., الفصل, المادة, fasl…) is rewritten the same way."""
    sing, plur = LIBELLE_ARTICLE.get(langue, LIBELLE_ARTICLE["fr"])

    def rep(m):
        lib = f"{plur if m.group('pl') else sing} {m.group(m.lastindex)}"
        if (not m.group(0).startswith("{{") or SANS_PARENTHESES.search(m.string[:m.start()])
                or m.string[m.end():m.end() + 1] == ")"):
            return lib
        return f"({lib})"
    t = MARQUE_ARTICLE.sub(rep, texte)
    return LABEL_ARTICLE.sub(lambda m: f"{plur if m.group('pl') else sing} ", t)


def etiqueter(texte: str, sources: list[dict], langue: str) -> str:
    """Label after the first citation of each article, taken from that article's source."""
    lab = {}
    for s in sources:
        if (s.get("article") or "").isdigit():
            lab.setdefault(s["article"], s["etiquette"])
    vus = set()

    def rep(m):
        n = m.group(1)
        if n not in lab or n in vus:
            return m.group(0)
        vus.add(n)
        return f"{m.group(0)} [{LIBELLE_ETIQUETTE.get(langue, {}).get(lab[n], lab[n])}]"
    return CITATION_N.sub(rep, texte)


def finaliser(texte: str, sources: list[dict], langue: str) -> str:
    """LLM text -> labels removed, then re-added from the sources; doubled units removed."""
    t = re.sub(r"(\bDT|%)(?:\s+(?:DT|dinars?|%))+(?!\w)", r"\1", sans_etiquettes(texte, langue))
    return etiqueter(t, sources, langue)


def nombres_en_dur(texte: str) -> list[str]:
    """Figures written by the LLM itself, in digits or in words, outside {{…}}, article citations and references."""
    t = EMPLACEMENT.sub(" ", texte)
    t = CITATION.sub(" ", REFERENCE.sub(" ", t))
    t = t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return (re.findall(r"(?<![A-Za-zÀ-ÿ؀-ۿ\d])\d+(?:[.,]\d+)?(?![A-Za-zÀ-ÿ؀-ۿ\d])", t)
            + [f"{w} ({v})" for w, v in gardes.nombres_en_lettres(t)])  # « ثلاثة أعضاء » is a figure too (dj01)


# a masked figure copied by the LLM instead of a placeholder (« J… dépassé depuis le …/…/… »)
MASQUE = re.compile(r"(?:\bJ|[/\d])…|…\s*/")


def masquer(x):
    """Tool facts for the LLM with every figure removed (the LLM must use placeholders)."""
    if isinstance(x, dict):
        return {k: masquer(v) for k, v in x.items() if not isinstance(v, (int, float)) or isinstance(v, bool)}
    if isinstance(x, list):
        return [masquer(v) for v in x if not isinstance(v, (int, float)) or isinstance(v, bool)]
    if isinstance(x, str):
        gardes = []  # references and article citations are kept, behind digit-free private-use markers

        def garder(m):
            gardes.append(m.group(0))
            return chr(0xE000 + len(gardes) - 1)
        s = CITATION.sub(garder, REFERENCE.sub(garder, x))
        s = re.sub(r"\d+(?:[.,: ]\d+)*", "…", s)
        for i, v in enumerate(gardes):
            s = s.replace(chr(0xE000 + i), v)
        return s
    return x
