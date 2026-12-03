import { supabase } from "@/lib/supabase";

const API_URL = import.meta.env.VITE_API_URL;

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized: () => void = () => {};

export const setUnauthorizedHandler = (handler: () => void) => {
  onUnauthorized = handler;
};

type ValidationIssue = { loc?: (string | number)[]; msg?: string };

const messageFor = async (response: Response) => {
  if (response.status === 401) return "Tu sesión venció. Vuelve a ingresar.";
  if (response.status === 403) return "Tu rol no tiene permiso para esta acción.";
  if (response.status === 503)
    return "El servicio no está disponible en este momento. Intenta de nuevo en unos segundos.";
  try {
    const body: { detail?: string | ValidationIssue[] } = await response.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail) && body.detail.length > 0)
      return body.detail.map((issue) => issue.msg ?? "Dato inválido").join(" · ");
  } catch {
    return `La API respondió con el error ${response.status}.`;
  }
  return `La API respondió con el error ${response.status}.`;
};

export async function request<T>(path: string, init: { method?: string; body?: unknown } = {}) {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: init.method ?? "GET",
      headers: {
        ...(init.body === undefined ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
  } catch {
    throw new ApiError(0, "No se pudo conectar con la API. Revisa que esté en marcha.");
  }
  if (!response.ok) {
    if (response.status === 401) onUnauthorized();
    throw new ApiError(response.status, await messageFor(response));
  }
  return (await response.json()) as T;
}
