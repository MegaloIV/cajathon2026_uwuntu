import type { Session } from "@supabase/supabase-js";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { setUnauthorizedHandler } from "@/api/client";
import { supabase } from "@/lib/supabase";
import { AuthContext, type AuthState, type UserProfile } from "./authContext";
import { toRole } from "./roleLabel";

type ProfileRow = {
  nombre: string | null;
  rol: string | null;
  agencia: string | null;
  region?: string | null;
};

async function loadProfile(session: Session): Promise<UserProfile> {
  // `*` y no la lista de columnas: una base sin la migración de `region` sigue funcionando.
  const { data } = await supabase
    .from("perfiles")
    .select("*")
    .eq("id", session.user.id)
    .maybeSingle<ProfileRow>();
  const fallbackName = session.user.email?.split("@")[0] ?? "Usuario";
  return {
    name: data?.nombre?.trim() || fallbackName,
    role: toRole(data?.rol),
    agency: data?.agencia ?? null,
    region: data?.region?.trim() || null,
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthState["status"]>("loading");
  const [user, setUser] = useState<UserProfile | null>(null);

  const applySession = useCallback(async (session: Session | null) => {
    if (!session) {
      setUser(null);
      setStatus("signedOut");
      return;
    }
    setUser(await loadProfile(session));
    setStatus("signedIn");
  }, []);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => applySession(data.session));
    const { data } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "SIGNED_IN" || event === "SIGNED_OUT") void applySession(session);
    });
    return () => data.subscription.unsubscribe();
  }, [applySession]);

  const signOut = useCallback(async () => {
    await supabase.auth.signOut();
  }, []);

  useEffect(() => setUnauthorizedHandler(() => void signOut()), [signOut]);

  const signIn = useCallback(async (email: string, password: string) => {
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (!error) return null;
    if (error.message.toLowerCase().includes("invalid login"))
      return "El correo o la contraseña no coinciden.";
    if (error.status === 0 || error.name === "AuthRetryableFetchError")
      return "No se pudo conectar con el servicio de ingreso. Revisa tu conexión.";
    return "No se pudo ingresar. Intenta de nuevo.";
  }, []);

  const value = useMemo(() => ({ status, user, signIn, signOut }), [status, user, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
