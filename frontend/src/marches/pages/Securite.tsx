import { useTranslation } from "react-i18next";
import {
  AppWindow, ArrowDown, Bot, Calculator, Cloud, DatabaseZap, FileLock2, Gauge, KeyRound, Library, Lock, Mic, PenLine,
  Network, Scale, ScrollText, Server, ShieldAlert, ShieldCheck, Users,
  type LucideIcon,
} from "lucide-react";
import { api } from "@/api/client";
import { usePolling } from "@/hooks/usePolling";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { fmtDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { PageHeader } from "../components/common";

function Bloc({ icon: Icon, titre, desc, className, children }: { icon: LucideIcon; titre: string; desc: string; className?: string; children?: React.ReactNode }) {
  return (
    <div className={cn("min-w-0 rounded-xl border bg-card p-3", className)}>
      <div className="flex items-center gap-2 text-sm font-bold text-afi-navy">
        <Icon className="size-4 shrink-0 text-afi-blue" />
        <span className="min-w-0">{titre}</span>
      </div>
      <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{desc}</p>
      {children}
    </div>
  );
}

const Fleche = () => <ArrowDown className="mx-auto my-1.5 size-5 text-afi-blue" aria-hidden />;

const Modele = ({ nom }: { nom: string }) => (
  <bdi dir="auto" className="mt-2 inline-block rounded bg-muted px-1.5 py-0.5 font-mono text-[11px]">
    {nom}
  </bdi>
);

function Schema() {
  const { t } = useTranslation();
  const bloc = (icon: LucideIcon, key: string, className?: string) => (
    <Bloc icon={icon} titre={t(`secu.${key}`)} desc={t(`secu.${key}_d`)} className={className} />
  );
  return (
    <div>
      <div className="mx-auto max-w-md">{bloc(AppWindow, "browser", "text-center [&>div]:justify-center")}</div>
      <Fleche />
      <div className="mx-auto max-w-md">{bloc(Server, "api", "border-afi-navy/40 text-center [&>div]:justify-center")}</div>
      <Fleche />
      <div className="rounded-2xl border border-dashed border-afi-navy/25 p-2 sm:p-3">
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
          {bloc(Calculator, "rules")}
          {bloc(Library, "corpus")}
          {bloc(DatabaseZap, "db")}
          {bloc(ScrollText, "journal")}
        </div>
        <div className="mt-2 rounded-xl border border-afi-blue/30 bg-accent/40 p-3">
          <div className="flex items-center gap-2 text-sm font-bold text-afi-navy">
            <Bot className="size-4 shrink-0 text-afi-blue" />
            {t("secu.agent")}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">{t("secu.agent_d")}</p>
          <div className="mt-2 grid gap-2 md:grid-cols-3">
            <Bloc icon={Cloud} titre={t("secu.cloud")} desc={t("secu.cloud_d")}>
              <div className="flex flex-col items-start">
                <Modele nom={`gpt-oss-120b (${t("secu.m_pitch")})`} />
                <Modele nom={`gpt-oss-20b (${t("secu.m_dev")})`} />
              </div>
            </Bloc>
            <Bloc icon={Lock} titre={t("secu.local")} desc={t("secu.local_d")} className="border-tag-interne/40">
              <Modele nom="qwen2.5 7B" />
            </Bloc>
            <Bloc icon={Mic} titre={t("secu.whisper")} desc={t("secu.whisper_d")} className="border-dashed">
              <Modele nom="Whisper · Groq" />
            </Bloc>
          </div>
        </div>
      </div>
    </div>
  );
}

function Statut() {
  const { t } = useTranslation();
  const { data: h, down } = usePolling(api.health);
  const lignes: [string, React.ReactNode][] = h
    ? [
        ["status", h.status === "ok" ? <Badge variant="vert">{t("secu.ok")}</Badge> : h.status],
        ["version", <bdi dir="ltr">{`${h.version} · ${h.commit}`}</bdi>],
        [
          "engine",
          h.llm.actif ? (
            <bdi dir="ltr">{[h.llm.provider, h.llm.modele, h.llm.usage].filter(Boolean).join(" · ")}</bdi>
          ) : (
            t("llm.off")
          ),
        ],
        ["confidential", t(h.confidentiel_disponible ? "secu.yes" : "secu.no")],
        ["ingestion", h.base.ingeree_le ? fmtDateTime(h.base.ingeree_le) : "—"],
      ]
    : [];
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Gauge className="size-4 text-afi-blue" />
          {t("secu.live")}
        </CardTitle>
      </CardHeader>
      <CardContent>
        {down ? (
          <p className="text-sm text-status-red">{t("common.backend_down")}</p>
        ) : (
          <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
            {lignes.map(([k, v]) => (
              <div key={k} className="min-w-0">
                <dt className="text-xs text-muted-foreground">{t(`secu.${k}`)}</dt>
                <dd className="mt-0.5 break-words text-sm font-semibold">{v}</dd>
              </div>
            ))}
          </dl>
        )}
        <p className="mt-3 text-[11px] text-muted-foreground">
          <bdi dir="ltr">GET /api/health</bdi> · {t("secu.refresh")}
        </p>
      </CardContent>
    </Card>
  );
}

const GARDES: { key: string; icon: LucideIcon }[] = [
  { key: "g_subst", icon: Scale },
  { key: "g_inj", icon: ShieldAlert },
  { key: "g_conf", icon: FileLock2 },
  { key: "g_write", icon: PenLine },
  { key: "g_access", icon: Users },
  { key: "g_secrets", icon: KeyRound },
  { key: "g_api", icon: ShieldCheck },
  { key: "g_api2", icon: Server },
  { key: "g_proxy", icon: Network },
];

/** Rows of docs/SECURITE.md; the proving tests are file names, not translated. */
const MENACES: [string, string][] = [
  ["t1", "test_analyse_document.py · test_redaction.py · test_agent.py"],
  ["t2", "test_actions_admin.py · test_agent.py"],
  ["t3", "test_confidentiel.py"],
  ["t4", "test_actions_admin.py"],
  ["t5", "test_securite.py"],
  ["t6", "test_securite.py"],
  ["t7", "test_securite.py"],
  ["t8", "test_securite.py"],
  ["t9", "test_api.py · test_analyse_document.py"],
  ["t11", "frontend/vite.config.ts"],
  ["t10", "pip-audit"],
];

const MODELES: [string, string][] = [
  ["openai/gpt-oss-120b · Groq", "mo1"],
  ["openai/gpt-oss-20b · Groq", "mo2"],
  ["qwen2.5 7B · Ollama", "mo3"],
  ["whisper-large-v3-turbo · Groq", "mo4"],
];

function Menaces() {
  const { t } = useTranslation();
  const ligne = "grid gap-1 py-2.5 md:grid-cols-[1.1fr_2fr_1.2fr] md:gap-4";
  return (
    <Card className="gap-2">
      <CardHeader>
        <CardTitle>{t("secu.threats")}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className={cn(ligne, "border-b text-xs font-bold text-muted-foreground max-md:hidden")}>
          <span>{t("secu.th_menace")}</span>
          <span>{t("secu.th_parade")}</span>
          <span>{t("secu.th_preuve")}</span>
        </div>
        {MENACES.map(([k, preuve]) => (
          <div key={k} className={cn(ligne, "border-b border-dashed last:border-0")}>
            <span className="text-[13px] font-semibold text-afi-navy">{t(`secu.${k}`)}</span>
            <span className="text-[13px] text-muted-foreground">{t(`secu.${k}_d`)}</span>
            <bdi dir="ltr" className="min-w-0 break-words font-mono text-[11px] text-muted-foreground rtl:text-right">
              {preuve}
            </bdi>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function Modeles() {
  const { t } = useTranslation();
  return (
    <Card className="gap-2">
      <CardHeader>
        <CardTitle>{t("secu.models")}</CardTitle>
      </CardHeader>
      <CardContent>
        <dl className="grid gap-3 sm:grid-cols-2">
          {MODELES.map(([nom, k]) => (
            <div key={k} className="rounded-xl border p-3">
              <dt>
                <bdi dir="ltr" className="font-mono text-xs font-bold text-afi-navy">
                  {nom}
                </bdi>
              </dt>
              <dd className="mt-1 text-[13px] leading-relaxed text-muted-foreground">{t(`secu.${k}`)}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}

const PRODUCTION = ["p_proxy", "p_https", "p_sso", "p_host", "p_persist"];

export default function Securite() {
  const { t } = useTranslation();
  return (
    <div className="space-y-5">
      <PageHeader title={t("secu.title")} subtitle={t("secu.subtitle")} />

      <Card>
        <CardHeader>
          <CardTitle>{t("secu.arch")}</CardTitle>
        </CardHeader>
        <CardContent>
          <Schema />
        </CardContent>
      </Card>

      <Statut />

      <section>
        <h2 className="mb-3 text-base font-bold text-afi-navy">{t("secu.guards")}</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {GARDES.map(({ key, icon: Icon }) => (
            <Card key={key} className="gap-2 py-4">
              <CardContent>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="flex min-w-0 items-center gap-2 text-sm">
                    <Icon className="size-4 shrink-0 text-afi-blue" />
                    {t(`secu.${key}`)}
                  </CardTitle>
                  <Badge variant="vert">{t("secu.in_place")}</Badge>
                </div>
                <p className="mt-2 text-[13px] leading-relaxed text-muted-foreground">{t(`secu.${key}_d`)}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      <Menaces />
      <Modeles />

      <Card className="gap-3 border border-afi-orange/40">
        <CardHeader>
          <CardTitle>{t("secu.prod")}</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">{t("secu.prod_intro")}</p>
          <ul className="mt-2 list-disc space-y-1 ps-5 text-sm">
            {PRODUCTION.map((k) => (
              <li key={k}>{t(`secu.${k}`)}</li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-muted-foreground">{t("secu.limits")}</p>
        </CardContent>
      </Card>
    </div>
  );
}
