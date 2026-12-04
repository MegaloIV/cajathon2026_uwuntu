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

const authHeader = async (): Promise<Record<string, string>> => {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  return token ? { Authorization: `Bearer ${token}` } : {};
};

const failIfNotOk = async (response: Response) => {
  if (response.ok) return;
  if (response.status === 401) onUnauthorized();
  throw new ApiError(response.status, await messageFor(response));
};

export async function request<T>(path: string, init: { method?: string; body?: unknown } = {}) {
  const auth = await authHeader();
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: init.method ?? "GET",
      headers: {
        ...(init.body === undefined ? {} : { "Content-Type": "application/json" }),
        ...auth,
      },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
  } catch {
    throw new ApiError(0, "No se pudo conectar con la API. Revisa que esté en marcha.");
  }
  await failIfNotOk(response);
  return (await response.json()) as T;
}

/** Un evento de un stream SSE de la API: su nombre y su `data` ya leído como JSON. */
export type StreamEvent = { event: string; data: unknown };

/** El stream se cortó antes de terminar o mandó algo que no se puede leer. */
export class StreamError extends Error {}

/**
 * POST que responde `text/event-stream` (SSE): llama a `onEvent` con cada evento apenas llega.
 *
 * Usa la misma sesión que `request`. Lanza `ApiError` si la API responde con error (401, 422…)
 * o no hay conexión, `StreamError` si el stream se corta o llega algo ilegible, y el
 * `AbortError` del navegador si se cancela con `signal`.
 */
export async function streamPost(
  path: string,
  body: unknown,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
) {
  const auth = await authHeader();
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream", ...auth },
      body: JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "No se pudo conectar con la API. Revisa que esté en marcha.");
  }
  await failIfNotOk(response);
  if (!response.body) throw new StreamError("La respuesta no trae un stream.");

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    // Se normaliza sobre todo el búfer: un "\r\n" puede venir partido entre dos trozos.
    buffer = (buffer + value).replace(/\r\n/g, "\n");
    let end = buffer.indexOf("\n\n");
    while (end !== -1) {
      const event = parseEvent(buffer.slice(0, end));
      buffer = buffer.slice(end + 2);
      if (event) onEvent(event);
      end = buffer.indexOf("\n\n");
    }
  }
}

/** Un bloque SSE (`event:` y `data:`); `null` si es solo un comentario de mantenimiento. */
function parseEvent(block: string): StreamEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  if (data.length === 0) return null;
  try {
    return { event, data: JSON.parse(data.join("\n")) };
  } catch {
    throw new StreamError("La API mandó un evento que no se puede leer.");
  }
}
