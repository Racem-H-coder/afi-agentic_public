/**
 * Centralised API client for AFI-Pilot (`/api/marches/*`).
 * Every type comes from `types.ts`, generated from the backend's /openapi.json (`npm run gen:api`):
 * no hand-written API interface lives in the front-end.
 */
import i18n from "@/i18n";
import type { components, operations } from "./types";

type S = components["schemas"];

export type Marche = S["Marche"];
export type LigneSuivi = S["LigneSuivi"];
export type FicheMarche = S["FicheMarche"];
export type Rapprochement = S["Rapprochement"];
export type Alerte = S["Alerte"];
export type ResultatRegle = S["ResultatRegle"];
export type Source = S["Source"];
export type SourceEtiquetee = S["SourceEtiquetee"];
export type Message = S["Message"];
export type Kpis = S["Kpis"];
export type Indicateur = S["Indicateur"];
export type Indicateurs = S["Indicateurs"];
export type RetardLancement = S["RetardLancement"];
export type Ecart = S["Ecart"];
export type Relance = S["Relance"];
export type Echeance = S["Echeance"];
export type Qualite = S["Qualite"];
export type ControlePlan = S["ControlePlan"];
export type SimulationSeuil = S["SimulationSeuil"];
export type SimulationSeuilReponse = S["SimulationSeuilReponse"];
export type CalculPenalites = S["CalculPenalites"];
export type Variation = S["Variation"];
export type ChatRequest = S["Chat"];
export type ReponseChat = S["ReponseChat"];
export type GraphiqueChat = S["GraphiqueChat"];
export type ActionProposee = S["ActionProposee"];
export type ResultatAction = S["ResultatAction"];
export type PageAudit = S["PageAudit"];
export type EntreeAudit = S["EntreeAudit"];
export type OutilsAudit = S["OutilsAudit"];
export type SignalementAudit = S["SignalementAudit"];
export type Prealable = S["Prealable"];
export type AffichageCorrection = S["AffichageCorrection"];
export type Signalement = S["Signalement"];
export type SignalementEnregistre = S["SignalementEnregistre"];
export type Scenario = S["Scenario"];
export type DemandeAvenant = S["DemandeAvenant"];
export type DemandePV = S["DemandePV"];
export type DocumentProjet = S["DocumentProjet"];
export type DemandePreparation = S["DemandePreparation"];
export type Transcription = S["Transcription"];
export type Criticite = S["Criticite"];
export type MarcheCritique = S["MarcheCritique"];
export type CritereCriticite = S["CritereCriticite"];
export type DemandeSynthese = S["DemandeSynthese"];
export type RapportAnalyse = S["RapportAnalyse"];
export type ControleDocument = S["ControleDocument"];
export type DemandeComparaison = S["DemandeComparaison"];
export type Offre = S["Offre"];
type AnalyseQuery = NonNullable<operations["analyser_document_api_marches_documents_analyser_post"]["parameters"]["query"]>;
type ComparaisonQuery = NonNullable<operations["comparer_offres_api_marches_offres_comparer_post"]["parameters"]["query"]>;
export type ArticleDecret = S["ArticleDecret"];
export type DemandePlanification = S["DemandePlanification"];
export type Planification = S["Planification"];
export type Creneau = S["Creneau"];
export type PlanningAnnuel = S["PlanningAnnuel"];
export type MoisPlanning = S["MoisPlanning"];
export type Occupation = S["Occupation"];
export type Tranche = Planification["tranche"];
export type LangueUI = NonNullable<DemandePlanification["langue"]>;

export type Etiquette = ResultatRegle["etiquette"];
export type Nature = NonNullable<SimulationSeuil["nature"]>;
export type Procedure = NonNullable<SimulationSeuil["procedure_choisie"]>;
export type Role = NonNullable<ChatRequest["role"]>;
export type LangueDoc = ArticleDecret["langue"];
export type FormatReponse = ReponseChat["format"];
/** Corrected / completed parameter of the dialogue; the API always sends the values as text (« 450000 », « true »). */
export type CorrectionChat = S["Correction"];
type AuditQuery = NonNullable<operations["journal_audit_api_marches_audit_get"]["parameters"]["query"]>;

/* ---- Transport ---- */
const BASE = (import.meta.env.VITE_API_URL || "/api").replace(/\/$/, "");
const MARCHES = `${BASE}/marches`;

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** Seconds from the Retry-After header of a 429. */
    public retryAfter?: number,
  ) {
    super(message);
  }
}

/** Server limit on a chat message (a longer one is refused with 413). */
export const MESSAGE_MAX = 4000;

const TROP_GROS: [string, string][] = [
  ["/voix/", "voix"],
  ["/documents/analyser", "document"],
  ["/offres/comparer", "offres"],
];

/** Rate and size refusals, worded once in the interface language; every other status keeps the server's text. */
function refus(path: string, res: Response): ApiError | null {
  if (res.status === 429) {
    // Without Retry-After it is not the rate limit (e.g. the PIN lockout): keep the server's wording.
    const n = Math.ceil(Number(res.headers.get("Retry-After")));
    return n > 0 ? new ApiError(429, i18n.t("err.429", { n }), n) : null;
  }
  if (res.status === 413) {
    const route = TROP_GROS.find(([p]) => path.includes(p))?.[1];
    return new ApiError(413, i18n.t(route ? `err.413_${route}` : "err.413"));
  }
  return null;
}

/** 422 of the validation layer on the chat message itself (longer than MESSAGE_MAX). */
async function messageTropLong(res: Response) {
  const body = (await res.json().catch(() => null)) as { detail?: { type?: string; loc?: string[] }[] } | null;
  return Array.isArray(body?.detail) && body.detail.some((d) => d.type === "string_too_long" && d.loc?.join(".") === "body.message");
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) } });
  } catch {
    throw new ApiError(0, i18n.t("err.injoignable"));
  }
  if (!res.ok) {
    const connu = refus(path, res);
    if (connu) throw connu;
    if (res.status === 422 && path.endsWith("/chat") && (await messageTropLong(res.clone()))) throw new ApiError(422, i18n.t("err.422_message"));
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const post = <T>(path: string, body: unknown) => request<T>(path, { method: "POST", body: JSON.stringify(body) });
const query = (params: Record<string, string | number | boolean | null | undefined>) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
};

/** Admin writes: only the id travels in the path or body; who confirms travels in the headers. */
type AdminAuth = { role: Role; pin?: string };
const admin = (path: string, { role, pin }: AdminAuth, body?: unknown) =>
  request<ResultatAction>(`${MARCHES}/admin/${path}`, {
    method: "POST",
    headers: { "X-Role": role, ...(pin ? { "X-Admin-Pin": pin } : {}) },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });

export const api = {
  action: {
    executer: (id: string, auth: AdminAuth) => admin("executer-action", auth, { action_id: id }),
    /** Cancelling a pending proposal writes nothing: role only, no PIN. */
    annuler: (id: string, { role }: AdminAuth) => admin(`annuler-action/${encodeURIComponent(id)}`, { role }),
    revenir: (id: string, auth: AdminAuth) => admin(`revenir/${encodeURIComponent(id)}`, auth),
  },

  health: () => request<S["Sante"]>(`${BASE}/health`),

  marches: () => request<Marche[]>(MARCHES),
  /** Never called with an empty reference (the caller guards it). */
  marche: (ref: string) => request<FicheMarche>(`${MARCHES}/${encodeURIComponent(ref)}`),
  alertes: (aujourdhui?: string) => request<Alerte[]>(`${MARCHES}/alertes${query({ aujourdhui })}`),
  kpis: (aujourdhui?: string) => request<Kpis>(`${MARCHES}/kpis${query({ aujourdhui })}`),
  echeances: (horizon_jours = 90) => request<Echeance[]>(`${MARCHES}/echeances${query({ horizon_jours })}`),
  qualite: () => request<Qualite>(`${MARCHES}/qualite`),
  criticite: (limite: number) => request<Criticite>(`${MARCHES}/criticite${query({ limite })}`),

  /** `langue` = interface language, for `commission_de_la_tranche_libelle`. */
  simulerSeuil: (b: SimulationSeuil) => post<SimulationSeuilReponse>(`${MARCHES}/simuler-seuil`, { ...b, langue: i18n.language as LangueUI }),
  penalites: (b: CalculPenalites) => post<ResultatRegle>(`${MARCHES}/penalites`, b),
  avenant: (b: Variation) => post<ResultatRegle>(`${MARCHES}/avenant`, b),

  planning: (annee: number, langue: LangueUI) => request<PlanningAnnuel>(`${MARCHES}/planning${query({ annee, langue })}`),
  planifier: (b: DemandePlanification) => post<Planification>(`${MARCHES}/planifier`, b),

  chat: (b: ChatRequest) => post<ReponseChat>(`${MARCHES}/chat`, b),
  signaler: (b: Signalement) => post<SignalementEnregistre>(`${MARCHES}/chat/signalement`, b),
  audit: (q: AuditQuery = {}) => request<PageAudit>(`${MARCHES}/audit${query(q)}`),

  article: (numero: string, langue: LangueDoc) => request<ArticleDecret>(`${MARCHES}/articles/${encodeURIComponent(numero)}${query({ langue })}`),
  demoScenarios: () => request<Scenario[]>(`${MARCHES}/demo-scenarios`),
  documentAvenant: (b: DemandeAvenant) => post<DocumentProjet>(`${MARCHES}/documents/avenant`, b),
  documentPV: (b: DemandePV) => post<DocumentProjet>(`${MARCHES}/documents/pv-ouverture`, b),
  documentPreparation: (b: DemandePreparation, aujourdhui?: string) =>
    post<DocumentProjet>(`${MARCHES}/documents/preparation${query({ aujourdhui })}`, b),

  documentSynthese: (b: DemandeSynthese) => post<DocumentProjet>(`${MARCHES}/documents/synthese-dg`, b),

  /** Raw file body (no multipart); `file` is null when a demo `exemple` is asked for. */
  analyserDocument: (file: Blob | null, q: AnalyseQuery, contentType = "application/octet-stream") =>
    request<RapportAnalyse>(`${MARCHES}/documents/analyser${query(q)}`, { method: "POST", body: file, headers: { "Content-Type": contentType } }),
  /** Either structured JSON (offers with lines) or a raw CSV / XLSX file (then base and langue go in the query). */
  comparerOffres: (body: DemandeComparaison | { file: Blob; contentType: string }, q: ComparaisonQuery = {}) =>
    "file" in body
      ? request<DocumentProjet>(`${MARCHES}/offres/comparer${query(q)}`, { method: "POST", body: body.file, headers: { "Content-Type": body.contentType } })
      : post<DocumentProjet>(`${MARCHES}/offres/comparer`, body),

  /** Raw audio body (no multipart). The returned text is shown for review, never sent to /chat automatically. */
  transcrire: (audio: Blob, langue?: "fr" | "ar" | "en") =>
    request<Transcription>(`${MARCHES}/voix/transcrire${langue ? `?langue=${langue}` : ""}`, { method: "POST", body: audio, headers: { "Content-Type": audio.type || "audio/webm" } }),
};
