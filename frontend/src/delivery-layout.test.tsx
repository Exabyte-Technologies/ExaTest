import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { gradingStatistics } from "./gradingStatistics";
import { DeliveryGrading } from "./DeliveryGrading";
import { Notice } from "./Notice";
import type { Attempt, Question } from "./types";

const questions: Question[] = [
  {
    id: "choice",
    type: "mcq",
    prompt: "Choose a planet",
    points: 2,
    options: ["Mars", "Venus"],
    correct: [0],
  },
  { id: "essay", type: "essay", prompt: "Explain", points: 8 },
];
const attempt = (
  id: string,
  choice: number | null = 2,
  essay: number | null = 8,
  extra: Partial<Attempt> = {},
): Attempt => ({
  id,
  delivery_id: "delivery",
  title: "Exam",
  first_name: "Example",
  last_name: id,
  status: "submitted",
  questions,
  grades: {
    choice: { score: choice, feedback: "" },
    essay: { score: essay, feedback: "" },
  },
  answers: {},
  flags: [],
  blocked: false,
  revision: 1,
  started_at: "",
  deadline: null,
  last_seen: "",
  submitted_at: "",
  server_time: "",
  total: 10,
  released: false,
  ...extra,
});

describe("grading progress and performance", () => {
  it("excludes Trash, archived and reopened work, and counts retakes as separate attempts", () => {
    const stats = gradingStatistics([
      attempt("retake-one"),
      attempt("retake-two", 0, 4),
      attempt("trash", 2, 8, { deleted_at: "2026-01-01" }),
      attempt("archive", 2, 8, { historical: true }),
      attempt("reopened", 2, 8, { status: "saved" }),
      attempt("running", 2, 8, { status: "running" }),
    ]);
    expect(stats.submitted).toBe(2);
    expect(stats.complete).toBe(2);
    expect(stats.average).toBe(70);
    expect(stats.median).toBe(70);
    expect([stats.minimum, stats.maximum]).toEqual([40, 100]);
  });
  it("excludes ungraded survey items from marks, workload and question performance", () => {
    const row = attempt("mixed");
    const survey: Question = {
      id: "survey",
      type: "likert",
      prompt: "Opinion",
      points: 0,
      grading_mode: "ungraded",
      schema_version: 2,
      config: { rows: [], columns: [] },
    };
    row.questions.push(survey);
    const stats = gradingStatistics([row]);
    expect(stats.average).toBe(100);
    expect(stats.complete).toBe(1);
    expect(stats.ungradedResponses).toBe(0);
    expect(stats.performance.some((row) => row.question.id === "survey")).toBe(
      false,
    );
    const ungradedOnly = gradingStatistics([
      { ...row, questions: [survey], grades: {} },
    ]);
    expect(ungradedOnly.scoreCount).toBe(0);
    expect(ungradedOnly.needsGrading).toBe(0);
  });
  it("keeps partial grades out of overall scores but includes them in per-question samples", () => {
    const stats = gradingStatistics([
      attempt("done"),
      attempt("partial", 0, null, {
        teacher_review_flags: ["essay", "choice"],
        results_withheld: true,
      }),
      attempt("missing", 0, 0, { grades: {} }),
    ]);
    expect(stats.complete).toBe(1);
    expect(stats.needsGrading).toBe(2);
    expect(stats.review).toBe(1);
    expect(stats.withheld).toBe(1);
    expect(stats.ungradedResponses).toBe(3);
    expect(stats.average).toBe(100);
    expect(stats.performance[0]).toMatchObject({
      graded: 2,
      ungraded: 1,
      average: 1,
      fullCredit: 1,
      fullCreditRate: 0.5,
    });
    expect(stats.performance[1]).toMatchObject({
      graded: 1,
      ungraded: 2,
      average: 8,
      fullCreditRate: 1,
    });
  });
  it("places zero, boundary and full scores in exactly one of ten bins", () => {
    const stats = gradingStatistics(
      Array.from({ length: 11 }, (_, i) =>
        attempt(String(i), 0, i, {
          questions: [{ ...questions[1], points: 10 }],
          grades: { essay: { score: i, feedback: "" } },
        }),
      ),
    );
    expect(stats.distribution.map((row) => row.count)).toEqual([
      1, 1, 1, 1, 1, 1, 1, 1, 1, 2,
    ]);
    expect(stats.distribution.reduce((sum, row) => sum + row.count, 0)).toBe(
      11,
    );
    expect(stats.median).toBe(50);
  });
  it("does not fabricate scores from missing, non-finite or zero-point grades", () => {
    const empty = gradingStatistics([]);
    expect([empty.average, empty.median, empty.minimum, empty.maximum]).toEqual(
      [null, null, null, null],
    );
    expect(empty.distribution.every((row) => row.count === 0)).toBe(true);
    const invalid = gradingStatistics([
      attempt("invalid", NaN, 8),
      attempt("zero", 0, 0, { questions: [{ ...questions[1], points: 0 }] }),
    ]);
    expect(invalid.scoreCount).toBe(0);
    expect(invalid.performance[0].graded).toBe(0);
  });
  it("renders both launch actions, score samples and accessible performance labels", () => {
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <DeliveryGrading
          delivery="d"
          attempts={[attempt("a")]}
          updatedAt="2026-12-07T00:00:00Z"
          refresh={vi.fn()}
        />
      </MemoryRouter>,
    );
    for (const label of [
      "Named grading",
      "Anonymous grading",
      "Refresh statistics",
      "Last updated",
      "Score distribution",
      "Question performance",
      "Full credit",
      "100%",
    ]) {
      expect(html).toContain(label);
    }
    expect(html).toContain('aria-label="90–100%: 1 attempt"');
    expect(html).not.toContain("NaN");
  });
  it("keeps loaded statistics visible alongside a failed-refresh warning", () => {
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <DeliveryGrading
          delivery="d"
          attempts={[attempt("a")]}
          updatedAt="2026-12-07T00:00:00Z"
          refresh={vi.fn()}
          loadError="Refresh unavailable."
        />
      </MemoryRouter>,
    );
    expect(html).toContain(
      "Refresh unavailable. Previously loaded statistics remain below.",
    );
    expect(html).toContain('class="notice error"');
    expect(html).toContain("100%");
    expect(html).toContain("Choose a planet");
  });
  it("explains empty score and question datasets without showing a fabricated average", () => {
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <DeliveryGrading
          delivery="d"
          attempts={[]}
          updatedAt=""
          refresh={vi.fn()}
        />
      </MemoryRouter>,
    );
    expect(html).toContain("No fully graded submissions yet");
    expect(html).toContain(
      "Question statistics will appear when attempts are available",
    );
    expect(html).not.toContain("<meter");
  });
});

describe("semantic notice variants", () => {
  it.each(["info", "warning", "success", "error"] as const)(
    "renders %s with the correct role and explicit color class",
    (kind) => {
      const html = renderToStaticMarkup(<Notice kind={kind}>Outcome</Notice>);
      expect(html).toContain(`class="notice ${kind}"`);
      expect(html).toContain(`role="${kind === "error" ? "alert" : "status"}"`);
      expect(html).toContain('aria-hidden="true"');
      expect(html).toContain('class="notice-content"');
      expect(html).toContain(
        kind === "info"
          ? "lucide-info"
          : kind === "success"
            ? "lucide-circle-check"
            : "lucide-triangle-alert",
      );
    },
  );
});
