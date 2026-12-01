/** Keeps a rendering error inside the page area: the navigation stays usable, never a blank screen. */
import { Component, type ErrorInfo, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";

function Fallback({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const { t } = useTranslation();
  return (
    <div role="alert" className="my-6 rounded-2xl border border-status-red/25 bg-status-red/5 p-6">
      <h2 className="flex items-center gap-2 text-base font-bold text-status-red">
        <AlertTriangle className="size-5" /> {t("crash.title")}
      </h2>
      <p className="mt-1 text-sm text-muted-foreground">{t("crash.sub")}</p>
      <p dir="ltr" className="mt-2 break-all text-start font-mono text-[11px] text-muted-foreground">
        {error.message}
      </p>
      <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>
        <RotateCw /> {t("common.retry")}
      </Button>
    </div>
  );
}

/** `resetKey` (the route) clears the error when the user navigates elsewhere. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, { error: Error | null }> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(error, info.componentStack);
  }

  componentDidUpdate(prev: { resetKey?: string }) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null });
  }

  render() {
    return this.state.error ? <Fallback error={this.state.error} onRetry={() => this.setState({ error: null })} /> : this.props.children;
  }
}
