import { NavLink, Outlet, useLocation } from "react-router";
import { useTranslation } from "react-i18next";
import { AnimatePresence, motion } from "motion/react";
import { BotMessageSquare, CalendarDays, FileSearch, Gauge, Hammer, Landmark, ScrollText, Shield } from "lucide-react";
import { PageTransition } from "@/components/motion";
import { DemoLauncher } from "./components/DemoBar";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { FloatingAssistant } from "./components/FloatingAssistant";
import { cn } from "@/lib/utils";

export const VIEWS = [
  { to: "/pilot", key: "cockpit", icon: Gauge, end: true },
  { to: "/pilot/passation", key: "passation", icon: Landmark },
  { to: "/pilot/execution", key: "execution", icon: Hammer },
  { to: "/planning", key: "planning", icon: CalendarDays },
  { to: "/pilot/assistant", key: "assistant", icon: BotMessageSquare },
  { to: "/pilot/documents", key: "documents", icon: FileSearch },
  { to: "/pilot/audit", key: "audit", icon: ScrollText },
  { to: "/securite", key: "securite", icon: Shield },
] as const;

export default function MarchesLayout() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const isActive = (to: string, end?: boolean) => (end ? pathname === to || pathname.startsWith("/pilot/marche") : pathname.startsWith(to));

  return (
    <div className="mx-auto flex max-w-[1500px] gap-6 px-3 sm:px-5">
      {/* Sidebar (desktop) — sits on the inline start, so it moves to the right in Arabic */}
      <aside className="sticky top-[var(--hdr)] hidden h-[calc(100dvh-var(--hdr))] w-60 shrink-0 flex-col py-5 ltr:pb-28 lg:flex">
        <nav className="flex flex-col gap-1">
          {VIEWS.map(({ to, key, icon: Icon, ...rest }) => {
            const active = isActive(to, "end" in rest);
            return (
              <NavLink
                key={key}
                to={to}
                end={"end" in rest}
                className={cn(
                  "group relative flex items-center gap-3 rounded-lg px-3 py-2.5 transition-colors",
                  active ? "text-afi-navy" : "text-muted-foreground hover:bg-muted/70 hover:text-afi-navy",
                )}
              >
                {active && (
                  <motion.span
                    layoutId="side-active"
                    className="absolute inset-0 rounded-lg bg-white shadow-sm ring-1 ring-afi-navy/10"
                    transition={{ type: "spring", stiffness: 450, damping: 36 }}
                  >
                    <span className="absolute inset-y-2 start-0 w-1 rounded-full bg-gradient-to-b from-afi-sky to-afi-navy" />
                  </motion.span>
                )}
                <Icon className={cn("relative size-[18px] shrink-0", active && "text-afi-blue")} />
                <span className="relative min-w-0">
                  <span className="block text-sm font-semibold leading-tight">{t(`nav.${key}`)}</span>
                  <span className="block truncate text-[11px] text-muted-foreground">{t(`nav.${key}_desc`)}</span>
                </span>
              </NavLink>
            );
          })}
        </nav>

        <div className="mt-4 border-t pt-4">
          <DemoLauncher variant="sidebar" />
        </div>
      </aside>

      <div className="min-w-0 flex-1 pb-10 sm:pb-24 lg:pb-10 lg:rtl:pl-16">
        {/* Mobile / tablet nav: horizontally scrollable pills */}
        <nav className="scrollbar-none sticky top-[var(--hdr)] z-30 -mx-3 flex gap-1.5 overflow-x-auto border-b bg-background/90 px-3 py-2 backdrop-blur lg:hidden sm:-mx-5 sm:px-5">
          {VIEWS.map(({ to, key, icon: Icon, ...rest }) => {
            const active = isActive(to, "end" in rest);
            return (
              <NavLink
                key={key}
                to={to}
                end={"end" in rest}
                className={cn(
                  "flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors",
                  active ? "border-afi-navy bg-afi-navy text-white" : "bg-card text-muted-foreground",
                )}
              >
                <Icon className="size-3.5" />
                {t(`nav.${key}`)}
              </NavLink>
            );
          })}
          <DemoLauncher variant="pill" />
        </nav>

        <AnimatePresence mode="wait">
          <PageTransition k={pathname}>
            <ErrorBoundary resetKey={pathname}>
              <Outlet />
            </ErrorBoundary>
          </PageTransition>
        </AnimatePresence>
      </div>
      <FloatingAssistant />
    </div>
  );
}
