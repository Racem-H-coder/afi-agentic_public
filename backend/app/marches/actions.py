"""Admin write actions with human confirmation (Human-in-the-Loop), within non-substitution.

chat: write request detected by lexicon (before the LLM) -> forbidden field (decision, holder, awarded amount,
signature, offer compliance, elimination) = non-substitution refusal, even for admin -> role other than
admin_juridique = read-only refusal -> admin: fields extracted (LLM JSON confirmed by Python, regex otherwise),
nature / procedure by the rules, controls by the rule engine, PROPOSAL stored server side (table actions_proposees).
Nothing is written until POST /admin/executer-action (X-Role + X-Admin-Pin). Writes go to separate tables
(saisies_marches, corrections_marches, offres), never into the Excel rows; applied as an overlay when reading
(ingest_excel.charger), kept on re-ingestion, each reversible (/admin/revenir).
"""
import json
import re
import sqlite3
import uuid
from datetime import date, datetime, timedelta

from app.marches import audit, emplacements, gabarits, gardes, textes
from app.marches import intent_router as ir
from app.marches.ingest_excel import db_path
from app.marches.legal.search import normaliser
from app.marches.models import Source
from app.marches.rules import seuils

SOURCE_SAISIE = "saisie assistant"
BADGE = "saisie assistant, à valider"
DUREE = timedelta(minutes=30)  # a proposal not confirmed within 30 min expires
INTENTIONS = {"action_proposee", "action_incomplete", "lecture_seule", "confirmation_chat"}  # never cached (a proposal is unique)
SOURCE_HITL = Source(texte="CDC AFI — Agent IA marchés publics", article="BF18 / XI.1 (non-substitution, validation humaine)")

# Whitelist. marché: objet, nature, planned procedure, estimated amount, planned dates, observations.
CHAMPS_MARCHE = ("objet", "nature", "procedure_prevue", "montant_estime", "ttc", "date_publication_prevue",
                 "date_limite_prevue", "date_ouverture_prevue", "observations")
CHAMPS_OFFRE = ("reference", "soumissionnaire", "montant", "date_depot")

# ---------------------------------------------------------------- lexicon (normalised text: lowercase, no accents)
# A write request is an IMPERATIVE: the verb opens the message, after an optional polite prefix (« give me an update
# on… », « le marché modifié par avenant… », « زيد فسرلي » are not write requests).
POLI = (r"^(?:(?:s'il te plait|s'il vous plait|stp|svp|merci de|merci d'|peux-tu|pouvez-vous|tu peux|veuillez|je veux|"
        r"je voudrais|il faut|please|can you|could you|kindly|i want to|من فضلك|رجاء|يرجى|الرجاء|يعيشك|عيشك|brabi|"
        r"3aychek|aychek)\s*[,:]?\s*)*")
VERBES_AJOUT = (r"ajout\w*|enregistr\w*|cree[rz]?|creez|saisir|saisissez|insere[rz]?|(?:add|create|record|register|enter|"
                r"insert|sajel|sajjel|sajjal|sajelli|اضف|اضيف|سجل|نسجل|سجللي|ادرج|اضافه|تسجيل)(?!\w)")
VERBES_MODIF = (r"modifi\w*|chang\w*|corrig\w*|mets a jour|mettre a jour|met a jour|remplac\w*|actualis\w*|(?:update|modify|"
                r"edit|correct|baddel|badel|bedel|baddelli|sala7|salla7|عدل|بدل|بدللي|صحح|صلح|حين|تعديل|تغيير|تحيين|غير)(?!\w)")
# « زيد » adds to the plan only when the plan (or « مشروع … للمخطط ») follows at once: « زيد فسرلي » stays a question
ZIDE_PLAN = (r"(?:زيد|زيدلي|زيدنا)(?!\w)\s+(?:لي\s+)?(?:(?:للمخطط|(?:في|علي|الي)\s+المخطط)(?!\w)"
             r"|(?:ال)?مشروع(?!\w).*(?:للمخطط|(?:في|علي|الي)\s+المخطط))")
# only to catch a forbidden field (« marque le marché comme signé », « set the status to awarded »)
VERBES_ETAT = r"marque\w*|declare\w*|indique\w*|passe le statut|mets le statut|(?:set|mark|flag|اعتبر)(?!\w)"
QUESTION = re.compile(r"\b(?:comment|pourquoi|qui|quand|quel|quelle|quels|quelles|est-ce|faut-il|how|why|who|when|what|"
                      r"which|kifech|3lech|chkoun|waqtech|chnowa|chnoua)\b|(?:^|\s)(?:كيف|كيفاش|علاش|شكون|متى|وقتاش|"
                      r"ما هو|ما هي|ماهي|شنو|شنوه|شنية|هل)(?:\s|$)")
MOT_MARCHE = r"\bmarche|\btender|\bcontract\b|\bprocurement\b|صفق"
MOT_OFFRE = r"\boffre|\bsoumission|\boffer|\bbid\b|\bbids\b|\b3ardh|عرض|عروض"
MOT_PLAN = r"\bplan\b|مخطط|المخطط"
INTERDITS = {  # field -> normalised forms; most specific first, each match is removed before the next test
    "montant_attribue": r"montant attribue|awarded amount|contract amount|مبلغ الاسناد|المبلغ المسند",
    "titulaire": r"titulaire|attributaire|adjudicataire|contractor|awardee|winner|successful bidder|صاحب الصفق|نائل",
    "signature": r"signature|tsayna|msayn|تاريخ الامضاء",
    "conformite": r"conform|compliant|complian|مطابق",
    "elimination": r"elimin|ecart|rejet|disqualif|reject|اقصاء|مقصي|استبعاد|مستبعد",
    "statut": r"attribu|\bsigne|approuv|infructu|award|\bsigned\b|approved|unsuccessful|مسند|اسناد|اسند|ممضا|ممضي|"
              r"امضاء|مصادق|غير مثمر",
}
# « oui, confirme » typed in the chat: never an execution (only the button + PIN confirm), whatever the role
CONFIRME = re.compile(r"(?:(?:oui|yes|ey|eyy|aywa|ouais|ok|okay|d accord|vas y|go|نعم|ايه|اي|ايوا|اجل|تمام)\s+)*"
                      r"(?:confirm\w*|valide\w*|akked\w*|akid\w*|akkid\w*|اكد\w*|تاكيد\w*|وافق\w*)"
                      r"(?:\s+(?:le|la|l|ca|cela|it|this|that|ذلك|هذا|هذه))*")
REF = re.compile(r"(?<![\d/])\b(\d{2}/20\d{2}|SA-\d+)\b", re.I)  # never the end of a date 15/12/2026


def champs_interdits(q: str) -> list[str]:
    out = []
    for champ, motif in INTERDITS.items():
        if re.search(motif, q):
            out.append(champ)
            q = re.sub(motif, " ", q)
    return out


def detecter(texte: str) -> dict | None:
    """-> {ecriture, interdits: [...], type} for a write REQUEST (not a question about one), else None."""
    q = normaliser(texte)
    nu = re.sub(r"[^\w\s]", " ", q).strip()
    if CONFIRME.fullmatch(nu):  # two words are too few to detect the language: « yes », « confirm », « akked » settle it
        return {"interdits": [], "type": "confirmation_chat", "langue": "en" if re.search(r"\b(?:yes|confirm|okay)\b", nu)
                else "arabizi" if re.search(r"\b(?:eyy?|aywa|akk?ed\w*|akk?id\w*)\b", nu) else None}
    if QUESTION.search(q):
        return None
    ajout, modif = re.match(POLI + f"(?:{VERBES_AJOUT}|{ZIDE_PLAN})", q), re.match(POLI + f"(?:{VERBES_MODIF})", q)
    if not (ajout or modif or re.match(POLI + f"(?:{VERBES_ETAT})", q)):
        return None
    if ajout and re.search(MOT_PLAN, q.split(":")[0]):  # « ajoute au plan le projet « … », 450 000 DT »
        interdits = champs_interdits(q)
        return {"interdits": interdits, "type": None if interdits else "ajouter_plan"}
    objet = re.search(MOT_MARCHE, q) or re.search(MOT_OFFRE, q) or REF.search(texte)
    if not objet:
        return None
    interdits = champs_interdits(q)
    if interdits:
        return {"interdits": interdits, "type": None}
    if not (ajout or modif):
        return None
    ref = (REF.search(gardes.norm_chiffres(texte)) or [None, None])[1]
    if ajout and re.search(MOT_OFFRE, q.split(":")[0]):  # « …observation : relance du soumissionnaire » is not an offer
        type_ = "ajouter_offre"
    elif modif or (ref and re.search(r"observ|remarq|\bnote|comment|ملاحظ|\bdate|montant|amount|مبلغ|تاريخ", q.split(":")[0])
                   and marche_existant(ref)):  # « ajoute une observation au marché 11/2026 : … »
        type_ = "modifier_marche"
    else:
        type_ = "ajouter_marche"
    return {"interdits": [], "type": type_}


# ---------------------------------------------------------------- texts (fr / ar / derja / en; arabizi -> derja)
LIB = {
    "fr": {"objet": "objet", "nature": "nature", "procedure_prevue": "procédure prévue", "montant_estime": "montant estimé",
           "ttc": "base", "date_publication_prevue": "publication prévue", "date_limite_prevue": "date limite prévue",
           "date_ouverture_prevue": "ouverture prévue", "observations": "observations", "reference": "marché",
           "soumissionnaire": "soumissionnaire", "montant": "montant de l'offre", "date_depot": "date de dépôt",
           "statut": "le statut de décision (attribué, signé, approuvé, infructueux)", "titulaire": "le titulaire",
           "montant_attribue": "le montant attribué", "signature": "la date de signature",
           "conformite": "la conformité d'une offre", "elimination": "l'élimination d'une offre",
           "ttc_oui": "TTC", "ttc_non": "HT", "ajouter_marche": "ajouter le marché", "modifier_marche": "modifier le marché",
           "ajouter_offre": "enregistrer l'offre", "vide": "(vide)"},
    "ar": {"objet": "الموضوع", "nature": "الطبيعة", "procedure_prevue": "طريقة الإبرام المبرمجة",
           "montant_estime": "الكلفة التقديرية", "ttc": "الأساس", "date_publication_prevue": "تاريخ النشر المبرمج",
           "date_limite_prevue": "آخر أجل مبرمج لقبول العروض", "date_ouverture_prevue": "تاريخ فتح العروض المبرمج",
           "observations": "الملاحظات", "reference": "الصفقة", "soumissionnaire": "العارض", "montant": "مبلغ العرض",
           "date_depot": "تاريخ الإيداع", "statut": "حالة القرار (إسناد، إمضاء، مصادقة، عدم الجدوى)",
           "titulaire": "صاحب الصفقة", "montant_attribue": "مبلغ الإسناد", "signature": "تاريخ الإمضاء",
           "conformite": "مطابقة عرض", "elimination": "إقصاء عرض", "ttc_oui": "باعتبار جميع الأداءات",
           "ttc_non": "دون اعتبار الأداءات", "ajouter_marche": "إضافة الصفقة", "modifier_marche": "تعديل الصفقة",
           "ajouter_offre": "تسجيل العرض", "vide": "(فارغ)"},
    "derja_ar": {"objet": "الموضوع", "nature": "الطبيعة", "procedure_prevue": "الإجراء المبرمج",
                 "montant_estime": "المبلغ التقديري", "ttc": "الأساس", "date_publication_prevue": "تاريخ النشر المبرمج",
                 "date_limite_prevue": "آخر أجل المبرمج", "date_ouverture_prevue": "تاريخ فتح العروض المبرمج",
                 "observations": "الملاحظات", "reference": "الصفقة", "soumissionnaire": "العارض", "montant": "مبلغ العرض",
                 "date_depot": "تاريخ الإيداع", "statut": "حالة القرار (مسندة، ممضية، مصادق عليها، غير مثمرة)",
                 "titulaire": "صاحب الصفقة", "montant_attribue": "مبلغ الإسناد", "signature": "تاريخ الإمضاء",
                 "conformite": "مطابقة عرض", "elimination": "إقصاء عرض", "ttc_oui": "بالأداءات",
                 "ttc_non": "من غير أداءات", "ajouter_marche": "نزيد الصفقة", "modifier_marche": "نبدّل في الصفقة",
                 "ajouter_offre": "نسجّل العرض", "vide": "(فارغ)"},
    "en": {"objet": "subject", "nature": "nature", "procedure_prevue": "planned procedure", "montant_estime": "estimated amount",
           "ttc": "basis", "date_publication_prevue": "planned publication", "date_limite_prevue": "planned deadline",
           "date_ouverture_prevue": "planned bid opening", "observations": "observations", "reference": "tender",
           "soumissionnaire": "bidder", "montant": "bid amount", "date_depot": "submission date",
           "statut": "the decision status (awarded, signed, approved, unsuccessful)", "titulaire": "the contractor",
           "montant_attribue": "the awarded amount", "signature": "the signature date",
           "conformite": "the compliance of a bid", "elimination": "the elimination of a bid", "ttc_oui": "incl. taxes",
           "ttc_non": "excl. taxes", "ajouter_marche": "add the tender", "modifier_marche": "update the tender",
           "ajouter_offre": "record the bid", "vide": "(empty)"},
}
T = {
    "fr": {
        "lecture_seule": "Je ne peux pas modifier les données : votre rôle est en lecture seule. Seul le rôle « admin juridique » "
                         "peut demander une saisie, et elle reste une proposition tant qu'un administrateur ne l'a pas "
                         "confirmée avec son code PIN.",
        "interdit": "Je ne peux pas saisir {champs} : c'est une décision réservée aux personnes et organes habilités "
                    "(commissions, autorité d'approbation, signataires), même en rôle administrateur ; elle vient du suivi "
                    "officiel. Je peux en revanche proposer de saisir l'objet, la nature, la procédure prévue, le montant "
                    "estimé, les dates prévues ou les observations d'un marché, ou d'enregistrer une offre reçue "
                    "(soumissionnaire, montant, date de dépôt).",
        "proposition": "Proposition de saisie, rien n'est encore enregistré : {titre}.",
        "controles": "Contrôles du moteur de règles :",
        "aucun_controle": "Contrôles du moteur de règles : aucune remarque.",
        "a_confirmer": "Pour l'enregistrer, un administrateur doit la confirmer (bouton « Confirmer » et code PIN) avant le "
                       "{expire}. Elle apparaîtra avec la mention « saisie assistant, à valider » et pourra être défaite.",
        "confirmation_chat": "La confirmation se fait uniquement avec le bouton « Confirmer » et le code PIN, sur la proposition affichée. Rien n'a été exécuté.",
        "manque": "Pour préparer cette saisie, il me manque : {champs}.",
        "existe": "Le marché {ref} existe déjà : demandez une modification de ses champs.",
        "introuvable": "Le marché {ref} est introuvable dans le suivi.",
        "aucun_champ": "Je n'ai trouvé aucun champ modifiable dans la demande (objet, nature, procédure prévue, montant estimé, "
                       "dates prévues, observations). Quel champ voulez-vous modifier ?",
        "execute": "Saisie enregistrée : {titre}. Elle porte la mention « saisie assistant, à valider » et peut être défaite.",
        "annule": "Proposition annulée : rien n'a été enregistré ({titre}).",
        "revenu": "Retour arrière effectué : {titre} est défait, les valeurs précédentes s'appliquent de nouveau.",
        "c_seuil": "Seuils : pour {montant} ({nature}), la procédure minimale est : {requise}.",
        "c_proc": "Procédure prévue ({proc}) : {verdict}.",
        "v_conforme": "compatible avec le minimum requis", "v_non_recommande": "non recommandé [Interne AFI] : la pratique de l'AFI est de rester dans la procédure de la tranche", "v_non_recommande_art50": "non recommandé [Interne AFI] : le texte arabe du décret, qui fait foi, prévoit la procédure simplifiée pour cette tranche (le texte français dit « peuvent ») ; la pratique de l'AFI est de rester dans la procédure de la tranche",
        "v_anomalie": "anomalie, en dessous de la procédure requise", "v_a_verifier": "à vérifier (base HT/TTC du montant)",
        "c_ht": "Montant sans base TTC confirmée : les seuils s'appliquent à la valeur estimée TTC, à vérifier.",
        "c_nature": "Nature non reconnue d'après l'objet : à préciser (travaux, études, fournitures/services, TIC).",
        "c_ordre": "Dates incohérentes : {a} postérieure à {b}.",
        "c_art53": "Délai entre la publication et la date limite inférieur à 30 jours pour un appel d'offres (Art. 53) : à vérifier.",
        "c_passe": "{champ} déjà passée ({date}) : à vérifier.",
        "c_saisie": "Saisie hors suivi officiel : à valider par la direction des marchés.",
        "c_offre_sans_estimation": "Aucune estimation saisie pour ce marché : aucune comparaison n'est faite.",
        "c_offre_ecart": "Offre à {pct} de l'estimation saisie ({estime}) : à examiner par la commission [Indicatif].",
    },
    "ar": {
        "lecture_seule": "لا يمكنني تعديل المعطيات : دورك يسمح بالاطلاع فقط. وحده دور « المسؤول القانوني » يمكنه طلب إدخال، "
                         "ويبقى الإدخال مقترحا إلى أن يؤكده مسؤول برمزه السري.",
        "interdit": "لا يمكنني إدخال {champs} : هذا قرار من صلاحيات الأشخاص والهياكل المؤهلة حصريا (اللجان، سلطة المصادقة، "
                    "الممضون)، حتى بصلاحيات المسؤول، ومصدره المتابعة الرسمية. يمكنني في المقابل اقتراح إدخال موضوع الصفقة "
                    "أو طبيعتها أو طريقة إبرامها المبرمجة أو كلفتها التقديرية أو تواريخها المبرمجة أو ملاحظاتها، أو تسجيل "
                    "عرض وارد (العارض، المبلغ، تاريخ الإيداع).",
        "proposition": "مقترح إدخال، لم يسجل أي شيء بعد : {titre}.",
        "controles": "مراقبات محرك القواعد :",
        "aucun_controle": "مراقبات محرك القواعد : لا ملاحظة.",
        "a_confirmer": "للتسجيل، يجب أن يؤكده مسؤول (زر « تأكيد » والرمز السري) قبل {expire}. سيظهر مع عبارة « إدخال المساعد، "
                       "للمصادقة » ويمكن التراجع عنه.",
        "confirmation_chat": "التأكيد يتم فقط عبر زر « تأكيد » والرمز السري على المقترح المعروض. لم يُنفَّذ أي شيء.",
        "manque": "لإعداد هذا الإدخال، ينقصني : {champs}.",
        "existe": "الصفقة {ref} موجودة : اطلب تعديل حقولها.",
        "introuvable": "الصفقة {ref} غير موجودة في المتابعة.",
        "aucun_champ": "لم أجد في الطلب أي حقل قابل للتعديل (الموضوع، الطبيعة، طريقة الإبرام المبرمجة، الكلفة التقديرية، "
                       "التواريخ المبرمجة، الملاحظات). أي حقل تريد تعديله؟",
        "execute": "تم التسجيل : {titre}. يحمل عبارة « إدخال المساعد، للمصادقة » ويمكن التراجع عنه.",
        "annule": "ألغي المقترح : لم يسجل أي شيء ({titre}).",
        "revenu": "تم التراجع : {titre} ألغي، وعادت القيم السابقة.",
        "c_seuil": "العتبات : لمبلغ {montant} ({nature})، طريقة الإبرام الدنيا هي : {requise}.",
        "c_proc": "طريقة الإبرام المبرمجة ({proc}) : {verdict}.",
        "v_conforme": "مطابقة للحد الأدنى المطلوب", "v_non_recommande": "غير موصى به [داخلي] : ممارسة الوكالة هي البقاء في إجراء الشريحة", "v_non_recommande_art50": "غير موصى به [داخلي] : النص العربي للأمر، وهو المعتمد، ينص على الإجراءات المبسّطة لهذه الشريحة (النص الفرنسي يقول « peuvent ») ؛ وممارسة الوكالة هي البقاء في إجراء الشريحة",
        "v_anomalie": "إخلال، دون طريقة الإبرام المطلوبة", "v_a_verifier": "للتثبت (أساس المبلغ دون أو باعتبار الأداءات)",
        "c_ht": "المبلغ دون أساس مؤكد باعتبار جميع الأداءات : العتبات تنطبق على القيمة التقديرية باعتبار الأداءات، للتثبت.",
        "c_nature": "لم يتم التعرف على الطبيعة من الموضوع : يجب تحديدها (أشغال، دراسات، تزود بمواد وخدمات، إعلامية).",
        "c_ordre": "تواريخ غير متناسقة : {a} بعد {b}.",
        "c_art53": "الأجل بين النشر وآخر أجل لقبول العروض أقل من 30 يوما في طلب العروض (الفصل 53) : للتثبت.",
        "c_passe": "{champ} فات ({date}) : للتثبت.",
        "c_saisie": "إدخال خارج المتابعة الرسمية : تصادق عليه إدارة الصفقات.",
        "c_offre_sans_estimation": "لا توجد كلفة تقديرية مدخلة لهذه الصفقة : لا مقارنة.",
        "c_offre_ecart": "العرض يمثل {pct} من الكلفة التقديرية المدخلة ({estime}) : تنظر فيه اللجنة [استرشادي].",
    },
    "derja_ar": {
        "lecture_seule": "ما نجمش نبدّل في المعطيات : الدور متاعك للاطلاع برك. كان دور « المسؤول القانوني » يجم يطلب إدخال، "
                         "ويقعد مقترح حتى يأكدو مسؤول بالرمز السري متاعو.",
        "interdit": "ما نجمش ندخل {champs} : هذا قرار متاع الناس والهياكل المؤهلة (اللجان، سلطة المصادقة، اللي يمضيو)، حتى "
                    "بصلاحيات المسؤول، ويجي من المتابعة الرسمية. أما نجم نقترح ندخل الموضوع، الطبيعة، الإجراء المبرمج، المبلغ "
                    "التقديري، التواريخ المبرمجة ولا الملاحظات متاع صفقة، ولا نسجّل عرض وصل (العارض، المبلغ، تاريخ الإيداع).",
        "proposition": "مقترح إدخال، حتى شي ما تسجّل : {titre}.",
        "controles": "المراقبات متاع محرك القواعد :",
        "aucun_controle": "المراقبات متاع محرك القواعد : حتى ملاحظة.",
        "a_confirmer": "باش يتسجّل، لازم مسؤول يأكدو (زر « تأكيد » والرمز السري) قبل {expire}. باش يظهر بعبارة « إدخال "
                       "المساعد، للمصادقة » ونجمو نرجعو فيه.",
        "confirmation_chat": "التأكيد يتعمل كان بالزر « تأكيد » والرمز السري على المقترح اللي ظاهر. حتى شي ما تنفّذ.",
        "manque": "باش نحضّر الإدخال هذا، ناقصني : {champs}.",
        "existe": "الصفقة {ref} موجودة : اطلب تبديل الحقول متاعها.",
        "introuvable": "الصفقة {ref} موش موجودة في المتابعة.",
        "aucun_champ": "ما لقيت حتى حقل نجم نبدّلو في الطلب (الموضوع، الطبيعة، الإجراء المبرمج، المبلغ التقديري، التواريخ "
                       "المبرمجة، الملاحظات). أي حقل تحب تبدّل؟",
        "execute": "تسجّل : {titre}. فيه عبارة « إدخال المساعد، للمصادقة » ونجمو نرجعو فيه.",
        "annule": "المقترح تلغى : حتى شي ما تسجّل ({titre}).",
        "revenu": "رجعنا فيه : {titre} تلغى، والقيم اللي قبل رجعت.",
        "c_seuil": "العتبات : لمبلغ {montant} ({nature})، الإجراء الأدنى هو : {requise}.",
        "c_proc": "الإجراء المبرمج ({proc}) : {verdict}.",
        "v_conforme": "يتماشى مع الأدنى المطلوب", "v_non_recommande": "موش موصى بيه [داخلي] : عادة الوكالة إنها تبقى في إجراء الشريحة", "v_non_recommande_art50": "موش موصى بيه [داخلي] : النص العربي متاع الأمر، اللي هو المعتمد، يقول بالإجراءات المبسّطة للشريحة هاذي (النص الفرنسي يقول « peuvent ») ؛ وعادة الوكالة إنها تبقى في إجراء الشريحة",
        "v_anomalie": "إخلال، تحت الإجراء المطلوب", "v_a_verifier": "لازم نثبتو (المبلغ بالأداءات ولا بلاش)",
        "c_ht": "المبلغ موش مؤكد بالأداءات : العتبات تتحسب على القيمة التقديرية بالأداءات، لازم نثبتو.",
        "c_nature": "ما عرفتش الطبيعة من الموضوع : لازم تحددها (أشغال، دراسات، تزود بمواد وخدمات، إعلامية).",
        "c_ordre": "تواريخ موش متناسقة : {a} بعد {b}.",
        "c_art53": "المدة بين النشر وآخر أجل أقل من 30 يوم في طلب العروض (الفصل 53) : لازم نثبتو.",
        "c_passe": "{champ} فات ({date}) : لازم نثبتو.",
        "c_saisie": "إدخال خارج المتابعة الرسمية : لازم تصادق عليه إدارة الصفقات.",
        "c_offre_sans_estimation": "ما فماش مبلغ تقديري مدخل للصفقة هاذي : ما عملناش مقارنة.",
        "c_offre_ecart": "العرض {pct} من المبلغ التقديري المدخل ({estime}) : اللجنة هي اللي تشوفو [للتوجيه].",
    },
    "en": {
        "lecture_seule": "I cannot change the data: your role is read-only. Only the “legal admin” role can request an entry, "
                         "and it stays a proposal until an administrator confirms it with their PIN.",
        "interdit": "I cannot enter {champs}: this decision belongs to the authorised persons and bodies (committees, approving "
                    "authority, signatories), even for the admin role; it comes from the official tracking file. I can "
                    "instead propose to enter a tender's subject, nature, planned procedure, estimated amount, planned dates "
                    "or observations, or to record a bid received (bidder, amount, submission date).",
        "proposition": "Proposed entry, nothing is recorded yet: {titre}.",
        "controles": "Rule engine checks:",
        "aucun_controle": "Rule engine checks: no remark.",
        "a_confirmer": "To record it, an administrator must confirm it (“Confirm” button and PIN) before {expire}. It will be "
                       "shown as “assistant entry, to be validated” and can be undone.",
        "confirmation_chat": "Confirmation is done only with the “Confirm” button and the PIN code, on the proposal shown. Nothing was executed.",
        "manque": "To prepare this entry, I need: {champs}.",
        "existe": "Tender {ref} already exists: ask for a change of its fields.",
        "introuvable": "Tender {ref} is not in the tracking file.",
        "aucun_champ": "I found no editable field in the request (subject, nature, planned procedure, estimated amount, "
                       "planned dates, observations). Which field do you want to change?",
        "execute": "Entry recorded: {titre}. It is marked “assistant entry, to be validated” and can be undone.",
        "annule": "Proposal cancelled: nothing was recorded ({titre}).",
        "revenu": "Undone: {titre} is reverted, the previous values apply again.",
        "c_seuil": "Thresholds: for {montant} ({nature}), the minimum procedure is: {requise}.",
        "c_proc": "Planned procedure ({proc}): {verdict}.",
        "v_conforme": "compatible with the required minimum", "v_non_recommande": "not recommended [AFI internal]: AFI practice is to stay within the procedure of the tranche", "v_non_recommande_art50": "not recommended [AFI internal]: the Arabic text of the decree, which prevails, provides for the simplified procedure for this tranche (the French text says “peuvent”); AFI practice is to stay within the procedure of the tranche",
        "v_anomalie": "anomaly, below the required procedure", "v_a_verifier": "to be checked (excl./incl. taxes basis)",
        "c_ht": "Amount without a confirmed incl.-taxes basis: thresholds apply to the estimated value incl. taxes, to be checked.",
        "c_nature": "Nature not recognised from the subject: to be specified (works, studies, supplies/services, ICT).",
        "c_ordre": "Inconsistent dates: {a} after {b}.",
        "c_art53": "Less than 30 days between publication and deadline for a call for tenders (Art. 53): to be checked.",
        "c_passe": "{champ} already past ({date}): to be checked.",
        "c_saisie": "Entry outside the official tracking file: to be validated by the procurement department.",
        "c_offre_sans_estimation": "No estimate entered for this tender: no comparison made.",
        "c_offre_ecart": "Bid at {pct} of the entered estimate ({estime}): for the committee to examine [Indicative].",
    },
}


# ajouter_plan (rules/ordonnancement.py): label of the action, launch month, chosen slot, tensions
for _lg, (_aj, _mois, _cr, _te, _st) in {
    "fr": ("ajouter au plan le projet", "mois de lancement",
           "Créneau n° {rang} retenu [Indicatif] : lancement {mois}, ouverture estimée le {ouverture}, CA visé le {ca}, score {score}.",
           "Contraintes en tension : {liste}.", "Aucune contrainte en tension sur ce créneau."),
    "ar": ("إضافة المشروع إلى المخطط", "شهر الإعلان",
           "الفترة رقم {rang} المقترحة [استرشادي] : الإعلان في {mois}، فتح العروض المقدر يوم {ouverture}، مجلس الإدارة المستهدف يوم {ca}، الدرجة {score}.",
           "قيود متوترة : {liste}.", "لا يوجد قيد متوتر في هذه الفترة."),
    "derja_ar": ("نزيد المشروع للمخطط", "شهر الإعلان",
                 "الفترة نمرو {rang} المقترحة [للتوجيه] : الإعلان في {mois}، فتح العروض تقريبا نهار {ouverture}، مجلس الإدارة نهار {ca}، النقطة {score}.",
                 "قيود فيها ضغط : {liste}.", "حتى قيد ما فيه ضغط في الفترة هاذي."),
    "en": ("add the project to the plan", "launch month",
           "Slot no. {rang} selected [Indicative]: launch {mois}, estimated bid opening on {ouverture}, target board meeting on {ca}, score {score}.",
           "Constraints under tension: {liste}.", "No constraint under tension for this slot."),
}.items():
    LIB[_lg].update(ajouter_plan=_aj, mois_lancement=_mois)
    T[_lg].update(c_creneau=_cr, c_tensions=_te, c_sans_tension=_st)


def _l(langue: str) -> str:
    L = gabarits.ECRITURE.get(langue, langue)  # arabizi -> derja in Arabic script (as the chat's deterministic answers)
    return L if L in T else "fr"


def _date(d: str, langue: str) -> str:
    return date.fromisoformat(d[:10]).strftime("%d/%m/%Y")


def _valeur(champ: str, v, langue: str) -> str:
    L = LIB[langue]
    if v is None or v == "":
        return L["vide"]
    if champ in ("montant_estime", "montant"):
        return emplacements.formater(v, "montant", langue)
    if champ == "ttc":
        return L["ttc_oui"] if v else L["ttc_non"]
    if champ.startswith("date"):
        return _date(v, langue)
    if champ == "nature":
        return seuils.LIBELLES[v] if langue == "fr" else gabarits.charger(langue)["libelles"][v]
    if champ == "procedure_prevue":
        return seuils.PROCEDURES[v] if langue == "fr" else gabarits.charger(langue)["libelles"][v]
    return str(v)


def refus(langue: str, interdits: list[str] | None = None) -> str:
    L = _l(langue)
    if interdits is None:
        return T[L]["lecture_seule"]
    sep = " ; " if L in ("fr", "en") else "، "
    return T[L]["interdit"].format(champs=sep.join(LIB[L][c] for c in interdits))


# ---------------------------------------------------------------- extraction (regex; LLM confirmed by Python)
DATES_MOTS = {"date_publication_prevue": r"publi|annonc|lancement|launch|نشر|اعلان|إعلان|الإعلان|nachr",
              "date_limite_prevue": r"limite|deadline|closing|remise des offres|آخر أجل|اخر اجل|آخر اجل|ختم|lekher ajal",
              "date_ouverture_prevue": r"ouverture|opening|فتح|fat7"}
SOCIETE = re.compile(r"((?:soci[ée]t[ée]|st[ée]|entreprise|bureau|groupement|company|firm|شركة|شركه|مؤسسة|مكتب|cherka|charika)"
                     r"\s+[^\s,;:.«»\"]+(?:\s+[^\s,;:.«»\"]+){0,3})", re.I)
ARRET = re.compile(r"(?:\s+(?:pour|montant|de|du|des|au|aux|à|a|avec|le|la|les|d[ée]pos\S*|sur|par|for|of|amount|with|on|"
                   r"in|submitted|dated|at|في|ب\S*|مودع\S*|لل\S*|متاع|مبلغ\S*|بتاريخ|fel|mta3)(?=\s|$)|\s+b(?=\s+\d)|\s+\d).*$",
                   re.I)


def _cite(texte: str) -> str | None:
    m = re.search(r"«\s*([^»]+?)\s*»|\"([^\"]+)\"|“([^”]+)”", texte)
    return next(g for g in m.groups() if g).strip() if m else None


def _apres_deux_points(texte: str, mots: str, jusqua_fin=False) -> str | None:
    m = re.search(rf"(?:{mots})[^:\n]{{0,60}}:\s*(.+)", texte, re.I)
    if not m:
        return None
    v = m.group(1).strip() if jusqua_fin else re.split(r"[,;،؛]\s|\s-\s", m.group(1))[0].strip()
    return v.strip(" .«»\"") or None


def _dates(texte: str) -> list[tuple[int, str]]:
    t = gardes.norm_chiffres(texte)
    out = []
    for m in gardes.DATE_MOIS.finditer(t):
        out.append((m.start(), f"{m.group(3)}-{gardes.MOIS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"))
    for m in gardes.DATE.finditer(t):
        if m.group(3):
            out.append((m.start(), f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"))
        else:
            out.append((m.start(), m.group(0)))
    valides = []
    for pos, iso in sorted(out):
        try:
            date.fromisoformat(iso)
            valides.append((pos, iso))
        except ValueError:
            pass
    return valides


def _regex(type_: str, texte: str) -> dict:
    t = gardes.norm_chiffres(texte)
    q = normaliser(texte)
    p: dict = {"reference": (REF.search(t) or [None, None])[1]}
    if p["reference"]:
        p["reference"] = p["reference"].upper() if p["reference"].lower().startswith("sa-") else p["reference"]
    dates = _dates(texte)
    if type_ == "ajouter_offre":
        montant = ir._regex("seuil_procedure", t).get("montant")
        nom = _cite(texte) or (SOCIETE.search(texte) and ARRET.sub("", SOCIETE.search(texte).group(1)).strip())
        p.update(soumissionnaire=nom or _apres_deux_points(texte, r"soumissionnaire|bidder|العارض"), montant=montant,
                 date_depot=dates[0][1] if dates else None)
        return p
    obs = _apres_deux_points(texte, r"observations?|remarques?|notes?\b|comments?|ملاحظ", jusqua_fin=True)
    sans_obs = texte[:texte.lower().find(obs.lower()[:20])] if obs else texte
    objet = _cite(sans_obs) or _apres_deux_points(sans_obs, r"objet|subject|موضوع|الموضوع")
    if type_ == "ajouter_marche" and not objet:  # « ajoute le marché acquisition de 20 imprimantes, montant… »
        m = re.search(r"(?:march[ée]|tender|contract|صفقة|صفقه)\s+(?:pour\s+|de\s+|d'|for\s+|:\s*)?(.+?)(?:[,;،؛]\s|$)",
                      REF.sub(" ", sans_obs), re.I)
        objet = m.group(1).strip(" .") if m else None
    p["objet"] = objet
    p["observations"] = obs
    explicite = re.search(r"\bnature\b|\bطبيع|tabi3a", q)
    p["nature"] = ir.nature_texte(q[explicite.end():]) if explicite else None
    montant = ir._regex("seuil_procedure", gardes.norm_chiffres(sans_obs)).get("montant")  # never a figure of the note
    p["procedure_prevue"] = ir.premier(sans_obs, ir.PROCEDURES)
    if type_ == "modifier_marche" and not re.search(r"proc[ée]d|procedure|اجراء|إجراء|طريقة|tender procedure|\bmode\b", q):
        p["procedure_prevue"] = None  # « appel d'offres » cited in passing is not a change of procedure
    p["montant_estime"] = montant
    p["ttc"] = ir.ttc(sans_obs) if montant else None
    for pos, iso in dates:
        avant = gardes.norm_chiffres(sans_obs)[:pos].lower()
        if pos >= len(sans_obs):
            continue
        champ = max(DATES_MOTS, key=lambda c: max((m.end() for m in re.finditer(DATES_MOTS[c], avant)), default=-1))
        if re.search(DATES_MOTS[champ], avant) and champ not in p:
            p[champ] = iso
    return p


SCHEMA_LLM = {"ajouter_marche": ["objet", "montant_estime", "date_publication_prevue", "date_limite_prevue",
                                 "date_ouverture_prevue", "observations"],
              "modifier_marche": ["objet", "montant_estime", "date_publication_prevue", "date_limite_prevue",
                                  "date_ouverture_prevue", "observations"],
              "ajouter_offre": ["soumissionnaire", "montant", "date_depot"]}


def _confirmer(cle: str, v, texte: str):
    """An LLM value is kept only if it is literally in the message (text, number) or is one of its dates."""
    if v in (None, ""):
        return None
    if cle.startswith("date"):
        return v if isinstance(v, str) and v[:10] in {d for _, d in _dates(texte)} else None
    if cle.startswith("montant"):
        try:
            x = float(v)
        except (TypeError, ValueError):
            return None
        return x if any(abs(x - n) < 1e-6 for n in gardes.extraire(texte)[1]) else None
    s = " ".join(str(v).split())
    return s if s and normaliser(s) in normaliser(texte) else None


# A field enters a proposal only if the request TARGETS it (keyword), and a text value is never the command itself.
OBS = re.compile(r"observations?|remarques?|notes?\b|comments?|ملاحظ\w*", re.I)
MOTS_CHAMP = {"objet": r"objet|intitule|titre|subject|title|موضوع|عنوان",
              "montant_estime": r"montant|amount|cout|estim|prix|price|budget|مبلغ|كلفة|تكلفة|قيمة|\bdt\b|\btnd\b|dinar|دينار",
              "procedure_prevue": r"proc[ée]d|procedure|اجراء|طريقة|\bmode\b"}
COMMANDE = re.compile(r"(?<!\w)(?:" + VERBES_AJOUT + "|" + VERBES_MODIF + ")")


def _filtrer(type_: str, p: dict, texte: str) -> dict:
    """Python-side guard, for the regex and the LLM alike: drop every field the request does not target."""
    def commande(v):  # the value overlaps the command part (verb, « le marché », a reference)
        n = normaliser(str(v))
        return bool(COMMANDE.search(n) or REF.search(gardes.norm_chiffres(str(v)))
                    or re.fullmatch(r"(?:le |the |la )?(?:marche|tender|contract|الصفقة|صفقة)[\s:]*", n))
    if type_ == "ajouter_offre":
        if p.get("soumissionnaire") and commande(p["soumissionnaire"]):
            p["soumissionnaire"] = None
        return p
    modif = type_ == "modifier_marche"
    obs = OBS.search(texte)
    fin = obs.end() + (k.start() if (k := re.search(r"[:«\"“]", texte[obs.end():][:60])) else len(texte)) if obs else len(texte)
    cmd, q = gardes.norm_chiffres(texte[:fin]), normaliser(texte[:fin])  # the request without the text of the observation
    cible = lambda c: bool(re.search(MOTS_CHAMP[c], q))
    # observations: keyword required; the value is what follows it
    if p.get("observations") and not (obs and normaliser(p["observations"]) in normaliser(texte[obs.end():])):
        p["observations"] = None
    if p.get("objet") is not None and not str(p["objet"]).strip(" :-"):
        p["objet"] = None
    # objet: never a reference or a command; a change of objet needs the keyword and quotes
    if p.get("objet") and (commande(p["objet"]) or (modif and not (cible("objet") and _cite(cmd) == p["objet"]))):
        p["objet"] = None
    for c in ("montant_estime", "procedure_prevue"):
        if p.get(c) is not None and (modif or c == "montant_estime") and not cible(c):
            p[c] = None
    if p.get("montant_estime") is None:
        p["ttc"] = None
    hors_refs = gardes.DATE.sub(" ", REF.sub(" ", gardes.norm_chiffres(cmd)))  # 2026 of « 05/2026 » is no amount
    if p.get("montant_estime") is not None and _confirmer("montant_estime", p["montant_estime"], hors_refs) is None:
        p["montant_estime"] = p["ttc"] = None
    for c, mots in DATES_MOTS.items():
        if p.get(c) and not (re.search(mots, q) and _confirmer(c, p[c], cmd)):
            p[c] = None
    return p


def extraire(type_: str, texte: str, llm=None) -> tuple[dict, str]:
    """-> (fields, method). Nature and procedure never come from the LLM (lexicon + rules)."""
    p = _regex(type_, texte)
    if llm is None:
        return _filtrer(type_, p, texte), "regex"
    try:
        r = llm.complete(messages=[
            {"role": "system", "content": "Extrais les champs d'une demande de saisie, sans rien calculer ni deviner. Recopie "
             "les textes tels qu'ils sont écrits ; dates au format AAAA-MM-JJ ; null si absent. Réponds uniquement en JSON "
             "avec les clés : " + json.dumps(SCHEMA_LLM[type_])},
            {"role": "user", "content": texte}], response_format={"type": "json_object"}, max_tokens=300, temperature=0)
        brut = json.loads(ir._json(r))
    except Exception:
        return _filtrer(type_, p, texte), "regex"
    p = _filtrer(type_, p, texte)  # each source is filtered on its own: a rejected LLM value never hides the regex one
    p.update({k: v for k, v in _filtrer(type_, {k: _confirmer(k, brut.get(k), texte) for k in SCHEMA_LLM[type_]},
                                        texte).items() if v is not None})
    return p, "llm"


# ---------------------------------------------------------------- controls (rule engine; shown, never blocking)
def controles(type_: str, d: dict, actuel: dict, langue: str, auj: date) -> list[str]:
    L = _l(langue)
    t, out = T[L], []
    v = {**actuel, **{k: x for k, x in d.items() if x is not None}}  # values after the change
    if type_ == "ajouter_offre":
        est = actuel.get("montant_estime")
        if not est:
            out.append(t["c_offre_sans_estimation"])
        elif d.get("montant"):
            pct = d["montant"] / est * 100
            if abs(pct - 100) > 20:  # ponytail: same 20 % benchmark as the offers comparison, [Indicatif]
                out.append(t["c_offre_ecart"].format(pct=emplacements.formater(round(pct, 1), "pct", L),
                                                      estime=_valeur("montant", est, L)))
        return out
    nature = v.get("nature")
    if not nature and (type_ == "ajouter_marche" or "objet" in d):
        out.append(t["c_nature"])
    if nature and v.get("montant_estime"):
        reco = seuils.recommander_procedure(nature, v["montant_estime"])
        req = reco.resultat["procedure"]
        out.append(t["c_seuil"].format(art=reco.source.article, montant=_valeur("montant", v["montant_estime"], L),
                                       nature=_valeur("nature", nature, L), requise=_valeur("procedure_prevue", req, L)))
        if v.get("procedure_prevue"):
            r = seuils.verifier_procedure(nature, v["montant_estime"], v["procedure_prevue"], True, v.get("ttc"))
            verdict = f"v_{r.resultat['statut']}" + ("_art50" if r.resultat['statut'] == "non_recommande" and req == "simplifiee" else "")
            out.append(t["c_proc"].format(proc=_valeur("procedure_prevue", v["procedure_prevue"], L), verdict=t[verdict]))
        elif v.get("ttc") is not True:
            out.append(t["c_ht"])
    dates = [(c, v.get(c)) for c in ("date_publication_prevue", "date_limite_prevue", "date_ouverture_prevue")]
    for (a, da), (b, db) in zip(dates, dates[1:]):
        if da and db and db < da:
            out.append(t["c_ordre"].format(a=LIB[L][a], b=LIB[L][b]))
    pub, lim = v.get("date_publication_prevue"), v.get("date_limite_prevue")
    if pub and lim and v.get("procedure_prevue") == "appel_offres" and \
            (date.fromisoformat(lim) - date.fromisoformat(pub)).days < 30:
        out.append(t["c_art53"])
    for c, x in dates:
        if x and c in d and date.fromisoformat(x) < auj:
            out.append(t["c_passe"].format(champ=LIB[L][c].capitalize() if L in ("fr", "en") else LIB[L][c],
                                           date=_date(x, L)))
    if type_ in ("ajouter_marche", "ajouter_plan"):
        out.append(t["c_saisie"])
    return out


# ---------------------------------------------------------------- storage
TABLES = """
CREATE TABLE IF NOT EXISTS actions_proposees (id TEXT PRIMARY KEY, type, titre, resume, donnees, avant, controles, langue,
    conversation_id, role, cree_le, expire_a, statut, execute_le, revenu_le);
CREATE TABLE IF NOT EXISTS saisies_marches (id INTEGER PRIMARY KEY, action_id, reference, donnees, source, horodatage, actif);
CREATE TABLE IF NOT EXISTS corrections_marches (id INTEGER PRIMARY KEY, action_id, reference, champ, ancien, nouveau,
    source, horodatage, actif);
CREATE TABLE IF NOT EXISTS offres (id INTEGER PRIMARY KEY, action_id, reference, soumissionnaire, montant, date_depot,
    source, horodatage, actif);
CREATE TABLE IF NOT EXISTS saisies_plan (id INTEGER PRIMARY KEY, action_id, donnees, source, horodatage, actif);
"""
NUMERO_PLAN = 1000  # a plan line entered through the assistant is « Plan n° 1000 + id », never a number of the Excel plan


def _con():
    db = db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    con.executescript(TABLES)
    return con


def _maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def marche_existant(ref: str):
    from app.marches.ingest_excel import charger
    return next((m for m in charger()[1] if m.reference and m.reference.lower() == ref.lower()), None)


def proposer(texte: str, type_: str, langue: str, role: str | None, conversation_id: str | None, llm=None,
             auj: date | None = None, nature: str | None = None) -> dict:
    """-> {intention, reponse, action (dict) | None, sources, avertissements, methode}. Stores the proposal only."""
    auj = auj or date.today()
    L = _l(langue)
    t, lib = T[L], LIB[L]
    p, methode = extraire(type_, texte, llm)
    ref = p.get("reference")
    m = marche_existant(ref) if ref else None

    def incomplet(msg):
        return {"intention": "action_incomplete", "reponse": msg, "action": None, "methode": methode}
    if type_ == "ajouter_plan":
        return _proposer_plan(texte, L, role, conversation_id, auj, nature)
    if type_ == "ajouter_marche":
        if m:
            return incomplet(t["existe"].format(ref=ref))
        if not p.get("objet"):
            return incomplet(t["manque"].format(champs=lib["objet"]))
    else:
        if not ref:
            return incomplet(t["manque"].format(champs=lib["reference"] + " (05/2026)"))
        if not m:
            return incomplet(t["introuvable"].format(ref=ref))
    if type_ == "ajouter_offre":
        manque = [lib[c] for c in ("soumissionnaire", "montant") if not p.get(c)]
        if manque:
            return incomplet(t["manque"].format(champs=", ".join(manque)))
        donnees = {c: p.get(c) for c in CHAMPS_OFFRE}
        avant, actuel = None, {"montant_estime": m.montant_estime}
    else:
        if p.get("objet") and not p.get("nature"):  # rules: classifier of the objet, never the LLM
            from app.marches.rules.preparation import classer_besoin
            p["nature"] = ir.nature_texte(p["objet"]) or classer_besoin(p["objet"]).resultat["nature"]
        donnees = {c: p.get(c) for c in CHAMPS_MARCHE if p.get(c) is not None}
        if type_ == "modifier_marche":
            if not donnees:
                return incomplet(t["aucun_champ"])
            actuel = {c: _jsonable(getattr(m, c)) for c in CHAMPS_MARCHE}
            avant = {c: actuel[c] for c in donnees}
            donnees = {"reference": m.reference, **donnees}
            from app.marches.rules.preparation import classer_besoin  # controls only: nature / procedure of the suivi
            actuel["nature"] = actuel["nature"] or classer_besoin(m.objet or "").resultat["nature"]
            actuel["procedure_prevue"] = actuel["procedure_prevue"] or {"ordinaire": "appel_offres",
                                                                        "simplifiee": "simplifiee"}.get(m.nature_ao)
        else:
            donnees = {"reference": ref, **donnees}
            avant, actuel = None, {}
    ctrl = controles(type_, donnees, actuel, L, auj)
    cible = donnees.get("reference") or donnees.get("objet")
    titre = f"{lib[type_]} {cible}" if type_ != "ajouter_offre" else \
        f"{lib[type_]} {donnees['soumissionnaire']} ({lib['reference']} {donnees['reference']})"
    champs = [c for c in donnees if c != "reference" or type_ == "ajouter_offre"]
    return _enregistrer(type_, titre, champs, donnees, avant, ctrl, L, conversation_id, role, methode)


def _enregistrer(type_, titre, champs, donnees, avant, ctrl, L, conversation_id, role, methode) -> dict:
    t, lib = T[L], LIB[L]
    sep = ": " if L == "en" else " : "
    resume = "\n".join(f"- {lib[c]}{sep}{_valeur(c, avant[c], L)} → {_valeur(c, donnees[c], L)}" if avant is not None
                       else f"- {lib[c]}{sep}{_valeur(c, donnees[c], L)}" for c in champs)
    cree, expire = datetime.now().replace(microsecond=0), datetime.now().replace(microsecond=0) + DUREE
    action = {"id": uuid.uuid4().hex, "type": type_, "titre": titre, "resume": resume, "donnees": donnees, "avant": avant,
              "controles": ctrl, "expire_a": expire.isoformat()}
    with _con() as con:
        con.execute("INSERT INTO actions_proposees VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (action["id"], type_, titre, resume, json.dumps(donnees, ensure_ascii=False),
                     json.dumps(avant, ensure_ascii=False), json.dumps(ctrl, ensure_ascii=False), L, conversation_id,
                     role, cree.isoformat(), expire.isoformat(), "proposee", None, None))
    audit.journaliser_action("proposition", action["id"], role, avant, donnees)
    lignes = [t["proposition"].format(titre=titre), resume,
              (t["controles"] + "\n" + "\n".join(f"- {c}" for c in ctrl)) if ctrl else t["aucun_controle"],
              t["a_confirmer"].format(expire=expire.strftime("%d/%m/%Y %H:%M"))]
    return {"intention": "action_proposee", "reponse": "\n\n".join(lignes), "action": action, "methode": methode}


CRENEAU = re.compile(r"cr[ée]neau\s*(?:n°\s*)?([123])|([123])(?:e|er|eme|ème)?\s+cr[ée]neau|slot\s*([123])|([123])(?:st|nd|rd)\s+slot")
# ajouter_plan whose nature was asked (« Nature non reconnue… à préciser »): the next message of the conversation may be
# just the nature (« travaux », « أشغال », « works »). ponytail: in-process dict, as agent.ETATS.
ATTENTE_NATURE: dict[str, dict] = {}


def nature_attendue(conversation_id: str | None, texte: str) -> dict | None:
    """-> {texte, langue, nature} when `texte` answers the nature question of the pending ajouter_plan of the
    conversation; the pending request is dropped by any other message (one try)."""
    a = ATTENTE_NATURE.pop(conversation_id, None) if conversation_id else None
    if not a or a["expire"] < datetime.now() or len(re.findall(r"\w+", normaliser(texte))) > 4:
        return None
    nature = ir.nature_texte(texte)  # lexicon (rules), never the LLM
    return {"texte": a["texte"], "langue": a["langue"], "nature": nature} if nature else None


def _proposer_plan(texte: str, L: str, role, conversation_id, auj: date, nature: str | None = None) -> dict:
    """« Ajoute au plan le projet « … », 450 000 DT »: planifier_marche, then a proposal with the chosen slot (1st by
    default, « créneau 2 »). Same guarantees as the other writes: PIN, whitelist, overlay, undo, audit."""
    from app.marches.ingest_excel import charger
    from app.marches.rules import ordonnancement
    from app.marches.rules.preparation import classer_besoin
    t, lib = T[L], LIB[L]
    objet = _cite(texte) or _apres_deux_points(texte, r"projet|objet|project|subject|مشروع|موضوع") or ir.objet_projet(texte)
    if not objet:  # « le marché de nettoyage des locaux, … »: the words up to the amount, two at least
        m = re.search(r"(?:march[ée]|صفقة|tender|contract)\s+(?:de\s+|d'|for\s+|:\s*)?(.+?)"
                      r"(?=\s+(?:à|a|de|pour|at|for|of|ب|بـ|بقيمة|بمبلغ)?\s*\d|[,;،؛.]|$)", gardes.norm_chiffres(texte), re.I)
        objet = m.group(1).strip(" .") if m and len(m.group(1).split()) >= 2 and not m.group(1)[0].isdigit() else None
    reste = texte.replace(objet, " ") if objet else texte  # never a figure of the objet (« 50 ordinateurs »)
    montant = ir._regex("seuil_procedure", gardes.norm_chiffres(reste)).get("montant")
    if not montant:
        return {"intention": "action_incomplete", "reponse": t["manque"].format(champs=lib["montant_estime"]),
                "action": None, "methode": "regex"}
    nature = nature or ((ir.nature_texte(objet) or classer_besoin(objet).resultat["nature"]) if objet else None) \
        or ir.nature_texte(reste)
    if not nature:
        if conversation_id:  # the answer « travaux » completes this request (nature_attendue)
            if len(ATTENTE_NATURE) >= 1000:
                ATTENTE_NATURE.clear()
            ATTENTE_NATURE[conversation_id] = {"texte": texte, "langue": L, "expire": datetime.now() + DUREE}
        return {"intention": "action_incomplete", "reponse": t["c_nature"], "action": None, "methode": "regex"}
    neutre = not objet  # no « … », no « objet : »: neutral localised title, flagged in the controls
    if neutre:
        objet = textes.objet_neutre(nature, montant, L)
    plan, marches = charger()
    r = ordonnancement.planifier_marche(plan, marches, objet, montant, nature, ir.ttc(reste), aujourdhui=auj).resultat
    k = CRENEAU.search(normaliser(texte))
    rang = min(int(next(g for g in k.groups() if g)) if k else 1, len(r["creneaux"]))
    cr = r["creneaux"][rang - 1]
    donnees = {"objet": objet, "nature": nature, "procedure_prevue": r["tranche"], "montant_estime": montant,
               "ttc": r["ttc"], "mois_lancement": cr["mois"], "date_publication_prevue": cr["publication"],
               "date_ouverture_prevue": cr["ouverture"], "creneau": rang}
    ctrl = controles("ajouter_plan", {c: donnees[c] for c in CHAMPS_MARCHE if c in donnees}, {}, L, auj)
    if neutre:
        ctrl.insert(0, textes.avis_objet_neutre(L))
    lg = gabarits.charger(L)["libelles"]
    ctrl.append(t["c_creneau"].format(rang=rang, mois=cr["mois"], ouverture=_date(cr["ouverture"], L),
                                      ca=_date(cr["ca_vise"], L) if cr["ca_vise"] else lib["vide"], score=cr["score"]))
    ctrl.append(t["c_tensions"].format(liste=", ".join(lg[f"plan_c_{c}"] for c in cr["tensions"])) if cr["tensions"]
                else t["c_sans_tension"])
    if r["zone_critique"]:
        ctrl.append(seuils.message_zone_critique(L))
    champs = ["objet", "nature", "procedure_prevue", "montant_estime", "ttc", "mois_lancement", "date_publication_prevue",
              "date_ouverture_prevue"]
    return _enregistrer("ajouter_plan", f"{lib['ajouter_plan']} {objet}", champs, donnees, None, ctrl, L, conversation_id,
                        role, "regex")


def _jsonable(v):
    return v.isoformat() if isinstance(v, (date, datetime)) else v


# ---------------------------------------------------------------- execution, cancellation, undo
class ErreurAction(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def lire(action_id: str, con=None) -> dict | None:
    own = con is None
    con = con or _con()
    try:
        con.row_factory = sqlite3.Row
        r = con.execute("SELECT * FROM actions_proposees WHERE id = ?", (action_id,)).fetchone()
    finally:
        if own:
            con.close()
    if r is None:
        return None
    d = dict(r)
    for k in ("donnees", "avant", "controles"):
        d[k] = json.loads(d[k]) if d[k] else None
    return d


def _public(a: dict) -> dict:
    return {k: a[k] for k in ("id", "type", "titre", "resume", "donnees", "avant", "controles", "expire_a")}


def _resultat(a: dict, cle: str) -> dict:
    a = lire(a["id"])
    return {"action": _public(a), "statut": a["statut"], "message": T[a["langue"]][cle].format(titre=a["titre"]),
            "journal": audit.journal_action(a["id"])}


def executer(action_id: str, role: str) -> dict:
    a = lire(action_id)
    if a is None:
        raise ErreurAction(404, "proposition introuvable")
    h = _maintenant()
    with _con() as con:
        if a["type"] == "modifier_marche":  # the marché must not have changed since the proposal
            m = marche_existant(a["donnees"]["reference"])
            actuel = {c: _jsonable(getattr(m, c)) for c in a["avant"]} if m else None
            if actuel != a["avant"]:
                raise ErreurAction(409, "le marché a changé depuis la proposition : refaites la demande")
        # atomic: only one confirmation can move « proposee » to « executee », and only before expiry
        n = con.execute("UPDATE actions_proposees SET statut='executee', execute_le=? WHERE id=? AND statut='proposee' "
                        "AND expire_a > ?", (h, action_id, h)).rowcount
        if n != 1:
            raise ErreurAction(409, "proposition expirée" if a["statut"] == "proposee" else f"proposition déjà {a['statut']}")
        d = a["donnees"]
        if a["type"] == "ajouter_marche":
            cur = con.execute("INSERT INTO saisies_marches (action_id, reference, donnees, source, horodatage, actif) "
                              "VALUES (?,?,?,?,?,1)", (action_id, d.get("reference"), json.dumps(d, ensure_ascii=False),
                                                       SOURCE_SAISIE, h))
            if not d.get("reference"):
                d = {**d, "reference": f"SA-{cur.lastrowid}"}
                con.execute("UPDATE saisies_marches SET reference=?, donnees=? WHERE id=?",
                            (d["reference"], json.dumps(d, ensure_ascii=False), cur.lastrowid))
                con.execute("UPDATE actions_proposees SET donnees=? WHERE id=?", (json.dumps(d, ensure_ascii=False), action_id))
        elif a["type"] == "modifier_marche":
            con.executemany("INSERT INTO corrections_marches (action_id, reference, champ, ancien, nouveau, source, "
                            "horodatage, actif) VALUES (?,?,?,?,?,?,?,1)",
                            [(action_id, d["reference"], c, json.dumps(a["avant"][c], ensure_ascii=False),
                              json.dumps(v, ensure_ascii=False), SOURCE_SAISIE, h) for c, v in d.items() if c != "reference"])
        elif a["type"] == "ajouter_plan":
            con.execute("INSERT INTO saisies_plan (action_id, donnees, source, horodatage, actif) VALUES (?,?,?,?,1)",
                        (action_id, json.dumps(d, ensure_ascii=False), SOURCE_SAISIE, h))
        else:
            con.execute("INSERT INTO offres (action_id, reference, soumissionnaire, montant, date_depot, source, horodatage, "
                        "actif) VALUES (?,?,?,?,?,?,?,1)", (action_id, d["reference"], d["soumissionnaire"], d["montant"],
                                                            d.get("date_depot"), SOURCE_SAISIE, h))
    audit.journaliser_action("confirmation", action_id, role, a["avant"], d)
    return _resultat(a, "execute")


def annuler(action_id: str, role: str) -> dict:
    a = lire(action_id)
    if a is None:
        raise ErreurAction(404, "proposition introuvable")
    with _con() as con:
        if con.execute("UPDATE actions_proposees SET statut='annulee' WHERE id=? AND statut='proposee'",
                       (action_id,)).rowcount != 1:
            raise ErreurAction(409, f"proposition déjà {a['statut']} : seule une proposition en attente s'annule")
    audit.journaliser_action("annulation", action_id, role, a["donnees"], None)
    return _resultat(a, "annule")


def revenir(action_id: str, role: str) -> dict:
    a = lire(action_id)
    if a is None:
        raise ErreurAction(404, "action introuvable")
    with _con() as con:
        if con.execute("UPDATE actions_proposees SET statut='revenue', revenu_le=? WHERE id=? AND statut='executee'",
                       (_maintenant(), action_id)).rowcount != 1:
            raise ErreurAction(409, f"action {a['statut']} : seule une écriture exécutée peut être défaite")
        for table in ("saisies_marches", "corrections_marches", "offres", "saisies_plan"):
            con.execute(f"UPDATE {table} SET actif=0 WHERE action_id=?", (action_id,))
    audit.journaliser_action("retour_arriere", action_id, role, a["donnees"], a["avant"])
    return _resultat(a, "revenu")


# ---------------------------------------------------------------- overlay when reading (ingest_excel.charger)
def version(con) -> str:
    """Part of the data fingerprint (/chat cache): changes with every confirmation and undo."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='actions_proposees'").fetchone():
        return ""
    n = con.execute("SELECT count(*), sum(statut='executee'), sum(statut='revenue') FROM actions_proposees "
                    "WHERE statut IN ('executee', 'revenue')").fetchone()
    return f":{n[1]}-{n[2]}" if n[0] else ""


def surcouche_plan(con, plan: list) -> list:
    """Plan lines added through the assistant (ajouter_plan): appended to the sheet of their tranche, with the badge."""
    from app.marches.models import LignePlan
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='saisies_plan'").fetchone():
        return plan
    for i, d in con.execute("SELECT id, donnees FROM saisies_plan WHERE actif=1 ORDER BY id"):
        d = json.loads(d)
        consultation = d["procedure_prevue"] == "consultation"
        plan.append(LignePlan(feuille="consultation" if consultation else "appel_offres", numero=NUMERO_PLAN + i,
                              objet=d["objet"], cout_estime_dt=d["montant_estime"], procedure=d["procedure_prevue"],
                              dates_prevues={"annonce": d["mois_lancement"], "ouverture": d["date_ouverture_prevue"][:7]},
                              source=SOURCE_SAISIE, badge=BADGE))
    return plan


def surcouche(con, marches: list) -> list:
    from pydantic import TypeAdapter
    from app.marches.models import Marche, OffreSaisie
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='saisies_marches'").fetchone():
        return marches
    for (d,) in con.execute("SELECT donnees FROM saisies_marches WHERE actif=1 ORDER BY id"):
        marches.append(Marche(**json.loads(d), source=SOURCE_SAISIE, badge=BADGE))
    par_ref = {m.reference: m for m in marches if m.reference}
    for ref, champ, v in con.execute("SELECT reference, champ, nouveau FROM corrections_marches WHERE actif=1 ORDER BY id"):
        m = par_ref.get(ref)
        if m and champ in CHAMPS_MARCHE:  # typed like the field (dates stored as ISO text)
            setattr(m, champ, TypeAdapter(Marche.model_fields[champ].annotation).validate_python(json.loads(v)))
            m.champs_saisis = list(dict.fromkeys([*m.champs_saisis, champ]))
            m.badge = BADGE
    for i, ref, s, mt, dd in con.execute("SELECT id, reference, soumissionnaire, montant, date_depot FROM offres "
                                         "WHERE actif=1 ORDER BY id"):
        if ref in par_ref:
            par_ref[ref].offres.append(OffreSaisie(id=i, soumissionnaire=s, montant=mt, date_depot=dd))
    return marches
