import type { Attempt, LiveAttempt } from "./types";
export function mergeAcknowledgement(
  current: Attempt,
  submitted: Attempt,
  server: Attempt,
) {
  const changed =
    current.answers !== submitted.answers ||
    current.flags !== submitted.flags ||
    current.essay_documents !== submitted.essay_documents ||
    current.annotations !== submitted.annotations;
  const dirty = changed && server.status === "running";
  const pending =
    server.status !== "running" && !sameWorkingState(current, server)
      ? {
          answers: current.answers,
          flags: current.flags,
          essay_documents: current.essay_documents,
          annotations: current.annotations,
          revision: current.revision,
        }
      : null;
  return {
    pending,
    dirty,
    attempt: dirty
      ? {
          ...server,
          answers: current.answers,
          flags: current.flags,
          essay_documents: current.essay_documents,
          annotations: current.annotations,
        }
      : server,
  };
}

export function sameAnswers(
  a: Record<string, unknown>,
  b: Record<string, unknown>,
) {
  const keys = Object.keys(a);
  return (
    keys.length === Object.keys(b).length &&
    keys.every((key) => JSON.stringify(a[key]) === JSON.stringify(b[key]))
  );
}
export function mergeDraftAcknowledgement<T extends { updated_at: string }>(
  current: T,
  submitted: T,
  server: T,
): T {
  return current === submitted
    ? server
    : { ...current, updated_at: server.updated_at };
}

export function applyLiveState(current: Attempt, live: LiveAttempt): Attempt {
  if (live.control_revision < (current.control_revision || 0)) return current;
  return { ...current, ...live, messages: live.messages ?? current.messages };
}

export function canEditAttempt(
  attempt: Attempt,
  contactAgeMs: number,
): boolean {
  return (
    attempt.status === "running" &&
    (!attempt.live_state || attempt.live_state === "running") &&
    attempt.questions.length > 0 &&
    !attempt.blocked &&
    contactAgeMs < 20000
  );
}

export function sameWorkingState(
  a: Pick<Attempt, "answers" | "flags" | "essay_documents" | "annotations">,
  b: Pick<Attempt, "answers" | "flags" | "essay_documents" | "annotations">,
): boolean {
  return (
    sameAnswers(a.answers, b.answers) &&
    JSON.stringify(a.flags) === JSON.stringify(b.flags) &&
    sameJSON(a.essay_documents || {}, b.essay_documents || {}) &&
    sameJSON(a.annotations || {}, b.annotations || {})
  );
}

export function sameJSON(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
  if (Array.isArray(a) || Array.isArray(b))
    return (
      Array.isArray(a) &&
      Array.isArray(b) &&
      a.length === b.length &&
      a.every((value, i) => sameJSON(value, b[i]))
    );
  const left = a as Record<string, unknown>,
    right = b as Record<string, unknown>;
  return (
    Object.keys(left).length === Object.keys(right).length &&
    Object.keys(left).every(
      (key) =>
        Object.prototype.hasOwnProperty.call(right, key) &&
        sameJSON(left[key], right[key]),
    )
  );
}
