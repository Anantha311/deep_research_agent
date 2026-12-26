export type Step = "planning" | "searching" | "fetching" | "selecting" | "answering";

export interface Source {
  title: string;
  url: string;
  domain: string;
}

export interface Progress {
  step: Step;
  data: string;
}

export type ResearchEvent =
  | Progress
  | { step: "sources"; sources: Source[] }
  | { step: "token"; data: string }
  | { step: "done"; answer: string; sources: Source[] }
  | { step: "error"; data: string };

export interface SavedTurn {
  query: string;
  answer: string;
  sources: Source[];
}

export interface Turn extends SavedTurn {
  id: string;
  status: "running" | "done" | "stopped" | "failed";
  progress?: Progress;
  error?: string;
}

export interface SessionInfo {
  id: string;
  title: string;
}
