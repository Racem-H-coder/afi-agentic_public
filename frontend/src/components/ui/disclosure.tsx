import { useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

/** Quiet accordion: one-line trigger, content revealed on demand (progressive disclosure). */
export function Disclosure({
  title,
  icon: Icon,
  children,
  defaultOpen = false,
  className,
  size = "md",
}: {
  title: ReactNode;
  icon?: LucideIcon;
  children: ReactNode;
  defaultOpen?: boolean;
  className?: string;
  size?: "sm" | "md";
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className={cn("rounded-xl bg-muted/40", className)}>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className={cn(
          "flex w-full items-center gap-2 text-start font-semibold text-secondary-foreground transition-colors hover:text-afi-navy",
          size === "sm" ? "px-3 py-2 text-xs" : "px-4 py-3 text-sm",
        )}
      >
        {Icon && <Icon className="size-4 shrink-0 text-afi-teal" />}
        <span className="flex-1">{title}</span>
        <ChevronDown className={cn("size-4 shrink-0 text-muted-foreground transition-transform duration-200", open && "rotate-180")} />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
            className="overflow-hidden"
          >
            <div className={cn(size === "sm" ? "px-3 pb-3" : "px-4 pb-4")}>{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
