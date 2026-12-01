import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center justify-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold w-fit whitespace-nowrap shrink-0 [&>svg]:size-3 transition-colors",
  {
    variants: {
      variant: {
        default: "border-transparent bg-primary text-primary-foreground",
        secondary: "border-transparent bg-secondary text-secondary-foreground",
        outline: "text-foreground bg-card",
        reg: "border-tag-reg/25 bg-tag-reg/10 text-tag-reg",
        interne: "border-tag-interne/25 bg-tag-interne/10 text-tag-interne",
        contrat: "border-tag-contrat/25 bg-tag-contrat/10 text-tag-contrat",
        indicatif: "border-tag-indicatif/25 bg-tag-indicatif/10 text-tag-indicatif",
        rouge: "border-status-red/25 bg-status-red/10 text-status-red",
        orange: "border-status-orange/30 bg-status-orange/10 text-status-orange",
        vert: "border-status-green/25 bg-status-green/10 text-status-green",
        mock: "border-dashed border-afi-orange/50 bg-afi-yellow/15 text-afi-orange",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

function Badge({ className, variant, ...props }: React.ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return <span data-slot="badge" className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
