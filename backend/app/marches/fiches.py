"""Deterministic detail appended to AFI data answers (marchés, alerts): the first items with their key facts read from
the tool outputs (objet, status, holder, amount, offer validity), then « … and N others ». Python only: every figure is
copied from the tool result, nothing is computed or decided here."""
from datetime import date

from app.marches import emplacements, gabarits

MAX_LIGNES = 5
OBJET_MAX = 90

T = {
    "fr": {"detail": "Détail (données AFI) :", "autres": "… et {n} autre(s).", "titulaire": "titulaire",
           "montant": "montant du contrat", "validite": "offres valides jusqu'au", "alertes": "Détail des alertes :",
           "plan": "ligne {n} du plan"},
    "en": {"detail": "Details (AFI data):", "autres": "… and {n} more.", "titulaire": "holder",
           "montant": "contract amount", "validite": "offers valid until", "alertes": "Alert details:",
           "plan": "plan line {n}"},
    "ar": {"detail": "التفاصيل (معطيات الوكالة) :", "autres": "… و{n} أخرى.", "titulaire": "صاحب الصفقة",
           "montant": "مبلغ العقد", "validite": "العروض صالحة إلى غاية", "alertes": "تفاصيل التنبيهات :",
           "plan": "السطر {n} من المخطط"},
    "derja_ar": {"detail": "التفاصيل (معطيات الوكالة) :", "autres": "… و{n} أخرين.", "titulaire": "صاحب الصفقة",
                 "montant": "مبلغ العقد", "validite": "العروض صالحة حتى لـ", "alertes": "تفاصيل التنبيهات :",
                 "plan": "السطر {n} من المخطط"},
    "arabizi": {"detail": "El détail (données AFI) :", "autres": "… w {n} okhrin.", "titulaire": "titulaire",
                "montant": "montant el contrat", "validite": "el offres valables 7atta", "alertes": "Détail el alertes :",
                "plan": "ligne {n} mta3 el plan"},
}
STATUTS_ARABIZI = {"en_evaluation": "fel évaluation", "attribue_non_signe": "attribué, el contrat mazel ma tsaynech",
                   "attribue": "attribué", "signe": "contrat signé", "infructueux": "infructueux",
                   "ouvert": "plis ouverts", "en_publication": "en publication", "non_lance": "mazel ma tlancech"}


def _t(langue: str) -> dict:
    return T.get(langue, T["fr"])


def _statut(statut: str, langue: str) -> str:
    if langue == "arabizi":
        return STATUTS_ARABIZI.get(statut, statut)
    lib = gabarits.charger(gabarits.FICHIERS.get(langue, "fr")).get("libelles", {})
    return lib.get(statut, statut)


def _objet(o: str | None) -> str:
    o = " ".join((o or "").split())
    return o if len(o) <= OBJET_MAX else o[:OBJET_MAX].rstrip() + "…"


def ligne_marche(m: dict, langue: str) -> str:
    t, lg = _t(langue), "fr" if langue == "arabizi" else langue
    morceaux = [m.get("reference") or "—"]
    if m.get("objet"):
        morceaux.append(_objet(m["objet"]))
    if m.get("statut"):
        morceaux.append(_statut(m["statut"], langue))
    if m.get("attributaire"):
        morceaux.append(f"{t['titulaire']} : {m['attributaire']}")
    if m.get("montant_contrat"):
        morceaux.append(f"{t['montant']} : {emplacements.formater(m['montant_contrat'], 'montant', lg)}")
    j120 = (((m.get("validite_offres") or {}).get("resultat")) or {}).get("j120")
    if j120:
        morceaux.append(f"{t['validite']} {emplacements.formater(j120, 'date', lg)}")
    return "- " + " — ".join(morceaux)


def detail_marches(sortie: dict, langue: str, deja: str = "") -> str:
    """Block listing the marchés of a rechercher_marches output; empty when the answer already names them all."""
    ms = sortie.get("marches") or []
    if not ms:
        return ""
    t = _t(langue)
    lignes = [ligne_marche(m, langue) for m in ms[:MAX_LIGNES]]
    if len(ms) > MAX_LIGNES:
        lignes.append(t["autres"].format(n=len(ms) - MAX_LIGNES))
    return t["detail"] + "\n" + "\n".join(lignes)


def detail_alertes(sortie: dict, langue: str, auj: date, marche_par_ref=None) -> str:
    """The first alerts, each rendered by the reviewed `alerte` template of the language (same texts as the cockpit)."""
    al = sortie.get("alertes") or []
    if not al:
        return ""
    t, lg = _t(langue), "fr" if langue == "arabizi" else langue
    lignes = []
    for a in al[:MAX_LIGNES]:
        appel = {"nom": "alertes", "entrees": {}, "sortie": {"nombre": 1, "alertes": [a]}}
        txt = gabarits.rendre("alerte", lg, [appel], emplacements.catalogue([appel], auj, marche_par_ref), [],
                              marche_par_ref) if lg != "en" or "alerte" in gabarits.charger("en") else None
        txt = " ".join((txt or a.get("message") or "").split())
        if not txt.startswith("- "):
            txt = "- " + txt
        if a.get("objet") and _objet(a["objet"]) not in txt:
            txt += f" ({_objet(a['objet'])})"
        lignes.append(txt)
    if len(al) > MAX_LIGNES:
        lignes.append(t["autres"].format(n=len(al) - MAX_LIGNES))
    return t["alertes"] + "\n" + "\n".join(lignes)


ENTETE = {"fr": "{n} marché(s) dans les données AFI", "en": "{n} contract(s) in the AFI data",
          "ar": "عدد الصفقات في معطيات الوكالة : {n}", "derja_ar": "عدد الصفقات في معطيات الوكالة : {n}",
          "arabizi": "{n} marché(s) fel données mta3 l'AFI"}
TRI = {"montant_desc": {"fr": "du plus cher au moins cher (montant du contrat)", "en": "from the highest contract amount",
                        "ar": "من الأعلى مبلغا إلى الأدنى", "derja_ar": "من الأغلى للأرخص", "arabizi": "mel a4la lel ar5es"},
       "montant_asc": {"fr": "du moins cher au plus cher (montant du contrat)", "en": "from the lowest contract amount",
                       "ar": "من الأدنى مبلغا إلى الأعلى", "derja_ar": "من الأرخص للأغلى", "arabizi": "mel ar5es lel a4la"}}


def direct(appels: list[dict]) -> dict | None:
    """rechercher_marches output of a zone / nature / ranking question: answered by Python alone (exact list)."""
    a = next((a for a in appels if a["nom"] == "rechercher_marches"), None)
    if a and any(a["entrees"].get(k) for k in ("texte", "nature", "tri")) and isinstance(a.get("sortie"), dict):
        return a
    return None


def reponse_directe(appel: dict, langue: str) -> str:
    s, e = appel["sortie"], appel["entrees"]
    t = ENTETE.get(langue, ENTETE["fr"]).format(n=s.get("nombre", 0))
    if e.get("tri"):
        t += " — " + TRI[e["tri"]].get(langue, TRI[e["tri"]]["fr"])
    t += " :" if not langue.startswith(("ar", "derja")) else ""
    lignes = [l for l in detail_marches(s, langue).splitlines()[1:]]
    return t + ("\n" + "\n".join(lignes) if lignes else "")


def completer(reponse: str, intention: str, appels: list[dict], langue: str, auj: date, fmt: str = "standard",
              marche_par_ref=None) -> str:
    """Data answer + its detail block, unless the format is short / a table, or the answer already names every
    listed reference (the LLM or the template already gave the list)."""
    if fmt in ("bref", "tableau") or intention not in ("marches_statut", "alertes_delais"):
        return reponse
    blocs = []
    for a in appels:
        s = a.get("sortie") if isinstance(a.get("sortie"), dict) else None
        if not s:
            continue
        if a["nom"] == "rechercher_marches":
            ms = s.get("marches") or []
            premier = ms[0] if ms else {}
            cles = [x for x in ((premier.get("attributaire") if len(ms) > 1 else None), _objet(premier.get("objet"))[:25]) if x]
            if ms and not any(c in reponse for c in cles):  # the answer has no detail of its own (refs only, a count)
                blocs.append(detail_marches(s, langue))
        elif a["nom"] == "alertes" and intention == "alertes_delais":
            refs = [x.get("reference") for x in (s.get("alertes") or [])[:MAX_LIGNES] if x.get("reference")]
            if s.get("alertes") and not (refs and all(r in reponse for r in refs)):
                blocs.append(detail_alertes(s, langue, auj, marche_par_ref))
    blocs = [b for b in blocs if b]
    return reponse.rstrip() + "\n\n" + "\n\n".join(blocs) if blocs else reponse
