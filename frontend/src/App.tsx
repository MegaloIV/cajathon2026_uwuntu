import { AnimatePresence } from "motion/react";
import { useCallback, useState, type ReactNode } from "react";
import { Intro } from "./components/Intro";
import { AppShell } from "./components/shell/AppShell";
import { MODULES, type ModuleId } from "./components/shell/modules";
import { Toasts } from "./components/toast/Toasts";
import { ExposureView } from "./features/exposure/ExposureView";
import { LoginScreen } from "./features/auth/LoginScreen";
import { WelcomeTransition } from "./features/auth/WelcomeTransition";
import { ManagerOnly } from "./features/auth/ManagerOnly";
import { RegionNotice } from "./features/auth/RegionNotice";
import { isManager } from "./features/auth/roleLabel";
import { useAuth } from "./features/auth/useAuth";
import { EvaluationView } from "./features/evaluation/EvaluationView";
import { HomeView } from "./features/home/HomeView";
import { evaluationFromUrl, setEvaluationInUrl } from "./features/history/evaluationUrl";
import { HistoryView } from "./features/history/HistoryView";
import { PlanningView } from "./features/planning/PlanningView";
import { PortfolioView } from "./features/portfolio/PortfolioView";
import { RestructuringView } from "./features/restructuring/RestructuringView";
import {
  restructuringFromUrl,
  setRestructuringInUrl,
} from "./features/restructuring/restructuringUrl";

const VIEWS: Record<Exclude<ModuleId, "home">, ReactNode> = {
  evaluation: <EvaluationView />,
  history: <HistoryView />,
  restructuring: <RestructuringView />,
  planning: <PlanningView />,
  portfolio: <PortfolioView />,
  exposure: <ExposureView />,
};

// Vistas que la API limita a la región del gerente regional (perfiles.region).
const REGION_SCOPED = new Set<ModuleId>([
  "history",
  "restructuring",
  "planning",
  "portfolio",
  "exposure",
]);

export function App() {
  const { status, user } = useAuth();
  const [intro, setIntro] = useState(true);
  const [afterIntro, setAfterIntro] = useState(true);
  // Con ?evaluation=<id> en la URL (p. ej. al recargar), se abre esa evaluación del historial;
  // con ?restructuring=<id>, esa solicitud de reprogramación.
  const [module, setModule] = useState<ModuleId>(() =>
    evaluationFromUrl() ? "history" : restructuringFromUrl() ? "restructuring" : "home",
  );
  const [previousStatus, setPreviousStatus] = useState(status);
  const [welcome, setWelcome] = useState(false);
  const endIntro = useCallback(() => setIntro(false), []);
  const endWelcome = useCallback(() => setWelcome(false), []);

  if (status !== previousStatus) {
    setPreviousStatus(status);
    if (status === "signedIn") setAfterIntro(false);
    // Solo al entrar desde el login, no al recargar con la sesión ya abierta.
    if (previousStatus === "signedOut" && status === "signedIn") setWelcome(true);
  }

  const selectModule = useCallback((id: ModuleId) => {
    setEvaluationInUrl(null); // desde el menú, el historial abre la lista
    setRestructuringInUrl(null); // …y la reprogramación, sin solicitud abierta
    setModule(id);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  return (
    <>
      <AnimatePresence mode="wait">
        {status === "signedIn" ? (
          <AppShell key="app" current={module} onSelect={selectModule}>
            {MODULES.find((m) => m.id === module)?.managerOnly && !isManager(user?.role) ? (
              <ManagerOnly />
            ) : module === "home" ? (
              <HomeView onNavigate={selectModule} />
            ) : (
              <>
                {REGION_SCOPED.has(module) && <RegionNotice />}
                {VIEWS[module]}
              </>
            )}
          </AppShell>
        ) : (
          status === "signedOut" && !intro && <LoginScreen key="login" afterIntro={afterIntro} />
        )}
      </AnimatePresence>
      <AnimatePresence>{intro && <Intro key="intro" onDone={endIntro} />}</AnimatePresence>
      <AnimatePresence>
        {welcome && status === "signedIn" && (
          <WelcomeTransition key="welcome" onDone={endWelcome} />
        )}
      </AnimatePresence>
      <Toasts />
    </>
  );
}
