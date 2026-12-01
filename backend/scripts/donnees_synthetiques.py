"""Synthetic AFI-like Excel files (fictitious objects/companies) with the same layout and traps as the
real ones: 2-row header, lots without N°, text amounts with comma, mixed datetime/text dates, #NUM!,
Excel zero dates (1900), recap lines, a reference-year typo.

    python scripts/donnees_synthetiques.py [dossier]   -> suivi_ao_2026.xlsx, plan_previsionnel_2026.xlsx
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import openpyxl

ZERO = datetime(1900, 1, 15)


def _jalons(ouverture: datetime):
    dl1 = ouverture + timedelta(days=1)
    j120 = dl1 + timedelta(days=120)
    return {21: dl1, 22: dl1 + timedelta(days=60), 23: dl1 + timedelta(days=90), 24: j120, 25: j120 - timedelta(days=45)}


def _ligne(numero=None, ref=None, objet=None, nature=None, delai=None, ouverture=None, ouverture_texte=False,
           progression=None, etat=None, envoi=None, rapport=None, attributaire=None, montant=None, ca=True,
           plan="2026-03-03", num_err=False, zero_dates=False):
    r = [None] * 38
    r[1], r[2], r[3], r[5], r[6], r[10] = numero, ref, objet, nature, delai, progression
    r[9] = etat
    r[11] = datetime.fromisoformat(plan) if plan and plan[0].isdigit() else plan
    if ouverture:
        o = datetime.fromisoformat(ouverture)
        r[14] = o.strftime("%d/%m/%Y %H:%M") if ouverture_texte else o
        r[4] = f"{(o + timedelta(days=121)):%d/%m/%Y}\nالأيام المتبقية : 0"
        for k, v in _jalons(o).items():
            r[k] = v
        r[13] = o - timedelta(days=32)
    if envoi:
        e = datetime.fromisoformat(envoi)
        r[16], r[17] = e, e + timedelta(days=15)  # same habit as the real file: +15 calendar days
    if rapport:
        r[18] = datetime.fromisoformat(rapport)
    r[20] = "Oui"
    if attributaire or montant:
        r[27], r[28] = datetime(2026, 9, 11), "Approuvé"
        r[29] = attributaire or "غير مثمر"
        if ca:
            r[30], r[31], r[32] = "201", "24/09/2026", "Approuvé"
        r[35] = montant
    if num_err:
        r[4] = "#NUM!"
    if zero_dates:
        r[17] = ZERO
        for k in (21, 22, 23, 24, 25):
            r[k] = ZERO.replace(month=1 + k % 4)
    r[36], r[37] = ref, objet
    return r


SUIVI = [
    _ligne(1, "01/2025", "أشغال تهيئة المنطقة الصناعية ألفا", "عادية", 360, "2026-05-19T09:30",
           progression="صاحب الصفقة: STE ALPHA TRAVAUX في انتظار ابرام العقد", envoi="2026-05-22",
           rapport="2026-07-06", attributaire="STE ALPHA TRAVAUX", montant="1250000,500"),
    _ligne(2, "02/2026", "مهمة إدارة و تنسيق و مراقبة أشغال تهيئة المنطقة الصناعية ألفا", "عادية", 360,
           "2026-05-20T09:30", progression="صاحب الصفقة: BUREAU BETA في انتظار ابرام العقد", envoi="2026-06-03",
           rapport="2026-07-24", attributaire="BUREAU BETA", montant="98000,000"),
    _ligne(3, "القسط 1 03/2026", "تنظيم دورات تكوينية لفائدة أعوان الوكالة", "عادية", 180, "2026-05-25T09:30",
           ouverture_texte=True, progression="صاحب الصفقة: FORMA PLUS في انتظار ابرام العقد", envoi="2026-06-09",
           rapport="2026-08-04", attributaire="FORMA PLUS", montant="12000,000"),
    _ligne(None, "القسط 2 03/2026", None, "عادية", 180, "2026-05-25T09:30", ouverture_texte=True,
           progression="قسط غير مثمر", envoi="2026-06-09", rapport="2026-08-04", montant="غير مثمر "),
    _ligne(None, "القسط 3 03/2026", None, "عادية", 180, "2026-05-25T09:30", ouverture_texte=True,
           progression="صاحب الصفقة: FORMA PLUS في انتظار ابرام العقد", envoi="2026-06-09", rapport="2026-08-04",
           attributaire="FORMA PLUS", montant="8000,000"),
    _ligne(None, "القسط 4 03/2026", None, "عادية", 180, "2026-05-25T09:30", ouverture_texte=True,
           progression="صاحب الصفقة: FORMA PLUS في انتظار ابرام العقد", envoi="2026-06-09", rapport="2026-08-04",
           attributaire="FORMA PLUS", montant="5000,000"),
    _ligne(4, "04/2026", 'اقتناء منظومات اعلامية "تراخيص برمجيات مكتبية"', "وفق الإجراءات المبسطة", 60,
           "2026-06-08T09:30", ouverture_texte=True, progression="صاحب الصفقة: INFO GAMMA في انتظار ابرام العقد",
           envoi="2026-06-15", rapport="2026-09-02", attributaire="INFO GAMMA", montant="245000,000", num_err=True),
    _ligne(5, "05/2026 القسط الأول", "اقتناء مواد مكتبية ومستهلكات الطابعات لفائدة الوكالة", "وفق الإجراءات المبسطة",
           20, "2026-08-10T09:30", ouverture_texte=True, etat="بصدد التقييم منذ :\n80 يوما",
           progression="صاحب الصفقة:  في انتظار ابرام العقد", envoi="2026-08-19"),
    _ligne(None, "05/2026 القسط الثاني", None, None, None, "2026-08-10T09:30", ouverture_texte=True,
           progression="صاحب الصفقة:  في انتظار ابرام العقد"),
    _ligne(6, "06/2026", "تأمين أسطول السيارات للوكالة", "إطارية", 365, "2026-08-21T09:30", ouverture_texte=True,
           etat="بصدد التقييم منذ :\n66 يوما", progression="صاحب الصفقة:  في انتظار ابرام العقد", envoi="2026-09-02"),
    _ligne(7, "07/2026", "أشغال تكملة تهيئة المنطقة الصناعية دلتا للمرة الثالثة", "عادية", 200, "2026-08-17T09:30",
           ouverture_texte=True, progression="طلب عروض غير مثمر", envoi="2026-08-17", rapport="2026-09-01",
           montant="غير مثمر "),
    _ligne(8, "08/2026", "اقتناء وسائل نقل لفائدة الوكالة (للمرة الثانية)", "وفق الإجراءات المبسطة", 90,
           "2026-12-01T09:30", ouverture_texte=True, plan="غير مبرمج بالمخطط",
           progression="صاحب الصفقة:  في انتظار ابرام العقد"),
    _ligne(9, None, "دراسة تهيئة المنطقة الصناعية إبسيلون", "عادية", None, None, num_err=True, zero_dates=True,
           progression="صاحب الصفقة:  في انتظار ابرام العقد", plan="2026-10-01"),
]
SUIVI[-1][7] = "لم يرد إلى غاية هذا التاريخ 16/11/2026"

PLAN_AO = [  # numero, objet, k DT, délai, mode, procédure, financement
    (1, "أشغال تهيئة المنطقة الصناعية ألفا", 1000, 360, "طلب عروض", "عادي", "الوكالة"),
    (2, "مهمة إدارة و تنسيق و مراقبة أشغال تهيئة المنطقة الصناعية ألفا", 80, 360, "طلب عروض", "إجراءات مبسطة", "الدولة"),
    (3, "أشغال تكملة تهيئة المنطقة الصناعية دلتا", 600, 200, "طلب عروض", "عادية", "الدولة"),
    (4, "إنجاز مشروع نموذجي بالمنطقة الصناعية غاما بإعتماد الطاقة الشمسية", 430, 130, "طلب عروض",
     "وفق الإجراءات المبسطة", "الوكالة"),
    (5, "دراسة تهيئة المنطقة الصناعية إبسيلون", 120, 150, "طلب عروض", "عادي", "الوكالة"),
]
PLAN_CS = [(1, "الدراسة المرورية للمنطقة الصناعية ألفا", 30, 30, "الوكالة"),
           (2, "أشغال تركيز شبكة التنوير العمومي بالمنطقة الصناعية دلتا", 130, 120, "ميزانية الوكالة")]
MOIS = ["فيفري 2026", "مارس 2026", "أفريل 2026", "أفريل 2026", "ماي 2026", "جوان 2026", "جويلية وأوت 2026",
        "جوان 2026", "حانفي 2027"]


def ecrire(dossier: Path) -> tuple[Path, Path]:
    dossier.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "آجال الصفقات"
    ws.cell(2, 74, 4); ws.cell(2, 75, 9)
    ws.cell(3, 9, "جدول متابعة (données synthétiques)")
    entetes = [None, "N°", "Référence AO/CS", "Objet", "J120", "Nature d'AO", "Les délais contractuels par jour"]
    ws.cell(6, 2, "Appel d'offres")  # group row, then column row (as in the real file)
    for j, v in enumerate(entetes):
        ws.cell(7, j + 1, v)
    for i, r in enumerate(SUIVI):
        for j, v in enumerate(r):
            if v is not None:
                ws.cell(8 + i, j + 1, v)
    n = 8 + len(SUIVI) + 2
    ws.cell(n, 5, "المنجزة"); ws.cell(n, 6, "المدرجة بالمخطط")
    ws.cell(n + 1, 4, "عدد طلبات عروض الدراسات"); ws.cell(n + 1, 5, 1); ws.cell(n + 1, 6, 2)
    suivi = dossier / "suivi_ao_2026.xlsx"
    wb.save(suivi)

    wb = openpyxl.Workbook()
    ao = wb.active
    ao.title = "طلبات العروض"
    ao.append([None, "الوكالة العقارية الصناعية (données synthétiques)"])
    ao.append(["رقم", "الموضوع ", "الكلفة التقديرية بالألف دينار", "آجال الإنجاز", "طريقة الإبرام", "الإجراءات",
               "مصدر التمويل", "التاريخ التقديري"])
    ao.append([None] * 7 + ["لإعداد كراس الشروط"])
    for p in PLAN_AO:
        ao.append(list(p) + MOIS)
    ao.append(["الكلفة الجملية بالألف دينار", None, sum(p[2] for p in PLAN_AO)])
    cs = wb.create_sheet("الإستشارات")
    cs.append(["رقم", "الموضوع ", "الكلفة التقديرية بالألف دينار", "آجال الإنجاز", "التمويل"])
    for p in PLAN_CS:
        cs.append(list(p) + MOIS)
    plan = dossier / "plan_previsionnel_2026.xlsx"
    wb.save(plan)
    return suivi, plan


if __name__ == "__main__":
    print(ecrire(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/synthetique")))
