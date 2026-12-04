import { AnimatePresence } from "motion/react";
import { useCallback, useState, type ReactNode } from "react";
import { Intro } from "./components/Intro";
import { AppShell } from "./components/shell/AppShell";
import { MODULES, type ModuleId } from "./components/shell/modules";
import { Toasts } from "./components/toast/Toasts";
import { ExposureView } from "./features/exposure/ExposureView";
import { LoginScreen } from "./features/auth/LoginScreen";
import { ManagerOnly } from "./features/auth/ManagerOnly";
import { isManager } from "./features/auth/roleLabel";
import { useAuth } from "./features/auth/useAuth";
import { EvaluationView } from "./features/evaluation/EvaluationView";
import { PlanningView } from "./features/planning/PlanningView";
import { PortfolioView } from "./features/portfolio/PortfolioView";
import { RestructuringView } from "./features/restructuring/RestructuringView";

const VIEWS: Record<ModuleId, ReactNode> = {
  evaluation: <EvaluationView />,
  restructuring: <RestructuringView />,
  planning: <PlanningView />,
  portfolio: <PortfolioView />,
  exposure: <ExposureView />,
};

export function App() {
  const { status, user } = useAuth();
  const [intro, setIntro] = useState(true);
  const [afterIntro, setAfterIntro] = useState(true);
  const [module, setModule] = useState<ModuleId>("evaluation");
  const [previousStatus, setPreviousStatus] = useState(status);
  const endIntro = useCallback(() => setIntro(false), []);

  if (status !== previousStatus) {
    setPreviousStatus(status);
    if (status === "signedIn") setAfterIntro(false);
  }

  const selectModule = useCallback((id: ModuleId) => {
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
            ) : (
              VIEWS[module]
            )}
          </AppShell>
        ) : (
          status === "signedOut" && !intro && <LoginScreen key="login" afterIntro={afterIntro} />
        )}
      </AnimatePresence>
      <AnimatePresence>{intro && <Intro key="intro" onDone={endIntro} />}</AnimatePresence>
      <Toasts />
    </>
  );
}
