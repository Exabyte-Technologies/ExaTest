import type { Attempt, LiveAttempt } from "./types";
export function mergeAcknowledgement(
  current: Attempt,
  submitted: Attempt,
  server: Attempt,
) {
  const changed =
    current.answers !== submitted.answers || current.flags !== submitted.flags;
  const dirty = changed && server.status === "running";
  const pending =
    server.status !== "running" && !sameAnswers(current.answers, server.answers)
      ? {
          answers: current.answers,
          flags: current.flags,
          revision: current.revision,
        }
      : null;
  return {
    pending,
    dirty,
    attempt: dirty
      ? { ...server, answers: current.answers, flags: current.flags }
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

export function canEditAttempt(attempt: Attempt, contactAgeMs: number): boolean {
  return attempt.status === "running" &&
    (!attempt.live_state || attempt.live_state === "running") &&
    attempt.questions.length > 0 && !attempt.blocked && contactAgeMs < 20000;
}
