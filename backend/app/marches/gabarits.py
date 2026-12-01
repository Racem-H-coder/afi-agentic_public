"""Quality templates for critical intents (templates/<langue>.yaml), used when the LLM is off or fails its guards.

Template line = text, or {si: condition, texte: ...}, or {inclure: other intent}.
- {{key}}   : figure from the placeholder catalogue (value + unit filled by Python, as for the LLM).
- {{@fact}} : verdict / code from the tool results, translated through the file's `libelles`.
- `*`       : the line is repeated for each marché reference ({{*}} = the reference itself).
- condition : "fact", "!fact", "fact=value", combined with " & ".
A line whose placeholders do not all resolve is dropped: no figure is ever made up.
"""
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from app.marches import emplacements

DOSSIER = Path(__file__).with_name("templates")
FICHIERS = {"fr": "fr", "en": "en", "ar": "ar", "derja_ar": "derja_ar"}
# Arabizi has no reviewed template: the deterministic answer is the reviewed derja one, in Arabic script (dz04: a
# French answer to an arabizi question). The LLM path writes arabizi itself (agent.CONSIGNES / FEW_SHOT_EMPL).
ECRITURE = {"arabizi": "derja_ar"}


@lru_cache
def charger(langue: str) -> dict:
    return yaml.safe_load((DOSSIER / f"{FICHIERS[langue]}.yaml").read_text(encoding="utf-8"))


def _faits_critiques(f: dict, ref_, c: dict):
    f["crit.vide"] = not c["classement"]
    for x in c["classement"]:
        ref = x["reference"]
        ref_(ref)  # iterated like marchés: `*` = marché reference
        f.update({f"crit.{ref}": True, f"crit.{ref}.statut": x["statut"]})
        for cr in x["criteres"]:
            f[f"crit.{ref}.{cr['code']}"] = True
            if cr["code"] == "infructueux":
                f[f"crit.{ref}.infructueux_total"] = bool(cr["detail"]["total"])
            f.update({f"crit.{ref}.inc_{mo}": True for mo in cr["detail"].get("motifs", [])})


def _cite(t: str | None) -> str:
    """A document passage shown as a quote: never a placeholder, never a template line break."""
    return re.sub(r"[{}]", "", " ".join((t or "").split()))[:300]


def _faits_document(f: dict, ref_, r: dict):
    sus = r["contenu_suspect"]
    f.update({"doc.statut_extraction": r["statut_extraction"], "doc.fichier": _cite(r["fichier"]) or "—",
              "doc.methode": f"methode_{r['methode']}", "doc.suspect": bool(sus),
              "doc.avec_non_recommande": bool(r["synthese"].get("non_recommande")), "doc.suspect_1": _cite(sus[0]) if sus else None})
    for c in r["controles"]:
        i = c["id"]
        ref_(i)  # iterated like marchés: `*` = control id (D1…)
        f.update({f"ctl.{i}": True, f"ctl.{i}.code": c["code"], f"ctl.{i}.cas": c["cas"],
                  f"ctl.{i}.statut": f"statut_{c['statut']}", f"ctl.{i}.extrait": bool(c["extrait"]),
                  f"ctl.{i}.texte": _cite(c["extrait"])})
        f.update({f"ctl.{i}.{k}": v for k, v in c["faits"].items()})


def faits(appels: list[dict], marche_par_ref=None) -> dict:
    """Verdicts and codes (no figures) read from the tool results."""
    f, refs = {}, []

    def ref_(r):
        if r and r not in refs:
            refs.append(r)
    for a in appels:
        nom, s = a["nom"], a["sortie"] or {}
        r = s.get("resultat") if isinstance(s, dict) else None
        f[f"outil.{nom}"] = True
        if isinstance(s, dict) and s.get("etiquette"):
            f[f"etiquette.{nom}"] = s["etiquette"]
        if nom == "classer_nature":
            f["seuil.nature"] = r.get("nature")
        elif nom == "recommander_procedure":
            f["seuil.procedure"], f["seuil.nature"] = r["procedure"], s["entrees"]["nature"]
            f["seuil.zone_critique"] = bool(r.get("zone_critique"))
        elif nom == "verifier_procedure":
            f.update({"seuil.statut": s.get("statut_ligne") or r["statut"], "seuil.procedure_choisie": r["procedure_choisie"],
                      "seuil.procedure_requise": r["procedure_requise"],
                      "seuil.zone_critique": bool(r.get("zone_critique")),
                      "seuil.reserve_estimee": s["entrees"].get("valeur_estimee") is False,
                      "seuil.reserve_ttc": s["entrees"].get("ttc") is None,  # basis unknown
                      "seuil.reserve_ht": s["entrees"].get("ttc") is False,
                      "seuil.base_ttc": bool(s.get("base_ttc_declaree"))})  # /simuler-seuil only
            f.setdefault("seuil.nature", s["entrees"].get("nature"))
        elif nom == "bandes_art50":
            f["seuil.nature"] = r["nature"]
        elif nom == "commission_competente":
            f["commission.procedure"] = r["procedure"]
            f["commission.pour_requise"] = bool(r.get("pour_procedure_requise"))
            f["commission.tranche"] = bool(r.get("commission_de_la_tranche"))
        elif nom == "calculer_penalites":
            f["penalites.plafonnees"] = r["plafonnees"]
        elif nom == "analyse_avancement":
            pen = r.get("penalites")
            f.update({"avancement.en_retard": r["en_retard"], "avancement.delai_depasse": r["delai_depasse"],
                      "avancement.niveau": f"niveau_{r['niveau_risque']}",
                      "avancement.projection_pct": r["duree_projetee_pct"] is not None,
                      "avancement.projection_jours": "duree_projetee_jours" in r, "avancement.penalites": bool(pen),
                      "penalites.plafonnees": bool(pen and pen["resultat"]["plafonnees"])})
            f.update({f"avancement.action.{x['code']}": True for x in r["actions"]})
        elif nom == "verifier_avenant":
            lim = s["entrees"]["limite_cdc_pct"]
            f.update({"avenant.statut": r["statut"], "avenant.hausse": r["variation_pct"] > 0,
                      "avenant.au_dela_limite": abs(r["variation_pct"]) > lim})
        elif nom == "alertes":
            f["alertes.aucune"] = s["nombre"] == 0
            for al in s["alertes"]:
                cle = al["reference"] or f"P{al['plan_numero']}"  # PLAN_NON_LANCE: no marché, the plan line is the key
                ref_(cle)
                f[f"alerte.{cle}.{al['code']}"] = True
                niveau = ((al.get("regle") or {}).get("resultat") or {}).get("niveau")
                if niveau:
                    f[f"validite.{cle}"] = niveau
                if al["code"] == "PLAN_NON_LANCE":
                    f[f"plan.{cle}.cdc"] = bool(al["regle"]["resultat"]["mois_cdc_prevu"])
        elif nom == "rechercher_marches":
            f["marches.aucun"] = s["nombre"] == 0
            for m in s["marches"]:
                ref_(m["reference"])
                f[f"statut.{m['reference']}"] = m["statut"]
        elif nom == "kpis":
            f["kpis.taux_calculable"] = (s.get("taux_infructuosite") or {}).get("valeur_pct") is not None
        elif nom in ("etapes_procedure", "prochaines_etapes"):
            f["etapes.procedure"] = r["procedure"]
            f["phases_courtes"] = "phases_courtes"
            if nom == "prochaines_etapes":
                f["prochaines.reference"], f["prochaines.statut"] = r["reference"], r["statut"]
            for et in r["etapes"]:
                i = et["id"]
                ref_(i)  # steps are iterated like marchés: `*` = step number
                # one grouped citation, labelled by the step (no label per article): « Art. 58 », « Arts 58, 59-60 »
                n = et["articles"]
                arts = (f"Art. {n[0]}" if len(n) == 1 else f"Arts {', '.join(n)}") if n else ""
                f.update({f"etape.{i}": True, f"etape.{i}.phase": f"phase_{et['phase']}",
                          f"etape.{i}.acteur": f"acteur_{et['acteur']}", f"etape.{i}.base": f" ({arts})" if arts else "",
                          f"etape.{i}.base_t": arts or "—", f"etape.{i}.echeance": bool(et.get("echeance")),
                          f"etape.{i}.depassee": et.get("depassee", False)})
                if "delai" in et:
                    f[f"etape.{i}.delai"] = f"delai_{et['delai']}"
                    f[f"etape.{i}.etiquette_delai"] = et["etiquette_delai"] or ""
                else:
                    f[f"etape.{i}.action"] = f"action_{et['action']}"
                    f[f"etape.{i}.etiquette"] = et["etiquette"]
        elif nom == "besoin":
            f.update({"prep.designation": s.get("designation"), "prep.quantite": bool(s.get("quantite")),
                      "prep.montant": bool(s.get("montant")), "prep.ttc": s.get("ttc") is True})
        elif nom == "calendrier_indicatif":
            for j in r["jalons"]:
                ref_(j["id"])  # iterated like marchés: `*` = milestone id (C1…)
                f.update({f"cal.{j['id']}": True, f"cal.{j['id']}.jalon": f"jalon_{j['jalon']}",
                          f"cal.{j['id']}.date": bool(j["date"]), f"cal.{j['id']}.etiquette": j["etiquette"]})
        elif nom == "rapprocher_besoin":
            f.update({"prep.non_programme": r["non_programme"], "prep.fractionnement": r["fractionnement_a_verifier"]})
            for x in r["rapproches"] + r["meme_nature"]:
                i = x["id"]
                ref_(i)  # R1… (same family of objects), F1… (same nature only)
                f.update({f"rapp.{i}": True, f"rapp.{i}.plan": x["source"] == "plan", f"rapp.{i}.proche": i[0] == "R",
                          f"rapp.{i}.objet": x["objet"], f"rapp.{i}.numero": str(x.get("numero") or "—"),
                          f"rapp.{i}.reference": x.get("reference") or f"N° {x.get('numero') or '—'}",
                          f"rapp.{i}.statut": x.get("statut") or x.get("procedure")})
        elif nom in ("criticite_marches", "synthese_dg"):
            _faits_critiques(f, ref_, r if nom == "criticite_marches" else r["critiques"])
            if nom == "synthese_dg":
                f["risque.aucun"] = not r["risques"]
                for x in r["risques"]:
                    liste = x["references"]
                    f[f"risque.{x['code']}"] = True
                    f[f"risque.{x['code']}.refs"] = ", ".join(liste[:8]) + (", …" if len(liste) > 8 else "")
        elif nom == "analyser_document":
            _faits_document(f, ref_, r)
        elif nom == "planifier":
            f.update({"plan.objet": _cite(r["objet"]) or "—", "plan.tranche": r["tranche"], "seuil.nature": r["nature"],
                      "plan.objet_neutre": bool((a.get("entrees") or {}).get("objet_neutre")),
                      "plan.reserve_ttc": r["reserve_ttc"], "plan.zone_critique": bool(r.get("zone_critique")),
                      "plan.vide": not r["creneaux"], "plan.tous_msg": "plan_tous_en_tension", "plan.tous_en_tension": r["tous_en_tension"],
                      "plan.ecarte": f"plan_ecarte_{r['mois_souhaite_ecarte']}" if r["mois_souhaite_ecarte"] else None,
                      "plan.ao": r["tranche"] == "appel_offres", "plan.consultation": r["tranche"] == "consultation",
                      "plan.base_publicite": f"plan_pub_{r['tranche']}",
                      "plan.ref_mediane": r["charge_reference"][r["tranche"]]["origine"] == "mediane_suivi",
                      "plan.ref_annee": str(r["charge_reference"][r["tranche"]]["annee"])})
            for c in r["creneaux"]:
                i = f"S{c['rang']}"
                ref_(i)  # iterated like marchés: `*` = slot S1…S3
                f.update({f"cr.{i}": True, f"cr.{i}.ca": bool(c["ca_vise"]), f"cr.{i}.dec": bool(c["decision"]),
                          f"cr.{i}.tension": c["en_tension"],
                          f"cr.{i}.tensions": [f"plan_c_{x}" for x in c["tensions"]] or ["plan_aucune"],
                          f"cr.{i}.charge_ids": ", ".join(o["id"] for o in c["charge"]["marches"][:8])
                          + (", …" if len(c["charge"]["marches"]) > 8 else "") or None})
                f.update({f"cr.{i}.pts_{d['code']}": True for d in c["score_detail"]})
        elif nom == "statistique":
            f.update({"stat.titre": f"stat_titre_{r['serie']}", "stat.serie": f"stat_serie_{r['base']}",
                      "stat.mois": r["periode"] == "mois", "stat.annuel": r["periode"] == "annee",
                      "stat.categories": not r["temporel"], "stat.annee": str(r["annee"]),
                      "stat.max_x": r["max_x"] or None, "stat.vide": not r["total"], "stat.exclus": bool(r["exclus"]),
                      "stat.motif_exclus": f"stat_exclus_{r['base']}"})
        elif nom == "ecart_estimation":
            f["ecarts.aucun"] = s["nombre"] == 0
            for x in s["ecarts"]:
                ref_(x["reference"])
                f[f"ecart.{x['reference']}.procedure_plan"] = x.get("procedure_plan")
                f[f"ecart.{x['reference']}.procedure_suivi"] = x.get("procedure_suivi")
                f[f"ecart.{x['reference']}.change"] = x.get("procedure_plan") != x.get("procedure_suivi")
    for ref in refs:
        m = marche_par_ref(ref) if marche_par_ref else None
        if m is not None:
            f[f"marche.{ref}.infructueux_total"] = m.infructueux
    f["_refs"] = refs
    return f


def condition(c: str, f: dict) -> bool:
    for atome in (x.strip() for x in c.split("&")):
        neg = atome.startswith("!")
        atome = atome.lstrip("!")
        cle, _, val = atome.partition("=")
        ok = (str(f.get(cle)) == val) if val else bool(f.get(cle))
        if ok == neg:
            return False
    return True


def _lignes(intention: str, tpl: dict, vus=()) -> list:
    out = []
    for item in tpl.get(intention, []):
        if isinstance(item, dict) and "inclure" in item and item["inclure"] not in vus:
            out += _lignes(item["inclure"], tpl, (*vus, intention))
        else:
            out.append(item)
    return out


def _aerer(lignes: list[str]) -> list[str]:
    """Markdown needs a blank line before and after a table (else it stays inside the list item above), and before a
    paragraph that follows a nested list (« L'agent prépare… » after the list of purchases)."""
    out = []
    for t in lignes:
        prec = out[-1] if out else ""
        if prec and ((t.startswith("|") != prec.startswith("|")) or (prec.startswith("  - ") and not t.startswith((" ", "-", "|")))):
            out.append("")
        out.append(t)
    return out


def rendre(intention: str, langue: str, appels: list[dict], cat: dict, sources: list[dict], marche_par_ref=None,
           format_: str = "standard") -> str | None:
    """format_ tableau / bref: the `<intent>_tableau` / `<intent>_bref` template when the file has one."""
    langue = ECRITURE.get(langue, langue)
    tpl = charger(langue)
    if f"{intention}_{format_}" in tpl:
        intention = f"{intention}_{format_}"
    lib = tpl.get("libelles", {})
    f = faits(appels, marche_par_ref)
    lignes = []

    def paires():
        for item in _lignes(intention, tpl):
            if isinstance(item, dict) and "chaque" in item:  # group repeated per marché: marché outermost
                yield from ((sub, ref, True) for ref in f["_refs"] for sub in item["chaque"])
                continue
            texte, si = (item, None) if isinstance(item, str) else (item["texte"], item.get("si"))
            etoile = "*" in texte or "*" in (si or "")
            yield from ((item, ref, False) for ref in (f["_refs"] if etoile else [None]))
    for item, ref, groupe in paires():
        texte, si = (item, None) if isinstance(item, str) else (item["texte"], item.get("si"))
        t, c = texte, si
        if ref:
            t = t.replace("{{*}}", ref)
            t = re.sub(r"\{\{([^{}]*)\}\}", lambda m: "{{" + m.group(1).replace("*", ref) + "}}", t)
            c = c.replace("*", ref) if c else c
        if c and not condition(c, f):
            continue
        manque = []

        def fait(m):
            v = f.get(m.group(1))
            if v is None:
                manque.append(m.group(1))
                return ""
            if isinstance(v, list):  # list of codes (missing pieces…), each one translated
                return ("، " if langue in ("ar", "derja_ar") else ", ").join(str(lib.get(x, x)) for x in v)
            return str(lib.get(str(v), v))
        t = re.sub(r"\{\{@([^{}]+)\}\}", fait, t)
        t, inconnus = emplacements.remplir(t, cat, langue)
        t = t.rstrip()
        if not manque and not inconnus and (groupe or t not in lignes):  # footer lines conditioned on `*` appear once
            lignes.append(t)
    if not lignes:
        return None
    lignes = _aerer(lignes)
    # step lists carry their labels explicitly (per step / per deadline), not after each article
    etapes_ = intention.startswith(("etapes_procedure", "prochaines_etapes"))
    return "\n".join(lignes) if etapes_ else emplacements.etiqueter("\n".join(lignes), sources, langue)


LANGUES_MESSAGE = {"fr": "fr", "ar": "ar", "tn": "derja_ar"}


def messages(intention: str, appels: list[dict], auj: date, marche_par_ref=None) -> dict:
    """Rule result(s) -> {fr, ar, tn}: the same templates, placeholders and units as the chat's quality answer."""
    from app.marches.agent import sources_de  # labels as in the chat (penalties: Art. 171 Réglementaire + AFI note + contract)
    cat, sources = emplacements.catalogue(appels, auj, marche_par_ref), []
    for a in appels:
        sources_de(a["sortie"], sources)
    out = {}
    for cle, langue in LANGUES_MESSAGE.items():
        t = rendre(intention, langue, appels, cat, sources, marche_par_ref)
        out[cle] = re.sub(r"(?m)^\s*- ", "", t) if t else None
    return out
