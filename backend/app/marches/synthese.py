"""Structured DG note: key indicators, top critical marchés, risks (each with the decision expected and a
recommendation, written in the templates). Everything comes from kpis + criticite; nothing is decided here."""
from datetime import date

from app.marches import criticite as c
from app.marches import kpis as k
from app.marches.models import ResultatRegle, Source

# risk code -> criteria that put a marché in it
RISQUES = {"validite_offres": ("validite_expiree", "validite_rouge"), "attente_signature": ("attribue_non_signe",),
           "infructuosite": ("infructueux", "relance"), "ecarts": ("ecart_estimation",),
           "donnees": ("donnees_incoherentes",)}
SOURCE = Source(texte="Synthèse AFI-Pilot : indicateurs du cockpit et criticité des marchés (pondérations indicatives) "
                      "sur les données AFI")


def synthese_dg(plan, marches, aujourdhui: date | None = None, limite: int = 5) -> ResultatRegle:
    auj = aujourdhui or date.today()
    kp = k.kpis(plan, marches, auj)
    tout = c.criticite_marches(plan, marches, auj, limite=10 ** 3).resultat
    ind = kp["indicateurs"]
    risques = []
    for code, criteres in RISQUES.items():
        refs = [x["reference"] for x in tout["classement"] if any(cr["code"] in criteres for cr in x["criteres"])]
        if refs:
            risques.append({"code": code, "nombre": len(refs), "references": refs})
    return ResultatRegle(
        resultat={"date_reference": auj.isoformat(),
                  "kpis": {"marches_suivis": kp["marches_suivis"], "en_evaluation": len(kp["en_evaluation"]),
                           "attribues_non_signes": len(kp["attribues_non_signes"]),
                           "taux_infructuosite_pct": kp["taux_infructuosite"]["valeur_pct"],
                           "infructueux": ind["infructueux"]["valeur"], "montant_attribue_dt": kp["montant_attribue_dt"],
                           "programmes": ind["programmes"]["valeur"], "realises": ind["realises"]["valeur"],
                           "taux_realises_pct": ind["realises"]["taux_pct"],
                           "non_programmes_a_verifier": len(kp["non_programmes_a_verifier"])},
                  "critiques": {**{x: tout[x] for x in ("date_reference", "evalues", "critiques", "seuil_ecart_pct")}, "limite": limite,
                                "classement": tout["classement"][:limite]},
                  "risques": risques, "ponderations": tout["ponderations"], "a_valider": tout["a_valider"]},
        formule="indicateurs du cockpit + score de criticité (somme de points documentés) + risques regroupés par critère",
        entrees={"aujourdhui": auj.isoformat(), "limite": limite}, source=SOURCE, etiquette="Indicatif")
