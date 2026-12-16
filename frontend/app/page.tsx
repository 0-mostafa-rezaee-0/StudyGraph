"use client";

import { useState } from "react";
import { reviewSession, startSession, type Decision, type Session } from "../lib/api";

const EXAMPLES = [
  "mean, median and spread",
  "how hypothesis tests work",
  "conditional probability",
  "the central limit theorem",
];

const STATUS_TEXT: Record<Session["status"], string> = {
  awaiting_review: "Waiting for your review",
  revising: "Revising",
  published: "Approved and published",
  rejected: "Rejected",
  no_match: "Nothing in the notes matches this goal",
};

export default function Home() {
  const [goal, setGoal] = useState("");
  const [feedback, setFeedback] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [remove, setRemove] = useState<string[]>([]);

  const toggle = (prompt: string) =>
    setRemove((cur) => (cur.includes(prompt) ? cur.filter((p) => p !== prompt) : [...cur, prompt]));

  async function run<T>(fn: () => Promise<T>, then: (value: T) => void) {
    setBusy(true);
    setError("");
    try {
      then(await fn());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  const start = (text: string) => {
    setGoal(text);
    setFeedback("");
    setRemove([]);
    run(() => startSession(text), setSession);
  };

  const review = (decision: Decision) =>
    session &&
    run(() => reviewSession(session.session_id, decision, feedback, remove), (next) => {
      setSession(next);
      setRemove([]);
    });

  const reviewing = session?.status === "awaiting_review";

  return (
    <>
      <h1>What do you want to study?</h1>
      <p className="muted">
        The agent plans study steps from the notes, writes questions, checks each one against its source sentence,
        retries when checks fail, and then waits for you to approve.
      </p>
      <form className="ask" onSubmit={(e) => { e.preventDefault(); if (goal.trim()) start(goal.trim()); }}>
        <input value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="e.g. measures of spread" />
        <button disabled={busy || !goal.trim()}>{busy ? "Working…" : "Plan"}</button>
      </form>
      <div className="examples">
        {EXAMPLES.map((ex) => (
          <button key={ex} className="chip" onClick={() => start(ex)} disabled={busy}>{ex}</button>
        ))}
      </div>
      {error && <p className="error">{error}</p>}

      {session && (
        <section className={`panel ${session.status}`}>
          <div className="badge">{STATUS_TEXT[session.status]}</div>
          {session.plan.map((step) => (
            <div key={step.step_id} className="step">
              <h3>Step {step.step_id}: {step.title} <span className="muted small">({step.doc_title})</span></h3>
              {session.questions.filter((q) => q.step_id === step.step_id).map((q) => (
                <details key={q.prompt} className={`question${remove.includes(q.prompt) ? " dropped" : ""}`}>
                  <summary>
                    {reviewing && (
                      <input
                        type="checkbox"
                        title="Drop this question"
                        checked={remove.includes(q.prompt)}
                        onChange={() => toggle(q.prompt)}
                        onClick={(e) => e.stopPropagation()}
                      />
                    )}{" "}
                    {q.prompt}
                  </summary>
                  <p><strong>Answer:</strong> {q.answer}</p>
                  <blockquote>{q.source_sentence}</blockquote>
                </details>
              ))}
              {!session.questions.some((q) => q.step_id === step.step_id) && (
                <p className="muted small">No question passed the checks for this step.</p>
              )}
            </div>
          ))}

          {session.rejected.length > 0 && (
            <details className="rejected">
              <summary>{session.rejected.length} question(s) failed the self-check</summary>
              <ul>
                {session.rejected.map((q) => (
                  <li key={q.prompt}><span className="error">{q.verdict.reason}</span>: {q.prompt}</li>
                ))}
              </ul>
            </details>
          )}

          {reviewing && (
            <>
              <p className="muted small">
                Tick questions to drop, add feedback, and press Revise: the agent replaces them and asks you again.
              </p>
              <div className="review">
                <input value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder="Optional feedback" />
                <button className="approve" onClick={() => review("approve")} disabled={busy}>Approve</button>
                <button className="revise" onClick={() => review("revise")} disabled={busy}>
                  Revise{remove.length ? ` (${remove.length})` : ""}
                </button>
                <button className="reject" onClick={() => review("reject")} disabled={busy}>Reject</button>
              </div>
            </>
          )}

          <details className="trace">
            <summary>Agent trace ({session.attempts} attempt(s), {session.revisions} revision(s))</summary>
            <ol>
              {session.trace.map((t, i) => (
                <li key={i}><code>{t.node}</code> {t.detail}</li>
              ))}
            </ol>
          </details>
        </section>
      )}
    </>
  );
}
