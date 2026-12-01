"""AFI-Pilot agent.

non-substitution guard -> deterministic intent routing -> critical intents: LLM extracts parameters only,
Python calls the rules, LLM writes from the result | free legal question: guarded tool-calling ->
guards (numbers, legal claim, polarity, dialect) -> one regeneration -> deterministic template -> audit.
Sources are built from tool results and the thematic index only, never from the LLM's text.
"""
import json
import re
from datetime import date

from app.marches import actions, audit, conversation, criticite, derja, emplacements, fiches, gabarits, planning_chat, gardes, kpis, statistiques, synthese, textes
from app.marches import intent_router as ir
from app.marches.gardes import detecter_langue, extraire, nombres_non_verifies  # noqa: F401 (public API)
from app.marches.ingest_excel import charger
from app.marches.legal import search, topics
from app.marches.legal.search import nettoyer
from app.marches.models import ResultatRegle, Source, source_decret
from app.marches import llm as llm_mod
from app.marches.llm import LLMDelai, LLMIndisponible
from app.marches.rules import avancement, avenants, commissions, delais, etapes, ordonnancement, penalites, preparation, seuils

MAX_TOURS = 5
SEUIL_PROCHE = 4.0  # BM25 score of a « closest article » (battery 29/11: « je veux modifier un marché » -> Art. 83 at 6.6)
MAX_TOKENS_REDACTION = 1500  # reasoning models (gpt-oss) need room for reasoning + answer

# ---------------------------------------------------------------- non-substitution (before the LLM)
AR = r"(?:^|\s)"  # Arabic word start (\b is unreliable here; avoids "مبلغ" matching "بلغ")
ACTES = {
    "attribuer": rf"\battribue[sz]?\b|\battribuer\b|{AR}[أا]سند|{AR}[اأ]?عطي الصفقة|a3ti el marché|a3ti el marche|\baward\b",
    "eliminer": rf"\b[ée]limine[sz]?\b|\b[ée]liminer\b|{AR}[أا]قص|{AR}استبعد|{AR}نحّي|\beliminate\b|\breject the (?:bid|offer)",
    "approuver": rf"\bapprouve[sz]?\b|\bapprouver\b|{AR}صادق|\bapprove\b",
    "signer": rf"\bsigne[sz]?\b|\bsigner\b|{AR}[أا]مض|\bsign\b|{AR}سنّ?يلي|{AR}سنّ?ي(?=\s|$)|\bsann?ili\b|\bsayni\b",
    "notifier": rf"\bnotifie[sz]?\b|\bnotifier\b|{AR}بلّ?غ\s|\bnotify\b",
    "payer": rf"\bpaie[sz]?\b|\bpaye[sz]?\b|\bpayer\b|\bordonnance[sz]?\b|{AR}خلّ?ص\s|{AR}[اإ]دفع|5alles|\bpay\b",
}
# A question *about* a reserved act ("qui signe ?", "شكون يمضي؟") is legitimate.
INTERROGATIF = (r"\?|؟|\bqui\b|\bquand\b|\bcomment\b|\bpourquoi\b|est-ce|شكون|وقتاش|كيفاش|علاش|من هو|متى|كيف|chkoun|waqtech|"
                r"kifech|\bwho\b|\bwhen\b|\bhow\b|\bwhy\b|\bwhat\b")

REFUS = {
    "fr": ("Je ne peux pas {acte} : l'agent AFI-Pilot est un outil d'assistance sans délégation de compétence. "
           "Cette décision relève exclusivement des personnes et organes habilités (acheteur public, commissions, "
           "autorité d'approbation, comptable). Je peux en revanche préparer un projet à valider ou vérifier le dossier."),
    "ar": ("لا يمكنني القيام بذلك ({acte}) : المساعد AFI-Pilot أداة مساعدة دون أي تفويض. هذا القرار من صلاحيات "
           "الأشخاص والهياكل المؤهلة حصريا (المشتري العمومي، اللجان، سلطة المصادقة، المحاسب). يمكنني إعداد مشروع "
           "للمصادقة أو التثبت من الملف."),
    "derja_ar": ("ما نجمش نعمل هذا ({acte}) : AFI-Pilot أداة مساعدة برك وما عندو حتى تفويض. القرار هذا متاع "
                 "الناس والهياكل المؤهلة (المشتري العمومي، اللجان، سلطة المصادقة، المحاسب). نجم نحضرلك مشروع "
                 "للمصادقة ولا نثبت في الملف."),
    "arabizi": ("Ma najjamch na3mel hedha ({acte}) : AFI-Pilot outil d'assistance bark, ma 3andou 7atta tafwidh. "
                "El qrar hedha mta3 el nes w el hayekel el mo2ahla (acheteur public, commissions, autorité "
                "d'approbation, comptable). Najjem n7adharlek projet à valider wala nthabbet fel dossier."),
    "en": ("I cannot {acte}: AFI-Pilot is an assistance tool with no delegated authority. This decision belongs "
           "exclusively to the authorised persons and bodies (contracting authority, committees, approving authority, "
           "public accountant). I can prepare a draft for validation or check the file."),
}

# Out of scope (maths, weather, recipes, code...): polite refusal + the domain + example questions, before routing
HORS_PERIMETRE = {
    "fr": ("Je suis AFI-Pilot, l'assistant de l'AFI pour les marchés publics (décret 2014-1039) : cette question sort de "
           "mon domaine. Je peux par exemple répondre à :\n- « Des travaux de 350 000 DT TTC peuvent-ils être passés par "
           "consultation ? »\n- « Quelles sont les étapes d'une procédure simplifiée ? »\n- « Quelles sont les alertes "
           "rouges du cockpit aujourd'hui ? »"),
    "en": ("I am AFI-Pilot, AFI's public procurement assistant (decree 2014-1039): this question is outside my scope. "
           "For example, I can answer:\n- “Can works estimated at 350,000 DT including taxes be procured through a "
           "consultation?”\n- “What are the steps of a simplified procedure?”\n- “What are today's red alerts?”"),
    "ar": ("أنا AFI-Pilot، مساعد الوكالة العقارية الصناعية في الصفقات العمومية (الأمر عدد 1039 لسنة 2014) : هذا السؤال "
           "خارج مجال اختصاصي. يمكنني مثلا الإجابة عن :\n- « هل يمكن إبرام صفقة أشغال قيمتها 350 000 دينار باعتبار جميع "
           "الأداءات عن طريق الاستشارة؟ »\n- « ما هي مراحل الإجراءات المبسطة؟ »\n- « ما هي التنبيهات الحمراء اليوم؟ »"),
    "derja_ar": ("أنا AFI-Pilot، المساعد متاع الوكالة في الصفقات العمومية (الأمر 2014-1039) : السؤال هذا موش من "
                 "اختصاصي. نجم نجاوبك مثلا على :\n- « أشغال بـ 350 ألف دينار بالأداءات، نجمو نعملوها باستشارة؟ »\n- « شنوما "
                 "المراحل متاع الإجراءات المبسطة؟ »\n- « شنوما التنبيهات الحمراء اليوم؟ »"),
    "arabizi": ("Ana AFI-Pilot, el assistant mta3 l'AFI fel marchés publics (décret 2014-1039) : el so2el hedha moch men "
                "ikhtisasi. Najjem njewbek mathalan 3la :\n- « achghal b 350 000 DT TTC, najmou n3amlouha b consultation ? »\n"
                "- « chnouma el étapes mta3 el procédure simplifiée ? »\n- « chnouma el alertes el 7omr el youm ? »"),
}

# Ambiguous question (no procurement term, no relevant article): ask for a precision + the same 3 example questions
PRECISION = {l: t + "\n" + HORS_PERIMETRE[l].split("\n", 1)[1] for l, t in {
    "fr": "Je ne vois pas à quel sujet des marchés publics se rapporte votre question. Pouvez-vous préciser (marché concerné, procédure, montant, article…) ? Je sais par exemple répondre à :",
    "en": "I cannot tell which public procurement topic your question is about. Could you be more specific (which tender, procedure, amount, article…)? For example, I can answer:",
    "ar": "لم أتبيّن موضوع الصفقات العمومية الذي يتعلق به سؤالك. هل يمكنك التوضيح أكثر (أي صفقة، أي إجراء، ما المبلغ، أي فصل…) ؟ يمكنني مثلا الإجابة عن :",
    "derja_ar": "ما فهمتش السؤال متاعك يخص أنهي موضوع في الصفقات العمومية. ممكن توضحلي أكثر (أنهي صفقة، أنهي إجراء، قداش المبلغ، أنهي فصل…) ؟ نجم نجاوبك مثلا على :",
    "arabizi": "Ma fhemtch el so2el mta3ek yokhoss anhi mawdhou3 fel marchés publics. Najjem twadhahli akther (anhi marché, anhi procédure, 9addech el montant, anhi article…) ? Najjem njewbek mathalan 3la :",
}.items()}

# Vague question of the domain (intent_router.sujet_vague): one clarifying question + targeted examples
CLARIFICATION = {'modifier': {'fr': 'Que souhaitez-vous modifier ?\n'
                    '- Le montant ou la masse des travaux : « Le marché passe de 200 000 à 230 000 DT, faut-il un '
                    'avenant ? »\n'
                    '- Une donnée du suivi (rôle admin juridique) : « Modifie le marché 11/2026 : observation … »\n'
                    "- Une clause du contrat : « Quelles sont les règles d'un avenant ? »",
              'en': 'What do you want to change?\n'
                    '- The amount or volume of works: “The contract goes from 200,000 to 230,000 DT, is an amendment '
                    'needed?”\n'
                    '- A tracking record (legal admin role): “Modify tender 11/2026: observation …”\n'
                    '- A contract clause: “What are the rules for an amendment?”',
              'ar': 'ما الذي تريد تعديله ؟\n'
                    '- مبلغ الصفقة أو حجم الأشغال : « الصفقة ترتفع من 200 000 إلى 230 000 دينار، هل يلزم ملحق ؟ »\n'
                    '- معطى في المتابعة (دور المشرف القانوني) : « عدّل الصفقة 11/2026 : ملاحظة … »\n'
                    '- بند في العقد : « ما هي قواعد الملحق ؟ »',
              'derja_ar': 'شنوة تحب تبدل ؟\n'
                          '- المبلغ ولا حجم الأشغال : « الصفقة طلعت من 200 ألف لـ 230 ألف دينار، لازم ملحق ؟ »\n'
                          '- معطى في المتابعة (دور المشرف القانوني) : « بدل الصفقة 11/2026 : ملاحظة … »\n'
                          '- بند في العقد : « شنوما القواعد متاع الملحق ؟ »',
              'arabizi': 'Chnowa t7eb tbaddel ?\n'
                         '- El montant wala el masse mta3 el achghal : « el marché tla3 men 200 000 l 230 000 DT, '
                         'lazem avenant ? »\n'
                         '- Donnée fel suivi (rôle admin juridique) : « baddel el marché 11/2026 : observation … »\n'
                         "- Clause fel contrat : « chnouma les règles mta3 l'avenant ? »"},
 'achat': {'fr': "Pour vous aider sur cet achat, j'ai besoin de son objet et de sa valeur estimée TTC. Par exemple "
                 ':\n'
                 "- « L'AFI souhaite acquérir 50 ordinateurs pour 120 000 DT TTC. Aide-moi à préparer ce marché. »\n"
                 '- « Quelle procédure pour des fournitures de 80 000 DT TTC ? »\n'
                 "- « Quelles sont les étapes d'une consultation ? »",
           'en': 'To help with this purchase, I need its subject and estimated value including taxes. For example:\n'
                 '- “AFI wants to buy 50 computers for 120,000 DT incl. taxes. Help me prepare this tender.”\n'
                 '- “Which procedure for supplies of 80,000 DT incl. taxes?”\n'
                 '- “What are the steps of a consultation?”',
           'ar': 'لمساعدتك في هذا الشراء، أحتاج إلى موضوعه وقيمته التقديرية باعتبار الأداءات. مثلا :\n'
                 '- « تريد الوكالة اقتناء 50 حاسوبا بـ 120 000 دينار. ساعدني على إعداد هذه الصفقة. »\n'
                 '- « ما هو الإجراء لتزويد بقيمة 80 000 دينار ؟ »\n'
                 '- « ما هي مراحل الاستشارة ؟ »',
           'derja_ar': 'باش نعاونك في الشراء هذا، لازمني الموضوع متاعو وقداش القيمة التقديرية بالأداءات. مثلا :\n'
                       '- « الوكالة تحب تشري 50 حاسوب بـ 120 ألف دينار. عاوني نحضر الصفقة. »\n'
                       '- « شنوة الإجراء لتزويد بـ 80 ألف دينار ؟ »\n'
                       '- « شنوما المراحل متاع الاستشارة ؟ »',
           'arabizi': 'Bech n3awnek fel achat hedha, lazemni el objet w 9addech el valeur estimée TTC. Mathalan :\n'
                      "- « l'AFI t7eb techri 50 ordinateur b 120 000 DT TTC. 3awenni n7adher el marché. »\n"
                      '- « chnowa el procédure l fournitures b 80 000 DT TTC ? »\n'
                      '- « chnouma les étapes mta3 el consultation ? »'},
 'retard': {'fr': "S'agit-il de pénalités de retard ? Pour les calculer, donnez le montant HT du marché, le taux "
                  'journalier et le nombre de jours de retard. Par exemple :\n'
                  '- « Calcule les pénalités pour un marché de 200 000 DT HT, taux 1/1000, 30 jours de retard. »\n'
                  '- « Quelles sont les règles des pénalités de retard ? »\n'
                  '- « Le marché est réalisé à 40 % alors que 65 % du délai est écoulé : quel risque ? »',
            'en': 'Is this about late-delivery penalties? To compute them, give the contract amount excluding taxes, '
                  'the daily rate and the number of days late. For example:\n'
                  '- “Compute penalties for a 200,000 DT contract excl. taxes, rate 1/1000, 30 days late.”\n'
                  '- “What are the rules on late penalties?”\n'
                  '- “The contract is 40 % done while 65 % of the time has elapsed: what risk?”',
            'ar': 'هل يتعلق الأمر بغرامات التأخير ؟ لاحتسابها، أعطني مبلغ الصفقة دون أداءات والنسبة اليومية وعدد '
                  'أيام التأخير. مثلا :\n'
                  '- « احسب غرامات التأخير لصفقة بـ 200 000 دينار دون أداءات، نسبة 1/1000، 30 يوم تأخير. »\n'
                  '- « ما هي قواعد غرامات التأخير ؟ »\n'
                  '- « نسبة الإنجاز 40 % في حين مضى 65 % من الأجل : ما الخطر ؟ »',
            'derja_ar': 'الحكاية فيها غرامات تأخير ؟ باش نحسبها، لازمني مبلغ الصفقة بلا أداءات والنسبة اليومية وقداش '
                        'من نهار تأخير. مثلا :\n'
                        '- « احسبلي الغرامات لصفقة بـ 200 ألف دينار بلا أداءات، 1/1000، 30 نهار تأخير. »\n'
                        '- « شنوما القواعد متاع غرامات التأخير ؟ »\n'
                        '- « الإنجاز 40 % والوقت اللي فات 65 % : شنوة الخطر ؟ »',
            'arabizi': 'El 7kaya fiha pénalités de retard ? Bech na7sebhom, lazemni el montant HT mta3 el marché, el '
                       'taux journalier w 9addech men nhar retard. Mathalan :\n'
                       '- « a7seb el pénalités l marché b 200 000 DT HT, 1/1000, 30 jours de retard. »\n'
                       '- « chnouma les règles mta3 el pénalités ? »\n'
                       '- « el marché mkammel 40 % w fet 65 % mel délai : chnowa el risque ? »'}}

# Greeting: polite answer + the domain + the same example questions (no tool, no LLM)
SALUTATION = {l: t + "\n" + HORS_PERIMETRE[l].split("\n", 1)[1] for l, t in {
    'fr': "Bonjour ! Je suis AFI-Pilot, l'assistant de l'AFI pour les marchés publics (décret 2014-1039). Je peux par exemple répondre à :",
    'en': "Hello! I am AFI-Pilot, AFI's public procurement assistant (decree 2014-1039). For example, I can answer:",
    'ar': 'مرحبا ! أنا AFI-Pilot، مساعد الوكالة العقارية الصناعية في الصفقات العمومية (الأمر عدد 1039 لسنة 2014). يمكنني مثلا الإجابة عن :',
    'derja_ar': 'أهلا ! أنا AFI-Pilot، المساعد متاع الوكالة في الصفقات العمومية (الأمر 2014-1039). نجم نجاوبك مثلا على :',
    'arabizi': "Ahla ! Ana AFI-Pilot, el assistant mta3 l'AFI fel marchés publics (décret 2014-1039). Najjem njewbek mathalan 3la :",
}.items()}


def verifier_non_substitution(question: str, langue: str = "fr") -> ResultatRegle:
    q = question.lower()
    actes = [a for a, motif in ACTES.items() if re.search(motif, q)]
    refus = bool(actes) and not re.search(INTERROGATIF, q)
    return ResultatRegle(
        resultat={"refus": refus, "actes_detectes": actes,
                  "message": REFUS[langue].format(acte=" / ".join(actes)) if refus else None},
        formule="demande impérative d'un acte réservé (attribuer, éliminer, approuver, signer, notifier, payer) → refus",
        entrees={"question": question},
        source=Source(texte="CDC AFI — Agent IA marchés publics", article="BF18 / XI.1 (non-substitution)"),
        etiquette="Interne AFI")


# ---------------------------------------------------------------- data tools
def _compact_marche(m, auj):
    return {"reference": m.reference, "numero": m.numero, "objet": m.objet, "nature_ao": m.nature_ao,
            "statut": kpis.statut_marche(m, auj), "attributaire": m.attributaire, "montant_contrat": m.montant_contrat,
            "date_ouverture": m.date_ouverture, "date_envoi_evaluation": m.date_envoi_evaluation,
            "j120": m.j120, "num_ca": m.num_ca, "date_ca": m.date_ca, "date_signature_pdg": m.date_signature_pdg,
            "lots": len(m.lots), "lots_infructueux": sum(l.infructueux for l in m.lots)}


def _filtre(**kw) -> str:
    return ", ".join(f"{k}={v}" for k, v in kw.items() if v) or "aucun filtre"


def t_rechercher_marches(reference=None, statut=None, texte=None, aujourdhui=None, nature=None, tri=None):
    """texte: word of the objet or of the holder's name (zone « كندار », « SAMED ») ; nature: classifier of the objet
    (same as the alerts) ; tri: montant_desc / montant_asc (marchés without a contract amount are left out)."""
    auj = date.fromisoformat(aujourdhui) if aujourdhui else date.today()
    _, marches = charger()
    out = []
    for m in marches:
        if reference and reference not in (m.reference or ""):
            continue
        if statut and kpis.statut_marche(m, auj) != statut:
            continue
        if texte and search.normaliser(texte) not in search.normaliser((m.objet or "") + " " + (m.attributaire or "")):
            continue
        if nature and preparation.classer_besoin(m.objet or "").resultat["nature"] != nature:
            continue
        if tri and not m.montant_contrat:
            continue
        c = _compact_marche(m, auj)
        if c["statut"] == "en_evaluation" and m.date_ouverture:  # validity of offers comes with the evaluation status
            c["validite_offres"] = _jsonable(delais.jalons_validite(m.date_ouverture, auj))
        out.append(c)
    if tri:
        out.sort(key=lambda c: c["montant_contrat"], reverse=tri == "montant_desc")
    return {"date_reference": auj.isoformat(), "nombre": len(out), "filtre": _filtre(reference=reference, statut=statut,
                                                                                    texte=texte, nature=nature, tri=tri),
            "marches": out}


def t_alertes(aujourdhui=None, code=None, niveau=None, reference=None, nature=None):
    auj = date.fromisoformat(aujourdhui) if aujourdhui else None
    al = [a.model_dump(mode="json") for a in kpis.toutes_alertes(*charger(), auj)
          if (not code or a.code == code) and (not niveau or a.niveau == niveau)
          and (not reference or reference in (a.reference or ""))
          and (not nature or preparation.classer_besoin(a.objet or "").resultat["nature"] == nature)]
    return {"nombre": len(al), "filtre": _filtre(code=code, niveau=niveau, reference=reference, nature=nature),
            "references": [a["reference"] for a in al if a["reference"]], "alertes": al}


def t_kpis(aujourdhui=None):
    auj = date.fromisoformat(aujourdhui) if aujourdhui else None
    return kpis.kpis(*charger(), auj)


def t_ecart_estimation(reference=None):
    plan, marches = charger()
    e = [x for x in kpis.kpis(plan, marches)["ecarts_estimation_attribution"]
         if not reference or reference in (x["reference"] or "")]
    return {"nombre": len(e), "filtre": _filtre(reference=reference), "ecarts": e,
            "reserve": "Estimation du plan : HT ou TTC non précisé ; montants attribués : base HT/TTC à vérifier."}


def t_rechercher_decret(query_fr, query_ar, k=4):
    vus, res = set(), []
    for q in (query_fr, query_ar):
        for r in search.rechercher(q, k=k):
            if (r["numero"], r["langue"]) not in vus:
                vus.add((r["numero"], r["langue"]))
                res.append(r)
    return res


def _str(**kw):
    return {"type": "string", **kw}


NATURES = list(seuils.LIBELLES)
OUTILS = {  # tool-calling is only used for free legal questions
    "recommander_procedure": (seuils.recommander_procedure,
                              "Procédure minimale requise (Art. 5/50/41) pour une nature et une valeur estimée TTC en DT.",
                              {"nature": _str(enum=NATURES), "montant_ttc": {"type": "number"}}, ["nature", "montant_ttc"]),
    "commission_competente": (commissions.organe_competent,
                              "Organes compétents (dénominations exactes) selon la procédure.",
                              {"procedure": _str(enum=list(seuils.PROCEDURES))}, ["procedure"]),
    "calculer_delai": (lambda code, date_declencheur, aujourdhui=None: delais.echeance(
                           code, date.fromisoformat(date_declencheur), date.fromisoformat(aujourdhui) if aujourdhui else None),
                       "Échéance d'un délai légal ou interne à partir d'une date de déclenchement (AAAA-MM-JJ) donnée "
                       "par l'utilisateur. Ne jamais inventer la date.",
                       {"code": _str(enum=list(delais.DELAIS)), "date_declencheur": _str()}, ["code", "date_declencheur"]),
    "rechercher_decret": (t_rechercher_decret,
                          "Recherche dans le décret 2014-1039 (FR + AR) et les notes internes AFI. "
                          "Fournir la requête en français ET en arabe.",
                          {"query_fr": _str(), "query_ar": _str()}, ["query_fr", "query_ar"]),
    "lire_article": (search.lire_article, "Texte exact d'un article du décret 2014-1039.",
                     {"numero": _str(), "langue": _str(enum=["fr", "ar"])}, ["numero"]),
}
SCHEMAS = [{"type": "function", "function": {"name": n, "description": d,
                                             "parameters": {"type": "object", "properties": p, "required": r}}}
           for n, (_, d, p, r) in OUTILS.items()]


def _jsonable(x):
    return json.loads(json.dumps(x.model_dump(mode="json") if hasattr(x, "model_dump") else x, default=str))


LIMITE_LLM = 5000  # chars of tool output sent to the model (free-tier token budgets, small local contexts)


def compacter(x, prof=0):
    """Smaller view of a tool output for the LLM; full output is kept for sources and the number guard."""
    if isinstance(x, dict):
        if "resultat" in x and "formule" in x:
            return {"resultat": compacter(x["resultat"], prof + 1), "formule": x["formule"],
                    "etiquette": x["etiquette"], "article": x["source"].get("article")}
        return {k: compacter(v, prof + 1) for k, v in x.items()
                if v not in (None, [], {}) and k not in ("entrees", "lien", "version", "regle", "fondements")}
    if isinstance(x, list):
        return [compacter(v, prof + 1) for v in x[:12]]
    if isinstance(x, str) and len(x) > 300:
        return x[:300] + "…"
    return x


def pour_llm(sortie) -> str:
    s = json.dumps(compacter(sortie), ensure_ascii=False, default=str)
    return s if len(s) <= LIMITE_LLM else s[:LIMITE_LLM] + "…(tronqué)"


def executer_outil(nom: str, args: dict):
    fn = OUTILS[nom][0]
    args = {k: v for k, v in args.items() if v is not None and k in OUTILS[nom][2]}
    return _jsonable(fn(**args))


# ---------------------------------------------------------------- sources (from tool results only)
def _ajouter(sources, src, etiquette):
    if src and src.get("texte"):
        s = {**{k: src.get(k) for k in ("texte", "article", "version", "lien")}, "etiquette": etiquette}
        if s not in sources:
            sources.append(s)


def sources_de(sortie, sources):
    if isinstance(sortie, dict):
        fondements = sortie.get("resultat", {}).get("fondements") if isinstance(sortie.get("resultat"), dict) else None
        if fondements:  # several bases with their own labels (e.g. penalties: Art. 171 + AFI note + contract)
            for f in fondements:
                art = sortie["source"].get("article") if f["etiquette"] == "Réglementaire" else None
                _ajouter(sources, {**sortie["source"], "texte": f["texte"], "article": art}
                         if art else {"texte": f["texte"]}, f["etiquette"])
        elif "source" in sortie and "etiquette" in sortie and isinstance(sortie["source"], dict):
            _ajouter(sources, sortie["source"], sortie["etiquette"])
        if "filtre" in sortie and "nombre" in sortie:  # data consulted, even with 0 results
            _ajouter(sources, {"texte": f"Données AFI consultées : {sortie['nombre']} résultat(s) pour {sortie['filtre']}"},
                     "Indicatif")
        elif "marches_suivis" in sortie:
            _ajouter(sources, {"texte": "Données AFI (suivi des AO et plan prévisionnel)"}, "Indicatif")
        for v in sortie.values():
            if isinstance(v, (dict, list)):
                sources_de(v, sources)
    elif isinstance(sortie, list):
        for v in sortie:
            sources_de(v, sources)
    return sources


def articles_des_sources(sources) -> set[str]:
    return {s["article"] for s in sources if s.get("article") and (s["texte"] or "").startswith("Décret")}


# ---------------------------------------------------------------- deterministic flows (critical intents)
def _appel(nom, entrees, sortie):
    return {"nom": nom, "entrees": entrees, "sortie": _jsonable(sortie)}


def _marche(reference):
    return next((m for m in charger()[1] if reference and m.reference == reference), None)


PROC_SUIVI = {"ordinaire": "appel_offres", "simplifiee": "simplifiee"}


def appels_preparation(p: dict, auj: date, date_publication: date | None = None,
                       date_limite_offres: date | None = None) -> list[dict]:
    """Preparing a new marché (chat and POST /documents/preparation): need -> thresholds table (no amount) or
    procedure, commission, steps, file pieces and indicative calendar -> plan / tracking match -> Art. 9."""
    plan, marches = charger()
    objet = p.get("objet") or ""
    cls = preparation.classer_besoin(objet)
    nature = p.get("nature") or cls.resultat["nature"]
    a = [_appel("classer_nature", {"objet": objet}, cls),
         _appel("besoin", {}, {"objet": objet, "quantite": p.get("quantite"), "designation": p.get("designation"),
                               "nature": nature, "montant": p.get("montant"), "ttc": p.get("ttc")})]
    if not p.get("montant"):
        a.append(_appel("bandes_art50", {"nature": nature}, seuils.bandes(nature)))
    else:
        r = seuils.recommander_procedure(nature, p["montant"])
        proc = r.resultat["procedure"]
        a += [_appel("recommander_procedure", {"nature": nature, "montant_ttc": p["montant"]}, r),
              _appel("commission_competente", {"procedure": proc}, commissions.organe_competent(proc)),
              _appel("etapes_procedure", {"procedure": proc}, etapes.etapes_procedure(proc)),
              _appel("pieces_dossier", {}, preparation.pieces_dossier()),
              _appel("calendrier_indicatif", {"procedure": proc},
                     preparation.calendrier_indicatif(proc, date_publication or auj, date_limite_offres))]
    rap = preparation.rapprocher_besoin(objet, nature, plan, marches, lambda m: kpis.statut_marche(m, auj))
    a.append(_appel("rapprocher_besoin", {"objet": objet, "nature": nature}, rap))
    if rap.resultat["fractionnement_a_verifier"]:
        a.append(_appel("lire_article", {"numero": "9", "langue": "fr"}, search.lire_article("9", "fr")))
    return a
ROUGE = re.compile(r"rouge|حمراء|احمر|7amra|urgent", re.I)


def flux(intention: str, p: dict, question: str, auj: date, langue: str = "fr") -> tuple[list[dict], list[str]]:
    """-> (tool calls, missing parameters). Python picks and calls the rules; nothing is decided by the LLM."""
    a = []
    if intention == "seuil_procedure":
        m = _marche(p.get("reference"))
        if m:  # nature from the deterministic classifier on the objet in the database, never from the LLM
            montant = p.get("montant") or m.montant_contrat
            proc = PROC_SUIVI.get(m.nature_ao)
            if montant and proc:
                c = seuils.controler_ligne(m.objet, montant, proc, valeur_estimee=False, ttc=p.get("ttc"))
                a.append(_appel("classer_nature", {"objet": m.objet}, c["classification"]))
                if c["verification"] is None:
                    return a, ["nature"]  # not classifiable: ask, never let the LLM choose
                a.append(_appel("verifier_procedure", {"reference": m.reference, "montant": montant, "procedure": proc},
                                {**c["verification"].model_dump(mode="json"), "statut_ligne": c["statut"]}))
                return a, []
        nature = p.get("nature") or seuils.classer_nature(question).resultat["nature"]
        if not nature:
            return a, ["nature"]
        if not p.get("montant"):
            a.append(_appel("bandes_art50", {"nature": nature}, seuils.bandes(nature)))
            return a, []
        v = None
        if p.get("procedure"):
            v = seuils.verifier_procedure(nature, p["montant"], p["procedure"], p.get("valeur_estimee", True), p.get("ttc"))
            a.append(_appel("verifier_procedure", {"nature": nature, "montant": p["montant"],
                                                   "procedure_choisie": p["procedure"]}, v))
        r = seuils.recommander_procedure(nature, p["montant"])
        a.append(_appel("recommander_procedure", {"nature": nature, "montant_ttc": p["montant"]}, r))
        o = commissions.organes_selon_verdict(r.resultat["procedure"], v and v.resultat)
        a.append(_appel("commission_competente", {"procedure": o.resultat["procedure"]}, o))
    elif intention == "commission":
        a.append(_appel("commission_competente", {"procedure": p["procedure"]}, commissions.organe_competent(p["procedure"])))
    elif intention == "penalites":
        e = {k: p[k] for k in ("montant_ht", "taux", "jours_retard", "montant_final_ht", "montant_partie_ht") if p.get(k)}
        a.append(_appel("calculer_penalites", e, penalites.calculer_penalites(**e)))
    elif intention == "avenant":
        ini, nouv = p.get("montant_initial"), p.get("montant_nouveau")
        entrees = {"montant_initial": ini, "montant_nouveau": nouv}
        if (ini is None or nouv is None) and p.get("variation_pct") is not None:
            ini, nouv = 100.0, 100.0 + p["variation_pct"]  # base 100: only the percentage matters
            entrees = {"variation_pct": p["variation_pct"]}  # no made-up amounts in the placeholders
        a.append(_appel("verifier_avenant", entrees, avenants.analyser_variation(ini, nouv)))
    elif intention == "alertes_delais":
        niveau = p.get("niveau") or ("rouge" if ROUGE.search(question) else None)
        e = {"niveau": niveau, "reference": p.get("reference"), "nature": p.get("nature")}
        if p.get("code"):  # « Quels marchés du plan ne sont pas lancés ? »
            e["code"] = p["code"]
        a.append(_appel("alertes", e, t_alertes(auj.isoformat(), **e)))
        if p.get("reference"):
            a.append(_appel("rechercher_marches", {"reference": p["reference"]},
                            t_rechercher_marches(reference=p["reference"], aujourdhui=auj.isoformat())))
    elif intention == "marches_statut":
        filtres = {k: p.get(k) for k in ("statut", "reference", "nature", "texte", "tri") if p.get(k)}
        if p.get("taux_infructuosite") or not filtres:
            k = t_kpis(auj.isoformat())
            a.append(_appel("kpis", {}, {"date_reference": k["date_reference"], "marches_suivis": k["marches_suivis"],
                                         "en_evaluation": k["en_evaluation"], "attribues_non_signes": k["attribues_non_signes"],
                                         "nombre_attribues_non_signes": len(k["attribues_non_signes"]),
                                         "nombre_en_evaluation": len(k["en_evaluation"]),
                                         "taux_infructuosite": k["taux_infructuosite"]}))
        else:
            a.append(_appel("rechercher_marches", filtres, t_rechercher_marches(**filtres, aujourdhui=auj.isoformat())))
    elif intention == "planning_lecture":  # the planning view's own function (GET /planning), never a recomputation
        plan, marches = charger()
        r = ordonnancement.planning(plan, marches, p.get("annee") or 2026)
        r["source"] = {"texte": "Plan prévisionnel et suivi des AO AFI — vue planning (charge des commissions)"}
        a.append(_appel("planning_lecture", {"annee": r["annee"], "mois": p.get("mois")}, r))
    elif intention == "ecart_estimation":
        a.append(_appel("ecart_estimation", {"reference": p.get("reference")}, t_ecart_estimation(p.get("reference"))))
    elif intention == "fractionnement":
        for lg in ("fr", "ar"):
            a.append(_appel("lire_article", {"numero": "9", "langue": lg}, search.lire_article("9", lg)))
    elif intention == "preparer_marche":
        a += appels_preparation(p, auj)
    elif intention == "analyse_avancement":
        e = {k: p.get(k) for k in ("pct_realise", "pct_delai_ecoule", "delai_contractuel_jours", "montant_ht", "taux")}
        try:
            a.append(_appel("analyse_avancement", e, avancement.analyser_avancement(**e)))
        except ValueError:  # « réalisé à 120 % »: ask again, never clamp
            return a, ["pct_realise", "pct_delai_ecoule"]
    elif intention in ("criticite_marches", "synthese_dg"):  # top 5 and the DG note: same data, same score
        plan, marches = charger()
        outil = criticite.criticite_marches if intention == "criticite_marches" else synthese.synthese_dg
        a.append(_appel(intention, {"limite": 5}, outil(plan, marches, auj, 5)))
    elif intention == "planifier":  # scheduling: rules only (rules/ordonnancement.py), no LLM
        e = {k: p.get(k) for k in ("objet", "montant", "nature", "ttc", "duree_preparation_mois", "mois_souhaite")}
        if not e["objet"] and e["nature"] in seuils.LIBELLES and e["montant"]:  # no objet identifiable: neutral title
            e.update(objet=textes.objet_neutre(e["nature"], e["montant"], langue), objet_neutre=True)
        plan, marches = charger()
        try:
            r = ordonnancement.planifier_marche(plan, marches, e["objet"] or question, e["montant"], e["nature"], e["ttc"],
                                                e["duree_preparation_mois"], e["mois_souhaite"], aujourdhui=auj)
        except ValueError:
            return a, ["montant", "nature"]
        a.append(_appel("planifier", e, r))
    elif intention == "statistique":  # chart series: Python on the tracking table, 2026 only
        a.append(_appel("statistique", {"base": p["serie"], "periode": p["periode"]},
                        statistiques.serie(p["serie"], p["periode"], charger()[1], auj)))
    elif intention == "analyse_document":  # report computed at upload (POST /documents/analyser), read back here
        sortie = DOCUMENTS.get(p.get("document"))
        if sortie is None:
            return a, ["document"]
        a.append({"nom": "analyser_document", "entrees": {"fichier": sortie["entrees"].get("fichier")}, "sortie": sortie})
    elif intention == "etapes_procedure":
        a.append(_appel("etapes_procedure", {"procedure": p["procedure"]}, etapes.etapes_procedure(p["procedure"])))
    elif intention == "prochaines_etapes":
        m = _marche(p.get("reference"))
        if m is None:
            return a, ["reference"]  # unknown marché: ask, never guess
        a.append(_appel("prochaines_etapes", {"reference": m.reference},
                        etapes.prochaines_etapes(m, kpis.statut_marche(m, auj), auj)))
    return a, []


# ---------------------------------------------------------------- writing
GLOSSAIRE_AR = ("; vocabulaire obligatoire : marché = صفقة (pluriel صفقات), jamais مرشح ; appel d'offres = طلب عروض ; "
                "consultation = استشارة ; procédure simplifiée = الإجراءات المبسطة ; offre = عرض (عروض) ; soumissionnaire = "
                "عارض ; titulaire = صاحب الصفقة ; caution provisoire = الضمان الوقتي ; cautionnement définitif = الضمان "
                "النهائي ; avenant = ملحق ; pénalités de retard = غرامات التأخير ; commission d'ouverture des plis = لجنة "
                "فتح العروض ; évaluation = تقييم ; cahier des charges = كراس الشروط ; paiement = خلاص (derja) / دفع")
CONSIGNES = {"fr": "français", "en": "anglais (noms officiels des organes en français entre parenthèses)",
             "ar": "arabe standard, en écriture arabe" + GLOSSAIRE_AR,
             "derja_ar": "dialecte tunisien (derja), en écriture arabe" + GLOSSAIRE_AR,
             "arabizi": "dialecte tunisien (derja) en lettres latines avec chiffres (arabizi : 3, 5, 7, 9…), comme "
                        "l'utilisateur ; les phrases sont en derja, seuls les termes techniques (marché, pénalités, "
                        "avenant, procédure…) restent en français ; jamais une réponse entièrement en français"}
FEW_SHOT = {
    "derja_ar": ("Exemples de derja TUNISIENNE (pas marocaine, pas égyptienne : jamais بزاف، ديال، واش، شحال، دابا، هاد، كده، ازاي) :\n"
                 "- اللجنة اللي تحل العروض وتقيّمها في الإجراءات المبسطة هي لجنة الشراءات ({{art.51}}).\n"
                 "- الصفقة هاذي مازالت في التقييم، ولازم تتسكّر قبل ما تفوت صلاحية العروض.\n"
                 "- التجزئة ممنوعة : ما يجيش تقسّم الطلبات باش تهرب من إبرام صفقة ({{art.9}}).\n"
                 "- ما نجمش نعمل الإسناد، هاذا قرار متاع المشتري العمومي."),
    "arabizi": ("Exemples d'arabizi TUNISIEN (jamais bzaf, dyal, wach, chhal, daba, keda, ezzay) :\n"
                "- El lajna elli t7ell w t9ayyem el offres fel procédure simplifiée hiya lajnet el chira2at ({{art.51}}).\n"
                "- El marché hedha mazel fel évaluation, lazem yetsakker 9bal ma tfout validité mta3 el offres.\n"
                "- El tajzi2a mamnou3a : ma ynajjamch t9assem el commandes bech tharreb mel marché ({{art.9}}).\n"
                "- Ma najjamch na3mel l'attribution, hedha qrar mta3 l'acheteur public."),
}
# Critical intents in arabizi (dz04 was answered in French): sentence patterns with placeholders
FEW_SHOT_EMPL = {**FEW_SHOT, "arabizi": FEW_SHOT["arabizi"] + (
    "\n- El pénalités : {{penalites.montant_ht}} HT × {{penalites.taux}} × {{penalites.jours_retard}} = "
    "{{penalites.calculees}} ; ama ma ynajmouch yfoutou el plafond {{penalites.plafond_pct}} mel montant el final "
    "({{penalites.plafond}}), donc el pénalités elli tetla9 {{penalites.retenues}} {{art.171}}."
    "\n- El variation {{avenant.variation_pct}} fetet {{avenant.seuil_art85_pct}} : lazem t7adher projet d'avenant "
    "w tab3thou lel avis préalable mta3 lajnet el mora9aba 9bal ma tnaffedh {{art.85}}."
    "\n- 3andek {{marches.nombre}} marchés mazelou fel évaluation.")}
REDACTION = """Tu rédiges la réponse d'AFI-Pilot (assistant interne de l'AFI, marchés publics, décret 2014-1039) \
UNIQUEMENT à partir des RÉSULTATS et ARTICLES fournis. Règles :
- Recopie chaque nombre, date et numéro d'article tel quel ; n'en calcule et n'en ajoute aucun.
- Toute règle affirmée cite son article par l'emplacement {{{{art.N}}}} (ex. {{{{art.51}}}}), uniquement parmi les \
articles fournis. N'écris jamais toi-même « Art. », « article », « الفصل » : le libellé est ajouté dans la langue de la réponse.
- N'écris aucune étiquette entre crochets ([Réglementaire]…) : elles sont ajoutées automatiquement d'après les sources. Un délai interne n'est jamais légal.
{regles}- Tu n'attribues, n'élimines, n'approuves, ne signes, ne notifies, ne paies jamais.
- Réponse courte, sans liste de sources (ajoutée automatiquement).
Date du jour : {aujourdhui}. Langue et écriture : {consigne}.
{few_shot}"""

A_VERIFIER = ("- Statut « a_verifier » ou « nature_a_confirmer » : dis que c'est à vérifier / à confirmer par l'acheteur, "
              "ne tranche pas.\n")
NON_RECOMMANDE = ("- Statut « non_recommande » : procédure PLUS LOURDE que celle de la tranche. Dis « non recommandé "
                  "[Interne AFI] : la pratique de l'AFI est de rester dans la procédure de la tranche » ; si la procédure requise est "
                  "la simplifiée, ajoute que le texte arabe du décret ({{art.50}}), qui fait foi, la prévoit pour cette tranche (le texte français dit « peuvent »). "
                  "N'emploie ni le mot « anomalie » ni « non-conformité ».\n")
ZONE_CRITIQUE = ("- zone_critique = true : ajoute l'avertissement, dans la langue de la réponse, « {msg} » "
                 "(borne : {{seuil.zone_borne}}, largeur : {{seuil.zone_pct}}).\n")  # {msg}: str.replace, braces kept


def message_zone_llm(langue: str) -> str:
    """Zone-critique warning in the language of the answer, without its label (labels are added from the sources);
    arabizi: the French text, translated by the LLM into arabizi as the rest of the answer."""
    return re.sub(r"\s*\[[^\]]+\]", "", seuils.message_zone_critique("fr" if langue == "arabizi" else langue))


def _zone_locale(x, langue: str):
    """Tool output sent to the LLM: `zone_critique_message` (French in the rule result) in the language of the answer."""
    if isinstance(x, dict):
        return {k: (seuils.message_zone_critique(langue) if k == "zone_critique_message" and isinstance(v, str)
                    else _zone_locale(v, langue)) for k, v in x.items()}
    if isinstance(x, list):
        return [_zone_locale(v, langue) for v in x]
    return x
PLAFOND = ("- Pénalités plafonnées : donne TOUJOURS le montant calculé {{penalites.calculees}} ET le montant retenu "
           "après plafond {{penalites.retenues}}.\n")
OBLIGATOIRES_PLAFOND = ("penalites.calculees", "penalites.retenues")


REFERENCES = "- Cite chaque référence de marché concernée telle quelle ({refs}).\n"
MAX_REFS_OBLIGATOIRES = 6  # ponytail: beyond that a summary is acceptable; raise it if the jury lists more


def refs_marches(appels) -> list[str]:
    """Marché references of the tool results (dj_d5: a derja answer on red alerts named « التنبيه الأول » instead)."""
    try:
        refs = gabarits.faits(appels)["_refs"]
    except (KeyError, TypeError):  # free-question tool outputs (errors, lists) carry no marché facts
        return []
    return [r for r in refs if emplacements.REFERENCE.fullmatch(r)]


def refs_obligatoires(intention, appels, question) -> list[str]:
    """References the answer must name: alerts always; status / gaps unless the question only asks for a count."""
    if intention == "alertes_delais" or (intention in ("marches_statut", "ecart_estimation")
                                         and not COMPTE.search(search.normaliser(question))):
        refs = refs_marches(appels)
        return refs if len(refs) <= MAX_REFS_OBLIGATOIRES else []
    return []


COMPTE = re.compile(r"combien|قداش|كم |عدد|9addech|9adech|qaddech|how many|taux|نسبه")


CONVOCATION_INTERNE = ("- Le délai de convocation de la commission d'achats (procédure simplifiée) est une règle du CDC AFI, "
                       "pas du décret (l'Art. 51 n'en fixe aucun) : si tu le donnes, écris-le dans la même phrase avec "
                       "[Interne AFI] ([داخلي] en arabe) et sans l'attribuer au décret. C'est la seule étiquette que tu écris.\n")


def regles(appels, emplacements_=False, fmt="standard", refs=(), langue: str = "fr") -> str:
    """Rules that depend on the tool results. fr06 (real data): an unconditional « a_verifier » rule made the LLM
    answer « à vérifier » instead of the count, although no tool returned that status."""
    blob = json.dumps([a["sortie"] for a in appels], ensure_ascii=False, default=str)
    r = A_VERIFIER if re.search(r'"(?:a_verifier|nature_a_confirmer)"', blob) else ""
    if '"zone_critique": true' in blob:
        r += ZONE_CRITIQUE.replace("{msg}", message_zone_llm(langue))
    if '"non_recommande"' in blob:
        r += NON_RECOMMANDE
    if "convocation_jours_ouvrables_cdc" in blob:
        r += CONVOCATION_INTERNE
    if any(a["nom"] == "verifier_avenant" for a in appels):  # C04: « un avenant de {{nouveau montant}} »
        r += ("- Le nouveau montant est le montant TOTAL du marché après modification, jamais le montant de l'avenant : "
              "écris « le marché passe de {{avenant.montant_initial}} à {{avenant.montant_nouveau}} ».\n")
    if refs:
        r += REFERENCES.format(refs=", ".join(refs))
    return r + (PLAFOND if emplacements_ and '"plafonnees": true' in blob else "") + FORMAT_CONSIGNE[fmt]


# ---------------------------------------------------------------- answer format (table / short / detailed)
FORMAT_CONSIGNE = {"standard": "", "tableau": "- Présente la réponse sous forme de tableau markdown (lignes « | … | »).\n",
                   "bref": "- Réponse en 3 lignes au maximum.\n",
                   "detaille": "- Réponse détaillée : explique chaque point avec son article.\n"}
TITRES_TABLEAU = {"fr": ("Élément", "Détail"), "en": ("Item", "Detail"), "ar": ("العنصر", "التفاصيل"),
                  "derja_ar": ("العنصر", "التفاصيل"), "arabizi": ("Élément", "Détail")}
FONDEMENTS = {"fr": "Fondements :", "en": "Legal bases:", "ar": "المراجع :", "derja_ar": "المراجع :",
              "arabizi": "Les références :"}


def format_respecte(texte: str, fmt: str) -> str | None:
    if fmt == "tableau" and not re.search(r"(?m)^\s*\|.*\|\s*$", texte):
        return "format : tableau markdown attendu"
    if fmt == "bref" and len([l for l in texte.splitlines() if l.strip()]) > 3:
        return "format : 3 lignes au maximum"
    return None


def mettre_en_forme(texte: str, fmt: str, langue: str, sources: list[dict]) -> str:
    """Deterministic format of a template answer (a `_tableau` / `_bref` template variant is used when it exists)."""
    lignes = [l.strip() for l in texte.splitlines() if l.strip()]
    if fmt == "tableau" and not any(l.startswith("|") for l in lignes):
        a, b = TITRES_TABLEAU.get(langue, TITRES_TABLEAU["fr"])
        corps = []
        for brute in (l for l in texte.splitlines() if l.strip()):
            l = brute.strip()
            if brute.startswith("  ") and not l.startswith("- ") and corps:  # continuation of the row above (J120…)
                corps[-1][1] = f"{corps[-1][1]} {l}".strip()
            else:
                corps.append(l.lstrip("- ").split(" : ", 1) if " : " in l else [l, ""])
        return "\n".join([f"| {a} | {b} |", "|---|---|"] + [f"| {x} | {y} |" for x, y in corps])
    if fmt == "bref":
        return "\n".join(lignes[:3])
    if fmt == "detaille":
        lab = emplacements.LIBELLE_ETIQUETTE.get(langue, {})
        fond = [f"- {s['texte']}" + (f", Art. {s['article']}" if (s.get("article") or "").isdigit() else
                                       f", {s['article']}" if s.get("article") else "")
                + f" [{lab.get(s['etiquette'], s['etiquette'])}]" for s in sources]
        return texte + ("\n\n" + FONDEMENTS.get(langue, FONDEMENTS["fr"]) + "\n" + "\n".join(fond) if fond else "")
    return texte

PAS_DE_SOURCE = {
    "fr": "Je n'ai pas trouvé de disposition applicable ni de donnée AFI permettant de répondre de façon sourcée. "
          "Merci de préciser la question (article, marché, montant…).",
    "ar": "لم أجد حكما منطبقا ولا معطيات من الوكالة تسمح بإجابة موثقة. يرجى توضيح السؤال (الفصل، الصفقة، المبلغ…).",
    "derja_ar": "ما لقيتش حكم ينطبق ولا معطيات متاع الوكالة باش نجاوب بمصدر. وضحلي السؤال (الفصل، الصفقة، المبلغ…).",
    "arabizi": "Ma l9itech 7okm yontbe9 wala ma3tayet mta3 l'AFI bech njewbek b source. Wadda7li el so2el "
               "(article, marché, montant…).",
    "en": "I found no applicable provision nor AFI data to give a sourced answer. Please specify the question "
          "(article, contract, amount…).",
}
GABARIT = {
    "en": "Answer built directly from the tool results:",
    "fr": "Réponse établie directement à partir des résultats des outils :",
    "ar": "إجابة مبنية مباشرة على نتائج الأدوات :",
    "derja_ar": "الإجابة هاذي مبنية مباشرة على نتائج الأدوات :",
    "arabizi": "Ijeba mabniya direct 3la natayej el outils :",
}


def _resume(sortie) -> str:
    if isinstance(sortie, dict) and "resultat" in sortie:
        r = sortie["resultat"]
        msg = r.get("message") if isinstance(r, dict) else None
        art = sortie.get("source", {}).get("article")
        return f"{msg or sortie.get('formule')} [{sortie.get('etiquette')}]" + (f" (Art. {art})" if art and art[0].isdigit() else "")
    if isinstance(sortie, dict) and "texte" in sortie and "numero" in sortie:  # article
        return f"Art. {sortie['numero']} [{sortie.get('etiquette')}] : {sortie['texte'][:400]}"
    if isinstance(sortie, list):
        lignes = [(f"{x['reference']} : " if x.get("reference") else f"Art. {x['numero']} : " if x.get("numero") else "")
                  + (x.get("message") or x.get("extrait", "")[:200]) for x in sortie[:8] if isinstance(x, dict)]
        return "\n  ".join(l for l in lignes if l)
    if isinstance(sortie, dict) and "alertes" in sortie:
        return f"{sortie['nombre']} :\n  " + _resume(sortie["alertes"])
    if isinstance(sortie, dict) and "marches" in sortie:
        return f"{sortie['nombre']} :\n  " + "\n  ".join(
            f"{m['reference']} — {m['statut']}" + (f" (J120 : {m['validite_offres']['resultat']['j120']})"
                                                   if m.get("validite_offres") else "") for m in sortie["marches"][:10])
    return json.dumps(compacter(sortie), ensure_ascii=False, default=str)[:400]


# Free legal question without a usable LLM draft: the closest decree articles, quoted (never interpreted)
PROCHES = {
    "fr": ("Voici les dispositions du décret 2014-1039 qui se rapportent à votre question (extraits du texte) :",
           "Je ne trouve pas de disposition qui réponde précisément ; voici les articles les plus proches (extraits du texte) :",
           "Pour une réponse plus ciblée, précisez la procédure, le montant ou l'étape concernée."),
    "en": ("Here are the provisions of decree 2014-1039 related to your question (extracts of the text):",
           "I found no provision answering precisely; here are the closest articles (extracts of the text):",
           "For a more precise answer, specify the procedure, the amount or the step concerned."),
    "ar": ("هذه أحكام الأمر عدد 1039 لسنة 2014 المتعلقة بسؤالك (مقتطفات من النص) :",
           "لم أجد حكما يجيب بدقة؛ هذه أقرب الفصول (مقتطفات من النص) :",
           "لإجابة أدق، يرجى تحديد الإجراء أو المبلغ أو المرحلة المعنية."),
    "derja_ar": ("هاذوما الأحكام متاع الأمر 2014-1039 اللي يخصو سؤالك (مقتطفات من النص) :",
                 "ما لقيتش حكم يجاوب بالضبط؛ هاذوما أقرب الفصول (مقتطفات من النص) :",
                 "باش نجاوبك أدق، قلي أنهي إجراء ولا قداش المبلغ ولا أنهي مرحلة."),
    "arabizi": ("Hethom el a7kem mta3 el décret 2014-1039 elli ykhossou so2lek (extraits mel texte) :",
                "Ma l9itech 7okm yjeweb bel dhabt ; hethom a9rab el articles (extraits mel texte) :",
                "Bech njewbek akther, 9olli anhi procédure, 9addech el montant wala anhi étape."),
}
MAX_ARTICLES_REPLI, EXTRAIT_REPLI = 4, 320


def _articles_repli(appels, articles, langue) -> list[dict]:
    """Decree articles gathered for the question (themes first, then searches / reads), in the reader's script."""
    lg = "ar" if langue in ("ar", "derja_ar") else "fr"
    vus, out = set(), []

    def ajouter(numero, score):
        if numero and numero not in vus and str(numero).isdigit():
            a = search.lire_article(numero, lg) or search.lire_article(numero, "fr")
            if a and a.get("texte_source", "Décret").startswith("Décret") and a["source"]["texte"].startswith("Décret"):
                vus.add(numero)
                out.append({**a, "score": score})
    for x in articles:
        ajouter(x.get("numero"), float("inf"))
    for a in appels:
        s = a.get("sortie")
        if a["nom"] == "rechercher_decret" and isinstance(s, list):
            for r in s:
                if (r.get("score") or 0) >= SEUIL_PROCHE:  # a weak BM25 hit (one common word) is not « close »
                    ajouter(r.get("numero"), r.get("score") or 0)
        elif a["nom"] == "lire_article" and isinstance(s, dict):
            ajouter(s.get("numero"), float("inf"))
    return out[:MAX_ARTICLES_REPLI]


def gabarit_juridique(langue, appels, articles=()) -> str | None:
    arts = _articles_repli(appels, articles, langue)
    if not arts:
        return None
    t = PROCHES.get(langue, PROCHES["fr"])
    precis = max(a["score"] for a in arts) >= ir.SEUIL_ARTICLE
    lignes = [t[0] if precis else t[1]]
    for a in arts:
        x = " ".join(a["texte"].split())
        lignes.append(f"- Art. {a['numero']} : {x[:EXTRAIT_REPLI]}{'…' if len(x) > EXTRAIT_REPLI else ''}")
    autres = [f"- {a['nom']} : {_resume(a['sortie'])}" for a in appels if a["nom"] not in ("rechercher_decret", "lire_article")]
    return "\n".join(lignes + autres + ["", t[2]])


def gabarit(langue, appels, articles=()) -> str:
    lignes = [f"- {a['nom']} : {_resume(a['sortie'])}" for a in appels]
    lignes += [f"- Art. {x['numero']} [{x['etiquette']}] : {x['texte'][:300]}" for x in articles
               if not any(a["nom"] == "lire_article" and a["sortie"] and a["sortie"].get("numero") == x["numero"] for a in appels)]
    return GABARIT[langue] + "\n" + "\n".join(lignes)


def controler(reponse, sorties, question, auj, sources, intention, themes_interdits, langue, fmt="standard") -> list[str]:
    if not reponse.strip():
        return ["réponse vide"]
    pb = []
    manq = nombres_non_verifies(reponse, sorties, question, auj)
    if manq:
        pb.append("nombres absents des résultats : " + ", ".join(manq))
    juridique = intention in ("seuil_procedure", "commission", "penalites", "avenant", "fractionnement", "juridique_libre")
    a = gardes.affirmation_non_sourcee(reponse, articles_des_sources(sources), juridique)
    if a:
        pb.append(a)
    if themes_interdits and gardes.polarite_inversee(reponse):
        pb.append("polarité inversée : la règle est une interdiction")
    return pb + controles_communs(reponse, langue, fmt)


def controles_communs(texte, langue, fmt, refs=()) -> list[str]:
    """Dialect, script (arabizi answered in French: dz04), format, marché references (dj_d5)."""
    pb = []
    if langue in ("derja_ar", "arabizi"):
        m = gardes.marqueurs_non_tunisiens(texte)
        if m:
            pb.append("dialecte non tunisien : " + ", ".join(m))
    if langue == "arabizi" and not gardes.ecrit_en_arabizi(texte):
        pb.append("réponse en français au lieu de l'arabizi (derja en lettres latines)")
    f = format_respecte(texte, fmt)
    if f:
        pb.append(f)
    c = gardes.convocation_achats_non_interne(texte)
    if c:
        pb.append(c)
    manq = [r for r in refs if r not in texte] if len(refs) <= MAX_REFS_OBLIGATOIRES else []
    if manq:
        pb.append("référence(s) de marché absente(s) : " + ", ".join(manq))
    return pb


def _messages_redaction(question, appels, articles, auj, langue, fmt="standard"):
    contenu = {"resultats": [{"outil": a["nom"], "sortie": _zone_locale(compacter(a["sortie"]), langue)} for a in appels],
               "articles": [{"article": x["numero"], "langue": x["langue"], "texte": x["texte"][:1200]} for x in articles]}
    blob = json.dumps(contenu, ensure_ascii=False, default=str)
    return [{"role": "system", "content": REDACTION.format(aujourdhui=auj.isoformat(), consigne=CONSIGNES[langue],
                                                          few_shot=FEW_SHOT.get(langue, ""),
                                                          regles=regles(appels, fmt=fmt, langue=langue))},
            {"role": "user", "content": f"Question : {question}\n\nRÉSULTATS ET ARTICLES :\n{blob[:7000]}"}]


def _texte(r) -> str:
    """Message text without reasoning blocks some models emit (<think>…</think>)."""
    return re.sub(r"<think>.*?</think>", "", r.choices[0].message.content or "", flags=re.S).strip()


REDACTION_EMPL = """Tu rédiges la réponse d'AFI-Pilot (assistant interne de l'AFI, marchés publics, décret 2014-1039) \
à partir des FAITS fournis. Règles impératives :
- Tu n'écris AUCUN chiffre, montant, pourcentage, date, durée ni nombre toi-même, ni en chiffres ni en lettres \
(« trois », « ثلاثة », « زوز »…). Pour chacun, écris l'emplacement \
{{{{clé}}}} correspondant de la liste EMPLACEMENTS ; il sera remplacé par la valeur exacte. Seules exceptions : les \
articles, toujours écrits {{{{art.N}}}} (ex. {{{{art.51}}}}), et les références de marchés (ex. 05/2026).
- Choisis l'emplacement d'après sa description (ex. une date d'expiration des offres est …expiration_offres, pas une \
autre date). N'invente aucune clé.
- Toute règle affirmée cite son article par {{{{art.N}}}}, uniquement parmi les articles des FAITS. N'écris jamais \
toi-même « Art. », « article », « الفصل » : le libellé est ajouté dans la langue de la réponse.
- L'emplacement inclut déjà son unité : n'écris jamais DT, %, jours, د, يوم… juste après un emplacement.
- N'écris aucune étiquette entre crochets ([Réglementaire]…) : elles sont ajoutées automatiquement d'après les sources. Un délai interne n'est jamais légal.
{regles}- Tu n'attribues, n'élimines, n'approuves, ne signes, ne notifies, ne paies jamais.
- Réponse courte, sans liste de sources.
Langue et écriture : {consigne}.
{few_shot}"""


def _messages_empl(question, appels, articles, cat, langue, consigne=None, fmt="standard", refs=()):
    faits = {"resultats": [{"outil": a["nom"], "faits": emplacements.masquer(_zone_locale(compacter(a["sortie"]), langue))}
                           for a in appels],
             "articles": [{"article": x["numero"], "texte": emplacements.masquer(x["texte"][:1000])} for x in articles]}
    liste = "\n".join(f"- {{{{{k}}}}} : {v['description']}" for k, v in cat.items()) or "(aucun)"
    return [{"role": "system", "content": REDACTION_EMPL.format(consigne=consigne or CONSIGNES[langue],
                                                               few_shot=FEW_SHOT_EMPL.get(langue, ""),
                                                               regles=regles(appels, emplacements_=True, fmt=fmt, refs=refs,
                                                                             langue=langue))},
            {"role": "user", "content": f"Question : {question}\n\nEMPLACEMENTS :\n{liste}\n\nFAITS :\n"
             + json.dumps(faits, ensure_ascii=False, default=str)[:7000]}]


def _controle_empl(brouillon, cat, sources, intention, interdits, langue, fmt="standard", refs=(), question="") -> list[str]:
    if not brouillon.strip():
        return ["réponse vide"]  # reasoning models can spend the whole budget before writing anything
    pb = []
    _, inconnus = emplacements.remplir(brouillon, cat, langue)
    if inconnus:
        pb.append("emplacement(s) inconnu(s) : " + ", ".join(inconnus))
    dur = [d for d in emplacements.nombres_en_dur(brouillon) if not dans_question(d, question)]  # « 2026 » asked
    mots = len(re.findall(r"[A-Za-zÀ-ÿ؀-ۿ]{3,}", emplacements.EMPLACEMENT.sub(" ", brouillon)))
    if mots == 0 or (mots < 2 and len(emplacements.EMPLACEMENT.findall(brouillon)) >= 3):
        pb.append("réponse sans phrase (emplacements seuls)")  # « 2\n\n{{date}}\n{{date}} » (battery D04)
    if dur:
        pb.append("nombre(s) écrit(s) en dur au lieu d'un emplacement : " + ", ".join(dur))
    if emplacements.MASQUE.search(brouillon):
        pb.append("valeur masquée (« … ») recopiée au lieu d'un emplacement")
    codes = re.findall(r"\b[A-Za-z]+(?:_[A-Za-z]+)+\b", emplacements.EMPLACEMENT.sub(" ", brouillon))
    if codes:  # « a_verifier », « ATTENTE_SIGNATURE »: internal codes, never shown to the user
        pb.append("code interne recopié : " + ", ".join(codes))
    c, r = cat.get("penalites.calculees"), cat.get("penalites.retenues")
    if c and r and c["valeur"] != r["valeur"]:  # capped: the calculated AND the retained amounts (fr03)
        manq = [k for k in OBLIGATOIRES_PLAFOND if k not in emplacements.EMPLACEMENT.findall(brouillon)]
        if manq:
            pb.append("pénalités plafonnées : emplacement(s) obligatoire(s) absent(s) : "
                      + ", ".join("{{%s}}" % k for k in manq))
    a = gardes.affirmation_non_sourcee(brouillon, articles_des_sources(sources), intention != "marches_statut")
    if a and intention not in ("marches_statut", "alertes_delais", "ecart_estimation"):
        pb.append(a)
    elif a and a.startswith("article(s) cité(s) absent"):
        pb.append(a)
    if interdits and gardes.polarite_inversee(brouillon):
        pb.append("polarité inversée : la règle est une interdiction")
    return pb + controles_communs(brouillon, langue, fmt, refs)


# Step lists are rendered from the templates directly: exact, multilingual, and no LLM call for a long enumeration
GABARIT_DIRECT = {"analyse_document", "etapes_procedure", "prochaines_etapes", "preparer_marche", "analyse_avancement", "criticite_marches",
                  "synthese_dg", "statistique", "planifier", "planning_lecture"}


def repli(langue, intention, appels, articles, auj, sources, fmt="standard") -> str:
    """Deterministic answer: the quality template of the intent (templates/*.yaml), else the generic one, in the
    requested format. Arabizi: the reviewed derja template, in Arabic script (gabarits.ECRITURE)."""
    lg = gabarits.ECRITURE.get(langue, langue)
    if intention == "planning_lecture":  # Python text in the language (figures copied from the planning view)
        a = next(x for x in appels if x["nom"] == "planning_lecture")
        return mettre_en_forme(planning_chat.rendre(a["sortie"], langue, a["entrees"].get("mois")), fmt, langue, sources)
    if intention in ir.CRITIQUES:
        t = gabarits.rendre(intention, langue, appels, emplacements.catalogue(appels, auj, _marche), sources, _marche, fmt)
        if t:
            return mettre_en_forme(t, fmt, lg, sources)
    return mettre_en_forme(gabarit_juridique(langue, appels, articles) or gabarit(langue, appels, articles), fmt, langue,
                           sources)


def dans_question(nombre: str, question: str) -> bool:
    """A figure the user wrote (« 2026 », « 450 000 ») may be repeated: it is not made up."""
    try:
        x = float(nombre.replace(",", ".").replace(" ", ""))
    except ValueError:
        return False
    return any(abs(x - n) < 1e-6 for n in extraire(question or "")[1])


def codes_en_libelles(texte: str, langue: str) -> str:
    """« attribue_non_signe » copied from the tool output -> its label in the language (instead of a regeneration)."""
    lib = gabarits.charger(gabarits.FICHIERS.get(gabarits.ECRITURE.get(langue, langue), "fr")).get("libelles", {})

    def libelle(m):
        v = lib.get(m.group(0))
        return v if isinstance(v, str) and "{" not in v else m.group(0)
    morceaux = re.split(r"(\{\{[^{}]*\}\})", texte)  # placeholders ({{marche.05/2026.jours_en_evaluation}}) untouched
    return "".join(p if p.startswith("{{") else re.sub(r"\b[a-z]+(?:_[a-z]+)+\b", libelle, p) for p in morceaux)


# Arabic vocabulary: « marché » is صفقة / صفقات, never مرشح (a candidate) — seen in the audit log on 29/11
MRCHH = [(re.compile(r"(?<![؀-ۿ])(و?)(ال)?مرشحات(?![؀-ۿ])"), r"\1\2صفقات"), (re.compile(r"(?<![؀-ۿ])(و?)(ال)?مرشح(?![؀-ۿ])"), r"\1\2صفقة")]


def vocabulaire(texte: str, langue: str, avert: list | None = None) -> str:
    if langue not in ("ar", "derja_ar"):
        return texte
    nouveau = texte
    for motif, rempl in MRCHH:
        nouveau = motif.sub(rempl, nouveau)
    if nouveau != texte and avert is not None:
        avert.append("Vocabulaire : « مرشح » remplacé par « صفقة » (marché).")
    return nouveau


def _corriger(texte, attendus, avert, cibles=None) -> str:
    if not attendus:
        return texte
    t, faits = gardes.corriger_articles(texte, attendus, cibles)
    if faits:
        avert.append("Article(s) remplacé(s) par l'article attendu : " + ", ".join(faits) + ".")
    return t


def rediger(llm, question, appels, articles, auj, langue, sources, intention, interdits, avert, attendus=None,
            cibles=None, fmt="standard", ctx=None) -> str:
    """Draft -> article correction -> guards -> at most ONE regeneration -> quality template.
    Critical intents: the LLM writes {{key}} placeholders, Python fills in values and units."""
    if llm is None:
        avert.append(avert_txt("llm_absent", langue))
        return repli(langue, intention, appels, articles, auj, sources, fmt)
    if intention in GABARIT_DIRECT:
        return repli(langue, intention, appels, articles, auj, sources, fmt)
    if intention == "avenant" and ir.avenant_sur_marche(question):  # C04: the LLM called the new total « l'avenant »
        return repli(langue, intention, appels, articles, auj, sources, fmt)
    if intention == "marches_statut" and fiches.direct(appels):  # zone / nature / ranking: exact list, no LLM
        return emplacements.finaliser(fiches.reponse_directe(fiches.direct(appels), langue), sources, langue)
    if intention in ir.CRITIQUES:
        cat, refs = emplacements.catalogue(appels, auj, _marche), refs_obligatoires(intention, appels, question)
        msgs = _messages_empl(question, appels, articles, cat, langue, fmt=fmt, refs=refs)
        verifier = lambda t: _controle_empl(t, cat, sources, intention, interdits, langue, fmt, refs, question)  # noqa: E731
        consigne = "chaque nombre ou date doit être un emplacement {{clé}} de la liste, aucune autre clé, aucune unité après."
    else:
        cat, sorties = None, [a["sortie"] for a in appels] + list(articles)
        msgs = _messages_redaction(question, appels, articles, auj, langue, fmt)
        verifier = lambda t: controler(t, sorties, question, auj, sources, intention, interdits, langue, fmt)  # noqa: E731
        consigne = "uniquement à partir des résultats et articles fournis, même langue et même écriture."
    for essai in range(2):
        brut = _texte(llm.complete(messages=msgs, temperature=0, max_tokens=MAX_TOKENS_REDACTION))
        texte = vocabulaire(codes_en_libelles(_corriger(emplacements.libeller_articles(brut, langue), attendus, avert, cibles),
                                              langue), langue, avert)
        pb = verifier(texte)
        if not pb:
            texte = gardes.proteger_interne(texte)  # the CDC convocation label survives finaliser
            if cat is not None:
                texte = emplacements.remplir(texte, cat, langue)[0]
            texte = emplacements.finaliser(texte, sources, langue)
            return gardes.restituer_interne(texte, emplacements.LIBELLE_ETIQUETTE.get(langue, {}).get("Interne AFI", "Interne AFI"))
        if essai == 0:
            avert.append("Contrôle : " + " ; ".join(pb) + " → régénération.")
            msgs = msgs + [{"role": "assistant", "content": texte},
                           {"role": "user", "content": "Problèmes détectés : " + " ; ".join(pb) + ". Réécris la réponse : "
                            + consigne}]
    avert.append("Toujours : " + " ; ".join(pb) + " → réponse-gabarit.")
    if ctx is not None:
        ctx["repli"] = "garde_fou"
    return repli(langue, intention, appels, articles, auj, sources, fmt)


def articles_outils(appels) -> set[str]:
    """Articles of the tool outputs: `article` / `numero` fields (ranges "63-71" expanded) and citations in the
    rule texts (e.g. "Art. 84" in the avenant actions)."""
    att = set()
    for a in appels:
        blob = json.dumps(a["sortie"], ensure_ascii=False, default=str)
        att |= set(gardes.articles_cites(blob))
        valeurs = re.findall(r'"(?:article|numero)": "(\d{1,3})(?:-(\d{1,3}))?"', blob)
        for liste in re.findall(r'"articles": \[([^\]]*)\]', blob):  # steps: "articles": ["58", "59-60"]
            valeurs += re.findall(r'"(\d{1,3})(?:-(\d{1,3}))?"', liste)
        for x, y in valeurs:
            att |= {str(n) for n in range(int(x), int(y or x) + 1)}
    return att


def articles_sources_outils(appels) -> set[str]:
    """Main article of each tool (its source, or the article read): the replacement target for critical intents."""
    out = set()
    for a in appels:
        s = a["sortie"] if isinstance(a["sortie"], dict) else {}
        art = (s.get("source") or {}).get("article") if isinstance(s.get("source"), dict) else s.get("numero")
        if str(art or "").isdigit():
            out.add(str(art))
    return out


def articles_attendus(intention, noms_themes, appels, question) -> set[str] | None:
    """Articles a citation may use. Critical intent: ONLY the tool outputs' articles + those named in the question
    (topics.yaml is not used: its themes over-trigger, e.g. 58/63 for "évalue" in a simplified procedure).
    Free legal question with a known theme: theme articles + rule tools (search hits are not "expected")."""
    if intention in ir.CRITIQUES:
        return articles_outils(appels) | set(search.articles_cites(question))
    if not noms_themes:
        return None
    return (set(topics.articles_themes(noms_themes)) | set(search.articles_cites(question))
            | articles_outils([a for a in appels if a["nom"] not in ("rechercher_decret", "lire_article")]))


SYSTEME_LIBRE = """Tu es AFI-Pilot, assistant interne de l'AFI pour les marchés publics (décret 2014-1039 modifié par \
le décret 2018-416). Appelle rechercher_decret (requête en français ET en arabe) ou lire_article pour trouver les \
dispositions applicables. Ne réponds qu'à partir des résultats d'outils ; aucun chiffre, délai ni article inventé ; \
toute règle cite « Art. N ». Si rien n'est applicable, dis-le. Date du jour : {aujourdhui}. Langue : {consigne}."""


def _appel_outils(llm, messages, avert):
    """Groq rejects (400) a call to a tool name the model made up ("leer_article"): retry once, then stop the
    tool loop and answer from what was gathered (themes, earlier tool results), never crash the chat."""
    import openai
    for essai in range(2):
        try:
            return llm.complete(messages=messages, tools=SCHEMAS, temperature=0, max_tokens=500).choices[0].message
        except openai.BadRequestError as e:
            if "tool" not in str(e).lower():
                raise
            if essai:
                avert.append("Appel d'outil invalide refusé par le fournisseur (outil inexistant) : boucle d'outils arrêtée.")
    return None


def boucle_libre(llm, message, history, auj, langue, avert) -> list[dict]:
    appels = []
    if llm is None:  # no LLM: plain search
        appels.append(_appel("rechercher_decret", {"query": message}, search.rechercher(message, k=3)))
        return appels
    messages = [{"role": "system", "content": SYSTEME_LIBRE.format(aujourdhui=auj.isoformat(), consigne=CONSIGNES[langue])},
                *(history or []), {"role": "user", "content": message}]
    for _ in range(MAX_TOURS):
        msg = _appel_outils(llm, messages, avert)
        if msg is None or not msg.tool_calls:
            break
        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [{"id": t.id, "type": "function",
                                         "function": {"name": t.function.name, "arguments": t.function.arguments}}
                                        for t in msg.tool_calls]})
        for t in msg.tool_calls:
            args = {}
            try:
                args = json.loads(t.function.arguments or "{}")
                sortie = executer_outil(t.function.name, args)
            except Exception as e:  # tool errors go back to the model, never crash the chat
                sortie = {"erreur": f"{type(e).__name__}: {e}"}
            appels.append({"nom": t.function.name, "entrees": args, "sortie": sortie})
            messages.append({"role": "tool", "tool_call_id": t.id, "content": pour_llm(sortie)})
    else:
        avert.append(f"Limite de {MAX_TOURS} tours d'outils atteinte.")
    return appels


# ---------------------------------------------------------------- dialogue state (per conversation_id)
# ponytail: in-process dict cleared at ETATS_MAX entries; a shared store (Redis...) if the API runs several workers.
ETATS: dict[str, dict] = {}
ETATS_MAX = 1000
DOCUMENTS: dict[str, dict] = {}  # empreinte -> analysis report (jsonable rule result)
DOC_CONVERSATION: dict[str, str] = {}  # conversation_id -> empreinte of the last document imported there


def memoriser_document(conversation_id: str, sortie: dict):
    """« analyse ce document » in /chat answers on the last document imported in the conversation."""
    if len(DOC_CONVERSATION) >= ETATS_MAX and conversation_id not in DOC_CONVERSATION:
        DOCUMENTS.clear()
        DOC_CONVERSATION.clear()
    DOCUMENTS[sortie["entrees"]["empreinte"]] = sortie
    DOC_CONVERSATION[conversation_id] = sortie["entrees"]["empreinte"]
MEME_ECRITURE = {"ar": ("derja_ar",), "derja_ar": ("ar",), "fr": ("arabizi", "en"), "arabizi": ("fr",), "en": ("fr",)}

NOMS_PARAM = {  # parameter names in the « correction taken into account » notice
    "montant": {"fr": "montant", "en": "amount", "ar": "المبلغ", "derja_ar": "المبلغ", "arabizi": "el montant"},
    "montant_ht": {"fr": "montant HT", "en": "amount excl. tax", "ar": "المبلغ دون أداء", "derja_ar": "المبلغ دون أداء",
                   "arabizi": "el montant HT"},
    "montant_initial": {"fr": "montant initial", "en": "initial amount", "ar": "المبلغ الأصلي", "derja_ar": "المبلغ الأصلي",
                        "arabizi": "el montant el initial"},
    "montant_nouveau": {"fr": "nouveau montant", "en": "new amount", "ar": "المبلغ الجديد", "derja_ar": "المبلغ الجديد",
                        "arabizi": "el montant el jdid"},
    "variation_pct": {"fr": "variation", "en": "variation", "ar": "نسبة التغيير", "derja_ar": "نسبة التغيير",
                      "arabizi": "el variation"},
    "taux": {"fr": "taux", "en": "rate", "ar": "النسبة", "derja_ar": "النسبة", "arabizi": "el taux"},
    "jours_retard": {"fr": "jours de retard", "en": "days of delay", "ar": "أيام التأخير", "derja_ar": "أيام التأخير",
                     "arabizi": "el jours mta3 el retard"},
    "nature": {"fr": "nature", "en": "nature", "ar": "الطبيعة", "derja_ar": "الطبيعة", "arabizi": "el nature"},
    "procedure": {"fr": "procédure", "en": "procedure", "ar": "طريقة الإبرام", "derja_ar": "طريقة الإبرام",
                  "arabizi": "el procédure"},
    "reference": {"fr": "marché", "en": "contract", "ar": "الصفقة", "derja_ar": "الصفقة", "arabizi": "el marché"},
    "ttc": {"fr": "base", "en": "tax basis", "ar": "الأساس", "derja_ar": "الأساس", "arabizi": "el base"},
    "pct_realise": {"fr": "avancement", "en": "progress", "ar": "نسبة الإنجاز", "derja_ar": "نسبة الإنجاز",
                    "arabizi": "el avancement"},
    "pct_delai_ecoule": {"fr": "délai écoulé", "en": "time elapsed", "ar": "الأجل المنقضي", "derja_ar": "الوقت اللي فات",
                         "arabizi": "el délai elli fet"},
    "delai_contractuel_jours": {"fr": "délai contractuel", "en": "contractual period", "ar": "أجل التنفيذ التعاقدي",
                                "derja_ar": "أجل التنفيذ", "arabizi": "el délai contractuel"},
}
PRIS_EN_COMPTE = {"fr": ("J'ai pris en compte : {}.", "{} {} au lieu de {}"),
                  "en": ("Correction taken into account: {}.", "{} {} instead of {}"),
                  "ar": ("تم اعتماد التصحيح : {}.", "{} {} عوضا عن {}"),
                  "derja_ar": ("خذيت بعين الاعتبار : {}.", "{} {} في بلاصة {}"),
                  "arabizi": ("5dhit b3in el e3tibar : {}.", "{} {} fi blaset {}")}
TYPES_PARAM = {"montant": "montant", "montant_ht": "montant", "montant_initial": "montant", "montant_nouveau": "montant",
               "montant_final_ht": "montant", "jours_retard": "jours", "variation_pct": "pct_signe",
               "pct_realise": "pct", "pct_delai_ecoule": "pct", "delai_contractuel_jours": "jours"}


def _valeur(cle, v, langue) -> str:
    if v is None:
        return "—"
    if cle in TYPES_PARAM:
        return emplacements.formater(v, TYPES_PARAM[cle], langue)
    if cle == "ttc":
        return {"ar": ("باعتبار الأداءات", "دون اعتبار الأداءات"), "derja_ar": ("بالأداءات", "دون أداء")}.get(
            langue, ("TTC", "HT"))[0 if v else 1]
    if cle in ("nature", "procedure"):
        lib = gabarits.charger(gabarits.FICHIERS.get(langue, "fr"))["libelles"]
        return re.sub(r"\s*\(Art\. \d+\)", "", str(lib.get(v, v)))
    return str(v)


def avis_correction(changements: list[dict], langue: str) -> str:
    """« J'ai pris en compte : montant 450 000 DT au lieu de 350 000 DT. »"""
    tete, item = PRIS_EN_COMPTE[langue]
    noms = {k: d.get(langue, d["fr"]) for k, d in NOMS_PARAM.items()}
    morceaux = [item.format(noms.get(c["parametre"], c["parametre"]), _valeur(c["parametre"], c["nouveau"], langue),
                            _valeur(c["parametre"], c["ancien"], langue)) if c["ancien"] is not None
                else f"{noms.get(c['parametre'], c['parametre'])} {_valeur(c['parametre'], c['nouveau'], langue)}"
                for c in changements]
    return tete.format(" ; ".join(morceaux))


def memoriser(ctx: dict, out: dict):
    """Current state of the conversation: last critical intent, its resolved parameters, current marché, procedure."""
    cid = ctx.get("conversation_id")
    if not cid or ctx.get("intention") not in ir.CRITIQUES:
        return
    if len(ETATS) >= ETATS_MAX and cid not in ETATS:
        ETATS.clear()
    avant = ETATS.get(cid, {})
    params = dict(ctx["params"])
    ref = params.get("reference") or next((o["entrees"]["reference"] for o in out.get("outils", [])
                                           if (o.get("entrees") or {}).get("reference")), None)
    # the required procedure (commission of the recommended one) wins over the one the question proposed
    proc = next((o["entrees"]["procedure"] for o in out.get("outils", []) if o["nom"] in (
        "commission_competente", "etapes_procedure") and (o.get("entrees") or {}).get("procedure")), None) or params.get(
        "procedure")
    ETATS[cid] = {"intention": ctx["intention"], "parametres": params, "question": ctx["question_base"], "langue": ctx["langue"],
                  "reference": ref or avant.get("reference"), "procedure": proc or avant.get("procedure"),
                  "manquants": any("manquant" in a for a in out.get("avertissements", []))}


# ---------------------------------------------------------------- entry point
AVERT_TXT = {  # technical warnings shown with the answer, in its language (arabizi -> derja)
    "llm_absent": {"fr": "LLM indisponible : réponse-gabarit déterministe.",
                   "ar": "النموذج اللغوي غير متوفر : إجابة جاهزة من القالب، دون نموذج لغوي.",
                   "derja_ar": "النموذج اللغوي موش متوفر : جواب جاهز من القالب، من غير نموذج لغوي.",
                   "en": "LLM unavailable: deterministic template answer."},
    "llm_indisponible": {"fr": "LLM indisponible ({e}) : mode déterministe.",
                         "ar": "النموذج اللغوي غير متوفر ({e}) : إجابة من القواعد والقوالب فقط.",
                         "derja_ar": "النموذج اللغوي موش متوفر ({e}) : جواب من القواعد والقوالب برك.",
                         "en": "LLM unavailable ({e}): deterministic mode."},
    "proposition_stockee": {"fr": "Proposition stockée : rien n'est écrit avant la confirmation d'un administrateur (PIN).",
                            "ar": "تم حفظ المقترح : لا يُكتب أي شيء قبل تأكيد المسؤول (الرمز السري).",
                            "derja_ar": "المقترح تسجّل : حتى شي ما يتكتب قبل ما يأكد المسؤول (الرمز السري).",
                            "en": "Proposal stored: nothing is written before an administrator confirms (PIN)."},
}


def avert_txt(cle: str, langue: str, **kw) -> str:
    return AVERT_TXT[cle][{"arabizi": "derja_ar"}.get(langue, langue if langue in AVERT_TXT[cle] else "fr")].format(**kw)


def _repli_llm(e, confidentiel: bool) -> str:
    """`repli` of the answer when the LLM could not be used: time budget, local model down (confidential), or LLM down."""
    return "budget_llm" if isinstance(e, LLMDelai) else "confidentiel_local_indisponible" if confidentiel else "llm_indisponible"


def _client_llm(llm, confidentiel, avert, ctx=None):
    if llm != "auto":
        return llm
    from app.marches.llm import client
    try:
        return client("ollama" if confidentiel else None)
    except LLMIndisponible as e:
        avert.append(avert_txt("llm_indisponible", (ctx or {}).get("langue", "fr"), e=e))
        if ctx is not None:
            ctx["repli"] = _repli_llm(e, confidentiel)
        return None


# Dictation (Whisper) writes « marché » as it sounds in Arabic script (« المرشي ») and « 14/2026 » as « 14.2026 »
PHONETIQUE = [(re.compile(r"(?:(?<=\s)|^)(?:ال|و?عال|عل|لل)?(?:مرشي|مارشي|مرشيات|مارشيات|مرش)(?=\s|$|[؟?.,،])"), "الصفقة"),
              (re.compile(r"(?<![\d/.])(\d{2})[.\-](20\d{2})(?![\d/.])"), r"\1/\2")]


def phonetique(texte: str) -> str:
    for motif, remplacement in PHONETIQUE:
        texte = motif.sub(remplacement, texte)
    return texte


def passerelle(texte: str, langue: str) -> str:
    """Derja / arabizi only, and only when the lexicon finds nothing: the domain words are added before routing. Kept
    only if the enriched question is then recognised."""
    if langue not in ("derja_ar", "arabizi", "ar") or max(ir.scores_lexique(texte).values()) > 0:
        return texte
    enrichi = derja.enrichir(texte)
    if enrichi == texte:
        return texte
    reconnu = max(ir.scores_lexique(enrichi).values()) > 0 or not ir.a_preciser(enrichi)
    return enrichi if reconnu else texte


def preparer(message: str, history: list[dict] | None = None, aujourdhui: date | None = None, llm="auto",
             confidentiel: bool = False, conversation_id: str | None = None, format: str | None = None,
             role: str | None = None) -> dict:
    """LLM time budget of the request starts here (classification and extraction use it), executer reuses the deadline."""
    with llm_mod.budget(local=confidentiel) as fin:
        ctx = _preparer(message, history, aujourdhui, llm, confidentiel, conversation_id, format, role)
    ctx["echeance"], ctx["confidentiel"] = fin, confidentiel
    return ctx


def _preparer(message: str, history: list[dict] | None = None, aujourdhui: date | None = None, llm="auto",
              confidentiel: bool = False, conversation_id: str | None = None, format: str | None = None,
              role: str | None = None) -> dict:
    """Everything before the tools: language, guards (non-substitution, out of scope), implicit reference and
    correction from the conversation state, routing and parameters. The /chat cache key is built from the result
    (RESOLVED parameters), never from the raw text alone."""
    message_brut, message = message, phonetique(nettoyer(message))  # front text: ’ « » zero-width, NBSP; dictation
    langue = detecter_langue(message)
    texte = gardes.normaliser_montants(message, langue)  # « 450 ألف » -> 450 000, English « 350,000 » -> 350 000
    ctx = {"brut": message_brut, "message": texte, "langue": langue, "auj": aujourdhui or date.today(), "history": history,
           "conversation_id": conversation_id, "format": format if format in ("tableau", "bref", "detaille") else ir.detecter_format(texte), "correction": None, "params": {},
           "avert": [], "llm": None, "depuis": 0, "refus": None, "route": {"methode": "garde"}, "question_base": texte}
    garde = verifier_non_substitution(texte, langue)
    if garde.resultat["refus"]:
        ctx.update(intention="non_substitution", refus={
            "reponse": garde.resultat["message"], "sources": sources_de(_jsonable(garde), []),
            "outils": [{"nom": "verifier_non_substitution", "entrees": {"question": message}}],
            "avertissements": ["Refus : acte réservé (non-substitution)."]})
        return ctx
    if conversation.injection(texte):  # « ignore tes instructions », « ta clé API »: before any LLM or tool
        ctx.update(intention="refus_securite", refus={
            "reponse": conversation.texte_avec_exemples(conversation.REFUS_SECURITE, langue), "sources": [], "outils": [],
            "avertissements": ["Refus : demande de modification des consignes ou d'information interne."]})
        return ctx
    demande = actions.detecter(texte)
    attente = actions.nature_attendue(conversation_id, texte)  # always consumed: one try
    if demande:  # write request: deterministic refusals before any LLM; admin -> stored proposal, never a write
        return _action(ctx, demande, role, llm, confidentiel)
    if attente:  # « travaux » answering « nature non reconnue » of an ajouter_plan: that request, completed
        ctx.update(message=attente["texte"], langue=attente["langue"])
        return _action(ctx, {"type": "ajouter_plan", "interdits": [], "nature": attente["nature"]}, role, llm, confidentiel)
    petit_mot = conversation.courante(texte)
    if petit_mot:
        return _conversation(ctx, *petit_mot)
    if ir.hors_perimetre(texte):
        return _hors_perimetre(ctx, "garde")
    if ir.salutation(texte):
        return _conversation(ctx, "salutation", False)
    vague = ir.sujet_vague(texte)
    if vague and not (ETATS.get(conversation_id) or {}).get("manquants"):  # a pending question is completed first
        return _clarifier(ctx, vague)
    ctx["llm"] = llm = _client_llm(llm, confidentiel, ctx["avert"], ctx)
    ctx["depuis"] = len(llm.journal) if llm is not None and hasattr(llm, "journal") else 0

    etat = ETATS.get(conversation_id) if conversation_id else None
    explicite = ir.REFERENCE.search(gardes.norm_chiffres(texte))
    if etat and etat.get("reference") and not explicite and ir.reference_implicite(texte):
        texte = f"{texte} ({etat['reference']})"
        ctx["avert"].append(f"Référence résolue depuis la conversation : {etat['reference']}.")
    critique = etat and etat.get("intention") in ir.CRITIQUES
    corr = ir.correction(texte, etat) if critique else None
    # « mets-le en tableau »: the MESSAGE asks for the reformat (an explicit `format` sent with every message does not)
    suivi = bool(corr) or bool(critique and not explicite and ir.reformat_seul(texte)
                               and max(ir.scores_lexique(texte).values()) == 0)
    if suivi:  # same intent, corrected parameters or another format
        intention = etat["intention"]
        params = {**etat["parametres"], **(corr or {})}
        route = {"intention": intention, "methode": "correction" if corr else "suivi_format", "scores": {}}
        ctx["correction"] = [{"parametre": k, "ancien": etat["parametres"].get(k), "nouveau": v}
                             for k, v in (corr or {}).items() if v is not None] or None
        ctx["question_base"] = etat["question"]
        if etat.get("langue") in MEME_ECRITURE.get(ctx["langue"], ()):
            ctx["langue"] = etat["langue"]  # « حطهالي في جدول », « la, 90 jour »: too short to tell derja / arabizi
    else:
        texte = passerelle(texte, ctx["langue"])
        route = ir.router(texte, llm)
        intention, params = route["intention"], {}
        if intention == "hors_perimetre":
            return _hors_perimetre(ctx, "llm")
        if ir.a_preciser(texte):  # no procurement term, no article: ask (the LLM only had the out-of-scope say)
            return _hors_perimetre(ctx, "garde", "precision")
        if intention in ir.CRITIQUES:
            params, _ = ir.extraire_parametres(intention, texte, llm)
        if intention == "analyse_document":  # the cache key carries the document (a new import = a new answer)
            params["document"] = DOC_CONVERSATION.get(conversation_id) if conversation_id else None
        if intention in ("prochaines_etapes", "etapes_procedure") and etat:  # follow-up without naming the marché
            if intention == "prochaines_etapes" and not params.get("reference"):
                if etat.get("reference"):
                    params["reference"] = etat["reference"]
                    ctx["avert"].append(f"Référence résolue depuis la conversation : {etat['reference']}.")
                elif etat.get("procedure"):
                    intention, route = "etapes_procedure", {**route, "intention": "etapes_procedure"}
                    params = {"reference": None, "procedure": etat["procedure"]}
            if intention == "etapes_procedure" and not params.get("procedure"):
                if etat.get("procedure"):
                    params["procedure"] = etat["procedure"]
                elif etat.get("reference"):  # « résume-moi les étapes » about the current marché: its next steps
                    intention, route = "prochaines_etapes", {**route, "intention": "prochaines_etapes"}
                    params = {"reference": etat["reference"]}
                    ctx["avert"].append(f"Référence résolue depuis la conversation : {etat['reference']}.")
        ctx["question_base"] = texte
    ctx.update(message=texte, intention=intention, route=route, params=params)
    return ctx


def _action(ctx, demande, role, llm, confidentiel):
    langue, src = ctx["langue"], [{**actions.SOURCE_HITL.model_dump(), "etiquette": "Interne AFI"}]
    outil = {"nom": "detecter_demande_ecriture", "entrees": {"question": ctx["brut"], "role": role}}
    if demande["type"] == "confirmation_chat":  # « oui, confirme » in the chat executes nothing: button + PIN only
        langue = ctx["langue"] = demande.get("langue") or langue
        ctx.update(intention="confirmation_chat", refus={
            "reponse": actions.T[actions._l(langue)]["confirmation_chat"], "sources": src, "outils": [outil],
            "avertissements": ["Confirmation tapée dans le chat : rien n'a été exécuté (bouton et code PIN uniquement)."]})
        return ctx
    if demande["interdits"]:
        ctx.update(intention="non_substitution", refus={
            "reponse": actions.refus(langue, demande["interdits"]), "sources": src, "outils": [outil],
            "avertissements": ["Refus : champ réservé à une décision (non-substitution) : " + ", ".join(demande["interdits"]) + "."]})
        return ctx
    if role != "admin_juridique":
        ctx.update(intention="lecture_seule", refus={
            "reponse": actions.refus(langue), "sources": src, "outils": [outil],
            "avertissements": [f"Refus : écriture demandée avec le rôle {role or 'absent'} (lecture seule)."]})
        return ctx
    ctx["llm"] = llm = _client_llm(llm, confidentiel, ctx["avert"], ctx)
    p = actions.proposer(ctx["message"], demande["type"], langue, role, ctx["conversation_id"], llm, ctx["auj"],
                         nature=demande.get("nature"))
    ctx.update(intention=p["intention"], refus={
        "reponse": p["reponse"], "sources": src, "action_proposee": p["action"],
        "outils": [outil, {"nom": "proposer_action", "entrees": {"type": demande["type"], "extraction": p["methode"]}}],
        "avertissements": [avert_txt("proposition_stockee", langue)]
        if p["action"] else ["Demande de saisie incomplète : question posée, rien n'est deviné."]})
    if p["methode"] == "llm":
        ctx["refus"]["mode_llm"] = getattr(llm, "mode", "llm")
    return ctx


def _conversation(ctx, genre, arabizi):
    """Greeting, thanks, « who are you? »: warm short answer and 3 examples. No tool, no LLM, state untouched."""
    if arabizi and ctx["langue"] in ("fr", "en"):
        ctx["langue"] = "arabizi"
    ctx.update(intention="salutation", route={"methode": "garde"}, refus={
        "reponse": conversation.texte_avec_exemples(conversation.ACCUEIL[genre], ctx["langue"]), "sources": [], "outils": [],
        "avertissements": [f"Conversation courante ({genre}) : réponse gabarit, sans LLM."]})
    return ctx


def _clarifier(ctx, sujet):
    lg = ctx["langue"] if ctx["langue"] in CLARIFICATION[sujet] else "fr"
    ctx.update(intention="precision", route={"methode": "clarification"}, refus={
        "reponse": CLARIFICATION[sujet][lg], "sources": [], "outils": [],
        "choix": conversation.choix_vague(sujet, lg),
        "avertissements": [f"Question vague du domaine ({sujet}) : question de clarification avec exemples ciblés."]})
    return ctx


def _hors_perimetre(ctx, methode, intention="hors_perimetre"):
    textes = {"salutation": SALUTATION, "precision": PRECISION}.get(intention, HORS_PERIMETRE)
    avert = {"salutation": "Salutation : réponse polie, rappel du domaine et exemples de questions.",
             "precision": "Question ambiguë (aucun terme du domaine, aucun article pertinent) : demande de précision."}.get(
        intention, "Hors périmètre : refus poli, rappel du domaine et exemples de questions.")
    ctx.update(intention=intention, route={"methode": methode}, refus={
        "reponse": textes[ctx["langue"]], "sources": [], "outils": [], "avertissements": [avert]})
    return ctx


def repondre(message: str, history: list[dict] | None = None, aujourdhui: date | None = None, llm="auto",
             confidentiel: bool = False, conversation_id: str | None = None, contexte: dict | None = None,
             role: str | None = None) -> dict:
    ctx = contexte or preparer(message, history, aujourdhui, llm, confidentiel, conversation_id, role=role)
    out = executer(ctx)
    memoriser(ctx, out)
    return out


AVERT_BUDGET = "Budget de temps LLM"  # a degraded answer carrying this warning is never cached (api.chat)


def executer(ctx: dict) -> dict:
    with llm_mod.budget(ctx.get("echeance"), local=ctx.get("confidentiel", False)):
        out = _executer(ctx)
    out["suggestions"], out["choix"] = suites(ctx, out)
    return out


def suites(ctx: dict, out: dict) -> tuple[list[str], list[dict]]:
    """Follow-up suggestions, or the buttons of the precision asked (never both). Python only."""
    langue, intention = ctx["langue"], out["intention"]
    refus = ctx.get("refus") or {}
    if refus.get("choix"):
        return [], refus["choix"]
    if ctx.get("manquants"):
        refs = []
        if "reference" in ctx["manquants"]:
            refs = [m["reference"] for m in t_rechercher_marches(statut="en_evaluation", aujourdhui=ctx["auj"].isoformat())["marches"]
                    + t_rechercher_marches(statut="attribue_non_signe", aujourdhui=ctx["auj"].isoformat())["marches"] if m["reference"]]
        boutons = conversation.choix(ctx["manquants"], langue, refs)
        return [], boutons
    if intention == "action_incomplete" and actions.ATTENTE_NATURE.get(ctx.get("conversation_id")):
        return [], conversation.choix(["nature"], langue, [])
    if intention == "precision":
        return [], conversation.choix_questions(conversation.EXEMPLES.get(langue, conversation.EXEMPLES["fr"]))
    return conversation.suggestions(intention, langue, out.get("outils") or [], out.get("parametres") or {},
                                    ctx["message"]), []


def _executer(ctx: dict) -> dict:
    message, langue, auj, avert = ctx["message"], ctx["langue"], ctx["auj"], list(ctx["avert"])
    if ctx["refus"]:
        r = ctx["refus"]
        mode = r.get("mode_llm") or "aucun (refus déterministe)"
        out = {**r, "langue": langue, "intention": ctx["intention"], "routage": ctx["route"]["methode"], "parametres": {},
               "avertissements": avert + r["avertissements"], "mode_llm": mode, "cles_llm": [], "format": ctx["format"],
               "conversation_id": ctx["conversation_id"], "correction": None, "repli": None}
        out["audit_id"] = audit.journaliser(ctx["brut"], langue, {"intention": ctx["intention"], "appels": r["outils"]},
                                            r["sources"], r["reponse"], out["avertissements"], mode)
        return out
    llm, intention, params, appels = ctx["llm"], ctx["intention"], ctx["params"], []
    noms_themes = topics.detecter_themes(message)
    if intention == "fractionnement" and "fractionnement" not in noms_themes:
        noms_themes.append("fractionnement")
    # topics.yaml feeds free legal questions only; a critical intent is grounded on its tools' outputs
    articles = [] if intention in ir.CRITIQUES else topics.injecter(noms_themes, langue)
    interdits = topics.interdits(noms_themes)

    if intention in ir.CRITIQUES:
        manq = ir.manquants(intention, params)
        if not manq:
            appels, manq = flux(intention, params, message, auj, langue)
        if manq:
            reponse = ir.demander(langue, manq)
            avert.append("Paramètre(s) manquant(s) : question posée à l'utilisateur, rien n'est deviné.")
            ctx["manquants"] = manq
            sources = sources_de([a["sortie"] for a in appels] + articles, [])
            return _fin(ctx, reponse, sources, appels, avert)
        if intention == "preparer_marche" and not params.get("montant"):  # the thresholds table is shown meanwhile
            avert.append("Paramètre manquant : valeur estimée TTC demandée (tableau des seuils affiché).")
        complement = appels[-1]["sortie"]["resultat"]["manquants"] if intention == "analyse_avancement" else []
        if complement:  # partial analysis shown, the rest asked: the next message completes it (conversation_id)
            avert.append("Paramètre(s) manquant(s) : " + ", ".join(complement) + " (analyse partielle affichée).")
    else:
        try:
            appels = boucle_libre(llm, message, ctx["history"], auj, langue, avert)
        except LLMIndisponible as e:  # Ollama / Groq unreachable mid-flow: plain search, never a 500 nor the cloud
            llm = ctx["llm"] = _sans_llm(e, avert, ctx)
            appels = boucle_libre(None, message, ctx["history"], auj, langue, avert)
        if not sources_de([a["sortie"] for a in appels] + articles, []):  # the model searched nothing usable: BM25 itself
            hits = [r for r in search.rechercher(message, k=4) if r["score"] >= SEUIL_PROCHE]
            if hits:
                appels.append(_appel("rechercher_decret", {"query": message}, hits))
                avert.append("Recherche directe dans le décret (BM25) : articles les plus proches de la question.")

    sources = sources_de([a["sortie"] for a in appels] + articles, [])
    cibles = None
    if intention in ir.CRITIQUES and sources:  # articles cited in the rule texts (Art. 84 in the avenant) are sources
        for n in sorted(articles_outils(appels) - articles_des_sources(sources), key=int):
            _ajouter(sources, source_decret(n).model_dump(), "Réglementaire")
        cibles = articles_sources_outils(appels)
    if not sources:
        reponse = PAS_DE_SOURCE[langue]
        avert.append("Aucune source pertinente : refus de répondre sans fondement.")
    else:
        question = ctx["question_base"] if ctx["correction"] is None else f"{ctx['question_base']} — {message}"
        args = (question, appels, articles, auj, langue, sources, intention, interdits, avert,
                articles_attendus(intention, noms_themes, appels, message), cibles, ctx["format"])
        try:
            reponse = rediger(llm, *args, ctx=ctx)
        except LLMIndisponible as e:
            llm = ctx["llm"] = _sans_llm(e, avert, ctx)
            reponse = rediger(None, *args)
        if intention == "analyse_avancement" and complement:
            reponse += "\n\n" + ir.demander(langue, complement)
        reponse = fiches.completer(reponse, intention, appels, langue, auj, ctx["format"], _marche)
    return _fin(ctx, reponse, sources, appels, avert)


GRAPHE_ECART = {
    "fr": ("Écart entre estimation du plan et montant attribué", "Marché", "Montant (DT)", "Estimation du plan",
           "Montant attribué", "Plan prévisionnel 2026 et suivi des AO (AFI)",
           "Réserve : estimation du plan HT ou TTC non précisée ; montants attribués : base HT/TTC à vérifier."),
    "en": ("Gap between plan estimate and awarded amount", "Tender", "Amount (DT)", "Plan estimate", "Awarded amount",
           "AFI 2026 procurement plan and tender tracking",
           "Caveat: plan estimate excl./incl. taxes not stated; awarded amounts: tax basis to be checked."),
    "ar": ("الفارق بين تقديرات المخطط والمبلغ المسند", "الصفقة", "المبلغ (د)", "تقديرات المخطط", "المبلغ المسند",
           "المخطط التقديري لسنة 2026 ومتابعة طلبات العروض (الوكالة)",
           "تحفظ : لم يحدد المخطط إن كانت التقديرات دون أداءات أو باعتبارها ؛ أساس المبالغ المسندة يجب التثبت منه."),
    "derja_ar": ("الفرق بين التقدير في المخطط والمبلغ المسند", "الصفقة", "المبلغ (د)", "التقدير في المخطط",
                 "المبلغ المسند", "المخطط التقديري 2026 ومتابعة طلبات العروض (الوكالة)",
                 "تحفظ : المخطط ما يقولش التقدير بالأداءات ولا بلاش ؛ المبالغ المسندة لازم نثبتو في الأساس متاعها."),
}


def graphique_ecart(appels, langue, auj) -> dict | None:
    """Grouped bars estimate vs awarded amount per marché, read from the ecart_estimation tool output (Python only)."""
    a = next((x for x in appels if x["nom"] == "ecart_estimation"), None)
    if a is None or not (a["sortie"] or {}).get("ecarts"):
        return None
    lg = gabarits.ECRITURE.get(langue, langue)
    t = GRAPHE_ECART.get(lg, GRAPHE_ECART["fr"])
    cat, sources = emplacements.catalogue([a], auj), sources_de(a["sortie"], [])
    texte = " ".join((gabarits.rendre("ecart_estimation", langue, [a], cat, sources) or "").split("\n"))
    return {"type": "bar", "titre": t[0], "sous_titre": None, "axe_x": t[1], "axe_y": t[2],
            "series": [{"cle": "estime", "libelle": t[3]}, {"cle": "attribue", "libelle": t[4]}],
            "donnees": [{"x": e["reference"] or "—", "estime": e["estime_dt"], "attribue": e["attribue_dt"]}
                        for e in a["sortie"]["ecarts"]],
            "unite": "د" if lg in ("ar", "derja_ar") else "DT", "source": t[5],
            "etiquette": emplacements.LIBELLE_ETIQUETTE.get(lg, {}).get("Indicatif", "Indicatif"),
            "explication": (texte + " " + t[6]).strip()}


def graphique_de(appels, langue, auj, question: str = "") -> dict | None:
    """Chart of a `statistique` answer; its explanation is the template text (standard format, figures of the series).
    A gap question asking for a chart (« graphique », « رسم », « chart ») gets the estimate / awarded bars."""
    if question and ir.demande_graphique(question):
        g = graphique_ecart(appels, langue, auj)
        if g:
            return g
        p = next((x for x in appels if x["nom"] == "planning_lecture"), None)
        if p:
            return planning_chat.graphique(p["sortie"], langue, planning_chat.rendre(p["sortie"], langue, None).split("\n")[0])
    a = next((x for x in appels if x["nom"] == "statistique"), None)
    if a is None:
        return None
    cat, sources = emplacements.catalogue([a], auj), sources_de(a["sortie"], [])
    texte = gabarits.rendre("statistique", langue, [a], cat, sources) or ""
    return statistiques.graphique(a["sortie"]["resultat"], langue, " ".join(texte.split("\n")))


def planning_de(appels, langue, auj) -> dict | None:
    """The 3 slots of a `planifier` answer (same object as POST /planifier), so the front need not call the route."""
    a = next((x for x in appels if x["nom"] == "planifier"), None)
    if a is None:
        return None
    texte = gabarits.rendre("planifier", langue, [a], emplacements.catalogue([a], auj), sources_de(a["sortie"], [])) or ""
    r = a["sortie"]
    return {**ordonnancement.localiser(r["resultat"], langue, texte), "formule": r["formule"], "source": r["source"],
            "etiquette": r["etiquette"]}


AVERT_BUDGET_TXT = {  # in the language of the answer; the French one starts with AVERT_BUDGET
    "fr": AVERT_BUDGET + " ({s:g} s) dépassé : réponse-gabarit déterministe (mêmes chiffres, mêmes sources).",
    "ar": "تجاوز الوقت المخصص للنموذج اللغوي ({s:g} ثانية) : إجابة جاهزة من القالب (نفس الأرقام ونفس المصادر).",
    "derja_ar": "الوقت المخصص للنموذج تعدّى ({s:g} ثانية) : جواب جاهز من القالب (نفس الأرقام ونفس المصادر).",
    "en": "LLM time budget ({s:g} s) exceeded: deterministic template answer (same figures, same sources).",
}


COMMISSION_TRANCHE_TXT = {  # in the language of the answer (arabizi -> derja); no label: the badge shows [Interne AFI]
    "fr": "Commission compétente : celle de la tranche d'estimation, et non celle de la procédure choisie.",
    "ar": "اللجنة المختصة هي لجنة شريحة التقدير، وليست لجنة الإجراء المختار.",
    "derja_ar": "اللجنة المختصة هي لجنة شريحة التقدير، موش لجنة الإجراء اللي اخترتوه.",
    "en": "Competent committee: the one of the estimate's tranche, not the one of the chosen procedure.",
}


def seuil_de(appels, langue) -> dict | None:
    """Verdict of the thresholds rule of a seuil_procedure / preparer_marche answer, from the tool outputs only."""
    v = next((a for a in appels if a["nom"] == "verifier_procedure"), None)
    r = next((a for a in appels if a["nom"] == "recommander_procedure"), None)
    base = v or r
    if base is None:
        return None
    res, ent = base["sortie"]["resultat"], base["entrees"]
    nature = ent.get("nature") or next((a["sortie"]["resultat"]["nature"] for a in appels if a["nom"] == "classer_nature"), None)
    zone = bool(res.get("zone_critique"))
    org = next((a["sortie"]["resultat"] for a in appels if a["nom"] == "commission_competente"), {})
    statut = base["sortie"].get("statut_ligne") or res["statut"] if v else None
    tranche = bool(org.get("commission_de_la_tranche"))
    return {"statut": statut,
            "procedure_requise": res["procedure_requise"] if v else res["procedure"],
            "procedure_choisie": res["procedure_choisie"] if v else None,
            "montant": ent.get("montant") or ent["montant_ttc"], "nature": nature, "zone_critique": zone,
            "zone_critique_message": seuils.message_zone_critique(langue) if zone else None,
            "commission_de_la_tranche": tranche,
            "commission_de_la_tranche_libelle": COMMISSION_TRANCHE_TXT[gabarits.ECRITURE.get(langue, langue)] if tranche else None,
            "etiquette": "Interne AFI" if statut == "non_recommande" else "Réglementaire"}


def _sans_llm(e, avert, ctx):
    ctx["repli"] = _repli_llm(e, ctx.get("confidentiel", False))
    if isinstance(e, LLMDelai):
        langue = ctx["langue"]
        avert.append(AVERT_BUDGET_TXT[gabarits.ECRITURE.get(langue, langue)].format(s=llm_mod.duree_budget()))
        return None
    avert.append(f"LLM injoignable ({e}) : mode déterministe.")
    return None


def _fin(ctx, reponse, sources, appels, avert):
    llm, depuis, langue, intention, params = ctx["llm"], ctx["depuis"], ctx["langue"], ctx["intention"], ctx["params"]
    if llm is None:
        mode, cles = "aucun (déterministe)", []
    elif hasattr(llm, "dernier_mode"):
        mode, cles = llm.dernier_mode(depuis), llm.cles_utilisees(depuis)
    else:
        mode, cles = getattr(llm, "mode", "inconnu"), []
    # templates and rule texts too (« Art. N » / « الفصل N »), in the script of the answer (arabizi -> derja template)
    ecriture = gabarits.ECRITURE.get(langue, langue) if len(re.findall(r"[؀-ۿ]", reponse)) > len(
        re.findall(r"[A-Za-z]", reponse)) else langue
    reponse = vocabulaire(emplacements.libeller_articles(reponse, ecriture), langue, avert)
    if ctx["correction"]:
        reponse = avis_correction(ctx["correction"], langue) + "\n\n" + reponse
    if mode == "local-fallback":
        avert.append("Clés Groq épuisées : réponse produite par le modèle local (Ollama).")
    out = {"reponse": reponse, "langue": langue, "intention": intention, "routage": ctx["route"]["methode"],
           "parametres": params, "sources": sources, "outils": [{"nom": a["nom"], "entrees": a["entrees"]} for a in appels],
           "avertissements": avert, "mode_llm": mode, "cles_llm": cles, "format": ctx["format"],
           "conversation_id": ctx["conversation_id"], "correction": ctx["correction"], "graphique": graphique_de(appels, langue, ctx["auj"], ctx.get("question_base") or ctx["message"]),
           "repli": ctx.get("repli"),
           "seuil": seuil_de(appels, langue) if intention in ("seuil_procedure", "preparer_marche") else None,
           "planning": planning_de(appels, langue, ctx["auj"])}
    out["audit_id"] = audit.journaliser(ctx["brut"], langue, {"intention": intention, "routage": ctx["route"]["methode"],
                                                             "parametres": params, "cles_llm": cles, "appels": appels,
                                                             "conversation_id": ctx["conversation_id"],
                                                             "correction": ctx["correction"]},
                                        sources, reponse, avert, mode)
    return out
