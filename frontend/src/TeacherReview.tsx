import { can } from "./access";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useBlocker, useParams, useSearchParams } from "react-router-dom";
import { api } from "./api";
import { ExportPanel } from "./ExportPanel";
import { BusyOverlay } from "./BusyOverlay";
import { RichContent } from "./EssayEditor";
import { MarkingSurface } from "./MarkingSurface";
import { newId } from "./compatibility";
import { Notice } from "./Notice";
import {
  annotationTargets,
  gradingMode,
  isAdvanced,
  isStructured,
  responseSummary,
} from "./question-system";
import { AdvancedReview } from "./AdvancedReview";
import { ReadOnlyAnnotations } from "./QuestionTools";
import { OptionContent } from "./RichOption";
import { EssayPdfSplit } from "./PdfReference";
import {
  questionNames,
  type Attempt,
  type Question,
  type TeacherMarking,
} from "./types";

export function responseText(a: Attempt, q: Question) {
  return responseSummary(q, a.answers[q.id]);
}
function RetainedFiles({
  attempt,
  question,
}: {
  attempt: Attempt;
  question: Question;
}) {
  const answer = attempt.answers[question.id];
  const bound = isStructured(answer) && "files" in answer ? answer.files : [];
  const files = (attempt.response_assets || []).filter(
    (asset) => asset.question_id === question.id && !bound.includes(asset.id),
  );
  if (!files.length) return null;
  return (
    <details className="retained-response-files">
      <summary>Other retained uploads for this question</summary>
      <p>
        These files are retained evidence, separate from the response currently
        selected for grading.
      </p>
      {files.map((asset) => (
        <article key={asset.id}>
          <div>
            <strong>{asset.name}</strong>
            <small>
              {asset.state} · {asset.received.toLocaleString()} acknowledged
              bytes
            </small>
            {asset.error && <p>{asset.error}</p>}
          </div>
          {asset.url && (
            <a
              className="button"
              href={asset.url}
              target="_blank"
              rel="noreferrer"
            >
              Open retained original
            </a>
          )}
        </article>
      ))}
    </details>
  );
}
function MarkedText({
  text,
  highlights = [],
}: {
  text: string;
  highlights?: { start: number; end: number; color: string; note?: string }[];
}) {
  const characters = Array.from(text);
  const boundaries = Array.from(
    new Set([
      0,
      characters.length,
      ...highlights.flatMap((h) => [
        Math.max(0, h.start),
        Math.min(characters.length, h.end),
      ]),
    ]),
  ).sort((a, b) => a - b);
  return (
    <>
      {boundaries.slice(0, -1).map((start, i) => {
        const chunk = characters.slice(start, boundaries[i + 1]).join("");
        const mark = highlights.find((h) => start >= h.start && start < h.end);
        return mark ? (
          <mark
            key={i}
            className={"student-highlight " + mark.color}
            title={mark.note}
          >
            {chunk}
          </mark>
        ) : (
          chunk
        );
      })}
    </>
  );
}
export function ReadOnlyResponse({
  attempt: a,
  question: q,
  correct = false,
  studentLayout = false,
}: {
  attempt: Attempt;
  question: Question;
  correct?: boolean;
  studentLayout?: boolean;
}) {
  const selected = a.answers[q.id];
  if (isAdvanced(q))
    return (
      <ReadOnlyAnnotations annotation={a.annotations?.[q.id] || {}}>
        <AdvancedReview
          q={q}
          value={selected}
          correct={correct}
          seed={a.id}
          studentLayout={studentLayout}
        />
      </ReadOnlyAnnotations>
    );
  if (q.type === "essay" && q.reference_pdf)
    return (
      <EssayPdfSplit url={q.reference_pdf}>
        <div className="written-response">
          <RichContent
            document={a.essay_documents?.[q.id]}
            plain={responseText(a, q) || "No response"}
          />
        </div>
      </EssayPdfSplit>
    );
  return (
    <>
      {q.image && (
        <img
          className="question-image"
          src={q.image}
          alt="Question illustration"
        />
      )}
      {q.options ? (
        <div
          className="readonly-options"
          role="group"
          aria-label="Read-only answer choices"
        >
          {q.options.map((option, i) => {
            const chosen = Array.isArray(selected) && selected.includes(i),
              right = correct && q.correct?.includes(i);
            return (
              <div
                key={i}
                className={
                  "readonly-option " +
                  (chosen ? "response-selected " : "") +
                  (right ? "response-correct" : "")
                }
              >
                <span className="readonly-letter">
                  {String.fromCharCode(65 + i)}
                </span>
                <span>
                  {q.option_content?.[i] ? (
                    <OptionContent
                      value={q.option_content[i]}
                      target={"option:" + i}
                      highlights={a.annotations?.[q.id]?.highlights?.filter(
                        (h) => h.target === "option:" + i,
                      )}
                    />
                  ) : (
                    <MarkedText
                      text={option}
                      highlights={a.annotations?.[q.id]?.highlights?.filter(
                        (h) => h.target === "option:" + i,
                      )}
                    />
                  )}
                </span>
                <span className="choice-markers">
                  {chosen && <small>Student selected</small>}
                  {right && <small>Correct answer</small>}
                </span>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="written-response">
          <RichContent
            document={a.essay_documents?.[q.id]}
            plain={responseText(a, q) || "No response"}
          />
        </div>
      )}
    </>
  );
}
function AnnotationSummary({
  attempt: a,
  question: q,
}: {
  attempt: Attempt;
  question: Question;
}) {
  const note = a.annotations?.[q.id];
  if (
    !note ||
    (!note.note && !note.highlights?.length && !note.eliminated?.length)
  )
    return null;
  return (
    <details className="annotation-summary">
      <summary>Student annotations</summary>
      {note.note && <p className="plain-response">{note.note}</p>}
      {!!note.eliminated?.length && (
        <p>
          Eliminated options:{" "}
          {note.eliminated.map((i) => String.fromCharCode(65 + i)).join(", ")}
        </p>
      )}
      {note.highlights?.map((h) => {
        const text = annotationTargets(q)[h.target] || "";
        return (
          <div className="annotation-note" key={h.id}>
            <mark className={"student-highlight " + h.color}>
              {Array.from(text).slice(h.start, h.end).join("")}
            </mark>
            {h.note && <p>{h.note}</p>}
          </div>
        );
      })}
    </details>
  );
}
function QuestionReview({
  a,
  q,
  index,
  change,
  enabled,
  student,
}: {
  a: Attempt;
  q: Question;
  index: number;
  change: (a: Attempt) => void;
  enabled: boolean;
  student: boolean;
}) {
  const value: TeacherMarking = a.teacher_markings?.[q.id] || {
    anchor: a.response_anchors?.[q.id] || "",
    strokes: [],
    highlights: [],
  };
  const [selection, setSelection] = useState<{
      start: number;
      end: number;
    } | null>(null),
    [note, setNote] = useState(""),
    [color, setColor] = useState("yellow");
  const response = useRef<HTMLDivElement>(null);
  const mark = (next: TeacherMarking) =>
    change({ ...a, teacher_markings: { ...a.teacher_markings, [q.id]: next } });
  const grade = a.grades?.[q.id] || { score: null, feedback: "" };
  return (
    <article
      className={
        "review-question-card " + (student ? "student-review-question" : "")
      }
    >
      <header className="review-question-header">
        <span className="question-chip">{index + 1}</span>
        <div>
          <small>
            {questionNames[q.type]} ·{" "}
            {gradingMode(q) === "ungraded" ? "Ungraded" : q.points + " points"}
          </small>
          <h2>
            <MarkedText
              text={q.prompt}
              highlights={a.annotations?.[q.id]?.highlights?.filter(
                (h) => h.target === "prompt",
              )}
            />
          </h2>
        </div>
        <span
          className={
            "badge " + (grade.score == null ? "status-waiting" : "status-ready")
          }
        >
          {gradingMode(q) === "ungraded"
            ? "Ungraded"
            : grade.score == null
              ? "Needs grading"
              : grade.score + " / " + q.points}
        </span>
      </header>
      <div className="question-review-layout">
        <div>
          <MarkingSurface
            key={a.id + q.id + a.submission_version}
            value={value}
            change={mark}
            enabled={enabled}
          >
            <div
              ref={response}
              onMouseUp={() => {
                if (!enabled) return;
                const s = window.getSelection();
                if (
                  !s?.rangeCount ||
                  !s.toString().trim() ||
                  !response.current?.contains(s.anchorNode)
                )
                  return;
                const text = responseText(a, q),
                  chosen = s.toString().trim(),
                  at = text.indexOf(chosen);
                if (at >= 0)
                  setSelection({
                    start: Array.from(text.slice(0, at)).length,
                    end: Array.from(text.slice(0, at + chosen.length)).length,
                  });
              }}
            >
              <ReadOnlyResponse
                attempt={a}
                question={q}
                correct={!student}
                studentLayout={student}
              />
            </div>
          </MarkingSurface>
          {!student && q.accepted && (
            <p className="answer-key">Accepted: {q.accepted.join(", ")}</p>
          )}
          {!student && q.answer !== undefined && (
            <p className="answer-key">Correct: {q.answer}</p>
          )}
          <RetainedFiles attempt={a} question={q} />
          <AnnotationSummary attempt={a} question={q} />
          {!!value.highlights?.length && (
            <div className="teacher-text-notes">
              <h4>Teacher highlights & comments</h4>
              {value.highlights.map((h) => (
                <div className="annotation-note" key={h.id}>
                  <mark className={"student-highlight " + h.color}>
                    {Array.from(responseText(a, q))
                      .slice(h.start, h.end)
                      .join("")}
                  </mark>
                  <p>{h.note}</p>
                  {enabled && (
                    <button
                      type="button"
                      onClick={() =>
                        mark({
                          ...value,
                          highlights: value.highlights!.filter(
                            (x) => x.id !== h.id,
                          ),
                        })
                      }
                    >
                      Remove highlight
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
          {selection && enabled && (
            <section className="highlight-note-editor">
              <h4>Comment on selected response</h4>
              <label className="field">
                Highlight color
                <select
                  value={color}
                  onChange={(e) => setColor(e.target.value)}
                >
                  {["yellow", "green", "blue", "pink"].map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                Comment
                <textarea
                  value={note}
                  maxLength={10000}
                  onChange={(e) => setNote(e.target.value)}
                />
              </label>
              <div className="uniform-actions">
                <button
                  type="button"
                  onClick={() => {
                    mark({
                      ...value,
                      highlights: [
                        ...(value.highlights || []),
                        { id: newId(), ...selection, color, note },
                      ],
                    });
                    setSelection(null);
                    setNote("");
                  }}
                >
                  Add highlight
                </button>
                <button type="button" onClick={() => setSelection(null)}>
                  Cancel
                </button>
              </div>
            </section>
          )}
        </div>
        <aside className="marking-panel">
          <h3>Teacher marking</h3>
          {q.rubric && (
            <details open>
              <summary>Rubric</summary>
              <p className="plain-response">{q.rubric}</p>
            </details>
          )}
          {student && (
            <details>
              <summary>Answer key</summary>
              {isAdvanced(q) && gradingMode(q) === "auto" ? (
                <AdvancedReview
                  q={q}
                  value={undefined}
                  correct
                  seed={a.id}
                  keyOnly
                />
              ) : (
                <p>
                  {gradingMode(q) === "ungraded"
                    ? "Ungraded response; excluded from totals."
                    : q.correct?.map((i) => q.options?.[i]).join("; ") ||
                      q.accepted?.join("; ") ||
                      q.answer ||
                      "Use the rubric for this response."}
                </p>
              )}
            </details>
          )}
          <label className="field">
            Points awarded
            <input
              type="number"
              min={0}
              max={q.points}
              step="0.1"
              disabled={!enabled || gradingMode(q) === "ungraded"}
              value={grade.score ?? ""}
              onChange={(e) =>
                change({
                  ...a,
                  grades: {
                    ...a.grades,
                    [q.id]: {
                      ...grade,
                      score:
                        e.target.value === "" ? null : Number(e.target.value),
                    },
                  },
                })
              }
            />
          </label>
          <label className="field">
            Feedback for student
            <textarea
              disabled={!enabled}
              value={grade.feedback}
              maxLength={10000}
              rows={4}
              onChange={(e) =>
                change({
                  ...a,
                  grades: {
                    ...a.grades,
                    [q.id]: { ...grade, feedback: e.target.value },
                  },
                })
              }
            />
          </label>
          {can(a, "grade_work") && (
            <label className="field">
              Private teacher note
              <textarea
                disabled={!enabled}
                rows={3}
                maxLength={10000}
                value={a.private_notes?.[q.id] || ""}
                onChange={(e) =>
                  change({
                    ...a,
                    private_notes: {
                      ...a.private_notes,
                      [q.id]: e.target.value,
                    },
                  })
                }
              />
            </label>
          )}
          <label className="checkbox">
            <input
              type="checkbox"
              disabled={!enabled}
              checked={!!a.teacher_review_flags?.includes(q.id)}
              onChange={(e) =>
                change({
                  ...a,
                  teacher_review_flags: e.target.checked
                    ? [...(a.teacher_review_flags || []), q.id]
                    : a.teacher_review_flags?.filter((id) => id !== q.id),
                })
              }
            />
            Return to this question
          </label>
          <small>
            Markings and feedback become visible after results release. Private
            notes stay teacher-only.
          </small>
        </aside>
      </div>
    </article>
  );
}
export function TeacherReview({
  attemptId,
  session,
  mode = "student",
  questionId,
  onSaved,
  onDirtyChange,
}: {
  attemptId: string;
  session?: string;
  mode?: "student" | "sheet";
  questionId?: string;
  onSaved?: () => void;
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const [a, setA] = useState<Attempt | null>(null),
    [saved, setSaved] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [index, setIndex] = useState(0),
    [version, setVersion] = useState("");
  const dirty = !!a && JSON.stringify(a) !== saved;
  useEffect(() => {
    onDirtyChange?.(dirty);
  }, [dirty, onDirtyChange]);
  const blocker = useBlocker(dirty);
  const load = useCallback(async () => {
    const result = await api<Attempt>(
      "/attempts/" +
        attemptId +
        "/review?" +
        new URLSearchParams({
          ...(session ? { session } : {}),
          ...(version ? { version } : {}),
        }),
    );
    setA(result);
    setSaved(JSON.stringify(result));
    setError("");
  }, [attemptId, session, version]);
  useEffect(() => {
    setA(null);
    void load().catch((err) => setError(err.message));
  }, [load]);
  useEffect(() => {
    const fn = (e: BeforeUnloadEvent) => {
      if (dirty) e.preventDefault();
    };
    window.addEventListener("beforeunload", fn);
    return () => window.removeEventListener("beforeunload", fn);
  }, [dirty]);
  useEffect(() => {
    if (blocker.state === "blocked") {
      if (window.confirm("Discard unsaved marking changes and leave?"))
        blocker.proceed();
      else blocker.reset();
    }
  }, [blocker]);
  async function save() {
    if (!a) return;
    setBusy(true);
    setError("");
    try {
      const result = await api<Attempt>(
        "/attempts/" + a.id + "/grading",
        {
          session,
          grading_revision: a.grading_revision,
          submission_version: a.submission_version,
          grades: a.grades,
          teacher_markings: a.teacher_markings || {},
          private_notes: a.private_notes || {},
          teacher_review_flags: a.teacher_review_flags || [],
        },
        "PATCH",
      );
      setA(result);
      setSaved(JSON.stringify(result));
      onSaved?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save grades.");
    } finally {
      setBusy(false);
    }
  }
  if (!a)
    return error ? (
      <Notice>{error}</Notice>
    ) : (
      <p role="status">Loading response…</p>
    );
  const questionIndex = questionId
    ? Math.max(
        0,
        a.questions.findIndex((q) => q.id === questionId),
      )
    : Math.min(index, a.questions.length - 1);
  const enabled =
    a.status === "submitted" && !a.historical && can(a, "grade_work");
  return (
    <div
      className={
        "teacher-review " +
        (mode === "student" ? "student-preview" : "answer-sheet")
      }
    >
      <header className="review-topbar">
        <div>
          <span className="eyebrow">
            Teacher review ·{" "}
            {a.historical ? "Archived submission" : "Read-only student answers"}
          </span>
          <h1>
            {a.first_name} {a.last_name}
          </h1>
          <p>
            {a.title} · Submission {a.submission_version}
          </p>
        </div>
        <div className="review-save-actions">
          <ExportPanel
            permissions={a.permissions}
            delivery={a.delivery_id}
            attempts={[a.id]}
            session={session}
            anonymous={a.anonymous}
            version={a.historical ? a.submission_version : undefined}
          />
          <span role="status">
            {dirty ? "Unsaved marking changes" : "All marking changes saved"}
          </span>
          <button
            type="button"
            className="primary"
            hidden={!can(a, "grade_work")}
            disabled={!enabled || !dirty || busy}
            onClick={() => void save()}
          >
            Save marking
          </button>
          <button
            type="button"
            onClick={() => {
              if (!dirty || window.confirm("Discard your unsaved changes?"))
                void load().catch((err) => setError(err.message));
            }}
          >
            Refresh
          </button>
          <label className="field">
            Submission
            <select
              value={version}
              onChange={(e) => {
                if (
                  !dirty ||
                  window.confirm("Discard unsaved marking changes?")
                )
                  setVersion(e.target.value);
              }}
            >
              <option value="">Current</option>
              {a.history_versions?.map((v) => (
                <option key={v} value={v}>
                  Archived {v}
                </option>
              ))}
            </select>
          </label>
        </div>
      </header>
      {!enabled && (
        <p className="notice info" role="status">
          {!can(a, "grade_work")
            ? "Read-only access. Your permissions do not include grading."
            : a.historical
              ? "This archived submission is preserved read-only."
              : "This attempt has not been submitted. You are viewing its last server-saved answers."}
        </p>
      )}
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      <nav className="review-question-nav" aria-label="Review questions">
        {a.questions.map((q, i) => (
          <button
            key={q.id}
            type="button"
            aria-current={i === questionIndex ? "step" : undefined}
            className={
              (i === questionIndex ? "selected " : "") +
              (a.grades?.[q.id]?.score == null ? "ungraded" : "graded")
            }
            onClick={() => {
              setIndex(i);
              document
                .getElementById("review-q-" + q.id)
                ?.scrollIntoView({ block: "start" });
            }}
          >
            {i + 1}
          </button>
        ))}
      </nav>
      {(mode === "sheet" && !questionId
        ? a.questions
        : [a.questions[questionIndex]]
      )
        .filter(Boolean)
        .map((q) => (
          <div id={"review-q-" + q.id} key={q.id}>
            <QuestionReview
              a={a}
              q={q}
              index={a.questions.indexOf(q)}
              change={setA}
              enabled={enabled}
              student={mode === "student"}
            />
          </div>
        ))}
      {mode === "student" && !questionId && (
        <div className="uniform-actions">
          <button
            disabled={questionIndex === 0}
            onClick={() => setIndex((i) => i - 1)}
          >
            Previous question
          </button>
          <button
            disabled={questionIndex === a.questions.length - 1}
            onClick={() => setIndex((i) => i + 1)}
          >
            Next question
          </button>
        </div>
      )}
      {busy && <BusyOverlay label="Saving marking…" />}
    </div>
  );
}
export function TeacherReviewPage() {
  const { attemptId } = useParams();
  const [params] = useSearchParams();
  return (
    <main className="review-page">
      <Link to="/deliveries">← Deliveries</Link>
      <TeacherReview
        attemptId={attemptId!}
        session={params.get("session") || undefined}
        mode={params.get("mode") === "sheet" ? "sheet" : "student"}
      />
    </main>
  );
}
