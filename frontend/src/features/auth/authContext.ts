import { createContext } from "react";

export type Role = "analista" | "supervisor" | "gerente_negocios" | "gerente_regional";

export type UserProfile = { name: string; role: Role; agency: string | null };

export type AuthState = {
  status: "loading" | "signedOut" | "signedIn";
  user: UserProfile | null;
  signIn: (email: string, password: string) => Promise<string | null>;
  signOut: () => Promise<void>;
};

export const AuthContext = createContext<AuthState | null>(null);
