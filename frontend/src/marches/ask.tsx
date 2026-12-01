/**
 * Contextual « 💬 ask the assistant » buttons: open the Assistant with a pre-formulated question
 * (filled in, never auto-sent — the user reviews it, and the shared LLM quota is spared).
 * Numbers are written as plain digits so the backend can extract them literally from the question.
 */
import { useNavigate } from "react-router";
import { MessagesSquare } from "lucide-react";
import { Button } from "@/components/ui/button";

export function useAskAssistant() {
  const navigate = useNavigate();
  return (prefill: string) => navigate("/pilot/assistant", { state: { prefill, nonce: Date.now() } });
}

export function AskAssistantButton({ label, question, className }: { label: string; question: string; className?: string }) {
  const ask = useAskAssistant();
  return (
    <Button type="button" variant="outline" onClick={() => ask(question)} className={className}>
      <MessagesSquare className="text-tag-interne" /> {label}
    </Button>
  );
}

/** Plain-digit rendering of a user input amount ("1 230 000,5" -> "1230000.5"). */
export const plain = (s: string) => String(s).replace(/\s/g, "").replace(",", ".");
