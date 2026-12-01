import type { TFunction } from "i18next";
import type { Alerte } from "@/api/client";

/** What identifies an alert on screen: the marché reference, or « Plan n° X » when the plan line has no marché yet. */
export const alertRef = (a: Alerte, t: TFunction) => a.reference ?? (a.plan_numero != null ? t("cockpit.plan_num", { n: a.plan_numero }) : null);
