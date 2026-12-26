import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, createSession, deleteSession, getTurns, streamResearch } from "../api/client";
import { loadActiveId, loadSessions, saveActiveId, saveSessions } from "../lib/sessions";
import type { Turn } from "../types";

let nextId = 0;
const newId = () => String(nextId++);
const messageOf = (error: unknown, fallback: string) => (error instanceof ApiError ? error.message : fallback);

export function useResearch() {
  const [sessions, setSessions] = useState(loadSessions);
  const [activeId, setActiveId] = useState(loadActiveId);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [loading, setLoading] = useState(activeId !== null);
  const [notice, setNotice] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  // The current load or research run. Starting anything else cancels it.
  const current = useRef<AbortController | null>(null);

  useEffect(() => saveSessions(sessions), [sessions]);
  useEffect(() => saveActiveId(activeId), [activeId]);

  const begin = useCallback(() => {
    current.current?.abort();
    current.current = new AbortController();
    return current.current;
  }, []);

  const reset = useCallback(() => {
    begin();
    setActiveId(null);
    setTurns([]);
    setNotice(null);
    setLoading(false);
    setRunning(false);
  }, [begin]);

  const openSession = useCallback(
    async (id: string) => {
      const controller = begin();
      setActiveId(id);
      setTurns([]);
      setNotice(null);
      setRunning(false);
      setLoading(true);
      try {
        const saved = await getTurns(id, controller.signal);
        if (controller.signal.aborted) return;
        setTurns(saved.map((turn) => ({ ...turn, id: newId(), status: "done" })));
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) {
          setSessions((list) => list.filter((session) => session.id !== id));
          setActiveId(null);
          setNotice("That research no longer exists, so it was removed from your list.");
        } else {
          setNotice(messageOf(error, "Couldn't load this research. Try again."));
        }
      }
      setLoading(false);
    },
    [begin],
  );

  // Reopen the last conversation when the page loads.
  useEffect(() => {
    const id = loadActiveId();
    if (id) void openSession(id);
    return () => current.current?.abort();
  }, [openSession]);

  const ask = useCallback(
    async (query: string) => {
      const controller = begin();
      const id = newId();
      const update = (change: Partial<Turn> | ((turn: Turn) => Partial<Turn>)) => {
        if (controller.signal.aborted) return;
        setTurns((list) =>
          list.map((turn) =>
            turn.id === id ? { ...turn, ...(typeof change === "function" ? change(turn) : change) } : turn,
          ),
        );
      };

      setRunning(true);
      setNotice(null);
      setTurns((list) => [
        ...list,
        { id, query, answer: "", sources: [], status: "running", progress: { step: "planning", data: "Starting" } },
      ]);

      try {
        let session = activeId;
        if (!session) {
          session = await createSession(controller.signal);
          const created = { id: session, title: query };
          setSessions((list) => [created, ...list]);
          setActiveId(session);
        }

        let finished = false;
        for await (const event of streamResearch(session, query, controller.signal)) {
          switch (event.step) {
            case "token":
              update((turn) => ({ answer: turn.answer + event.data }));
              break;
            case "sources":
              update({ sources: event.sources });
              break;
            case "done":
              finished = true;
              update({ status: "done", answer: event.answer, sources: event.sources });
              break;
            case "error":
              finished = true;
              update({ status: "failed", error: event.data });
              break;
            default:
              update({ progress: event });
          }
        }
        if (!finished) update({ status: "failed", error: "The connection closed before the answer was ready." });
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) {
          setSessions((list) => list.filter((session) => session.id !== activeId));
          setActiveId(null);
          update({ status: "failed", error: "This research no longer exists. Try again to start a new one." });
        } else {
          update({ status: "failed", error: messageOf(error, "The connection was lost.") });
        }
      }
      if (!controller.signal.aborted) setRunning(false);
    },
    [activeId, begin],
  );

  const stop = useCallback(() => {
    current.current?.abort();
    setRunning(false);
    setTurns((list) => list.map((turn) => (turn.status === "running" ? { ...turn, status: "stopped" } : turn)));
  }, []);

  const retry = useCallback(
    (turn: Turn) => {
      setTurns((list) => list.filter((other) => other.id !== turn.id));
      void ask(turn.query);
    },
    [ask],
  );

  const removeSession = useCallback(
    async (id: string) => {
      try {
        await deleteSession(id);
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) {
          setNotice(messageOf(error, "Couldn't delete this research. Try again."));
          return;
        }
      }
      setSessions((list) => list.filter((session) => session.id !== id));
      if (id === activeId) reset();
    },
    [activeId, reset],
  );

  return { sessions, activeId, turns, loading, notice, running, ask, stop, retry, openSession, removeSession, reset };
}
