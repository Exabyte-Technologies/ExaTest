import { useCallback, useEffect, useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { api } from "./api";
import { TeacherReview } from "./TeacherReview";
import { ExportPanel } from "./ExportPanel";
import { Notice } from "./Notice";
export type GradingContext = {
  id: string;
  delivery_id: string;
  title: string;
  permissions?: string[];
  anonymous: boolean;
  questions: { id: string; prompt: string; points: number }[];
  attempts: {
    id: string;
    label: string;
    status: string;
    grading_complete: boolean;
    ungraded: string[];
    review_flags: string[];
    results_withheld: boolean;
  }[];
};
export function OpenGrading({ delivery }: { delivery: string }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  return (
    <div className="grading-launch">
      <h2>Grading workspace</h2>
      <p>
        Mark by student or by question, keep a review queue, and generate
        reports.
      </p>
      <div className="uniform-actions">
        {[false, true].map((anonymous) => (
          <button
            key={String(anonymous)}
            type="button"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const result = await api<{ id: string }>(
                  "/deliveries/" + delivery + "/grading-sessions",
                  { anonymous },
                );
                navigate("/grading/" + result.id);
              } catch (err) {
                setError(
                  err instanceof Error
                    ? err.message
                    : "Could not start grading.",
                );
              } finally {
                setBusy(false);
              }
            }}
          >
            {anonymous ? "Anonymous grading" : "Named grading"}
          </button>
        ))}
      </div>
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
export function GradingWorkspace() {
  const [queueBusy, setQueueBusy] = useState(false),
    [queueRevision, setQueueRevision] = useState(0);
  const { sessionId } = useParams();
  const [session, setSession] = useState<GradingContext | null>(null),
    [error, setError] = useState("");
  const [params, setParams] = useSearchParams(),
    [search, setSearch] = useState(""),
    [dirty, setDirty] = useState(false);
  const mode = params.get("method") || "student",
    active = params.get("attempt") || "",
    question = params.get("question") || "";
  const load = useCallback(
    async () => setSession(await api("/grading-sessions/" + sessionId)),
    [sessionId],
  );
  useEffect(() => {
    void load().catch((err) => setError(err.message));
  }, [load]);
  function choose(next: Record<string, string>) {
    setParams(next); // TeacherReview owns the route blocker and its single discard confirmation.
  }
  if (!session)
    return error ? (
      <Notice>{error}</Notice>
    ) : (
      <p role="status">Loading grading workspace…</p>
    );
  const rows = session.attempts.filter(
    (a) =>
      a.status === "submitted" &&
      a.label.toLowerCase().includes(search.toLowerCase()) &&
      (mode !== "needs" || a.ungraded.length) &&
      (mode !== "review" || a.review_flags.length),
  );
  const current = rows.find((a) => a.id === active) || rows[0],
    qid = question || session.questions[0]?.id;
  const filteredQuestions =
    mode === "needs"
      ? session.questions.filter((q) => current?.ungraded.includes(q.id))
      : mode === "review"
        ? session.questions.filter((q) => current?.review_flags.includes(q.id))
        : session.questions;
  const focusQuestion = ["question", "needs", "review"].includes(mode)
    ? filteredQuestions.some((q) => q.id === qid)
      ? qid
      : filteredQuestions[0]?.id
    : undefined;
  const ordinal = rows.findIndex((a) => a.id === current?.id);
  return (
    <>
      <div className="page-head">
        <div>
          <Link to={"/deliveries/" + session.delivery_id + "?tab=grading"}>
            ← Delivery
          </Link>
          <h1>{session.title}</h1>
          <p>
            Grading ·{" "}
            {session.anonymous ? "Anonymous candidates" : "Named students"} ·{" "}
            {
              session.attempts.filter(
                (a) => a.status === "submitted" && a.grading_complete,
              ).length
            }{" "}
            complete
          </p>
        </div>
        <div className="uniform-actions">
          <button
            type="button"
            disabled={queueBusy}
            onClick={async () => {
              if (
                dirty &&
                !window.confirm(
                  "Discard unsaved marking changes and refresh the queue?",
                )
              )
                return;
              setQueueBusy(true);
              try {
                setSession(
                  await api(
                    "/grading-sessions/" + session.id,
                    { refresh: true },
                    "PATCH",
                  ),
                );
                setDirty(false);
                setQueueRevision((old) => old + 1);
                setError("");
              } catch (err) {
                setError(
                  err instanceof Error
                    ? err.message
                    : "Could not refresh the grading queue.",
                );
              } finally {
                setQueueBusy(false);
              }
            }}
          >
            {queueBusy ? "Refreshing queue…" : "Refresh queue"}
          </button>
          <button
            type="button"
            onClick={async () => {
              if (dirty && !window.confirm("Discard unsaved marking changes?"))
                return;
              try {
                setSession(
                  await api(
                    "/grading-sessions/" + session.id,
                    { anonymous: !session.anonymous },
                    "PATCH",
                  ),
                );
                setDirty(false);
              } catch (err) {
                setError(
                  err instanceof Error ? err.message : "Could not change mode.",
                );
              }
            }}
          >
            {session.anonymous
              ? "Leave anonymous mode"
              : "Hide student identities"}
          </button>
        </div>
      </div>
      <section className="grading-controls">
        <label className="field">
          Grading method
          <select
            value={mode}
            onChange={(e) => choose({ method: e.target.value })}
          >
            <option value="student">All questions for each student</option>
            <option value="question">Each question across students</option>
            <option value="needs">Needs grading</option>
            <option value="review">Teacher review queue</option>
          </select>
        </label>
        <label className="field">
          Find {session.anonymous ? "candidate" : "student"}
          <input
            type="search"
            value={search}
            onChange={(e) => {
              if (
                !dirty ||
                window.confirm("Discard unsaved marking changes?")
              ) {
                if (dirty) setQueueRevision((old) => old + 1);
                setDirty(false);
                setSearch(e.target.value);
              }
            }}
          />
        </label>
        {mode !== "student" && (
          <label className="field">
            Question
            <select
              value={focusQuestion || ""}
              onChange={(e) =>
                choose({
                  method: mode,
                  attempt: current?.id || "",
                  question: e.target.value,
                })
              }
            >
              {filteredQuestions.map((q) => (
                <option key={q.id} value={q.id}>
                  {session.questions.indexOf(q) + 1}. {q.prompt.slice(0, 70)}
                </option>
              ))}
            </select>
          </label>
        )}
        <ExportPanel
          delivery={session.delivery_id}
          permissions={session.permissions}
          session={session.id}
          anonymous={session.anonymous}
        />
      </section>
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      <div className="grading-workspace">
        <aside className="grading-candidates">
          <h2>{session.anonymous ? "Candidates" : "Students"}</h2>
          {rows.map((a) => (
            <button
              type="button"
              key={a.id}
              className={current?.id === a.id ? "selected" : ""}
              onClick={() =>
                choose({
                  method: mode,
                  attempt: a.id,
                  ...(focusQuestion ? { question: focusQuestion } : {}),
                })
              }
            >
              <strong>{a.label}</strong>
              <small>
                {a.grading_complete
                  ? "Graded"
                  : `${a.ungraded.length} to grade`}
                {a.review_flags.length ? " · Review" : ""}
              </small>
            </button>
          ))}
        </aside>
        <div className="grading-content">
          {current ? (
            <>
              <div className="grading-navigation">
                <button
                  disabled={ordinal <= 0}
                  onClick={() =>
                    choose({
                      method: mode,
                      attempt: rows[ordinal - 1].id,
                      ...(focusQuestion ? { question: focusQuestion } : {}),
                    })
                  }
                >
                  Previous student
                </button>
                <span>
                  {ordinal + 1} / {rows.length}
                </span>
                <button
                  disabled={ordinal >= rows.length - 1}
                  onClick={() =>
                    choose({
                      method: mode,
                      attempt: rows[ordinal + 1].id,
                      ...(focusQuestion ? { question: focusQuestion } : {}),
                    })
                  }
                >
                  Next student
                </button>
              </div>
              <div className="uniform-actions">
                <Link
                  className="button"
                  target="_blank"
                  rel="noopener"
                  to={`/review/${current.id}?session=${session.id}&mode=student`}
                >
                  Open student view
                </Link>
                <Link
                  className="button"
                  target="_blank"
                  rel="noopener"
                  to={`/review/${current.id}?session=${session.id}&mode=sheet`}
                >
                  Open answer sheet
                </Link>
              </div>
              <TeacherReview
                key={current.id + String(session.anonymous) + queueRevision}
                attemptId={current.id}
                session={session.id}
                mode={mode === "student" ? "sheet" : "student"}
                questionId={focusQuestion}
                onSaved={() => void load()}
                onDirtyChange={setDirty}
              />
            </>
          ) : (
            <div className="empty">
              <h2>No submissions in this queue</h2>
              <p>
                Choose another grading method or wait for students to submit.
              </p>
            </div>
          )}
        </div>
      </div>
    </>
  );
}

export { ExportPanel } from "./ExportPanel";
