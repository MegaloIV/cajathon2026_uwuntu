import { AnimatePresence } from "motion/react";
import { useCallback, useState } from "react";
import { Intro } from "./components/Intro";
import { AppShell } from "./components/shell/AppShell";
import type { ModuleId } from "./components/shell/modules";
import { Toasts } from "./components/toast/Toasts";
import { LoginScreen } from "./features/auth/LoginScreen";
import { useAuth } from "./features/auth/useAuth";
import { EvaluationView } from "./features/evaluation/EvaluationView";
import { RestructuringView } from "./features/restructuring/RestructuringView";

export function App() {
  const { status } = useAuth();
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
            {module === "evaluation" ? <EvaluationView /> : <RestructuringView />}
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
