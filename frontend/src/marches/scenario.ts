/** Demo scenarios (GET /demo-scenarios): the launcher navigates with `state.scenario`; the target page picks it up once. */
import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router";
import type { Message, Scenario } from "@/api/client";

export const VIEW_PATH: Record<Scenario["vue"], string> = {
  cockpit: "/pilot",
  passation: "/pilot/passation",
  execution: "/pilot/execution",
  assistant: "/pilot/assistant",
};

/** The API types `payload` as a free dict; each page reads the fields it needs. */
export type ScenarioPayload = Record<string, unknown>;

const handled = new Set<string>();

/** Scenarios played in the chat: plain questions and charts. */
export const joueDansLeChat = (s: Scenario) => s.action === "chat" || s.action === "graphique";

/** The screen that handles a scenario: chat scenarios always open the Assistant, even when their journey (`vue`) is
 *  another one (n° 15 « préparer un marché » is a passation journey played in the chat). */
export const scenarioPath = (s: Scenario) =>
  joueDansLeChat(s) ? VIEW_PATH.assistant : s.action === "analyse_document" || s.action === "comparatif_offres" ? "/pilot/documents" : VIEW_PATH[s.vue];

/** The question a chat scenario sends, in the UI language (`Scenario.messages`), else the payload's own message. */
export const scenarioMessage = (s: Scenario, loc: (m: Message | null | undefined, fallback?: string | null) => string) =>
  loc(s.messages, typeof s.payload?.message === "string" ? s.payload.message : null);

export function useRunScenario() {
  const navigate = useNavigate();
  return (s: Scenario) =>
    // `vue_prealable`: the view is opened first; the page then offers to continue (nothing is sent yet).
    s.vue_prealable?.ecran === "planning"
      ? navigate("/planning", { state: { suite: s, nonce: Date.now() } })
      : navigate(scenarioPath(s), { state: { scenario: s, nonce: Date.now() } });
}

/**
 * Calls `cb(payload)` when the page is opened by a scenario of type `action` (once per navigation and per
 * consumer). `consumer` lets two hooks react to the same scenario (e.g. a page switching tab + the form filling in).
 */
export function useScenario(action: Scenario["action"], cb: (p: ScenarioPayload, s: Scenario) => void, consumer: string = action) {
  const loc = useLocation();
  const ref = useRef(cb);
  ref.current = cb;
  useEffect(() => {
    const st = loc.state as { scenario?: Scenario; nonce?: number } | null;
    if (!st?.scenario || st.scenario.action !== action) return;
    const key = `${consumer}-${loc.key}-${st.nonce}`;
    if (handled.has(key)) return;
    handled.add(key);
    ref.current(st.scenario.payload ?? {}, st.scenario);
  }, [loc.key, loc.state, action, consumer]);
}

/* Small typed readers for scenario payloads */
export const num = (p: ScenarioPayload, k: string): number | undefined => (typeof p[k] === "number" ? (p[k] as number) : undefined);
export const str = (p: ScenarioPayload, k: string): string | undefined => (typeof p[k] === "string" ? (p[k] as string) : undefined);
