import { useId } from "react";
import { motion } from "motion/react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export interface TabItem<T extends string> {
  value: T;
  label: string;
  icon?: LucideIcon;
  count?: number;
}

/**
 * Segmented tabs with a sliding pill. Panels are rendered by the caller with `hidden={value !== x}`
 * so that inactive panels stay mounted (scenario hooks keep working, state is preserved).
 */
export function Tabs<T extends string>({
  items,
  value,
  onChange,
  className,
}: {
  items: TabItem<T>[];
  value: T;
  onChange: (v: T) => void;
  className?: string;
}) {
  const id = useId();
  return (
    <div role="tablist" className={cn("scrollbar-none flex w-full gap-1 overflow-x-auto rounded-xl bg-muted/70 p-1 sm:w-fit", className)}>
      {items.map(({ value: v, label, icon: Icon, count }) => {
        const active = v === value;
        return (
          <button
            key={v}
            role="tab"
            aria-selected={active}
            onClick={() => onChange(v)}
            className={cn(
              "relative flex flex-1 shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-lg px-4 py-2 text-sm font-semibold transition-colors sm:flex-none",
              active ? "text-afi-navy" : "text-muted-foreground hover:text-afi-navy",
            )}
          >
            {active && (
              <motion.span
                layoutId={`tab-pill-${id}`}
                className="absolute inset-0 rounded-lg bg-white shadow-sm"
                transition={{ type: "spring", stiffness: 450, damping: 36 }}
              />
            )}
            {Icon && <Icon className="relative size-4" />}
            <span className="relative">{label}</span>
            {count !== undefined && (
              <span className={cn("num relative rounded-full px-1.5 text-[11px]", active ? "bg-afi-navy/10" : "bg-background/70")}>{count}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
