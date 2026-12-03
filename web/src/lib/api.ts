/** Panel API on the same host as the live socket (served by so101.serve). */
export const API_URL = `http://${location.hostname}:8765`;

/** Call the panel API and return its JSON. Errors carry the FastAPI detail text. */
export async function apiCall<T = unknown>(
  method: "GET" | "POST" | "PUT",
  path: string,
  body?: unknown,
): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = (await response.json().catch(() => ({}))) as { detail?: unknown };
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : response.statusText);
  }
  return data as T;
}
