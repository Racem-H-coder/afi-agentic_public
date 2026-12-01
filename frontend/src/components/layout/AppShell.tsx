import { Link, NavLink, Outlet } from "react-router";
import { useTranslation } from "react-i18next";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { LlmStatus } from "./LlmStatus";
import { RoleSelect } from "./RoleSelect";
import { AmineAvatar } from "@/marches/components/AmineAvatar";

/** AFI-Pilot has its own site (Dalila, thématique 1, is a separate application). */
export function AppShell() {
  const { t } = useTranslation();

  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-40 border-b bg-white/85 backdrop-blur-md supports-[backdrop-filter]:bg-white/70">
        {/* One 64px row on every screen size; height mirrored in --hdr (index.css). */}
        <div className="mx-auto flex h-[calc(var(--hdr)-3px)] max-w-[1500px] items-center gap-3 px-3 sm:px-5">
          {/* Logo: top-left in LTR (charter p.17); mirrors to the inline start in RTL */}
          <NavLink to="/pilot" className="flex min-w-0 items-center gap-2.5" aria-label={t("app.agency")}>
            <img src="/logo-afi.png" alt={`AFI — ${t("app.agency")}`} className="h-9 w-auto shrink-0 sm:h-11" />
            <div className="min-w-0 leading-tight max-sm:hidden">
              <div className="truncate text-[15px] font-bold text-afi-navy">{t("app.name")}</div>
              <div className="truncate text-[11px] text-muted-foreground">
                {t("app.tagline")}
                <span className="max-md:hidden"> · {t("app.agency")}</span>
              </div>
            </div>
          </NavLink>

          <Link to="/pilot/assistant" aria-label={t("assistant.ask_name")} title={t("assistant.tagline")} className="flex shrink-0 items-center gap-1.5 border-s ps-3 max-sm:border-0 max-sm:ps-0">
            <AmineAvatar size="sm" className="size-8" />
            <span className="text-sm font-bold text-afi-navy max-md:hidden">{t("assistant.name")}</span>
          </Link>

          <div className="ms-auto flex shrink-0 items-center gap-1.5 sm:gap-2">
            <LlmStatus />
            <RoleSelect />
            <LanguageSwitcher />
          </div>
        </div>
        {/* Brand stripe in the logo colours */}
        <div className="flex h-[3px]">
          <span className="flex-[5] bg-afi-navy" />
          <span className="flex-[3] bg-afi-teal" />
          <span className="flex-[2] bg-afi-green" />
          <span className="flex-[1.5] bg-afi-orange" />
          <span className="flex-1 bg-afi-yellow" />
        </div>
      </header>
      <Outlet />
    </div>
  );
}
