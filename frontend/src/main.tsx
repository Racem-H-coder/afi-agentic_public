import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { MotionConfig } from "motion/react";
import "./i18n";
import "./index.css";
import App from "./App";
import { TooltipProvider } from "@/components/ui/tooltip";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <TooltipProvider delayDuration={150}>
        <App />
      </TooltipProvider>
    </MotionConfig>
  </StrictMode>,
);
