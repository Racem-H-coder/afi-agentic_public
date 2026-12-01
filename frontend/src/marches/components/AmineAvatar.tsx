/**
 * Illustrated mascot of the assistant (files in public/amine/, WebP with PNG fallback). For 20 px and under, the favicon
 * and printed documents, use the monogram AmineMark instead.
 */
import { useTranslation } from "react-i18next";
import { isRtl } from "@/i18n";
import { cn } from "@/lib/utils";

const TAILLES = { sm: "size-6", md: "size-9", lg: "size-12", xl: "size-24" };

/** Round portrait, framed on the face. */
export function AmineAvatar({ size = "md", className }: { size?: keyof typeof TAILLES; className?: string }) {
  const { t } = useTranslation();
  return (
    <span className={cn("block shrink-0 overflow-hidden rounded-full border-2 border-afi-sky bg-accent", TAILLES[size], className)}>
      <picture>
        <source srcSet="/amine/amine-buste.webp" type="image/webp" />
        {/* The bust is almost square: the zoom is what frames the face. */}
        <img src="/amine/amine-buste.png" alt={t("assistant.alt")} width={506} height={512} className="size-full origin-[50%_22%] scale-[1.35] object-cover object-top" />
      </picture>
    </span>
  );
}

/** Full-length figure. Mirrored in right-to-left so the open hand still points towards the content. */
export function AminePortrait({ className }: { className?: string }) {
  const { t, i18n } = useTranslation();
  return (
    <picture className={cn("block shrink-0", className)}>
      <source srcSet="/amine/amine-pied.webp" type="image/webp" />
      <img
        src="/amine/amine-pied.png"
        alt={t("assistant.alt")}
        width={496}
        height={714}
        loading="lazy"
        className={cn("h-full w-auto", isRtl(i18n.language) && "-scale-x-100")}
      />
    </picture>
  );
}
