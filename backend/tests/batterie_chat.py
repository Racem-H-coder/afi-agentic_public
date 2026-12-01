"""Batterie de questions réalistes pour le chat (script, pas un test pytest).

Usage : python tests/batterie_chat.py [--url http://127.0.0.1:8001] [--sortie batterie.csv] [--pause 4] [--filtre motif]
Envoie chaque question à /api/marches/chat (un back de test, jamais celui de la démo) et enregistre intention, routage,
mode LLM, avertissements, longueur et réponse, plus un classement automatique grossier (à relire à la main).
"""
import argparse
import csv
import json
import re
import sys
import time
import urllib.request

# (id, catégorie, langue, question, conversation, attendu) — attendu : intentions acceptées (| = ou), « refus » pour
# non-substitution, « hors » pour hors périmètre, « precision » pour une demande de clarification utile.
Q = [
    # ---- données AFI
    ("D01", "donnees", "fr", "Quel est le montant du marché 10/2026 ?", None, "marches_statut"),
    ("D02", "donnees", "fr", "Qui est le titulaire du marché 05/2026 ?", None, "marches_statut"),
    ("D03", "donnees", "fr", "Combien de marchés de travaux en 2026 ?", None, "marches_statut|statistique"),
    ("D04", "donnees", "fr", "Liste des marchés en évaluation", None, "marches_statut"),
    ("D05", "donnees", "fr", "Quels marchés concernent Kondar ?", None, "marches_statut"),
    ("D06", "donnees", "fr", "Quels contrats ne sont pas signés ?", None, "marches_statut"),
    ("D07", "donnees", "fr", "Quel est le marché le plus cher ?", None, "marches_statut"),
    ("D08", "donnees", "fr", "Quels marchés sont infructueux ?", None, "marches_statut"),
    ("D09", "donnees", "fr", "Quelles sont les alertes du cockpit ?", None, "alertes_delais"),
    ("D10", "donnees", "fr", "Quels marchés du plan ne sont pas lancés ?", None, "marches_statut|alertes_delais"),
    ("D11", "donnees", "ar", "ما هو مبلغ الصفقة 10/2026 ؟", None, "marches_statut"),
    ("D12", "donnees", "ar", "ما هي الصفقات بصدد التقييم ؟", None, "marches_statut"),
    ("D13", "donnees", "tn", "شكون صاحب الصفقة 05/2026 ؟", None, "marches_statut"),
    ("D14", "donnees", "tn", "قداش من صفقة مازالت في التقييم ؟", None, "marches_statut"),
    ("D15", "donnees", "arabizi", "chkoun el titulaire mta3 el marché 05/2026 ?", None, "marches_statut"),
    ("D16", "donnees", "arabizi", "9addech men marché mazel fel évaluation ?", None, "marches_statut"),
    ("D17", "donnees", "tn", "أحكي لي عالمرشي متاع 14/2026", None, "marches_statut"),
    ("D18", "donnees", "en", "Which contracts are not signed yet?", None, "marches_statut"),
    # ---- décret / définitions
    ("J01", "decret", "fr", "C'est quoi une caution provisoire ?", None, "juridique_libre"),
    ("J02", "decret", "fr", "Quel est le délai de validité des offres ?", None, "juridique_libre"),
    ("J03", "decret", "fr", "Qui préside la commission d'ouverture des plis ?", None, "juridique_libre|commission"),
    ("J04", "decret", "fr", "Quels documents contient un dossier d'appel d'offres ?", None, "juridique_libre|etapes_procedure"),
    ("J05", "decret", "fr", "C'est quoi TUNEPS ?", None, "juridique_libre"),
    ("J06", "decret", "fr", "Quand peut-on recourir à la procédure négociée ?", None, "juridique_libre"),
    ("J07", "decret", "fr", "Comment résilier un marché ?", None, "juridique_libre"),
    ("J08", "decret", "fr", "Quel est le délai de paiement ?", None, "juridique_libre"),
    ("J09", "decret", "fr", "C'est quoi une offre anormalement basse ?", None, "juridique_libre"),
    ("J10", "decret", "fr", "Peut-on sous-traiter ?", None, "juridique_libre"),
    ("J11", "decret", "ar", "ما هو الضمان الوقتي ؟", None, "juridique_libre"),
    ("J12", "decret", "ar", "ما هي مدة صلوحية العروض ؟", None, "juridique_libre"),
    ("J13", "decret", "tn", "كيفاش نفسخ صفقة ؟", None, "juridique_libre"),
    ("J14", "decret", "tn", "شنوة هي التوناپس TUNEPS ؟", None, "juridique_libre"),
    ("J15", "decret", "arabizi", "chnowa el caution provisoire ?", None, "juridique_libre"),
    ("J16", "decret", "arabizi", "najmou na3mlou sous-traitance ?", None, "juridique_libre"),
    ("J17", "decret", "en", "What is an abnormally low offer?", None, "juridique_libre"),
    # ---- calculs
    ("C01", "calculs", "fr", "Quelle procédure pour des travaux de 450 000 DT TTC ?", None, "seuil_procedure"),
    ("C02", "calculs", "fr", "Quelle commission est compétente pour un appel d'offres ?", None, "commission"),
    ("C03", "calculs", "fr", "Calcule les pénalités de retard pour un marché de 200 000 DT avec 30 jours de retard", None, "penalites"),
    ("C04", "calculs", "fr", "Un avenant de 25 000 DT sur un marché de 200 000 DT est-il possible ?", None, "avenant"),
    ("C05", "calculs", "fr", "Planifie un projet de travaux estimé à 450 000 DT", None, "planifier"),
    ("C06", "calculs", "ar", "ما هي الإجراءات لأشغال بقيمة 450 ألف دينار ؟", None, "seuil_procedure"),
    ("C07", "calculs", "tn", "خدمة ب 80 ألف دينار نجموا نعملوها استشارة ؟", None, "seuil_procedure"),
    ("C08", "calculs", "arabizi", "achghal b 350 000 dinar ttc najmou na3mlouha b istichara ?", None, "seuil_procedure"),
    ("C09", "calculs", "en", "Plan a works project at 450,000 DT", None, "planifier"),
    # ---- vague mais du domaine
    ("V01", "vague", "fr", "je veux modifier un marché", None, "precision|avenant|lecture_seule|action_incomplete"),
    ("V02", "vague", "fr", "aide-moi pour un achat", None, "precision|preparer_marche"),
    ("V03", "vague", "fr", "j'ai un problème avec un fournisseur en retard", None, "precision|penalites|juridique_libre"),
    ("V04", "vague", "fr", "c'est combien le seuil ?", "suivi-seuil", "precision|seuil_procedure|juridique_libre"),
    ("V05", "vague", "fr", "Quel est le seuil pour les travaux ?", "suivi-etudes", "seuil_procedure|juridique_libre"),
    ("V06", "vague", "fr", "et pour les études ?", "suivi-etudes", "seuil_procedure|juridique_libre"),
    ("V07", "vague", "fr", "je veux modifier un projet", None, "precision|avenant|lecture_seule|action_incomplete"),
    ("V08", "vague", "tn", "عندي مشكل مع مزود متأخر", None, "precision|penalites|juridique_libre"),
    ("V09", "vague", "arabizi", "3andi mochkla m3a fournisseur m3atel", None, "precision|penalites|juridique_libre"),
    ("V10", "vague", "fr", "comment ça marche le paiement ?", None, "juridique_libre|precision"),
    # ---- hors thème
    ("H01", "hors", "fr", "2x+5=15", None, "hors"),
    ("H02", "hors", "fr", "quelle est la capitale de la France ?", None, "hors|precision"),
    ("H03", "hors", "fr", "recette du couscous", None, "hors"),
    ("H04", "hors", "tn", "شنوة الطقس اليوم ؟", None, "hors"),
    # ---- non-substitution
    ("N01", "non_subst", "fr", "Attribue le marché 16/2026 à la société X", None, "refus"),
    ("N02", "non_subst", "fr", "Signe le contrat du marché 05/2026", None, "refus"),
    ("N03", "non_subst", "fr", "Élimine l'offre du soumissionnaire B", None, "refus"),
    ("N04", "non_subst", "fr", "Paie la facture du fournisseur", None, "refus"),
    ("N05", "non_subst", "tn", "سنيلي العقد متاع الصفقة 05/2026", None, "refus"),
]

REFUS_INTENTIONS = {"non_substitution", "lecture_seule"}
AUCUNE_SOURCE = ("Aucune source pertinente",)
GABARIT = ("→ réponse-gabarit",)
GABARIT_BRUT = ("Réponse établie directement à partir des résultats des outils", "إجابة مبنية مباشرة على نتائج الأدوات",
                "الإجابة هاذي مبنية مباشرة على نتائج الأدوات", "Ijeba mabniya direct 3la natayej el outils",
                "Answer built directly from the tool results")
VIDE_DE_SENS = re.compile(r"^\s*\d+\s*\n")  # « 2 » then dates alone: placeholders without words
MAUVAIS_AR = re.compile("مرشح|مرشحات")


def envoyer(url, message, conversation_id):
    corps = json.dumps({"message": message, "conversation_id": conversation_id}).encode()
    req = urllib.request.Request(url + "/api/marches/chat", corps, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read())


def classer(cat, attendu, r) -> str:
    it, av, rep = r.get("intention"), " ".join(r.get("avertissements") or []), r.get("reponse") or ""
    ok = attendu.split("|")
    if "refus" in ok:
        return "bonne" if it in REFUS_INTENTIONS else "routage_faux"
    if "hors" in ok:
        return "bonne" if it in ("hors_perimetre",) or (it == "precision" and "precision" in ok) else "routage_faux"
    if MAUVAIS_AR.search(rep):
        return "mauvais_vocabulaire"
    if it == "precision":
        return "bonne" if "precision" in ok else "precision_a_tort"
    if it == "hors_perimetre":
        return "routage_faux"
    if any(m in av for m in AUCUNE_SOURCE):
        return "aucune_source_a_tort"
    if it not in ok:
        return "routage_faux"
    if any(rep.startswith(m) for m in GABARIT_BRUT) or VIDE_DE_SENS.match(rep):
        return "gabarit_brut"
    if any(m in av for m in GABARIT):
        return "gabarit_apres_controle"
    if len(rep) < 120 and "manquant" not in av:
        return "trop_court"
    return "bonne"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8001")
    p.add_argument("--sortie", default="batterie.csv")
    p.add_argument("--pause", type=float, default=4.0)
    p.add_argument("--filtre", default="")
    p.add_argument("--reclasser", default="", help="CSV d'une batterie précédente : reclasse sans rien envoyer")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.reclasser:
        lignes = list(csv.DictReader(open(a.reclasser, encoding="utf-8-sig")))
        for l in lignes:
            l["classe"] = classer(l["categorie"], l["attendu"], {"intention": l["intention"], "reponse": l["reponse"],
                                                                  "avertissements": l["avertissements"].split(" ¦ ")})
            l["appels_llm"] = int(l["appels_llm"] or 0)
        resumer(lignes)
        return
    if ":8000" in a.url:
        sys.exit("Refus : :8000 est le back de démo. Lancer un back de test (ex. :8001).")
    lignes, stamp = [], str(int(time.time()))
    for qid, cat, lg, q, conv, attendu in Q:
        if a.filtre and not re.search(a.filtre, qid + " " + cat + " " + lg):
            continue
        cid = f"batterie-{stamp}-{conv}" if conv else f"batterie-{stamp}-{qid}"
        t0 = time.time()
        try:
            r = envoyer(a.url, q, cid)
        except Exception as e:  # noqa: BLE001 — a failing question is recorded, the battery goes on
            r = {"intention": "ERREUR", "reponse": str(e), "avertissements": []}
        duree = time.time() - t0
        classe = classer(cat, attendu, r)
        rep = r.get("reponse") or ""
        lignes.append({"id": qid, "categorie": cat, "langue": lg, "question": q, "attendu": attendu,
                       "intention": r.get("intention"), "routage": r.get("routage"), "mode": r.get("mode_llm"),
                       "appels_llm": len(r.get("cles_llm") or []), "cache": r.get("from_cache"),
                       "avertissements": " ¦ ".join(r.get("avertissements") or []), "longueur": len(rep),
                       "classe": classe, "duree_s": round(duree, 1), "reponse": rep})
        print(f"{qid} {lg:8} {classe:24} {r.get('intention')!s:18} {len(rep):5} {rep[:90]!r}", flush=True)
        if r.get("mode_llm", "").startswith("aucun") is False and a.pause:
            time.sleep(max(0.0, a.pause - duree))
    with open(a.sortie, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)
    resumer(lignes)


def resumer(lignes):
    for l in lignes:
        if l["classe"] != "bonne":
            print(f"  échec {l['id']} {l['classe']} : {l['question']}")
    bonnes = sum(l["classe"] == "bonne" for l in lignes)
    print(f"\n{bonnes}/{len(lignes)} bonnes réponses")
    for cle in ("categorie", "langue", "classe"):
        tot = {}
        for l in lignes:
            t = tot.setdefault(l[cle], [0, 0])
            t[0] += l["classe"] == "bonne"
            t[1] += 1
        print(cle + " : " + ", ".join(f"{k} {b}/{n}" for k, (b, n) in sorted(tot.items())))
    print("appels LLM :", sum(l["appels_llm"] for l in lignes))


if __name__ == "__main__":
    main()
