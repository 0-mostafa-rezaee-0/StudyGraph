// Typed client for the StudyGraph FastAPI backend.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Step = { step_id: number; title: string; doc_title: string; chunk_ids: string[] };

export type Question = {
  step_id: number;
  prompt: string;
  answer: string;
  source_chunk_id: string;
  source_sentence: string;
  kind: string;
  verdict: { ok: boolean; reason: string };
};

export type Session = {
  session_id: string;
  goal: string;
  status: "awaiting_review" | "revising" | "published" | "rejected" | "no_match";
  plan: Step[];
  questions: Question[];
  rejected: Question[];
  attempts: number;
  revisions: number;
  feedback: string;
  trace: { node: string; detail: string }[];
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { cache: "no-store", ...init });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const startSession = (goal: string) => post<Session>("/sessions", { goal });

export type Decision = "approve" | "reject" | "revise";

export const reviewSession = (id: string, decision: Decision, feedback: string, remove: string[] = []) =>
  post<Session>(`/sessions/${id}/review`, { decision, feedback, remove });
