import type { SessionInfo } from "../types";

// The server has no logins, so each browser remembers only its own sessions.
const LIST_KEY = "deep-research-sessions";
const ACTIVE_KEY = "deep-research-active";
const MAX_SESSIONS = 50;

export function loadSessions(): SessionInfo[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(LIST_KEY) ?? "[]");
    return Array.isArray(saved) ? saved.filter((s) => typeof s?.id === "string" && typeof s?.title === "string") : [];
  } catch {
    return [];
  }
}

export function saveSessions(sessions: SessionInfo[]) {
  localStorage.setItem(LIST_KEY, JSON.stringify(sessions.slice(0, MAX_SESSIONS)));
}

export function loadActiveId(): string | null {
  return localStorage.getItem(ACTIVE_KEY);
}

export function saveActiveId(id: string | null) {
  if (id) localStorage.setItem(ACTIVE_KEY, id);
  else localStorage.removeItem(ACTIVE_KEY);
}
