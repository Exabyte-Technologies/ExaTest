import { newId } from "./compatibility";
import type { Answer, EssayDocument, Question, QuestionType } from "./types";

export const advancedQuestionNames = {
  cloze: "Fill in the blank",
  dropdown: "Dropdown",
  ordering: "Ordered list",
  hotspot: "Hotspot",
  matching: "Matching",
  file_upload: "File upload",
  likert: "Likert table",
  table: "Fill in a table",
  classification: "Classification",
  hot_text: "Hot text",
  drawing: "Canvas drawing",
  coding: "Coding IDE",
  audio: "Audio recording",
  video: "Video recording",
  slider: "Slider",
} as const;
export type AdvancedQuestionType = keyof typeof advancedQuestionNames;
export type RichOption = {
  id: string;
  text: string;
  document?: EssayDocument;
  image?: string;
  alt?: string;
};
export type TextKey = { accepted: string[]; case_sensitive?: boolean };
export type NumberKey = { value: string; tolerance?: string };
export type HotspotRegion = {
  id: string;
  shape: "rect" | "ellipse" | "polygon";
  points: [number, number][];
};
export type Blank = { id: string; label: string; options?: RichOption[] };
export type TableCell = {
  id: string;
  row_id: string;
  column_id: string;
  editable?: boolean;
  kind?: "text" | "number" | "dropdown";
  content?: RichOption;
  options?: RichOption[];
};
export type Language = { id: number; name: string; version: string };
export type QuestionConfig = {
  options?: RichOption[];
  items?: RichOption[];
  left?: RichOption[];
  right?: RichOption[];
  rows?: RichOption[];
  columns?: RichOption[];
  categories?: RichOption[];
  bank?: RichOption[];
  multiple?: boolean;
  min_selections?: number;
  max_selections?: number;
  shuffle?: boolean;
  passage?: string;
  blanks?: Blank[];
  mode?:
    | "text"
    | "dropdown"
    | "wordbank"
    | "one_to_one"
    | "many_to_one"
    | "many_to_many";
  reuse?: boolean;
  alt?: string;
  accepted_types?: string[];
  max_files?: number;
  max_size_mb?: number;
  allow_na?: boolean;
  cells?: TableCell[];
  spans?: { id: string; start: number; end: number }[];
  background?: string;
  background_alt?: string;
  grid?: "none" | "lined" | "square";
  width?: number;
  height?: number;
  language?: Language;
  starter_code?: string;
  stdin?: string;
  max_seconds?: number;
  allow_upload?: boolean;
  min?: number;
  max?: number;
  step?: number | "any";
  labels?: { value: number; content: RichOption }[];
  display_value?: boolean;
};
export type QuestionKey = {
  selected?: string[];
  order?: string[];
  values?: Record<string, string | TextKey | NumberKey>;
  links?: [string, string][];
  regions?: HotspotRegion[];
  assignments?: Record<string, string[]>;
  value?: number;
  tolerance?: number;
  min?: number;
  max?: number;
};
export type CanvasStroke = {
  id: string;
  tool: "pen" | "highlighter" | "line" | "rectangle" | "ellipse";
  color: "black" | "red" | "yellow" | "green" | "blue" | "pink";
  width: number;
  points: [number, number][];
};
export type StructuredAnswer =
  | { kind: "dropdown" | "hot_text"; selected: string[] }
  | { kind: "ordering"; order: string[] }
  | { kind: "cloze" | "likert" | "table"; values: Record<string, string> }
  | { kind: "matching"; links: [string, string][] }
  | { kind: "hotspot"; points: [number, number][] }
  | { kind: "file_upload" | "audio" | "video"; files: string[] }
  | { kind: "classification"; assignments: Record<string, string[]> }
  | { kind: "drawing"; strokes: CanvasStroke[] }
  | { kind: "coding"; source: string }
  | { kind: "slider"; value: number | null };

export const richOption = (text = ""): RichOption => ({ id: newId(), text });
export const isAdvanced = (q: Question) => q.type in advancedQuestionNames;
export const isStructured = (a: Answer | undefined): a is StructuredAnswer =>
  !!a && typeof a === "object" && !Array.isArray(a) && "kind" in a;
export const gradingMode = (q: Question) =>
  q.grading_mode ||
  (["likert", "slider"].includes(q.type)
    ? "ungraded"
    : [
          "short",
          "essay",
          "file_upload",
          "drawing",
          "coding",
          "audio",
          "video",
        ].includes(q.type)
      ? "manual"
      : "auto");

export function annotationTargets(q: Question): Record<string, string> {
  const targets: Record<string, string> = {
    prompt: q.prompt,
    ...Object.fromEntries((q.options || []).map((v, i) => ["option:" + i, v])),
  };
  const visit = (value: unknown) => {
    if (Array.isArray(value)) value.forEach(visit);
    else if (value && typeof value === "object") {
      const record = value as Record<string, unknown>;
      if (typeof record.id === "string" && typeof record.text === "string")
        targets["item:" + record.id] = record.text;
      Object.values(record).forEach((v) => {
        if (v && typeof v === "object") visit(v);
      });
    }
  };
  visit(q.config);
  return targets;
}

export function makeAdvancedQuestion(type: AdvancedQuestionType): Question {
  const a = richOption("Option 1"),
    b = richOption("Option 2");
  const row = richOption("Statement 1");
  const configs: Record<AdvancedQuestionType, QuestionConfig> = {
    cloze: {
      passage: "Complete this sentence: {{blank1}}.",
      mode: "text",
      blanks: [{ id: newId(), label: "blank1", options: [a, b] }],
      bank: [],
      reuse: false,
    },
    dropdown: {
      options: [a, b],
      multiple: false,
      min_selections: 1,
      max_selections: 2,
    },
    ordering: { items: [a, b], shuffle: true },
    hotspot: { alt: "", max_selections: 1 },
    matching: { left: [a], right: [b], mode: "one_to_one", shuffle: true },
    file_upload: {
      accepted_types: ["pdf", "png", "jpg"],
      max_files: 1,
      max_size_mb: 25,
    },
    likert: {
      rows: [row],
      columns: [richOption("Agree"), richOption("Disagree")],
      allow_na: false,
    },
    table: {
      rows: [row],
      columns: [a, b],
      cells: [a, b].map((c) => ({
        id: newId(),
        row_id: row.id,
        column_id: c.id,
        editable: true,
        kind: "text",
      })),
    },
    classification: {
      items: [a, b],
      categories: [richOption("Category 1"), richOption("Category 2")],
      multiple: false,
    },
    hot_text: {
      passage: "Select the correct words.",
      spans: [],
      max_selections: 100,
    },
    drawing: { grid: "none", width: 1000, height: 700 },
    coding: { starter_code: "", stdin: "" },
    audio: { max_seconds: 300, max_size_mb: 25, allow_upload: false },
    video: { max_seconds: 300, max_size_mb: 100, allow_upload: false },
    slider: { min: 0, max: 100, step: "any", display_value: true, labels: [] },
  };
  const q: Question = {
    id: newId(),
    type,
    schema_version: 2,
    prompt: "",
    points: ["likert", "slider"].includes(type) ? 0 : 1,
    config: configs[type],
    key: {},
    partial_credit: false,
  };
  q.grading_mode = gradingMode(q);
  return q;
}

export function responseCompletion(
  q: Question,
  a: Answer | undefined,
  assets?: { id: string; state: string }[],
): "empty" | "partial" | "complete" {
  if (!isStructured(a))
    return (
      Array.isArray(a)
        ? a.length > 0
        : typeof a === "string" && a.trim().length > 0
    )
      ? "complete"
      : "empty";
  const cfg = q.config || {};
  let count = 0,
    expected = 1;
  switch (a.kind) {
    case "cloze":
    case "likert":
    case "table":
      count = Object.values(a.values).filter((v) => v.trim()).length;
      expected =
        a.kind === "cloze"
          ? cfg.blanks?.length || 0
          : a.kind === "likert"
            ? cfg.rows?.length || 0
            : cfg.cells?.filter((c) => c.editable !== false).length || 0;
      break;
    case "classification":
      count = Object.values(a.assignments).filter((v) => v.length).length;
      expected = cfg.items?.length || 0;
      break;
    case "matching":
      count = new Set(a.links.map((p) => p[0])).size;
      expected = cfg.left?.length || 0;
      break;
    case "ordering":
      count = a.order.length;
      expected = cfg.items?.length || 0;
      break;
    case "dropdown":
      count = a.selected.length;
      expected = Math.max(1, cfg.min_selections ?? 1);
      break;
    case "hot_text":
      count = a.selected.length;
      break;
    case "hotspot":
      count = a.points.length;
      break;
    case "drawing":
      count = a.strokes.length;
      break;
    case "coding":
      count = a.source.trim().length;
      break;
    case "file_upload":
    case "audio":
    case "video":
      if (
        a.files.length &&
        assets &&
        a.files.some(
          (id) => assets.find((asset) => asset.id === id)?.state !== "ready",
        )
      )
        return "partial";
      count = a.files.length;
      break;
    case "slider":
      count = a.value === null ? 0 : 1;
      break;
  }
  return count === 0 ? "empty" : count >= expected ? "complete" : "partial";
}

export function responseSummary(q: Question, a: Answer | undefined): string {
  if (!isStructured(a))
    return Array.isArray(a)
      ? a.map((i) => q.options?.[i] || "").join("; ")
      : a || "";
  const cfg = q.config || {};
  const pool: RichOption[] = [
    cfg.options,
    cfg.items,
    cfg.left,
    cfg.right,
    cfg.rows,
    cfg.columns,
    cfg.categories,
    cfg.bank,
    ...(cfg.blanks || []).map((b) => b.options),
    ...(cfg.cells || []).map((c) => c.options),
  ].flatMap((v) => v || []);
  const label = (id: string) => {
    const item = pool.find((v) => v.id === id);
    return item
      ? item.text || (item.alt ? "Image: " + item.alt : "Image option")
      : id === "na"
        ? "N/A"
        : id;
  };
  switch (a.kind) {
    case "dropdown":
      return a.selected.map(label).join("; ");
    case "hot_text":
      return (cfg.spans || [])
        .filter((s) => a.selected.includes(s.id))
        .map((s) =>
          Array.from(cfg.passage || "")
            .slice(s.start, s.end)
            .join(""),
        )
        .join("; ");
    case "ordering":
      return a.order.map((id, i) => `${i + 1}. ${label(id)}`).join("\n");
    case "matching":
      return a.links.map(([l, r]) => label(l) + " → " + label(r)).join("\n");
    case "cloze":
      return (cfg.blanks || [])
        .map(
          (b) =>
            `${b.label}: ${cfg.mode === "text" ? a.values[b.id] || "" : label(a.values[b.id] || "")}`,
        )
        .join("\n");
    case "likert":
      return (cfg.rows || [])
        .map((r) => r.text + ": " + label(a.values[r.id] || ""))
        .join("\n");
    case "table":
      return (cfg.cells || [])
        .filter((c) => c.editable !== false)
        .map(
          (c) =>
            `${label(c.row_id)} / ${label(c.column_id)}: ${c.kind === "dropdown" ? label(a.values[c.id] || "") : a.values[c.id] || ""}`,
        )
        .join("\n");
    case "classification":
      return Object.entries(a.assignments)
        .map(([id, values]) => label(id) + ": " + values.map(label).join(", "))
        .join("\n");
    case "coding":
      return a.source;
    case "slider":
      return a.value === null ? "" : String(a.value);
    case "hotspot":
      return a.points
        .map(
          ([x, y], i) =>
            `Marker ${i + 1}: ${(x * 100).toFixed(1)}%, ${(y * 100).toFixed(1)}%`,
        )
        .join("\n");
    case "drawing":
      return `${a.strokes.length} drawing strokes`;
    case "file_upload":
    case "audio":
    case "video":
      return a.files.length
        ? `${a.files.length} attached ${a.kind === "file_upload" ? "file(s)" : "recording"}`
        : "";
  }
}

/** Stable per-attempt shuffle. Never use answer-key order as a presentation seed. */
export function shuffled<T extends { id: string }>(
  items: T[],
  seed: string,
): T[] {
  let state = 2166136261;
  for (const c of seed)
    state = Math.imul(state ^ c.charCodeAt(0), 16777619) >>> 0;
  const result = [...items].sort((a, b) => a.id.localeCompare(b.id));
  for (let i = result.length - 1; i > 0; i--) {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    const j = (state >>> 0) % (i + 1);
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result;
}

export const questionGroups: { label: string; types: QuestionType[] }[] = [
  {
    label: "Text and numbers",
    types: ["blank", "short", "essay", "numerical", "cloze"],
  },
  {
    label: "Choices and passages",
    types: ["mcq", "multiple_select", "true_false", "dropdown", "hot_text"],
  },
  {
    label: "Arrange and connect",
    types: ["ordering", "matching", "classification", "hotspot"],
  },
  { label: "Tables and scales", types: ["table", "likert", "slider"] },
  {
    label: "Files and creative work",
    types: ["file_upload", "drawing", "coding", "audio", "video"],
  },
];
export const questionDescriptions: Record<QuestionType, string> = {
  mcq: "Choose one correct option. Example: Which planet is closest to the Sun?",
  multiple_select: "Choose every correct option. Example: Select the mammals.",
  true_false: "Choose whether a statement is true or false.",
  blank:
    "Type a word or phrase; define accepted alternatives. Example: Name the process plants use to make food.",
  short: "Write a brief response for teacher marking.",
  essay: "Write a rich-text response, optionally beside a reference PDF.",
  numerical:
    "Enter a number with an accepted tolerance. Example: Calculate the area.",
  cloze:
    "Complete paragraph blanks by typing, dropdowns or a shared word bank.",
  dropdown: "Choose one or several rich options from a dropdown.",
  ordering:
    "Arrange items in sequence. Example: Order stages of the water cycle.",
  matching: "Connect related options across two columns with snapping lines.",
  hotspot:
    "Place one or more markers on an image. Example: Identify the heart.",
  table: "Complete text, number or dropdown cells beside fixed content.",
  likert: "Rate statements on a scale; ungraded by default.",
  classification: "Sort items into one or several categories.",
  hot_text: "Select correct words or phrases in a passage.",
  drawing: "Draw on a blank, gridded or image-backed canvas.",
  coding:
    "Edit and run code in a pinned isolated runtime; teachers mark the source.",
  file_upload: "Submit private documents or pictures for teacher marking.",
  audio:
    "Record a spoken response with optional teacher-approved file fallback.",
  video:
    "Record a visual response with optional teacher-approved file fallback.",
  slider:
    "Choose a position on a continuous or stepped range; ungraded by default.",
};
