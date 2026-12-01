/**
 * Mark of « Amine » (name in i18n: assistant.name): the letter « أ » in a shield, charter colours only, no face.
 * Decorative: the name or an aria-label always comes with it. public/favicon.svg is generated from this same SVG.
 */
import { cn } from "@/lib/utils";

const TAILLES = { sm: "size-6", md: "size-10", lg: "size-16" };

export function AmineMark({ size = "md", className }: { size?: keyof typeof TAILLES; className?: string }) {
  return (
    <svg viewBox="0 0 48 48" aria-hidden="true" focusable="false" className={cn("shrink-0", TAILLES[size], className)}>
      <path d="M24 1L45 8.5V24C45 35.5 36.5 43 24 47C11.5 43 3 35.5 3 24V8.5Z" fill="var(--afi-navy)" />
      <path d="M24 4.5L42 11V24C42 33.5 35 40 24 43.8C13 40 6 33.5 6 24V11Z" fill="none" stroke="var(--afi-sky)" strokeWidth="1" />
      {/* hamza, then alif */}
      <path d="M28.5 11.5C24.5 9.5 20.5 11 20.5 13.8C20.5 16 23 16.8 26 16.2L19 19.2" fill="none" stroke="var(--card)" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M24 23V36" fill="none" stroke="var(--card)" strokeWidth="5.5" strokeLinecap="round" />
    </svg>
  );
}
