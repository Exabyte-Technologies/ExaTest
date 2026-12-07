import { gradingMode } from "./question-system";
import type { Attempt, Question } from "./types";

export type QuestionPerformance = {
  question: Question;
  graded: number;
  ungraded: number;
  average: number | null;
  fullCredit: number;
  fullCreditRate: number | null;
};
const mean = (values: number[]) =>
  values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
const scored = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value);

export function gradingStatistics(attempts: Attempt[]) {
  const available = attempts.filter((a) => !a.deleted_at && !a.historical);
  const submitted = available.filter((a) => a.status === "submitted");
  const complete = submitted.filter(
    (a) =>
      a.questions.length > 0 &&
      a.questions.every(
        (q) => gradingMode(q) === "ungraded" || scored(a.grades?.[q.id]?.score),
      ),
  );
  const percentages = complete
    .flatMap((a) => {
      const questions = a.questions.filter(
        (q) => gradingMode(q) !== "ungraded",
      );
      const total = questions.reduce((sum, q) => sum + q.points, 0);
      return total > 0
        ? [
            (100 *
              questions.reduce((sum, q) => sum + a.grades![q.id].score!, 0)) /
              total,
          ]
        : [];
    })
    .sort((a, b) => a - b);
  const questions = new Map<string, Question>();
  for (const attempt of available)
    for (const question of attempt.questions)
      if (gradingMode(question) !== "ungraded" && !questions.has(question.id))
        questions.set(question.id, question);
  const performance: QuestionPerformance[] = Array.from(questions.values()).map(
    (question) => {
      const rows = submitted.filter((a) =>
        a.questions.some((q) => q.id === question.id),
      );
      const scores = rows
        .map((a) => a.grades?.[question.id]?.score)
        .filter(scored);
      const fullCredit = scores.filter(
        (score) => score === question.points,
      ).length;
      return {
        question,
        graded: scores.length,
        ungraded: rows.length - scores.length,
        average: mean(scores),
        fullCredit,
        fullCreditRate: scores.length ? fullCredit / scores.length : null,
      };
    },
  );
  const distribution = Array.from({ length: 10 }, (_, index) => ({
    label: index === 9 ? "90–100%" : `${index * 10}–<${(index + 1) * 10}%`,
    count: percentages.filter(
      (value) => Math.min(9, Math.max(0, Math.floor(value / 10))) === index,
    ).length,
  }));
  const middle = Math.floor(percentages.length / 2);
  return {
    submitted: submitted.length,
    complete: complete.length,
    needsGrading: submitted.length - complete.length,
    review: submitted.filter((a) => a.teacher_review_flags?.length).length,
    ungradedResponses: performance.reduce((sum, row) => sum + row.ungraded, 0),
    withheld: submitted.filter((a) => a.results_withheld).length,
    average: mean(percentages),
    median: percentages.length
      ? percentages.length % 2
        ? percentages[middle]
        : (percentages[middle - 1] + percentages[middle]) / 2
      : null,
    minimum: percentages[0] ?? null,
    maximum: percentages[percentages.length - 1] ?? null,
    scoreCount: percentages.length,
    distribution,
    performance,
  };
}
