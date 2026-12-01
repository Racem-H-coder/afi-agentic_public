/**
 * Amine greeting the user on the empty chat: a short video of him waving, then frozen on its last frame, while his bubble
 * is typed letter by letter. Purely decorative and never blocking; remounting (new conversation) plays it again.
 * With reduced motion, a blocked autoplay or a playback error: the still last frame, with no message.
 */
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { isRtl } from "@/i18n";
import { cn } from "@/lib/utils";
import "./AmineAccueil.css";

const DELAI_LETTRE = 35;
/** Second of the video where the hand goes up: the typing starts there. */
const LEVER_MAIN = 1;
/** Typing starts anyway if the video has not got that far (very slow loading). */
const ATTENTE_MAX = 3000;

const sansMouvement = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Mounted with `key={texte}`, so a language change restarts the typing. */
function Saisie({ texte, actif }: { texte: string; actif: boolean }) {
  const [n, setN] = useState(() => (sansMouvement() ? texte.length : 0));

  useEffect(() => {
    if (!actif || n >= texte.length) return;
    const id = setTimeout(() => setN(n + 1), n === 0 ? 0 : DELAI_LETTRE);
    return () => clearTimeout(id);
  }, [n, texte, actif]);

  // The untyped part stays in the layout, so the lines never reflow while typing.
  return (
    <span aria-hidden>
      {texte.slice(0, n)}
      <span className="amine-todo">{texte.slice(n)}</span>
    </span>
  );
}

export function AmineAccueil() {
  const { t, i18n } = useTranslation();
  const texte = t("assistant.greeting");
  const video = useRef<HTMLVideoElement>(null);
  const [fixe, setFixe] = useState(sansMouvement);
  const [saisie, setSaisie] = useState(false);

  const abandonner = () => {
    setFixe(true);
    setSaisie(true);
  };

  useEffect(() => {
    // `autoPlay` alone fails silently when the browser blocks it: asking again tells us.
    video.current?.play().catch(abandonner);
    const id = setTimeout(() => setSaisie(true), ATTENTE_MAX);
    return () => clearTimeout(id);
  }, []);

  // Same box for the video and the still image, reserved before loading. Mirrored in right-to-left.
  const media = cn("amine-media block aspect-[300/360] h-[13.8rem] w-auto sm:h-[16.1rem]", isRtl(i18n.language) && "-scale-x-100");

  return (
    <div className="relative flex flex-col items-center">
      <p className="relative mb-3 max-w-full rounded-2xl bg-accent px-4 py-2 text-sm font-bold text-afi-navy ring-1 ring-afi-sky/40">
        {/* Full text for screen readers from the start; the typed copy is visual only */}
        <span className="sr-only" aria-live="polite">{texte}</span>
        <Saisie key={texte} texte={texte} actif={saisie} />
        <span aria-hidden className="absolute -bottom-1.5 left-1/2 size-3 -translate-x-1/2 rotate-45 border-b border-r border-afi-sky/40 bg-accent" />
      </p>
      {fixe ? (
        <picture>
          <source srcSet="/amine/amine-salut-fin.webp" type="image/webp" />
          <img src="/amine/amine-salut-fin.png" alt={t("assistant.alt")} width={300} height={360} className={media} />
        </picture>
      ) : (
        <video
          ref={video}
          autoPlay
          muted
          playsInline
          preload="auto"
          poster="/amine/amine-salut-fin.webp"
          width={300}
          height={360}
          disablePictureInPicture
          aria-label={t("assistant.alt")}
          className={media}
          onTimeUpdate={(e) => e.currentTarget.currentTime >= LEVER_MAIN && setSaisie(true)}
          onError={abandonner}
        >
          <source src="/amine/amine-salut.webm" type="video/webm" />
          {/* The error of the last source means that none could be played */}
          <source src="/amine/amine-salut.mp4" type="video/mp4" onError={abandonner} />
        </video>
      )}
    </div>
  );
}
