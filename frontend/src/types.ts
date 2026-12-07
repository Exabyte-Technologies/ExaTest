import type { AccessInfo } from "./access";
import { newId } from "./compatibility";
import {
  advancedQuestionNames,
  makeAdvancedQuestion,
  type AdvancedQuestionType,
  type QuestionConfig,
  type QuestionKey,
  type RichOption,
  type StructuredAnswer,
} from "./question-system";
export type QuestionType =
  | "mcq"
  | "multiple_select"
  | "true_false"
  | "blank"
  | "short"
  | "essay"
  | "numerical"
  | AdvancedQuestionType;
export type Question = {
  id: string;
  type: QuestionType;
  prompt: string;
  points: number;
  options?: string[];
  correct?: number[];
  accepted?: string[];
  answer?: string;
  tolerance?: string;
  case_sensitive?: boolean;
  rubric?: string;
  image?: string;
  schema_version?: 1 | 2;
  config?: QuestionConfig;
  key?: QuestionKey;
  grading_mode?: "auto" | "manual" | "ungraded";
  partial_credit?: boolean;
  option_content?: RichOption[];
  reference_pdf?: string;
};
export type TestRecord = AccessInfo & {
  id: number;
  title: string;
  description: string;
  questions: Question[];
  archived: boolean;
  role: string;
  owner: string;
  updated_at: string;
  versions: number;
  shares?: { teacher__email: string; role: string }[];
};
export type Student = {
  id: string;
  first_name: string;
  last_name: string;
  username: string;
  active: boolean;
};
export type Roster = AccessInfo & {
  id: number;
  title: string;
  role: string;
  owner: string;
  count: number;
  students?: Student[];
  shares?: { teacher__email: string; role: string }[];
};
export type InfoField = {
  id: string;
  label: string;
  type: "text" | "number" | "date" | "select";
  options?: string[];
};
export type Delivery = AccessInfo & {
  requirements?: {
    microphone: boolean;
    camera: boolean;
    microphone_required: boolean;
    camera_required: boolean;
    file_upload: boolean;
    pdf: boolean;
    coding: boolean;
  };
  public_origin?: string;
  seb_verification_mode?: "config" | "strict";
  seb_options?: import("./SebSettings").SebOptions;
  seb_config_revision?: number;
  seb_effective_settings?: Record<string, unknown>;
  seb_locked?: boolean;
  instructions?: string;
  id: string;
  title: string;
  entry_mode: "account" | "name" | "both";
  fields: InfoField[];
  seb_required: boolean;
  ready: boolean;
  duration_minutes: number;
  timing_mode?: "timed" | "untimed";
  timer_warning_minutes?: number;
  opens_at: string | null;
  closes_at: string | null;
  closed: boolean;
  allow_early_submission?: boolean;
  start_mode?: "independent" | "unified";
  class_paused?: boolean;
  unified_started_at?: string | null;
  released: boolean;
  show_answers: boolean;
  question_count: number;
  version: number;
  max_attempts: number;
  roster_id?: number;
  accommodation_students?: Student[];
  browser_keys?: string[];
  attempt_count?: number;
  submitted_count?: number;
  config_url?: string;
  launch_url?: string;
};
export type Grade = {
  score: number | null;
  feedback: string;
  ungraded?: boolean;
};
export type Answer = string | number[] | StructuredAnswer;
export type ProctorMessage = {
  id: number;
  kind: "announce" | "teacher_message" | "student_message";
  text: string;
  created_at: string;
  deleted?: boolean;
};
export type LiveAttempt = {
  battery_level?: number | null;
  battery_charging?: boolean | null;
  battery_seen_at?: string | null;
  timing_mode?: "timed" | "untimed";
  timer_warning_minutes?: number;
  checkpoint_due_at?: string | null;
  checkpoint_confirmed?: boolean;
  saved_at?: string | null;
  resume_released?: boolean;
  resume_available_at?: string | null;
  resume_expires_at?: string | null;
  allow_early_submission?: boolean;
  chat?: import("./Chat").ChatPage;
  status: string;
  live_state:
    | "waiting"
    | "running"
    | "paused"
    | "submitted"
    | "not_started"
    | "saving"
    | "saved";
  control_revision: number;
  deadline: string | null;
  remaining_seconds: number | null;
  server_time: string;
  blocked: boolean;
  hand_raised_at: string | null;
  messages?: ProctorMessage[];
};
export type EssayDocument = {
  type: string;
  text?: string;
  content?: EssayDocument[];
  marks?: { type: string }[];
  attrs?: { textAlign?: string; level?: number; order?: number };
};
export type Highlight = {
  id: string;
  target: string;
  start: number;
  end: number;
  color: "yellow" | "green" | "blue" | "pink";
  note?: string;
};
export type Annotation = {
  note?: string;
  highlights?: Highlight[];
  eliminated?: number[];
};
export type DrawingStroke = {
  id: string;
  tool: "pen" | "highlighter" | "rectangle" | "ellipse" | "arrow";
  color: "red" | "yellow" | "green" | "blue" | "pink" | "black";
  width: number;
  points: [number, number][];
};
export type TeacherMarking = {
  anchor: string;
  strokes: DrawingStroke[];
  highlights?: {
    id: string;
    start: number;
    end: number;
    color: string;
    note?: string;
  }[];
};
export type Attempt = AccessInfo &
  Partial<LiveAttempt> & {
    instructions?: string;
    id: string;
    delivery_id: string;
    title: string;
    first_name: string;
    last_name: string;
    status: string;
    blocked: boolean;
    revision: number;
    started_at: string;
    deadline: string | null;
    last_seen: string;
    submitted_at: string | null;
    answers: Record<string, Answer>;
    response_assets?: import("./StudentMedia").ResponseAsset[];
    answered_count?: number;
    question_count?: number;
    flags: string[];
    questions: Question[];
    released: boolean;
    total: number;
    score?: number;
    grades?: Record<string, Grade>;
    submission_version?: number;
    grading_revision?: number;
    teacher_markings?: Record<string, TeacherMarking>;
    private_notes?: Record<string, string>;
    teacher_review_flags?: string[];
    results_withheld?: boolean;
    response_anchors?: Record<string, string>;
    history_versions?: number[];
    historical?: boolean;
    anonymous?: boolean;
    candidate?: string;
    grading_complete?: boolean;
    server_time: string;
    recovery_code?: string;
    resume_code?: string;
    essay_documents?: Record<string, EssayDocument>;
    annotations?: Record<string, Annotation>;
    individually_paused?: boolean;
    last_contact?: string | null;
    deleted_at?: string | null;
    eligible_actions?: Record<string, string | null>;
    activity?: { action: string; created_at: string }[];
    information?: Record<string, string>;
    student_id?: string;
    username?: string;
  };
export const questionNames: Record<QuestionType, string> = {
  mcq: "Multiple choice",
  multiple_select: "Multiple select",
  true_false: "True or false",
  blank: "Text answers",
  short: "Short answer",
  essay: "Essay",
  numerical: "Numerical input",
  ...advancedQuestionNames,
};
export const newQuestion = (type: QuestionType = "mcq"): Question =>
  type in advancedQuestionNames
    ? makeAdvancedQuestion(type as AdvancedQuestionType)
    : {
        id: newId(),
        type,
        prompt: "",
        points: 1,
        ...(type === "mcq" || type === "multiple_select"
          ? { options: ["", ""], correct: [] }
          : {}),
        ...(type === "true_false"
          ? { options: ["True", "False"], correct: [] }
          : {}),
        ...(type === "blank" ? { accepted: [] } : {}),
        ...(type === "numerical" ? { answer: "", tolerance: "0" } : {}),
      };
