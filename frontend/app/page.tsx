"use client";

import { useState } from "react";
import { reviewSession, startSession, type Session } from "../lib/api";

const EXAMPLES = [
  "mean, median and spread",
  "how hypothesis tests work",
  "conditional probability",
  "the central limit theorem",
];

const STATUS_TEXT: Record<Session["status"], string> = {
  awaiting_review: "Waiting for your review",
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
    run(() => startSession(text), setSession);
  };

  const review = (approved: boolean) =>
    session && run(() => reviewSession(session.session_id, approved, feedback), setSession);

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
                <details key={q.prompt} className="question">
                  <summary>{q.prompt}</summary>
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

          {session.status === "awaiting_review" && (
            <div className="review">
              <input value={feedback} onChange={(e) => setFeedback(e.target.value)} placeholder="Optional feedback" />
              <button className="approve" onClick={() => review(true)} disabled={busy}>Approve</button>
              <button className="reject" onClick={() => review(false)} disabled={busy}>Reject</button>
            </div>
          )}

          <details className="trace">
            <summary>Agent trace ({session.attempts} attempt(s))</summary>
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
