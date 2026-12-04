// Cloudflare Pages Function: reenvía /api/* a la API en Cloud Run.
//
// El frontend llama a /api/v1/... en su mismo dominio (crediflow.pages.dev), así que el
// navegador nunca toca *.run.app (algunas redes lo bloquean) ni necesita CORS. La URL de la
// API se puede cambiar con la variable API_ORIGIN del proyecto de Pages.

const DEFAULT_API_ORIGIN = "https://uwuntu-api-598845104323.southamerica-west1.run.app";

export async function onRequest({ request, env }) {
  const incoming = new URL(request.url);
  const target = new URL(incoming.pathname + incoming.search, env.API_ORIGIN || DEFAULT_API_ORIGIN);

  const headers = new Headers(request.headers);
  headers.delete("host");
  // Sin Origin, la petición llega a la API como de servidor a servidor: CORS no aplica.
  headers.delete("origin");

  return fetch(target, {
    method: request.method,
    headers,
    body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
    redirect: "manual",
  });
}
