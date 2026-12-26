import type { ResearchEvent, SavedTurn } from "../types";
import { readNdjson } from "./ndjson";

// Leave VITE_API_URL unset when the API is served from the same origin.
const BASE_URL = `${import.meta.env.VITE_API_URL ?? ""}/api`;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(BASE_URL + path, init);
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new ApiError(0, "Can't reach the server. Check that the backend is running.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`;
    throw new ApiError(response.status, detail);
  }
  return response;
}

export async function createSession(signal?: AbortSignal): Promise<string> {
  const response = await request("/sessions", { method: "POST", signal });
  return (await response.json()).session_id;
}

export async function getTurns(sessionId: string, signal?: AbortSignal): Promise<SavedTurn[]> {
  return (await request(`/sessions/${encodeURIComponent(sessionId)}/turns`, { signal })).json();
}

export async function* streamResearch(
  sessionId: string,
  query: string,
  signal: AbortSignal,
): AsyncGenerator<ResearchEvent> {
  const response = await request(`/sessions/${encodeURIComponent(sessionId)}/research`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
    signal,
  });
  if (response.body) yield* readNdjson<ResearchEvent>(response.body);
}

export async function deleteSession(sessionId: string): Promise<void> {
  await request(`/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
}
