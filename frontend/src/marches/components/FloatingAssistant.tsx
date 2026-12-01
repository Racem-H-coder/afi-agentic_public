/**
 * Floating shortcut to the assistant, bottom-left on every page of the site except the assistant itself (the printable
 * documents live outside this layout). The layout keeps its corner free: see MarchesLayout.
 * Not on phones: it would hide content while scrolling, and the sticky header already links to the assistant.
 */
import { useTranslation } from "react-i18next";
import { Link, useLocation } from "react-router";
import { AmineAvatar } from "./AmineAvatar";

export function FloatingAssistant() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  if (pathname.startsWith("/pilot/assistant")) return null;
  const label = t("assistant.ask_name");
  return (
    <div className="no-print group fixed bottom-5 left-5 z-40 max-sm:hidden">
      <Link to="/pilot/assistant" aria-label={label} className="flex flex-col items-center gap-0.5 rounded-full outline-none focus-visible:ring-2 focus-visible:ring-afi-sky">
        <AmineAvatar size="lg" className="shadow-lg transition group-hover:scale-105 lg:size-14" />
        <span className="rounded-full bg-card px-2 text-[11px] font-bold text-afi-navy shadow ring-1 ring-black/5 max-lg:hidden">{t("assistant.name")}</span>
      </Link>
      <span aria-hidden className="pointer-events-none absolute bottom-6 left-full ms-2 hidden whitespace-nowrap rounded-lg bg-afi-navy px-2.5 py-1.5 text-xs font-semibold text-white shadow-lg group-focus-within:block group-hover:block">
        {label}
      </span>
    </div>
  );
}
