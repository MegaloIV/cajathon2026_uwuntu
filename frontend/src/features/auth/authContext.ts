import { createContext } from "react";

export type Role = "asesor" | "gerente";

/** `region`: null ve todas las regiones; con valor (gerente regional), solo esa. */
export type UserProfile = {
  name: string;
  role: Role;
  agency: string | null;
  region: string | null;
};

export type AuthState = {
  status: "loading" | "signedOut" | "signedIn";
  user: UserProfile | null;
  signIn: (email: string, password: string) => Promise<string | null>;
  signOut: () => Promise<void>;
};

export const AuthContext = createContext<AuthState | null>(null);
