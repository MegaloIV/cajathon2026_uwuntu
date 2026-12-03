import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Logo } from "@/components/Logo";
import { PrimaryButton } from "@/components/ui/PrimaryButton";
import { EASE_IN_OUT, EASE_OUT } from "@/lib/motion";
import { SeasonWave } from "./SeasonWave";
import { useAuth } from "./useAuth";

const FULL = "M0 0 H100 C100 20 100 40 100 58 C100 76 100 90 100 100 H0 Z";
const CURVE = "M0 0 H57 C47 20 61 40 53 58 C45 76 49 90 58 100 H0 Z";

export function LoginScreen({ afterIntro }: { afterIntro: boolean }) {
  const { signIn } = useAuth();
  const reduced = useReducedMotion();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!email.trim() || !password) {
      setError("Escribe tu correo y tu contraseña para continuar.");
      return;
    }
    setError("");
    setSending(true);
    const failure = await signIn(email.trim(), password);
    if (failure) {
      setError(failure);
      setSending(false);
    }
  };

  const base = afterIntro ? 0.45 : 0;
  const enter = (offset: number) => ({
    duration: 0.65,
    ease: EASE_OUT,
    delay: base + 0.35 + offset,
  });

  return (
    <motion.main
      className="relative min-h-dvh overflow-hidden bg-white"
      exit={{ opacity: 0, transition: { duration: 0.35 } }}
    >
      <svg
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        className="absolute inset-0 hidden h-full w-full lg:block"
        aria-hidden
      >
        <motion.path
          fill="var(--brand)"
          initial={{ d: afterIntro && !reduced ? FULL : CURVE }}
          animate={{ d: CURVE }}
          transition={{ duration: 1, ease: EASE_IN_OUT, delay: base }}
        />
      </svg>
      <div
        className="absolute inset-x-0 top-0 h-[52vh] rounded-b-[48px] bg-brand lg:hidden"
        aria-hidden
      />

      <div className="relative mx-auto grid min-h-dvh max-w-[1480px] lg:grid-cols-[50%_50%]">
        <section className="flex flex-col justify-between px-8 pb-10 pt-9 text-white sm:px-14 lg:pb-12 lg:pt-12">
          <motion.div
            initial={{ opacity: 0, y: reduced ? 0 : -10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={enter(0)}
          >
            <Logo className="w-[170px]" />
          </motion.div>
          <div className="my-10 max-w-[520px]">
            <motion.h1
              className="text-balance font-display text-[42px] font-bold leading-[0.98] tracking-[-0.03em] sm:text-[58px]"
              initial={{ opacity: 0, y: reduced ? 0 : 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={enter(0.06)}
            >
              La cuota sube y baja con el negocio
            </motion.h1>
            <motion.p
              className="mt-5 max-w-[42ch] text-[16px] leading-relaxed text-white/90"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={enter(0.14)}
            >
              Se evalúa en la visita, se conversa con el cliente y nunca se impone. Si llueve
              fuerte, el plan B ya está pactado.
            </motion.p>
            <div className="mt-10">
              <SeasonWave delay={base + 0.6} />
            </div>
          </div>
          <motion.p
            className="text-[12.5px] text-white/80"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={enter(0.3)}
          >
            Caja Municipal de Ahorro y Crédito de Trujillo
          </motion.p>
        </section>

        <section className="flex items-center justify-center px-6 pb-12 lg:justify-end lg:pr-20 xl:pr-28">
          <motion.form
            onSubmit={submit}
            noValidate
            className="w-full max-w-[440px] rounded-[40px] bg-white p-8 shadow-[0_30px_80px_-40px_rgba(90,15,5,0.45)] lg:p-10 lg:shadow-none"
            initial={{ opacity: 0, y: reduced ? 0 : 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={enter(0.1)}
          >
            <h2 className="font-display text-[32px] font-bold tracking-[-0.025em]">
              Hola de nuevo
            </h2>
            <p className="mt-1 text-[15px] text-muted">
              Entra con tu cuenta de asesor de negocios.
            </p>

            <label className="mt-7 block">
              <span className="mb-2 block px-5 text-[13px] font-semibold">Correo</span>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="username"
                placeholder="rquispe@cajatrujillo.com.pe"
                className="h-14 w-full rounded-full bg-sunken px-5 text-[15.5px] outline-none ring-brand transition-shadow placeholder:text-faint focus:ring-2"
              />
            </label>
            <label className="mt-4 block">
              <span className="mb-2 block px-5 text-[13px] font-semibold">Contraseña</span>
              <span className="flex h-14 items-center rounded-full bg-sunken pl-5 pr-2 ring-brand transition-shadow focus-within:ring-2">
                <input
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  className="h-full min-w-0 flex-1 bg-transparent text-[15.5px] outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Ocultar contraseña" : "Mostrar contraseña"}
                  className="pressable grid h-10 w-10 place-items-center rounded-full text-muted hover:bg-white"
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </span>
            </label>

            <AnimatePresence>
              {error && (
                <motion.p
                  role="alert"
                  className="mt-3 px-5 text-[13px] font-medium text-brand-ink"
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                >
                  {error}
                </motion.p>
              )}
            </AnimatePresence>

            <PrimaryButton
              type="submit"
              icon={ArrowRight}
              busy={sending}
              className="mt-7 text-[16px]"
            >
              {sending ? "Ingresando…" : "Entrar"}
            </PrimaryButton>
            <p className="mt-5 text-center text-[12.5px] text-muted">
              ¿Olvidaste tu contraseña? Escribe a Mesa de Ayuda TI.
            </p>
          </motion.form>
        </section>
      </div>
    </motion.main>
  );
}
