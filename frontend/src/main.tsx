import { PublicHome } from "./PublicHome";
import { ExamTimer } from "./ExamTimer";
import {
  useStudentDevice,
  StudentDeviceIndicators,
  BatteryNotice,
} from "./StudentDevice";
import { InboxButton, InboxPage } from "./Inbox";
import { Sharing } from "./Sharing";
import { can } from "./access";
import { StudentAttempts } from "./StudentAttempts";
import { CredentialCards, RosterCredentialTools } from "./CredentialExport";
import { AccountSettings, ConfirmEmailChange } from "./AccountSettings";
import {
  ExitExam,
  RecoveryDetails,
  RecoveryScanner,
  SecretValue,
} from "./RecoveryTools";
import { GradingWorkspace } from "./GradingWorkspace";
import { DeliveryGrading } from "./DeliveryGrading";
import { Notice } from "./Notice";
import { TeacherReviewPage, ReadOnlyResponse } from "./TeacherReview";
import { MarkingSurface } from "./MarkingSurface";
import { EssayEditor, RichContent } from "./EssayEditor";
import { BusyOverlay } from "./BusyOverlay";
import {
  QuestionAnnotations,
  AnnotatedText,
  EliminationButton,
  EliminationToggle,
  LineReader,
  useQuestionTools,
} from "./QuestionTools";
import { ReceiptRecovery } from "./ReceiptRecovery";
import { StudentChat } from "./Chat";
import { createRefreshLoop, mergeMessages, refreshInterval } from "./adaptive";
import { TeacherProctor, type LiveStudent } from "./Proctor";
import type { LiveAttempt } from "./types";
import { applyLiveState, canEditAttempt } from "./sync";
import { copyJSON, newId, detectFlexGap } from "./compatibility";
import React, {
  useState,
  useEffect,
  useCallback,
  useContext,
  createContext,
  type ReactNode,
  type FormEvent,
} from "react";
import { createRoot } from "react-dom/client";
import {
  createBrowserRouter,
  RouterProvider,
  useBlocker,
  Routes,
  Route,
  Link,
  NavLink,
  useNavigate,
  useParams,
  useSearchParams,
  Navigate,
} from "react-router-dom";
import {
  BookOpen,
  Plus,
  Search,
  Users,
  Send,
  ShieldCheck,
  FileText,
  ChevronRight,
  ChevronLeft,
  ChevronUp,
  ChevronDown,
  Copy,
  Trash2,
  Check,
  Download,
  Flag,
  Clock,
  ExternalLink,
  LogOut,
  Menu,
  X,
  Settings,
  LockKeyhole,
  ImagePlus,
  GripVertical,
  ClipboardCheck,
  TriangleAlert,
} from "lucide-react";
import { get, set, del } from "idb-keyval";
import { api, ApiError, downloadCSV, sebProof } from "./api";
import {
  type Question,
  type QuestionType,
  type TestRecord,
  type Roster,
  type Delivery,
  type Attempt,
  type InfoField,
  type Grade,
  type Answer,
  type EssayDocument,
  questionNames,
  newQuestion,
} from "./types";
import "./styles.css";
import "./question-system.css";
import "./question-media.css";
import {
  isAdvanced,
  responseCompletion,
  richOption,
  gradingMode,
  questionGroups,
  questionDescriptions,
} from "./question-system";
import { AdvancedResponse } from "./AdvancedResponse";
import { CodeExecution } from "./CodeExecution";
import { OptionContent, RichOptionEditor } from "./RichOption";
import {
  AdvancedQuestionEditor,
  EssayReferenceSettings,
  GradingSettings,
} from "./AdvancedQuestionEditor";
import { EssayPdfSplit } from "./PdfReference";
import { pendingMedia } from "./StudentMedia";
import { ExamReadiness } from "./ExamReadiness";
import {
  SebConfigurationFields,
  SebDeliverySettings,
  emptySebDraft,
  configurationPayload,
} from "./SebSettings";
import {
  mergeAcknowledgement,
  mergeDraftAcknowledgement,
  sameAnswers,
  sameWorkingState,
} from "./sync";

type User = { id: number; name: string; email: string; verified: boolean };
const Session = createContext<{
  user: User | null;
  refresh: () => Promise<void>;
}>({ user: null, refresh: async () => {} });
const secretsInMemory = new Map<string, string>();
const formatDate = (s: string | null) =>
  s
    ? new Date(s).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "Not scheduled";
const errorText = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong. Try again.";
function Empty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="empty">
      <BookOpen size={32} strokeWidth={1.4} />
      <h2>{title}</h2>
      <div>{children}</div>
    </div>
  );
}
function Loading() {
  return (
    <div className="loading" role="status">
      <span className="skeleton" />
      <span className="skeleton" />
      <span className="skeleton" />
      <p>Loading workspace…</p>
    </div>
  );
}
function Field({
  label,
  children,
  hint,
  grouped = false,
}: {
  label: string;
  children: ReactNode;
  hint?: string;
  grouped?: boolean;
}) {
  const Container = grouped ? "div" : "label";
  return (
    <Container className="field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </Container>
  );
}
function PageHeader({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {children && <div className="actions">{children}</div>}
    </div>
  );
}
function useResource<T>(path: string, poll = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const flight = React.useRef<Promise<void> | null>(null);
  const requestPath = React.useRef(path);
  if (requestPath.current !== path) {
    requestPath.current = path;
    flight.current = null;
  }
  const reload = useCallback(() => {
    if (flight.current) return flight.current;
    const request = (async () => {
      const controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), 10000);
      try {
        const result = await api<T>(
          path,
          undefined,
          undefined,
          controller.signal,
        );
        if (requestPath.current === path) {
          setData(result);
          setError("");
        }
      } catch (e) {
        if (requestPath.current === path) setError(errorText(e));
        throw e;
      } finally {
        window.clearTimeout(timeout);
      }
    })();
    flight.current = request;
    void request
      .finally(() => {
        if (flight.current === request) flight.current = null;
      })
      .catch(() => {});
    return request;
  }, [path]);
  useEffect(() => {
    if (poll < 0) return;
    setData(null);
    const loop = createRefreshLoop({
      run: reload,
      interval: () => poll,
      active: () => !document.hidden && navigator.onLine,
    });
    const wake = () => {
      if (poll) loop.wake();
    };
    if (poll) loop.wake();
    else void reload().catch(() => {});
    window.addEventListener("online", wake);
    document.addEventListener("visibilitychange", wake);
    return () => {
      loop.stop();
      window.removeEventListener("online", wake);
      document.removeEventListener("visibilitychange", wake);
    };
  }, [reload, poll]);
  return { data, setData, error, reload };
}
function AsyncForm({
  children,
  submit,
  label = "Save",
  className = "",
}: {
  children: ReactNode;
  submit: () => Promise<void>;
  label?: string;
  className?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <form
      className={"async-form " + (className || "")}
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy) return;
        setBusy(true);
        setError("");
        try {
          await submit();
        } catch (x) {
          setError(errorText(x));
        } finally {
          setBusy(false);
        }
      }}
    >
      {children}
      {error && <Notice>{error}</Notice>}
      {busy && <BusyOverlay label={label + "…"} />}
      <button className="primary" type="submit" disabled={busy}>
        {busy ? "Saving…" : label}
      </button>
    </form>
  );
}
function Confirm({
  children,
  onConfirm,
  label = "Confirm",
}: {
  children: ReactNode;
  onConfirm: () => Promise<void>;
  label?: string;
}) {
  const [open, setOpen] = useState(false);
  return open ? (
    <div className="confirm">
      <p>{children}</p>
      <AsyncForm
        submit={async () => {
          await onConfirm();
          setOpen(false);
        }}
        label={label}
      >
        <button type="button" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </AsyncForm>
    </div>
  ) : (
    <button type="button" onClick={() => setOpen(true)}>
      {label}
    </button>
  );
}
function Shell() {
  const { user, refresh } = useContext(Session);
  const [menu, setMenu] = useState(false);
  if (!user) return <Navigate to="/login" replace />;
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <Link to="/" className="brand">
          <span className="brand-mark">
            <BookOpen size={21} />
          </span>
          ExaTest
        </Link>
        <button
          className="mobile-menu"
          type="button"
          aria-label="Toggle navigation"
          onClick={() => setMenu(!menu)}
        >
          {menu ? <X /> : <Menu />}
        </button>
        <nav
          aria-label="Teacher navigation"
          className={menu ? "open" : ""}
          onClick={() => setMenu(false)}
        >
          <NavLink to="/" end>
            <FileText size={17} />
            Tests
          </NavLink>
          <NavLink to="/rosters">
            <Users size={17} />
            Student rosters
          </NavLink>
          <NavLink to="/deliveries">
            <Send size={17} />
            Deliveries
          </NavLink>
          <NavLink to="/help">
            <ShieldCheck size={17} />
            Help
          </NavLink>
        </nav>
        <div className="account">
          <InboxButton />
          <Link className="icon" to="/account" aria-label="Account settings">
            <Settings size={19} />
          </Link>
          <span className="avatar">{user.name.slice(0, 1).toUpperCase()}</span>
          <span>
            {user.name}
            <small>Teacher workspace</small>
          </span>
          <button
            className="icon"
            type="button"
            aria-label="Sign out"
            onClick={async () => {
              await api("/auth/logout", {});
              await refresh();
            }}
          >
            <LogOut size={18} />
          </button>
        </div>
      </header>
      <main id="main" className="container">
        <Routes>
          <Route index element={<TestList />} />
          <Route path="tests/:id" element={<TestEditor />} />
          <Route path="rosters" element={<RosterList />} />
          <Route path="rosters/:id" element={<RosterDetail />} />
          <Route path="deliveries" element={<DeliveryList />} />
          <Route path="deliveries/new" element={<CreateDelivery />} />
          <Route path="deliveries/:id" element={<DeliveryMonitor />} />
          <Route path="help" element={<Help />} />
          <Route path="inbox" element={<InboxPage />} />
          <Route
            path="account"
            element={<AccountSettings refresh={refresh} />}
          />
          <Route path="grading/:sessionId" element={<GradingWorkspace />} />
          <Route path="review/:attemptId" element={<TeacherReviewPage />} />
          <Route
            path="*"
            element={
              <Empty title="Page not found">
                <Link to="/">Go to your tests</Link>
              </Empty>
            }
          />
        </Routes>
      </main>
      <footer className="footer">
        <span>ExaTest</span>
        <span>Made for the classroom.</span>
        <Link to="/help">Delivery & support</Link>
      </footer>
    </>
  );
}
function AuthPage() {
  const { refresh } = useContext(Session);
  const nav = useNavigate();
  const [params] = useSearchParams();
  const initial = location.pathname === "/reset" ? "reset-confirm" : "login";
  const [mode, setMode] = useState(initial);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  return (
    <main className="auth-page">
      <Link to="/" className="brand">
        <span className="brand-mark">
          <BookOpen size={22} />
        </span>
        ExaTest
      </Link>
      <div className="auth-layout">
        <section className="auth-copy">
          <h1>
            A little less admin.
            <br />
            More room to teach.
          </h1>
          <p>
            Create thoughtful tests. Deliver them with confidence. See where
            your students need you.
          </p>
          <div className="auth-note">
            <ShieldCheck size={25} />
            <div>
              <strong>Your classroom, your settings.</strong>
              <p>
                Reusable student accounts, flexible entry, and Safe Exam Browser
                delivery.
              </p>
            </div>
          </div>
        </section>
        <section className="auth-form">
          <h2>
            {mode === "login"
              ? "Welcome back"
              : mode === "register"
                ? "Your next test starts here"
                : mode === "reset-confirm"
                  ? "Choose a new password"
                  : "Check your inbox"}
          </h2>
          <p>
            {mode === "login"
              ? "Sign in to your teacher workspace."
              : mode === "register"
                ? "Create your free teacher account."
                : "We’ll help you get back to your workspace."}
          </p>
          {message && <Notice kind="success">{message}</Notice>}
          <AsyncForm
            label={
              mode === "login"
                ? "Sign in"
                : mode === "register"
                  ? "Create account"
                  : mode === "reset-confirm"
                    ? "Reset password"
                    : "Send email"
            }
            submit={async () => {
              const body =
                mode === "reset-confirm"
                  ? {
                      user: params.get("user"),
                      token: params.get("token"),
                      password,
                    }
                  : { email, password, name };
              const result = await api<{ message?: string }>(
                "/auth/" + mode,
                body,
              );
              if (mode === "login") {
                await refresh();
                nav("/");
              } else {
                setMessage(
                  result.message || "Password changed. You can now sign in.",
                );
                if (mode === "reset-confirm") setMode("login");
              }
            }}
          >
            {mode === "register" && (
              <Field label="Your name">
                <input
                  autoComplete="name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </Field>
            )}
            {mode !== "reset-confirm" && (
              <Field label="Email address">
                <input
                  type="email"
                  autoComplete="email"
                  placeholder="you@school.edu"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </Field>
            )}
            {["login", "register", "reset-confirm"].includes(mode) && (
              <Field
                label="Password"
                hint={
                  mode !== "login"
                    ? "Use at least 8 characters and avoid common passwords."
                    : undefined
                }
              >
                <input
                  type="password"
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  minLength={mode === "login" ? 1 : 8}
                />
              </Field>
            )}
          </AsyncForm>
          <div className="auth-links">
            {mode === "login" ? (
              <>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => {
                    setMode("reset");
                    setMessage("");
                  }}
                >
                  Forgot password?
                </button>
                <p>
                  New to ExaTest?{" "}
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => {
                      setMode("register");
                      setMessage("");
                    }}
                  >
                    Create an account
                  </button>
                </p>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => setMode("resend")}
                >
                  Resend verification email
                </button>
              </>
            ) : (
              <button
                type="button"
                className="text-button"
                onClick={() => {
                  setMode("login");
                  setMessage("");
                }}
              >
                Back to sign in
              </button>
            )}
          </div>
        </section>
      </div>
      <p className="auth-footer">
        Taking a test? Use the link your teacher shared.
      </p>
    </main>
  );
}
function Verify() {
  const [p] = useSearchParams();
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    api("/auth/verify", { token: p.get("token") })
      .then(() => setMsg("Your email is verified. You can now sign in."))
      .catch((e) => setError(errorText(e)));
  }, [p]);
  return (
    <main className="narrow">
      <h1>Email verification</h1>
      {error ? (
        <Notice>{error}</Notice>
      ) : (
        <Notice kind={msg ? "success" : "info"}>
          {msg || "Verifying your email…"}
        </Notice>
      )}
      <Link className="button" to="/login">
        Sign in
      </Link>
    </main>
  );
}
function TestList() {
  const { data, error, reload } = useResource<TestRecord[]>("/tests");
  const [q, setQ] = useState("");
  const [filter, setFilter] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const [title, setTitle] = useState("");
  const nav = useNavigate();
  const tab = filter.get("status") || "active";
  const rows = (data || []).filter(
    (t) =>
      (tab === "archived"
        ? t.archived
        : tab === "shared"
          ? t.role !== "owner" && !t.archived
          : !t.archived) && t.title.toLowerCase().includes(q.toLowerCase()),
  );
  return (
    <>
      <PageHeader
        title="Your tests"
        description="Good questions. A clear picture of learning."
      >
        <button
          type="button"
          className="primary"
          onClick={() => setCreating(!creating)}
        >
          <Plus size={18} />
          Create test
        </button>
      </PageHeader>
      {creating && (
        <section className="inline-panel">
          <h2>Start with a title</h2>
          <AsyncForm
            label="Create test"
            submit={async () => {
              const t = await api<TestRecord>("/tests", { title });
              nav("/tests/" + t.id);
            }}
          >
            <Field label="Test title">
              <input
                autoFocus
                placeholder="For example, Year 8 science"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                maxLength={180}
                required
              />
            </Field>
            <button type="button" onClick={() => setCreating(false)}>
              Cancel
            </button>
          </AsyncForm>
        </section>
      )}
      <div className="toolbar">
        <div className="tabs" aria-label="Filter tests">
          {[
            ["active", "All tests"],
            ["shared", "Shared with me"],
            ["archived", "Archived"],
          ].map(([key, label]) => (
            <button
              type="button"
              key={key}
              className={tab === key ? "selected" : ""}
              onClick={() => setFilter({ status: key })}
            >
              {label}
              {data && (
                <span>
                  {
                    data.filter((t) =>
                      key === "archived"
                        ? t.archived
                        : key === "shared"
                          ? t.role !== "owner" && !t.archived
                          : !t.archived,
                    ).length
                  }
                </span>
              )}
            </button>
          ))}
        </div>
        <label className="search">
          <Search size={17} />
          <input
            aria-label="Search tests"
            placeholder="Search tests…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </label>
      </div>
      {error ? (
        <>
          <Notice>{error}</Notice>
          <button type="button" onClick={() => void reload().catch(() => {})}>
            Try again
          </button>
        </>
      ) : !data ? (
        <Loading />
      ) : rows.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Test name</th>
                <th>Questions</th>
                <th>Access</th>
                <th>Last edited</th>
                <th>
                  <span className="sr-only">Open test</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((t) => (
                <tr key={t.id}>
                  <td>
                    <Link className="test-name" to={"/tests/" + t.id}>
                      <span className="test-icon">
                        <FileText size={22} strokeWidth={1.5} />
                      </span>
                      <span>
                        <strong>{t.title}</strong>
                        <small>
                          {t.versions
                            ? `${t.versions} published ${t.versions === 1 ? "version" : "versions"}`
                            : "Draft, ready for your questions"}
                        </small>
                      </span>
                    </Link>
                  </td>
                  <td data-label="Questions">{t.questions.length}</td>
                  <td data-label="Access">
                    <span className="badge">
                      {t.role === "owner"
                        ? "Your test"
                        : t.role === "edit"
                          ? "Can edit"
                          : "Can view"}
                    </span>
                  </td>
                  <td data-label="Last edited">{formatDate(t.updated_at)}</td>
                  <td>
                    <Link
                      className="icon"
                      aria-label={"Open " + t.title}
                      to={"/tests/" + t.id}
                    >
                      <ChevronRight size={18} />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty
          title={q ? "No matching tests" : "Make room for your first test"}
        >
          <p>
            {q
              ? "Try another title."
              : "Start with a question, then build from there."}
          </p>
          <button
            type="button"
            className="primary"
            onClick={() => setCreating(true)}
          >
            Create a test
          </button>
        </Empty>
      )}
      <aside className="tip">
        <ShieldCheck size={23} />
        <div>
          <strong>A familiar test, a focused environment.</strong>
          <p>
            Turn on Safe Exam Browser when you create a delivery. Students use
            the same test link on Windows, macOS, or iOS/iPadOS.
          </p>
        </div>
        <Link to="/help">
          How delivery works <ChevronRight size={16} />
        </Link>
      </aside>
    </>
  );
}
function QuestionResponse({
  q,
  value,
  onChange,
  disabled = false,
  essayDocument,
  onEssayChange,
  seed = "preview",
  attemptId,
  deliveryId,
  controlRevision,
  testId,
  onBusy,
}: {
  q: Question;
  value: Answer | undefined;
  onChange: (v: Answer) => void;
  disabled?: boolean;
  essayDocument?: EssayDocument;
  onEssayChange?: (document: EssayDocument, text: string) => void;
  seed?: string;
  attemptId?: string;
  deliveryId?: string;
  controlRevision?: number;
  testId?: string | number;
  onBusy?: (busy: boolean) => void;
}) {
  const tools = useQuestionTools();
  if (isAdvanced(q))
    return (
      <AdvancedResponse
        key={q.id}
        q={q}
        value={value}
        onChange={onChange}
        disabled={disabled}
        seed={seed}
        attemptId={attemptId}
        deliveryId={deliveryId}
        controlRevision={controlRevision}
        testId={testId}
        onBusy={onBusy}
      />
    );
  const essay = (
    <EssayEditor
      key={q.id}
      document={essayDocument}
      plain={typeof value === "string" ? value : ""}
      disabled={disabled}
      onChange={(doc, text) =>
        onEssayChange ? onEssayChange(doc, text) : onChange(text)
      }
    />
  );
  return (
    <div className="response">
      {q.image && (
        <img
          className="question-image"
          src={q.image}
          alt="Question illustration"
        />
      )}
      {["mcq", "multiple_select", "true_false"].includes(q.type) ? (
        <fieldset disabled={disabled}>
          <legend className="sr-only">
            Choose{" "}
            {q.type === "multiple_select"
              ? "all correct answers"
              : "one answer"}
          </legend>
          {q.options?.map((option, i) => (
            <div className="option-row" key={i}>
              <label
                className={
                  "option " +
                  (tools?.annotation.eliminated?.includes(i)
                    ? "eliminated "
                    : "") +
                  (Array.isArray(value) && value.includes(i) ? "chosen" : "")
                }
                key={i}
              >
                <input
                  type={q.type === "multiple_select" ? "checkbox" : "radio"}
                  name={"q-" + q.id}
                  checked={Array.isArray(value) && value.includes(i)}
                  onChange={() => {
                    tools?.restoreChoice(i);
                    onChange(
                      q.type === "multiple_select"
                        ? Array.isArray(value) && value.includes(i)
                          ? value.filter((v) => v !== i)
                          : [...(Array.isArray(value) ? value : []), i]
                        : [i],
                    );
                  }}
                />
                <span className="option-letter">
                  {String.fromCharCode(65 + i)}
                </span>
                <span>
                  {q.option_content?.[i] ? (
                    <OptionContent
                      value={q.option_content[i]}
                      target={"option:" + i}
                    />
                  ) : (
                    <AnnotatedText
                      text={option || "Untitled option"}
                      target={"option:" + i}
                    />
                  )}
                </span>
              </label>
              <EliminationButton index={i} />
            </div>
          ))}
        </fieldset>
      ) : (
        <Field
          label={q.type === "essay" ? "Your response" : "Your answer"}
          grouped={q.type === "essay"}
        >
          {q.type === "essay" ? (
            q.reference_pdf ? (
              <EssayPdfSplit url={q.reference_pdf}>{essay}</EssayPdfSplit>
            ) : (
              essay
            )
          ) : q.type === "short" ? (
            <textarea
              disabled={disabled}
              rows={4}
              value={typeof value === "string" ? value : ""}
              onChange={(e) => onChange(e.target.value)}
              maxLength={50000}
            />
          ) : (
            <input
              disabled={disabled}
              type={q.type === "numerical" ? "text" : "text"}
              inputMode={q.type === "numerical" ? "decimal" : undefined}
              value={typeof value === "string" ? value : ""}
              onChange={(e) => onChange(e.target.value)}
              maxLength={50000}
            />
          )}
        </Field>
      )}
    </div>
  );
}
function TestEditor() {
  const { id } = useParams();
  const { data, setData, error, reload } = useResource<TestRecord>(
    "/tests/" + id,
  );
  const [draft, setDraft] = useState<TestRecord | null>(null);
  const [index, setIndex] = useState(0);
  const [progress, setProgress] = useState<Record<string, LiveStudent>>({});
  const updateProgress = useCallback(
    (attempts: LiveStudent[]) =>
      setProgress(Object.fromEntries(attempts.map((a) => [a.id, a]))),
    [],
  );
  const [tab, setTab] = useSearchParams();
  const [saved, setSaved] = useState("");
  const [err, setErr] = useState("");
  const [saving, setSaving] = useState(false);
  const nav = useNavigate();
  useEffect(() => {
    if (data)
      setDraft((current) =>
        !current || current.id !== data.id
          ? copyJSON(data)
          : {
              ...current,
              shares: data.shares,
              role: data.role,
              permissions: data.permissions,
              shared_by: data.shared_by,
              owner_name: data.owner_name,
              owner_email: data.owner_email,
              share_id: data.share_id,
              can_leave: data.can_leave,
              archived: data.archived,
              versions: data.versions,
            },
      );
  }, [data]);
  const dirty =
    !!draft &&
    !!data &&
    JSON.stringify({ ...draft, shares: undefined }) !==
      JSON.stringify({ ...data, shares: undefined });
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname,
  );
  useEffect(() => {
    if (!dirty) return;
    const fn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener("beforeunload", fn);
    return () => window.removeEventListener("beforeunload", fn);
  }, [dirty]);
  if (error) return <Notice>{error}</Notice>;
  if (!draft || !data) return <Loading />;
  const canEdit = can(draft, "edit");
  const selected = draft.questions[index];
  const current = tab.get("tab") || "questions";
  const update = (patch: Partial<Question>) =>
    setDraft({
      ...draft,
      questions: draft.questions.map((q, i) =>
        i === index ? { ...q, ...patch } : q,
      ),
    });
  const save = async () => {
    setSaving(true);
    setErr("");
    try {
      const result = await api<TestRecord>(
        "/tests/" + id,
        {
          title: draft.title,
          description: draft.description,
          questions: draft.questions,
          updated_at: data.updated_at,
        },
        "PATCH",
      );
      const accepted = { ...result, shares: data.shares };
      setData(accepted);
      setDraft((current) =>
        mergeDraftAcknowledgement(current || draft, draft, accepted),
      );
      setSaved("Submitted changes saved");
      return true;
    } catch (e) {
      setErr(errorText(e));
      return false;
    } finally {
      setSaving(false);
    }
  };
  return (
    <>
      {saving && <BusyOverlay label="Saving test changes…" />}
      {blocker.state === "blocked" && (
        <section
          className="notice info"
          role="dialog"
          aria-label="Unsaved test changes"
        >
          <div>
            <h2>Save your changes before leaving?</h2>
            <p>Your draft has unsaved edits.</p>
            <div className="actions">
              <button
                type="button"
                disabled={saving}
                className="primary"
                onClick={async () => {
                  if (await save()) blocker.proceed();
                }}
              >
                Save and leave
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => blocker.proceed()}
              >
                Discard and leave
              </button>
              <button type="button" onClick={() => blocker.reset()}>
                Keep editing
              </button>
            </div>
          </div>
        </section>
      )}
      <div className="breadcrumb">
        <Link to="/">Tests</Link>
        <ChevronRight size={15} />
        <span>{draft.title}</span>
      </div>
      <PageHeader
        title={draft.title}
        description={`${draft.questions.length} questions, ${draft.questions.reduce((n, q) => n + q.points, 0)} points`}
      >
        {canEdit && (
          <button
            type="button"
            disabled={saving || !dirty}
            onClick={() => void save()}
          >
            {saving ? (
              "Saving…"
            ) : dirty ? (
              "Save changes"
            ) : (
              <>
                <Check size={17} />
                Saved
              </>
            )}
          </button>
        )}
        {can(draft, "publish") && !draft.archived && (
          <button
            type="button"
            className="primary"
            disabled={saving}
            onClick={async () => {
              if (dirty) {
                await save();
                return;
              }
              nav("/deliveries/new?test=" + id);
            }}
          >
            <Send size={17} />
            Create delivery
          </button>
        )}
      </PageHeader>
      {err && <Notice>{err}</Notice>}
      {saved && !dirty && (
        <p role="status" className="save-note">
          {saved}
        </p>
      )}
      <div className="toolbar">
        <div className="tabs">
          {["questions", "preview", "sharing", "settings"].map((t) => (
            <button
              type="button"
              className={current === t ? "selected" : ""}
              key={t}
              onClick={() => setTab({ tab: t })}
            >
              {t[0].toUpperCase() + t.slice(1)}
            </button>
          ))}
        </div>
        <button
          type="button"
          hidden={!can(draft, "copy")}
          disabled={dirty || saving}
          title={dirty ? "Save changes before making a copy" : undefined}
          onClick={async () => {
            try {
              const copy = await api<TestRecord>("/tests/" + id, {});
              nav("/tests/" + copy.id);
            } catch (e) {
              setErr(errorText(e));
            }
          }}
        >
          <Copy size={16} />
          Make a copy
        </button>
      </div>
      <fieldset disabled={saving} aria-busy={saving}>
        {current === "questions" ? (
          <div className="editor-grid">
            <aside className="question-rail">
              <div className="rail-head">
                <h2>Questions</h2>
                <span>{draft.questions.length}</span>
              </div>
              {draft.questions.map((q, i) => (
                <button
                  type="button"
                  key={q.id}
                  onClick={() => setIndex(i)}
                  className={"question-nav " + (i === index ? "selected" : "")}
                >
                  <span>{i + 1}</span>
                  <div>
                    <strong>{q.prompt || "Untitled question"}</strong>
                    <small>{questionNames[q.type]}</small>
                  </div>
                </button>
              ))}
              {canEdit && (
                <button
                  className="add-question"
                  type="button"
                  onClick={() => {
                    setDraft({
                      ...draft,
                      questions: [...draft.questions, newQuestion()],
                    });
                    setIndex(draft.questions.length);
                  }}
                >
                  <Plus size={17} />
                  Add question
                </button>
              )}
            </aside>
            <section className="question-editor">
              {selected ? (
                <>
                  <div className="question-heading">
                    <h2>Question {index + 1}</h2>
                    <div className="actions">
                      {canEdit && (
                        <>
                          <button
                            className="icon"
                            type="button"
                            aria-label="Move question up"
                            disabled={index === 0}
                            onClick={() => {
                              const qs = [...draft.questions];
                              [qs[index], qs[index - 1]] = [
                                qs[index - 1],
                                qs[index],
                              ];
                              setDraft({ ...draft, questions: qs });
                              setIndex(index - 1);
                            }}
                          >
                            <ChevronUp size={17} />
                          </button>
                          <button
                            className="icon"
                            type="button"
                            aria-label="Move question down"
                            disabled={index === draft.questions.length - 1}
                            onClick={() => {
                              const qs = [...draft.questions];
                              [qs[index], qs[index + 1]] = [
                                qs[index + 1],
                                qs[index],
                              ];
                              setDraft({ ...draft, questions: qs });
                              setIndex(index + 1);
                            }}
                          >
                            <ChevronDown size={17} />
                          </button>
                          <button
                            className="icon"
                            type="button"
                            aria-label="Duplicate question"
                            onClick={() => {
                              const qs = [...draft.questions];
                              qs.splice(index + 1, 0, {
                                ...copyJSON(selected),
                                id: newId(),
                              });
                              setDraft({ ...draft, questions: qs });
                              setIndex(index + 1);
                            }}
                          >
                            <Copy size={17} />
                          </button>
                          <Confirm
                            label="Delete question"
                            onConfirm={async () => {
                              setDraft({
                                ...draft,
                                questions: draft.questions.filter(
                                  (_, i) => i !== index,
                                ),
                              });
                              setIndex(Math.max(0, index - 1));
                            }}
                          >
                            Delete this question from the draft?
                          </Confirm>
                        </>
                      )}
                    </div>
                  </div>
                  <fieldset disabled={!canEdit}>
                    <div className="form-row">
                      <Field label="Question type">
                        <select
                          aria-label="Question type"
                          value={selected.type}
                          onChange={(e) =>
                            setDraft({
                              ...draft,
                              questions: draft.questions.map((q, i) =>
                                i === index
                                  ? {
                                      ...newQuestion(
                                        e.target.value as QuestionType,
                                      ),
                                      id: q.id,
                                      prompt: q.prompt,
                                      points: ["likert", "slider"].includes(
                                        e.target.value,
                                      )
                                        ? 0
                                        : q.points || 1,
                                      image: q.image,
                                    }
                                  : q,
                              ),
                            })
                          }
                        >
                          {questionGroups.map((group) => (
                            <optgroup key={group.label} label={group.label}>
                              {group.types.map((type) => (
                                <option key={type} value={type}>
                                  {questionNames[type]}
                                </option>
                              ))}
                            </optgroup>
                          ))}
                        </select>
                        <small>{questionDescriptions[selected.type]}</small>
                      </Field>
                      <Field label="Points">
                        <input
                          type="number"
                          min={
                            selected.grading_mode === "ungraded" ? "0" : "0.1"
                          }
                          max="1000"
                          step="0.1"
                          value={selected.points}
                          disabled={selected.grading_mode === "ungraded"}
                          onChange={(e) =>
                            update({ points: Number(e.target.value) })
                          }
                        />
                      </Field>
                    </div>
                    <GradingSettings q={selected} change={update} />
                    <Field label="Question">
                      <textarea
                        rows={4}
                        placeholder="What would you like your students to answer?"
                        value={selected.prompt}
                        onChange={(e) => update({ prompt: e.target.value })}
                      />
                    </Field>
                    <div className="media-tools">
                      <label className="button">
                        <ImagePlus size={16} />
                        Add image
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp"
                          className="sr-only"
                          onChange={async (e) => {
                            const file = e.target.files?.[0];
                            if (!file) return;
                            const form = new FormData();
                            form.append("file", file);
                            setSaving(true);
                            try {
                              const result = await api<{ url: string }>(
                                `/tests/${id}/media`,
                                form,
                              );
                              update({ image: result.url });
                            } catch (x) {
                              setErr(errorText(x));
                            } finally {
                              setSaving(false);
                            }
                          }}
                        />
                      </label>
                      {selected.image && (
                        <button
                          type="button"
                          onClick={() => update({ image: undefined })}
                        >
                          Remove image
                        </button>
                      )}
                    </div>
                    {selected.image && (
                      <img
                        className="question-image"
                        src={selected.image}
                        alt="Question illustration"
                      />
                    )}
                    {isAdvanced(selected) && (
                      <AdvancedQuestionEditor
                        key={selected.id + selected.type}
                        q={selected}
                        change={update}
                        testId={id!}
                        disabled={!canEdit}
                      />
                    )}
                    {selected.type === "essay" && (
                      <EssayReferenceSettings
                        q={selected}
                        change={update}
                        testId={id!}
                      />
                    )}
                    {["mcq", "multiple_select", "true_false"].includes(
                      selected.type,
                    ) && (
                      <div className="answer-editor">
                        <h3>Answer options</h3>
                        <p>
                          Select{" "}
                          {selected.type === "multiple_select"
                            ? "all correct answers"
                            : "the correct answer"}{" "}
                          for automatic marking.
                        </p>
                        {selected.options?.map((option, i) => (
                          <div className="option-edit" key={i}>
                            <input
                              aria-label={"Option " + (i + 1) + " is correct"}
                              type={
                                selected.type === "multiple_select"
                                  ? "checkbox"
                                  : "radio"
                              }
                              name="correct"
                              checked={selected.correct?.includes(i) || false}
                              onChange={() =>
                                update({
                                  correct:
                                    selected.type === "multiple_select"
                                      ? selected.correct?.includes(i)
                                        ? selected.correct.filter(
                                            (x) => x !== i,
                                          )
                                        : [...(selected.correct || []), i]
                                      : [i],
                                })
                              }
                            />
                            <span>{String.fromCharCode(65 + i)}</span>
                            <RichOptionEditor
                              value={
                                selected.option_content?.[i] ||
                                richOption(option)
                              }
                              testId={id!}
                              label={"Option " + (i + 1)}
                              disabled={!canEdit}
                              fixedText={selected.type === "true_false"}
                              change={(value) =>
                                update({
                                  options: selected.options?.map((o, k) =>
                                    k === i ? value.text : o,
                                  ),
                                  option_content: selected.options?.map(
                                    (o, k) =>
                                      k === i
                                        ? value
                                        : selected.option_content?.[k] ||
                                          richOption(o),
                                  ),
                                })
                              }
                            />
                            {selected.type !== "true_false" && (
                              <button
                                type="button"
                                className="icon"
                                disabled={(selected.options?.length || 0) <= 2}
                                aria-label={"Remove option " + (i + 1)}
                                onClick={() =>
                                  update({
                                    options: selected.options?.filter(
                                      (_, k) => k !== i,
                                    ),
                                    correct: selected.correct
                                      ?.filter((k) => k !== i)
                                      .map((k) => (k > i ? k - 1 : k)),
                                    option_content:
                                      selected.option_content?.filter(
                                        (_, k) => k !== i,
                                      ),
                                  })
                                }
                              >
                                <X size={16} />
                              </button>
                            )}
                          </div>
                        ))}
                        {selected.type !== "true_false" && (
                          <button
                            type="button"
                            disabled={(selected.options?.length || 0) >= 20}
                            onClick={() =>
                              update({
                                options: [...(selected.options || []), ""],
                                ...(selected.option_content
                                  ? {
                                      option_content: [
                                        ...selected.option_content,
                                        richOption(),
                                      ],
                                    }
                                  : {}),
                              })
                            }
                          >
                            <Plus size={16} />
                            Add option
                          </button>
                        )}
                      </div>
                    )}
                    {selected.type === "blank" && (
                      <>
                        <Field
                          label="Accepted answers"
                          hint="One accepted answer per line. Leading and trailing spaces are ignored."
                        >
                          <textarea
                            rows={4}
                            value={selected.accepted?.join("\n") || ""}
                            onChange={(e) =>
                              update({ accepted: e.target.value.split("\n") })
                            }
                          />
                        </Field>
                        <label className="checkline">
                          <input
                            type="checkbox"
                            checked={selected.case_sensitive || false}
                            onChange={(e) =>
                              update({ case_sensitive: e.target.checked })
                            }
                          />
                          Match letter case
                        </label>
                      </>
                    )}
                    {selected.type === "numerical" && (
                      <div className="form-row">
                        <Field label="Correct numerical answer">
                          <input
                            inputMode="decimal"
                            value={selected.answer || ""}
                            onChange={(e) => update({ answer: e.target.value })}
                          />
                        </Field>
                        <Field label="Allowed tolerance">
                          <input
                            inputMode="decimal"
                            value={selected.tolerance || "0"}
                            onChange={(e) =>
                              update({ tolerance: e.target.value })
                            }
                          />
                        </Field>
                      </div>
                    )}
                    {["short", "essay"].includes(selected.type) && (
                      <Field
                        label="Marking rubric"
                        hint="Only teachers can see this guidance."
                      >
                        <textarea
                          rows={5}
                          placeholder="What should a strong answer include?"
                          value={selected.rubric || ""}
                          onChange={(e) => update({ rubric: e.target.value })}
                        />
                      </Field>
                    )}
                  </fieldset>
                  <div className="editor-foot">
                    <span>
                      {gradingMode(selected) === "ungraded"
                        ? "Ungraded / survey"
                        : gradingMode(selected) === "manual"
                          ? "Teacher marked"
                          : "Automatically marked"}
                    </span>
                    <span>
                      Changes affect this draft. Published deliveries keep their
                      version.
                    </span>
                  </div>
                </>
              ) : (
                <Empty title="What will you ask first?">
                  <p>Choose from 22 question types.</p>
                  {canEdit && (
                    <button
                      type="button"
                      className="primary"
                      onClick={() => {
                        setDraft({ ...draft, questions: [newQuestion()] });
                        setIndex(0);
                      }}
                    >
                      Add your first question
                    </button>
                  )}
                </Empty>
              )}
            </section>
          </div>
        ) : current === "preview" ? (
          <section className="preview reading">
            <Notice kind="info">
              Teacher preview. Responses here are not saved.
            </Notice>
            {draft.questions.map((q, i) => (
              <article className="preview-question" key={q.id}>
                <span className="muted">
                  Question {i + 1} / {draft.questions.length}
                </span>
                <h2>{q.prompt || "Untitled question"}</h2>
                <p>
                  {q.points} {q.points === 1 ? "point" : "points"}
                </p>
                <PreviewResponse q={q} />
              </article>
            ))}
          </section>
        ) : current === "sharing" ? (
          <Sharing
            kind="tests"
            id={draft.id}
            shares={data.shares || []}
            onChange={reload}
            owner={draft.role === "owner"}
          />
        ) : (
          <section className="reading">
            <h2>Test settings</h2>
            <Field label="Test title">
              <input
                disabled={!canEdit}
                value={draft.title}
                maxLength={180}
                onChange={(e) => setDraft({ ...draft, title: e.target.value })}
              />
            </Field>
            <Field label="Instructions">
              <textarea
                disabled={!canEdit}
                rows={5}
                value={draft.description}
                onChange={(e) =>
                  setDraft({ ...draft, description: e.target.value })
                }
              />
            </Field>
            {canEdit && (
              <button
                type="button"
                className="primary"
                disabled={!dirty || saving}
                onClick={() => void save()}
              >
                Save settings
              </button>
            )}
            {can(draft, "archive") && (
              <div className="danger-area">
                <h3>{draft.archived ? "Restore test" : "Archive test"}</h3>
                <p>Published deliveries and student results are retained.</p>
                <Confirm
                  label={draft.archived ? "Restore test" : "Archive test"}
                  onConfirm={async () => {
                    await api(
                      "/tests/" + id,
                      { archived: !draft.archived },
                      "PATCH",
                    );
                    await reload();
                  }}
                >
                  Change this test’s archive status?
                </Confirm>
              </div>
            )}
          </section>
        )}
      </fieldset>
    </>
  );
}
function PreviewResponse({ q }: { q: Question }) {
  const { id } = useParams();
  const [value, setValue] = useState<Answer>();
  return (
    <QuestionResponse q={q} value={value} onChange={setValue} testId={id} />
  );
}
function RosterList() {
  const { data, error, reload } = useResource<Roster[]>("/rosters");
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const nav = useNavigate();
  return (
    <>
      <PageHeader
        title="Student rosters"
        description="One student account. Every test they’re assigned."
      >
        <button
          type="button"
          className="primary"
          onClick={() => setOpen(!open)}
        >
          <Plus size={18} />
          Create roster
        </button>
      </PageHeader>
      {open && (
        <section className="inline-panel">
          <AsyncForm
            label="Create roster"
            submit={async () => {
              const r = await api<Roster>("/rosters", { title });
              nav("/rosters/" + r.id);
            }}
          >
            <Field label="Roster name">
              <input
                placeholder="For example, Year 8 · Class A"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
            </Field>
          </AsyncForm>
        </section>
      )}
      {error ? (
        <Notice>{error}</Notice>
      ) : !data ? (
        <Loading />
      ) : data.length ? (
        <table>
          <thead>
            <tr>
              <th>Roster</th>
              <th>Students</th>
              <th>Access</th>
              <th>Owner</th>
            </tr>
          </thead>
          <tbody>
            {data.map((r) => (
              <tr key={r.id}>
                <td>
                  <Link className="test-name" to={"/rosters/" + r.id}>
                    <Users size={21} />
                    <strong>{r.title}</strong>
                  </Link>
                </td>
                <td data-label="Students">{r.count}</td>
                <td data-label="Access">{r.role}</td>
                <td data-label="Owner">{r.owner}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <Empty title="Bring your class together">
          <p>
            Create a roster, generate student logins, and share access with
            another teacher.
          </p>
        </Empty>
      )}
      <aside className="tip">
        <LockKeyhole size={23} />
        <p>
          Passwords can be printed or exported when generated. Later, a teacher
          with manage access can reset them.
        </p>
        <button type="button" onClick={() => void reload().catch(() => {})}>
          Refresh rosters
        </button>
      </aside>
    </>
  );
}
function RosterDetail() {
  const { id } = useParams();
  const { data, error, reload } = useResource<Roster>("/rosters/" + id);
  const [names, setNames] = useState("");
  const [credentials, setCredentials] = useState<Record<string, string>[]>([]);
  const [single, setSingle] = useState<{
    username: string;
    password: string;
  } | null>(null);
  const [progress, setProgress] = useState<Record<string, LiveStudent>>({});
  const updateProgress = useCallback(
    (attempts: LiveStudent[]) =>
      setProgress(Object.fromEntries(attempts.map((a) => [a.id, a]))),
    [],
  );
  const [tab, setTab] = useSearchParams();
  const [err, setErr] = useState("");
  if (error) return <Notice>{error}</Notice>;
  if (!data) return <Loading />;
  const manage = can(data, "add_students");
  return (
    <>
      <div className="breadcrumb">
        <Link to="/rosters">Student rosters</Link>
        <ChevronRight size={15} />
        <span>{data.title}</span>
      </div>
      <PageHeader
        title={data.title}
        description={`${data.count} students, reusable across shared teacher accounts`}
      />
      {can(data, "reset_passwords") && (
        <RosterCredentialTools roster={id!} students={data.students || []} />
      )}
      <div className="toolbar">
        <div className="tabs">
          <button
            type="button"
            className={tab.get("tab") !== "sharing" ? "selected" : ""}
            onClick={() => setTab({})}
          >
            Students
          </button>
          <button
            type="button"
            className={tab.get("tab") === "sharing" ? "selected" : ""}
            onClick={() => setTab({ tab: "sharing" })}
          >
            Sharing
          </button>
        </div>
      </div>
      {tab.get("tab") === "sharing" ? (
        <Sharing
          kind="rosters"
          id={data.id}
          shares={data.shares || []}
          onChange={reload}
          owner={data.role === "owner"}
        />
      ) : (
        <>
          {err && <Notice>{err}</Notice>}
          {manage && (
            <details className="inline-panel">
              <summary>
                <Plus size={17} />
                Add students and generate logins
              </summary>
              <AsyncForm
                label="Generate credentials"
                submit={async () => {
                  const students = names
                    .split("\n")
                    .filter((s) => s.trim())
                    .map((line) => {
                      const [first_name, ...last] = line.split(",");
                      return {
                        first_name: first_name.trim(),
                        last_name: last.join(",").trim(),
                      };
                    });
                  const r = await api<{
                    credentials: Record<string, string>[];
                  }>("/rosters/" + id, { students });
                  setCredentials(r.credentials);
                  setNames("");
                  await reload();
                }}
              >
                <Field
                  label="Student names"
                  hint="One student per line, formatted First name, Last name. Up to 200 at a time."
                >
                  <textarea
                    rows={5}
                    placeholder={"Alex, Chen\nSam, Taylor"}
                    value={names}
                    onChange={(e) => setNames(e.target.value)}
                    required
                  />
                </Field>
              </AsyncForm>
            </details>
          )}
          {credentials.length > 0 && (
            <CredentialCards
              rows={credentials.map((c) => ({
                ...c,
                username: c.username,
                password: c.password,
              }))}
              close={() => setCredentials([])}
            />
          )}
          {single && (
            <CredentialCards rows={[single]} close={() => setSingle(null)} />
          )}
          {data.students?.length ? (
            <table>
              <thead>
                <tr>
                  <th>Student</th>
                  <th>Username</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.students.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <strong>
                        {s.first_name} {s.last_name}
                      </strong>
                    </td>
                    <td data-label="Username">{s.username}</td>
                    <td data-label="Status">
                      <span className="badge">
                        {s.active ? "Active" : "Disabled"}
                      </span>
                    </td>
                    <td>
                      {manage && (
                        <Confirm
                          label="Reset password"
                          onConfirm={async () => {
                            try {
                              setSingle(
                                await api(
                                  `/rosters/${id}/students/${s.id}/reset`,
                                  {},
                                ),
                              );
                            } catch (e) {
                              setErr(errorText(e));
                            }
                          }}
                        >
                          Reset {s.first_name}’s password? This changes their
                          login for all teachers who use the account.
                        </Confirm>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <Empty title="This roster is ready for students">
              <p>
                Add names above to generate individual usernames and passwords.
              </p>
            </Empty>
          )}
        </>
      )}
    </>
  );
}
function DeliveryList() {
  const { data, error } = useResource<Delivery[]>("/deliveries", 15000);
  return (
    <>
      <PageHeader
        title="Test deliveries"
        description="One version of a test, one link for your students."
      >
        <Link className="button primary" to="/deliveries/new">
          <Plus size={18} />
          Create delivery
        </Link>
      </PageHeader>
      {error ? (
        <Notice>{error}</Notice>
      ) : !data ? (
        <Loading />
      ) : data.length ? (
        <table>
          <thead>
            <tr>
              <th>Delivery</th>
              <th>Environment</th>
              <th>Attempts</th>
              <th>Status</th>
              <th>Duration</th>
            </tr>
          </thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.id}>
                <td>
                  <Link className="test-name" to={"/deliveries/" + d.id}>
                    <Send size={21} />
                    <span>
                      <strong>{d.title}</strong>
                      <small>Version {d.version}</small>
                    </span>
                  </Link>
                </td>
                <td data-label="Environment">
                  {d.seb_required ? (
                    <>
                      <ShieldCheck size={15} /> Safe Exam Browser
                    </>
                  ) : (
                    "Normal browser allowed"
                  )}
                </td>
                <td data-label="Attempts">
                  {d.submitted_count} / {d.attempt_count} submitted
                </td>
                <td data-label="Status">
                  <span
                    className={
                      "badge " +
                      (!d.ready ? "warning" : d.closed ? "" : "success")
                    }
                  >
                    {d.closed
                      ? "Closed"
                      : !d.ready
                        ? "SEB setup needed"
                        : d.opens_at && new Date(d.opens_at) > new Date()
                          ? "Scheduled"
                          : "Open"}
                  </span>
                </td>
                <td data-label="Duration">
                  {d.timing_mode === "untimed"
                    ? "Untimed"
                    : d.duration_minutes + " min"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <Empty title="Ready when your test is">
          <p>
            Create a delivery to choose entry methods, set a schedule, and get a
            student link.
          </p>
        </Empty>
      )}
    </>
  );
}
function CreateDelivery() {
  const [params] = useSearchParams();
  const { data: tests } = useResource<TestRecord[]>("/tests");
  const { data: rosters } = useResource<Roster[]>("/rosters");
  const [test, setTest] = useState(params.get("test") || "");
  const [title, setTitle] = useState("");
  const [entry, setEntry] = useState("name");
  const [roster, setRoster] = useState("");
  const [seb, setSeb] = useState(true);
  const [sebDraft, setSebDraft] = useState(emptySebDraft);
  const [duration, setDuration] = useState(45);
  const [timingMode, setTimingMode] = useState("timed");
  const [timerWarning, setTimerWarning] = useState(5);
  const [startMode, setStartMode] = useState("independent");
  const [attempts, setAttempts] = useState(1);
  const [opens, setOpens] = useState("");
  const [closes, setCloses] = useState("");
  const [fields, setFields] = useState<InfoField[]>([]);
  const nav = useNavigate();
  return (
    <>
      <div className="breadcrumb">
        <Link to="/deliveries">Deliveries</Link>
        <ChevronRight size={15} />
        <span>New delivery</span>
      </div>
      <PageHeader
        title="Make it ready for your class"
        description="Publishing freezes a test version. You can keep editing the original."
      />
      <section className="reading">
        <AsyncForm
          label="Create delivery"
          submit={async () => {
            const d = await api<Delivery & { quit_password: string }>(
              "/deliveries",
              {
                test_id: Number(test),
                title:
                  title || tests?.find((t) => t.id === Number(test))?.title,
                entry_mode: entry,
                roster_id: entry === "name" ? null : Number(roster),
                seb_required: seb,
                ...(seb ? configurationPayload(sebDraft) : {}),
                duration_minutes: duration,
                timing_mode: timingMode,
                timer_warning_minutes: timerWarning,
                start_mode: startMode,
                max_attempts: attempts,
                opens_at: opens ? new Date(opens).toISOString() : null,
                closes_at: closes ? new Date(closes).toISOString() : null,
                fields,
              },
            );
            secretsInMemory.set(d.id, d.quit_password);
            nav("/deliveries/" + d.id);
          }}
        >
          <h2>Test and environment</h2>
          <Field label="Test">
            <select
              value={test}
              onChange={(e) => setTest(e.target.value)}
              required
            >
              <option value="">Choose a test</option>
              {tests
                ?.filter((t) => can(t, "publish") && !t.archived)
                .map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.title} ({t.questions.length} questions)
                  </option>
                ))}
            </select>
          </Field>
          <Field
            label="Delivery title"
            hint="Leave blank to use the test title."
          >
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="For example, Class A, December assessment"
              maxLength={180}
            />
          </Field>
          <label className="checkline">
            <input
              type="checkbox"
              checked={seb}
              onChange={(e) => setSeb(e.target.checked)}
            />
            <span>
              <strong>Require Safe Exam Browser</strong>
              <small>
                Windows, macOS, and iOS/iPadOS. Configure the exam here;
                Automatic mode needs no manual keys.
              </small>
            </span>
          </label>
          {seb && (
            <SebConfigurationFields value={sebDraft} onChange={setSebDraft} />
          )}
          <h2>Student entry</h2>
          <Field label="Allowed entry methods">
            <select value={entry} onChange={(e) => setEntry(e.target.value)}>
              <option value="name">First and last name</option>
              <option value="account">Student username and password</option>
              <option value="both">Let students choose either method</option>
            </select>
          </Field>
          {entry !== "name" && (
            <Field label="Assigned roster">
              <select
                value={roster}
                onChange={(e) => setRoster(e.target.value)}
                required
              >
                <option value="">Choose a roster</option>
                {rosters
                  ?.filter((r) => can(r, "use"))
                  .map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.title}
                    </option>
                  ))}
              </select>
            </Field>
          )}
          {entry !== "account" && (
            <p className="muted">
              Name entry does not verify identity. Attempt limits for these
              students apply to the current browser session.
            </p>
          )}
          <h3>Optional student information</h3>
          <p className="muted">
            First and last name are always required for name entry.
          </p>
          {fields.map((f, i) => (
            <div className="custom-field" key={f.id}>
              <div className="form-row">
                <Field label="Field label">
                  <input
                    value={f.label}
                    onChange={(e) =>
                      setFields(
                        fields.map((s, k) =>
                          k === i ? { ...s, label: e.target.value } : s,
                        ),
                      )
                    }
                    required
                  />
                </Field>
                <Field label="Field type">
                  <select
                    value={f.type}
                    onChange={(e) =>
                      setFields(
                        fields.map((s, k) =>
                          k === i
                            ? {
                                ...s,
                                type: e.target.value as InfoField["type"],
                              }
                            : s,
                        ),
                      )
                    }
                  >
                    <option value="text">Text</option>
                    <option value="number">Number</option>
                    <option value="date">Date</option>
                    <option value="select">Dropdown</option>
                  </select>
                </Field>
                <button
                  type="button"
                  className="icon"
                  aria-label="Remove optional field"
                  onClick={() => setFields(fields.filter((_, k) => k !== i))}
                >
                  <Trash2 size={17} />
                </button>
              </div>
              {f.type === "select" && (
                <Field label="Dropdown options, one per line">
                  <textarea
                    value={f.options?.join("\n") || ""}
                    onChange={(e) =>
                      setFields(
                        fields.map((s, k) =>
                          k === i
                            ? { ...s, options: e.target.value.split("\n") }
                            : s,
                        ),
                      )
                    }
                  />
                </Field>
              )}
            </div>
          ))}
          <button
            type="button"
            onClick={() =>
              setFields([...fields, { id: newId(), label: "", type: "text" }])
            }
          >
            <Plus size={16} />
            Add optional field
          </button>
          <h2>Timing and attempts</h2>
          <div className="form-row">
            <Field label="Timing mode">
              <select
                value={timingMode}
                onChange={(e) => setTimingMode(e.target.value)}
              >
                <option value="timed">Timed</option>
                <option value="untimed">Untimed</option>
              </select>
            </Field>
            <Field label="Mandatory red timer warning (minutes)">
              <input
                type="number"
                min={1}
                max={60}
                value={timerWarning}
                onChange={(e) => setTimerWarning(Number(e.target.value))}
                required
              />
            </Field>
          </div>
          <Field label="How students start">
            <select
              value={startMode}
              onChange={(event) => setStartMode(event.target.value)}
            >
              <option value="independent">Independent start</option>
              <option value="unified">Unified start</option>
            </select>
            <small>
              {startMode === "unified"
                ? "Students wait in a lobby until you start the exam for the class."
                : "Each student’s timer starts when they enter."}
            </small>
          </Field>
          <div className="form-row">
            <Field label="Duration in minutes">
              <input
                type="number"
                min={1}
                max={1440}
                required={timingMode === "timed"}
                disabled={timingMode === "untimed"}
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value))}
              />
            </Field>
            <Field label="Attempts per student">
              <input
                type="number"
                min={1}
                max={100}
                required
                value={attempts}
                onChange={(e) => setAttempts(Number(e.target.value))}
              />
            </Field>
          </div>
          <div className="form-row">
            <Field
              label="Opens at"
              hint="Optional. Uses your current device’s timezone."
            >
              <input
                type="datetime-local"
                value={opens}
                onChange={(e) => setOpens(e.target.value)}
              />
            </Field>
            <Field
              label="Closes at"
              hint="Optional. Running attempts end at closing time."
            >
              <input
                type="datetime-local"
                value={closes}
                onChange={(e) => setCloses(e.target.value)}
              />
            </Field>
          </div>
        </AsyncForm>
      </section>
    </>
  );
}
function DeliveryTimingSettings({
  delivery,
  reload,
}: {
  delivery: Delivery;
  reload: () => Promise<void>;
}) {
  const [warning, setWarning] = useState(delivery.timer_warning_minutes || 5);
  const [mode, setMode] = useState(delivery.timing_mode || "timed");
  const localDate = (value: string | null) =>
    value
      ? new Date(
          Date.parse(value) - new Date(value).getTimezoneOffset() * 60000,
        )
          .toISOString()
          .slice(0, 16)
      : "";
  const [closes, setCloses] = useState(localDate(delivery.closes_at));
  return (
    <>
      <h2>Timing and timer visibility</h2>
      <AsyncForm
        label="Save timing settings"
        submit={async () => {
          await api(
            "/deliveries/" + delivery.id,
            {
              ...(can(delivery, "edit_settings")
                ? {
                    timer_warning_minutes: warning,
                    closes_at: closes ? new Date(closes).toISOString() : null,
                  }
                : {}),
              ...(!delivery.attempt_count && can(delivery, "set_timing")
                ? { timing_mode: mode }
                : {}),
            },
            "PATCH",
          );
          await reload();
        }}
      >
        <div className="form-row">
          <Field label="Timing mode">
            <select
              value={mode}
              disabled={
                !!delivery.attempt_count || !can(delivery, "set_timing")
              }
              onChange={(e) => setMode(e.target.value as "timed" | "untimed")}
            >
              <option value="timed">Timed</option>
              <option value="untimed">Untimed</option>
            </select>
            <small>
              After entry, use student actions to change individual timing.
            </small>
          </Field>
          <Field label="Mandatory red warning (minutes)">
            <input
              type="number"
              min={1}
              max={60}
              value={warning}
              disabled={!can(delivery, "edit_settings")}
              required
              onChange={(e) => setWarning(Number(e.target.value))}
            />
          </Field>
          <Field label="Scheduled closing time">
            <input
              type="datetime-local"
              value={closes}
              disabled={!can(delivery, "edit_settings")}
              onChange={(e) => setCloses(e.target.value)}
            />
            <small>
              Saved attempts cannot resume after this time until you extend it.
            </small>
          </Field>
        </div>
      </AsyncForm>
    </>
  );
}
function DeliveryMonitor() {
  const { id } = useParams();
  const { data, error, reload } = useResource<{
    delivery: Delivery;
    attempts: Attempt[];
  }>("/deliveries/" + id + "/monitor", 0);
  const [updatedAt, setUpdatedAt] = useState("");
  useEffect(() => {
    if (data) setUpdatedAt(new Date().toISOString());
  }, [data]);
  const [progress, setProgress] = useState<Record<string, LiveStudent>>({});
  const updateProgress = useCallback(
    (attempts: LiveStudent[]) =>
      setProgress(Object.fromEntries(attempts.map((a) => [a.id, a]))),
    [],
  );
  const [tab, setTab] = useSearchParams();
  const [err, setErr] = useState("");
  const [selected, setSelected] = useState<Attempt | null>(null);
  const [grades, setGrades] = useState<Record<string, Grade>>({});
  const [student, setStudent] = useState("");
  const [retakes, setRetakes] = useState(2);
  const [extra, setExtra] = useState(0);
  const [untimedAccommodation, setUntimedAccommodation] = useState(false);
  const { data: rosters } = useResource<Roster[]>("/rosters");
  const [students, setStudents] = useState<Roster["students"]>([]);
  const [supervisor, setSupervisor] = useState(
    () => secretsInMemory.get(id || "") || "",
  );
  useEffect(() => {
    if (data?.delivery.roster_id)
      api<Roster>("/rosters/" + data.delivery.roster_id)
        .then((r) => setStudents(r.students))
        .catch(() => {});
  }, [data?.delivery.roster_id]);
  if (error && !data) return <Notice>{error}</Notice>;
  if (!data) return <Loading />;
  const { delivery: d, attempts } = data;
  const requestedTab = tab.get("tab") || "progress";
  const current = [
    "progress",
    "setup",
    "accommodations",
    "grading",
    "sharing",
  ].includes(requestedTab)
    ? requestedTab
    : "progress";
  const change = async (body: unknown) => {
    await api("/deliveries/" + id, body, "PATCH");
    await reload();
  };
  return (
    <>
      <div className="breadcrumb">
        <Link to="/deliveries">Deliveries</Link>
        <ChevronRight size={15} />
        <span>{d.title}</span>
      </div>
      <PageHeader
        title={d.title}
        description={`Test version ${d.version}, ${d.question_count} questions, ${d.timing_mode === "untimed" ? "Untimed" : d.duration_minutes + " minutes"}`}
      >
        {can(d, "export_reports") && (
          <a className="button" href={"/api/v1/deliveries/" + id + "/export"}>
            <Download size={16} />
            Export results
          </a>
        )}
        <Link className="button primary" to={"/join/" + id} target="_blank">
          <ExternalLink size={16} />
          Student entry page
        </Link>
      </PageHeader>
      {err && <Notice>{err}</Notice>}
      {error && current !== "grading" && (
        <Notice>{error} Previously loaded delivery data is shown.</Notice>
      )}
      {supervisor && (
        <section className="credential-panel">
          <h2>Save your supervisor password</h2>
          <p>This password exits SEB in an emergency. It is shown only now.</p>
          <code>{supervisor}</code>
          <button
            type="button"
            onClick={() => {
              setSupervisor("");
              secretsInMemory.delete(id || "");
            }}
          >
            I’ve saved it
          </button>
        </section>
      )}
      <div className="delivery-summary">
        <div>
          <span>Environment</span>
          <strong>
            {d.seb_required ? "Safe Exam Browser" : "Normal browser allowed"}
          </strong>
        </div>
        <div>
          <span>Submitted</span>
          <strong>
            {attempts.filter((a) => a.status === "submitted").length} /{" "}
            {attempts.length}
          </strong>
        </div>
        <div>
          <span>Results</span>
          <strong>
            {d.released ? "Released to students" : "Held for review"}
          </strong>
        </div>
        <div>
          <span>Delivery</span>
          <strong
            className={
              "badge " +
              (d.closed
                ? "status-closed"
                : d.ready
                  ? "status-ready"
                  : "status-waiting")
            }
          >
            {d.closed ? "Closed" : d.ready ? "Ready" : "Setup needed"}
          </strong>
        </div>
      </div>
      <div className="link-box">
        <label htmlFor="student-link">Student link</label>
        <input id="student-link" readOnly value={d.launch_url || ""} />
        <button
          type="button"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(d.launch_url || "");
              setErr("");
            } catch {
              setErr("Select and copy the student link manually.");
            }
          }}
        >
          <Copy size={16} />
          Copy link
        </button>
      </div>
      <div className="toolbar">
        <div className="tabs">
          {[
            ["progress", "Live progress"],
            ["setup", "SEB & settings"],
            ["accommodations", "Accommodations"],
            ...(can(d, "view_work") ? [["grading", "Grading"]] : []),
            ["sharing", "Sharing"],
          ].map(([key, label]) => (
            <button
              type="button"
              key={key}
              className={current === key ? "selected" : ""}
              onClick={() => {
                setSelected(null);
                setTab({ tab: key });
              }}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {current === "progress" ? (
        <>
          {!selected && (
            <TeacherProctor
              key={d.id}
              delivery={d}
              onChange={reload}
              onProgress={updateProgress}
            />
          )}
          {!d.ready && (
            <Notice kind="info">
              Finish Strict verification setup before sharing this delivery with
              students, or switch to Automatic verification before any attempt
              starts.
            </Notice>
          )}
          {selected ? (
            <section className="reading">
              <button type="button" onClick={() => setSelected(null)}>
                <ChevronLeft size={16} />
                All attempts
              </button>
              <h2>
                {selected.first_name} {selected.last_name}
              </h2>
              <p>
                {selected.username}, submitted{" "}
                {formatDate(selected.submitted_at)}
              </p>
              {Object.entries(selected.information || {}).map(
                ([key, value]) => (
                  <p key={key}>
                    {d.fields.find((f) => f.id === key)?.label || key}: {value}
                  </p>
                ),
              )}
              <AsyncForm
                label="Save grades"
                submit={async () => {
                  await api(
                    "/attempts/" + selected.id + "/manage",
                    { grades },
                    "PATCH",
                  );
                  setSelected(null);
                  await reload();
                }}
              >
                {selected.questions.map((q, i) => (
                  <article className="grade-question" key={q.id}>
                    <span className="muted">
                      Question {i + 1}, {q.points} points
                    </span>
                    <h3>{q.prompt}</h3>
                    {q.rubric && (
                      <div className="rubric">
                        <strong>Rubric</strong>
                        <p>{q.rubric}</p>
                      </div>
                    )}
                    <div className="student-answer">
                      <strong>Student response</strong>
                      <RichContent
                        document={selected.essay_documents?.[q.id]}
                        plain={
                          Array.isArray(selected.answers[q.id])
                            ? (selected.answers[q.id] as number[])
                                .map((n) => q.options?.[n])
                                .join("; ")
                            : String(selected.answers[q.id] || "")
                        }
                      />
                    </div>
                    <div className="form-row">
                      <Field label="Points awarded">
                        <input
                          type="number"
                          min={0}
                          max={q.points}
                          step="0.1"
                          value={grades[q.id]?.score ?? ""}
                          onChange={(e) =>
                            setGrades({
                              ...grades,
                              [q.id]: {
                                ...grades[q.id],
                                feedback: grades[q.id]?.feedback || "",
                                score:
                                  e.target.value === ""
                                    ? null
                                    : Number(e.target.value),
                              },
                            })
                          }
                        />
                      </Field>
                      <Field label="Feedback">
                        <textarea
                          rows={2}
                          value={grades[q.id]?.feedback || ""}
                          onChange={(e) =>
                            setGrades({
                              ...grades,
                              [q.id]: {
                                ...grades[q.id],
                                score: grades[q.id]?.score ?? null,
                                feedback: e.target.value,
                              },
                            })
                          }
                        />
                      </Field>
                    </div>
                  </article>
                ))}
              </AsyncForm>
            </section>
          ) : (
            <StudentAttempts
              attempts={attempts}
              delivery={d}
              progress={progress}
              reload={reload}
              grade={(attempt) => {
                setSelected(attempt);
                setGrades(copyJSON(attempt.grades || {}));
              }}
            />
          )}
          {can(d, "release_results") && (
            <div className="release-bar">
              <div>
                <h3>Release results when you’re ready</h3>
                <p>Students receive scores and feedback only after release.</p>
              </div>
              <Confirm
                label={d.released ? "Hide results" : "Release results"}
                onConfirm={() => change({ released: !d.released })}
              >
                {d.released
                  ? "Hide scores and feedback from students?"
                  : "Release current marks and feedback? Incomplete manual grading will be labelled as provisional."}
              </Confirm>
            </div>
          )}
        </>
      ) : current === "sharing" ? (
        <Sharing kind="deliveries" id={d.id} onChange={reload} />
      ) : current === "grading" && can(d, "view_work") ? (
        <DeliveryGrading
          delivery={d.id}
          attempts={attempts}
          updatedAt={updatedAt}
          refresh={reload}
          loadError={error}
        />
      ) : current === "setup" ? (
        <section className="reading">
          {d.seb_required && can(d, "configure_seb") ? (
            <SebDeliverySettings
              delivery={d}
              onSaved={reload}
              onPassword={(password) => {
                secretsInMemory.set(id || "", password);
                setSupervisor(password);
              }}
            />
          ) : (
            <Notice kind="info">
              The delivery environment is fixed at publication. SEB
              configuration can be changed only by teachers with configuration
              access, before attempts begin.
            </Notice>
          )}
          {(can(d, "edit_settings") || can(d, "set_timing")) && (
            <DeliveryTimingSettings delivery={d} reload={reload} />
          )}
          <h2>Results and access</h2>
          <label className="checkline">
            <input
              type="checkbox"
              checked={d.show_answers}
              disabled={!can(d, "show_answers")}
              onChange={async (e) => {
                try {
                  await change({ show_answers: e.target.checked });
                } catch (x) {
                  setErr(errorText(x));
                }
              }}
            />
            Include correct answers when results are released
          </label>
          <dl className="details-list">
            <div>
              <dt>Opens</dt>
              <dd>{d.opens_at ? formatDate(d.opens_at) : "Immediately"}</dd>
            </div>
            <div>
              <dt>Closes</dt>
              <dd>
                {d.closes_at
                  ? formatDate(d.closes_at)
                  : "When you close the delivery"}
              </dd>
            </div>
            <div>
              <dt>Entry</dt>
              <dd>
                {d.entry_mode === "both"
                  ? "Account or name entry"
                  : d.entry_mode === "account"
                    ? "Account only"
                    : "First and last name"}
              </dd>
            </div>
            <div>
              <dt>Roster</dt>
              <dd>
                {rosters?.find((r) => r.id === d.roster_id)?.title ||
                  "No roster assigned"}
              </dd>
            </div>
          </dl>
          {can(d, d.closed ? "open_entry" : "close_entry") && (
            <Confirm
              label={d.closed ? "Reopen delivery" : "Close delivery"}
              onConfirm={() => change({ closed: !d.closed })}
            >
              {d.closed
                ? "Allow new starts again within the delivery schedule?"
                : "Prevent new attempts? Students already taking the test can finish within their deadlines."}
            </Confirm>
          )}
        </section>
      ) : (
        <section className="reading">
          <h2>Extra time and retakes</h2>
          <p>
            Set accommodations before a student starts. For a running attempt,
            add time from Live progress. A retake creates a separate attempt and
            retains earlier results.
          </p>
          {d.roster_id && can(d, "accommodations") ? (
            <AsyncForm
              label="Save accommodation"
              submit={async () => {
                await api("/deliveries/" + id + "/monitor", {
                  student_id: student,
                  max_attempts: retakes,
                  extra_minutes: extra,
                  untimed: untimedAccommodation,
                });
                setErr("");
              }}
            >
              <Field label="Student">
                <select
                  value={student}
                  onChange={(e) => setStudent(e.target.value)}
                  required
                >
                  <option value="">Choose a student</option>
                  {(d.accommodation_students || students)?.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.first_name} {s.last_name}
                    </option>
                  ))}
                </select>
              </Field>
              <label className="checkline">
                <input
                  type="checkbox"
                  checked={untimedAccommodation}
                  onChange={(e) => setUntimedAccommodation(e.target.checked)}
                />
                Untimed accommodation
              </label>
              <div className="form-row">
                <Field label="Total allowed attempts">
                  <input
                    type="number"
                    min={1}
                    max={100}
                    value={retakes}
                    onChange={(e) => setRetakes(Number(e.target.value))}
                  />
                </Field>
                <Field label="Extra minutes per new attempt">
                  <input
                    type="number"
                    min={0}
                    max={1440}
                    value={extra}
                    onChange={(e) => setExtra(Number(e.target.value))}
                  />
                </Field>
              </div>
            </AsyncForm>
          ) : (
            <Notice kind="info">
              Accommodations require assigned student accounts and accommodation
              permission. Authorized proctors can adjust running attempts from
              Live progress.
            </Notice>
          )}
        </section>
      )}
    </>
  );
}
function Help() {
  return (
    <section className="docs-help">
      <header>
        <h1>Documentation</h1>
        <a className="button" href="/docs/" target="_blank" rel="noreferrer">
          Open documentation in a new tab
        </a>
      </header>
      <iframe title="ExaTest documentation" src="/docs/" />
    </section>
  );
}
function StudentFrame({
  children,
  title,
  detail,
  tools,
}: {
  children: ReactNode;
  title?: string;
  detail?: string;
  tools?: ReactNode;
}) {
  return (
    <>
      <header className="exam-top">
        <Link className="brand" to="#">
          <span className="brand-mark">
            <BookOpen size={21} />
          </span>
          ExaTest
        </Link>
        <div>
          <strong>{title || "Student test entry"}</strong>
          {detail && <small>{detail}</small>}
        </div>
        <div className="exam-tools">{tools}</div>
      </header>
      <main className="exam-container">{children}</main>
    </>
  );
}
function Join() {
  const { id } = useParams();
  const [ticket] = useState(
    () =>
      new URLSearchParams(location.hash.slice(1)).get("recovery_ticket") || "",
  );
  const { data: d, error } = useResource<Delivery>("/deliveries/" + id);
  const [launch, setLaunch] = useState<{
    config_url: string;
    seb_url: string;
  } | null>(null);
  const [err, setErr] = useState("");
  const started = React.useRef(false);
  useEffect(() => {
    if (!d || started.current) return;
    started.current = true;
    if (!d.seb_required) return;
    api<{ config_url: string; seb_url: string }>(
      "/deliveries/" + id + "/launch",
      ticket ? { recovery_ticket: ticket } : {},
    )
      .then((r) => {
        setLaunch(r);
        location.href = r.seb_url;
      })
      .catch((e) => setErr(errorText(e)));
  }, [d, id]);
  return (
    <StudentFrame
      title={d?.title}
      tools={id ? <ExitExam delivery={id} /> : undefined}
    >
      <section className="student-entry">
        <div className="entry-symbol">
          <ShieldCheck size={30} />
        </div>
        <h1>{d?.title || "Getting your test ready"}</h1>
        {error && <Notice>{error}</Notice>}
        {err && <Notice>{err}</Notice>}
        {!d && !error ? (
          <Loading />
        ) : (
          d && (
            <>
              <p>
                {d.question_count} questions,{" "}
                {d.timing_mode === "untimed"
                  ? "Untimed"
                  : d.duration_minutes + " minutes"}
              </p>
              <dl className="details-list">
                <div>
                  <dt>Entry</dt>
                  <dd>
                    {d.entry_mode === "both"
                      ? "Student login or first and last name"
                      : d.entry_mode === "account"
                        ? "Student username and password"
                        : "First and last name"}
                  </dd>
                </div>
                <div>
                  <dt>Environment</dt>
                  <dd>
                    {d.seb_required
                      ? "Safe Exam Browser required"
                      : "Normal browser allowed"}
                  </dd>
                </div>
              </dl>
              {ticket && <SecretValue title="Recovery ticket" value={ticket} />}
              {d.seb_required ? (
                <>
                  <p>
                    Your test opens in the Safe Exam Browser app. Confirm the
                    browser’s prompt to continue.
                  </p>
                  {launch ? (
                    <>
                      <a className="button primary" href={launch.seb_url}>
                        Open Safe Exam Browser
                      </a>
                      <a className="text-link" href={launch.config_url}>
                        Download the exam configuration instead
                      </a>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          setLaunch(
                            await api(
                              "/deliveries/" + id + "/launch",
                              ticket ? { recovery_ticket: ticket } : {},
                            ),
                          );
                          setErr("");
                        } catch (e) {
                          setErr(errorText(e));
                        }
                      }}
                    >
                      Retry launch
                    </button>
                  )}
                  <p className="muted">
                    SEB not installed?{" "}
                    <a
                      href="https://safeexambrowser.org/download_en.html"
                      target="_blank"
                      rel="noreferrer"
                    >
                      Get it from the official website.
                    </a>
                  </p>
                </>
              ) : (
                <Link
                  className="button primary"
                  to={
                    "/take/" +
                    id +
                    (ticket
                      ? "?recovery_ticket=" + encodeURIComponent(ticket)
                      : "")
                  }
                >
                  Continue to student entry
                </Link>
              )}
              <Link className="text-link" to={"/results/" + id}>
                Already submitted? View your results
              </Link>
            </>
          )
        )}
      </section>
    </StudentFrame>
  );
}
function StudentEntry() {
  const { id } = useParams();
  const freshAttempt = React.useRef(
    new URLSearchParams(location.search).get("new_attempt") === "1",
  );
  const recoveryTicket = React.useRef(
    new URLSearchParams(location.search).get("recovery_ticket") || "",
  );

  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const { data: d, error } = useResource<Delivery>(
    "/deliveries/" + id,
    attempt ? -1 : 10000,
  );
  const [mode, setMode] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [info, setInfo] = useState<Record<string, string>>({});
  const [recovery, setRecovery] = useState("");
  const [err, setErr] = useState("");
  const [recovering, setRecovering] = useState(false);
  const [resuming, setResuming] = useState(true);
  const [deviceReady, setDeviceReady] = useState(false);
  useEffect(() => {
    if (!id) return;
    let aid: string | null = null;
    if (freshAttempt.current) {
      try {
        sessionStorage.removeItem("exatest-attempt-" + id);
      } catch {}
      setResuming(false);
      return;
    }
    try {
      aid = sessionStorage.getItem("exatest-attempt-" + id);
    } catch {
      setErr(
        "Session storage is unavailable. Ask your proctor for a recovery QR if you need to rejoin.",
      );
    }
    if (!aid && !recoveryTicket.current) {
      setResuming(false);
      return;
    }
    let active = true;
    sebProof(id)
      .then((seb) =>
        recoveryTicket.current
          ? api<Attempt>("/deliveries/" + id + "/redeem", {
              ticket: recoveryTicket.current,
              seb,
            })
          : api<Attempt>("/attempts/" + aid + "/read", { seb }),
      )
      .then((a) => {
        if (active) {
          recoveryTicket.current = "";
          try {
            sessionStorage.setItem("exatest-attempt-" + id, a.id);
          } catch {}
          setAttempt(a);
        }
      })
      .catch((e) => {
        if (active) setErr(errorText(e));
      })
      .finally(() => {
        if (active) setResuming(false);
      });
    return () => {
      active = false;
    };
  }, [id]);
  useEffect(() => {
    if (d && !mode) setMode(d.entry_mode === "name" ? "name" : "account");
  }, [d, mode]);
  const accept = (a: Attempt) => {
    try {
      sessionStorage.setItem("exatest-attempt-" + id, a.id);
    } catch {
      setErr(
        "Session storage is unavailable. Your proctor can help you recover this attempt.",
      );
    }
    setAttempt(a);
  };
  if (attempt)
    return (
      <ExamRunner key={attempt.id} initial={attempt} onUpdate={setAttempt} />
    );
  return (
    <StudentFrame
      title={d?.title}
      tools={id ? <ExitExam delivery={id} /> : undefined}
    >
      <section className="student-entry">
        <div className="entry-symbol">
          {recovering ? (
            <LockKeyhole size={28} />
          ) : (
            <ClipboardCheck size={28} />
          )}
        </div>
        <h1>{recovering ? "Recover your attempt" : "Before you begin"}</h1>
        <p>{d?.title || "Connecting to your test…"}</p>
        {d?.instructions && (
          <p className="test-instructions">{d.instructions}</p>
        )}
        {error && <Notice>{error}</Notice>}
        {err && <Notice>{err}</Notice>}
        {d?.closed && (
          <Notice kind="info">
            Entry is closed. If you already joined, sign in again or recover
            your attempt.
          </Notice>
        )}
        {resuming ? (
          <Loading />
        ) : (
          d && (
            <>
              {d.seb_required && (
                <p className="environment">
                  <ShieldCheck size={17} />
                  Safe Exam Browser verification required
                </p>
              )}
              {recovering ? (
                <AsyncForm
                  label="Recover attempt"
                  submit={async () => {
                    const a = await api<Attempt>(
                      "/deliveries/" +
                        id +
                        (recovery.includes(".")
                          ? "/recover"
                          : /^\d{6}$/.test(recovery)
                            ? "/resume-code"
                            : "/redeem"),
                      {
                        recovery_code: recovery,
                        code: recovery,
                        ticket: recovery,
                        seb: await sebProof(id!),
                      },
                    );
                    accept(a);
                  }}
                >
                  <RecoveryScanner
                    delivery={id!}
                    accept={async (scanned) => {
                      const proof = await sebProof(id!);
                      const result =
                        scanned.kind === "ticket"
                          ? await api<Attempt>(
                              "/deliveries/" + id + "/redeem",
                              { ticket: scanned.value, seb: proof },
                            )
                          : /^\d{6}$/.test(scanned.value)
                            ? await api<Attempt>(
                                "/deliveries/" + id + "/resume-code",
                                { code: scanned.value, seb: proof },
                              )
                            : await api<Attempt>(
                                "/deliveries/" + id + "/recover",
                                { recovery_code: scanned.value, seb: proof },
                              );
                      accept(result);
                    }}
                  />
                  <Field label="Recovery code, six-digit resume code or one-time ticket">
                    <textarea
                      rows={3}
                      value={recovery}
                      onChange={(e) => setRecovery(e.target.value.trim())}
                      required
                      autoComplete="off"
                    />
                  </Field>
                </AsyncForm>
              ) : (
                <>
                  {d.entry_mode === "both" && (
                    <div className="tabs entry-tabs">
                      <button
                        type="button"
                        className={mode === "account" ? "selected" : ""}
                        onClick={() => setMode("account")}
                      >
                        Student login
                      </button>
                      <button
                        type="button"
                        className={mode === "name" ? "selected" : ""}
                        onClick={() => setMode("name")}
                      >
                        Enter your name
                      </button>
                    </div>
                  )}
                  <AsyncForm
                    label={
                      d.start_mode === "unified" && !d.unified_started_at
                        ? "Join waiting room"
                        : "Start or resume test"
                    }
                    submit={async () => {
                      if (
                        d.requirements &&
                        Object.values(d.requirements).some(Boolean) &&
                        !deviceReady
                      )
                        throw new Error(
                          "Complete the device check before starting this test.",
                        );
                      accept(
                        await api<Attempt>("/deliveries/" + id + "/enter", {
                          mode,
                          username,
                          password,
                          first_name: first,
                          last_name: last,
                          information: info,
                          seb: await sebProof(id!),
                        }),
                      );
                      setPassword("");
                    }}
                  >
                    {d.requirements && (
                      <ExamReadiness
                        requirements={d.requirements}
                        change={setDeviceReady}
                      />
                    )}
                    {mode === "account" ? (
                      <>
                        <Field label="Student username">
                          <input
                            autoComplete="username"
                            value={username}
                            onChange={(e) => setUsername(e.target.value)}
                            required
                            autoCapitalize="none"
                          />
                        </Field>
                        <Field label="Password">
                          <input
                            type="password"
                            autoComplete="current-password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            required
                          />
                        </Field>
                      </>
                    ) : (
                      <div className="form-row">
                        <Field label="First name">
                          <input
                            autoComplete="given-name"
                            value={first}
                            onChange={(e) => setFirst(e.target.value)}
                            required
                            maxLength={100}
                          />
                        </Field>
                        <Field label="Last name">
                          <input
                            autoComplete="family-name"
                            value={last}
                            onChange={(e) => setLast(e.target.value)}
                            required
                            maxLength={100}
                          />
                        </Field>
                      </div>
                    )}
                    {d.fields.map((f) => (
                      <Field key={f.id} label={f.label + " (optional)"}>
                        {f.type === "select" ? (
                          <select
                            value={info[f.id] || ""}
                            onChange={(e) =>
                              setInfo({ ...info, [f.id]: e.target.value })
                            }
                          >
                            <option value="">Choose an option</option>
                            {f.options?.map((o) => (
                              <option key={o}>{o}</option>
                            ))}
                          </select>
                        ) : (
                          <input
                            type={f.type === "text" ? "text" : f.type}
                            value={info[f.id] || ""}
                            onChange={(e) =>
                              setInfo({ ...info, [f.id]: e.target.value })
                            }
                            maxLength={1000}
                          />
                        )}
                      </Field>
                    ))}
                    <div className="entry-instructions">
                      <Clock size={19} />
                      <p>
                        You have{" "}
                        {d.timing_mode === "untimed"
                          ? "Untimed"
                          : d.duration_minutes + " minutes"}
                        .{" "}
                        {d.start_mode === "unified"
                          ? "Your proctor starts the exam for everyone."
                          : "Your timer starts when your attempt is created."}{" "}
                        Unfinished work resumes with its original deadline.
                      </p>
                    </div>
                  </AsyncForm>
                </>
              )}
              <button
                className="text-button"
                type="button"
                onClick={() => setRecovering(!recovering)}
              >
                {recovering ? "Back to student entry" : "Have a recovery code?"}
              </button>
              {d.seb_required && (
                <Link className="text-link" to={"/join/" + id}>
                  Return to SEB launch
                </Link>
              )}
            </>
          )
        )}
      </section>
    </StudentFrame>
  );
}
function StudentResults() {
  const { id } = useParams();
  const { data: d, error } = useResource<Delivery>("/deliveries/" + id);
  const [mode, setMode] = useState("account");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  if (attempt) return <Receipt initial={attempt} resultsOnly />;
  return (
    <StudentFrame
      title={d?.title}
      tools={id ? <ExitExam delivery={id} /> : undefined}
    >
      <section className="student-entry">
        <h1>View submitted results</h1>
        <p>
          Sign in with your student account or use your recovery code. Scores
          stay hidden until your teacher releases them.
        </p>
        {error && <Notice>{error}</Notice>}
        <div className="tabs">
          <button
            type="button"
            className={mode === "account" ? "selected" : ""}
            onClick={() => setMode("account")}
          >
            Student login
          </button>
          <button
            type="button"
            className={mode === "code" ? "selected" : ""}
            onClick={() => setMode("code")}
          >
            Recovery code
          </button>
        </div>
        <AsyncForm
          label="View submission"
          submit={async () => {
            const a =
              mode === "account"
                ? await api<Attempt>("/deliveries/" + id + "/results", {
                    username,
                    password,
                  })
                : await api<Attempt>("/deliveries/" + id + "/recover", {
                    recovery_code: code,
                  });
            if (a.status !== "submitted")
              throw new Error(
                "This attempt is still running. Return to your test link in its required browser.",
              );
            setPassword("");
            setAttempt(a);
          }}
        >
          {mode === "account" ? (
            <>
              <Field label="Student username">
                <input
                  autoComplete="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                />
              </Field>
              <Field label="Password">
                <input
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </Field>
            </>
          ) : (
            <>
              <RecoveryScanner
                delivery={id!}
                accept={async (scanned) => {
                  const result =
                    scanned.kind === "ticket"
                      ? await api<Attempt>("/deliveries/" + id + "/redeem", {
                          ticket: scanned.value,
                          results_only: true,
                        })
                      : await api<Attempt>("/deliveries/" + id + "/recover", {
                          recovery_code: scanned.value,
                        });
                  if (result.status !== "submitted")
                    throw new Error(
                      "This attempt is still in progress. Rejoin through the test entry page.",
                    );
                  setAttempt(result);
                }}
              />
              <Field label="Recovery code">
                <textarea
                  value={code}
                  onChange={(e) => setCode(e.target.value.trim())}
                  required
                />
              </Field>
            </>
          )}
        </AsyncForm>
      </section>
    </StudentFrame>
  );
}
type Pending = {
  essay_documents?: Attempt["essay_documents"];
  annotations?: Attempt["annotations"];
  answers: Record<string, Answer>;
  flags: string[];
  revision: number;
};
function ExamRunner({
  initial,
  onUpdate,
}: {
  initial: Attempt;
  onUpdate: (a: Attempt) => void;
}) {
  const [a, setA] = useState(initial);
  const [hydrating, setHydrating] = useState(true);
  const ref = React.useRef(initial);
  const [index, setIndex] = useState(0);
  const [err, setErr] = useState("");
  const [saveState, setSaveState] = useState("All answers saved");
  const [dirty, setDirty] = useState(false);
  const dirtyRef = React.useRef(false);
  const busy = React.useRef(false);
  const [remaining, setRemaining] = useState(0);
  const [timerHidden, setTimerHidden] = useState(false);
  const [resumingSaved, setResumingSaved] = useState(false);
  const [review, setReview] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [mediaOperations, setMediaOperations] = useState<
    Record<string, boolean>
  >({});
  const [conflict, setConflict] = useState<Pending | null>(null);
  const clockOffset = React.useRef(
    new Date(initial.server_time).getTime() - Date.now(),
  );
  const device = useStudentDevice(["waiting", "running"].includes(a.status));
  useEffect(() => {
    setConfirm(false);
  }, [review, index]);
  const key = "exatest-pending-" + initial.id;
  const lastLiveContact = React.useRef(Date.now());
  const [disconnected, setDisconnected] = useState(false);
  const [liveError, setLiveError] = useState("");
  const expiryPoll = React.useRef(0);
  const canAnswer = () =>
    canEditAttempt(ref.current, Date.now() - lastLiveContact.current);
  const persist = (next: Attempt) => {
    void set(key, {
      answers: next.answers,
      flags: next.flags,
      essay_documents: next.essay_documents,
      annotations: next.annotations,
      revision: next.revision,
    }).catch(() =>
      setErr(
        "Device recovery storage is unavailable. Keep this page open and check that answers are saved.",
      ),
    );
  };
  const replace = (next: Attempt) => {
    ref.current = next;
    setA(next);
  };
  useEffect(() => {
    const updateAsset = (event: Event) => {
      const detail = (
        event as CustomEvent<{
          attemptId: string;
          asset: NonNullable<Attempt["response_assets"]>[number];
        }>
      ).detail;
      if (
        !detail ||
        detail.attemptId !== ref.current.id ||
        !ref.current.questions.some(
          (q) => q.id.toLowerCase() === detail.asset.question_id.toLowerCase(),
        )
      )
        return;
      const existing = ref.current.response_assets || [];
      if (
        JSON.stringify(existing.find((a) => a.id === detail.asset.id)) ===
        JSON.stringify(detail.asset)
      )
        return;
      replace({
        ...ref.current,
        response_assets: [
          ...existing.filter((a) => a.id !== detail.asset.id),
          detail.asset,
        ],
      });
    };
    window.addEventListener("exatest-asset-updated", updateAsset);
    return () =>
      window.removeEventListener("exatest-asset-updated", updateAsset);
  }, [initial.id]);
  useEffect(() => {
    let active = true;
    void get<Pending>(key)
      .then((p) => {
        if (!active || !p || ref.current.status !== "running") return;
        if (p.revision === initial.revision) {
          const next = {
            ...initial,
            answers: p.answers,
            flags: p.flags,
            essay_documents: p.essay_documents || initial.essay_documents,
            annotations: p.annotations || initial.annotations,
          };
          ref.current = next;
          setA(next);
          dirtyRef.current = true;
          setDirty(true);
          setSaveState("Restored pending answers");
        } else if (!sameWorkingState({ ...initial, ...p }, initial)) {
          setConflict(p);
          setSaveState("Answer versions need review");
        } else void del(key);
      })
      .catch(() => {
        if (active)
          setErr(
            "Device recovery storage could not be read. Your server-saved answers are available.",
          );
      })
      .finally(() => {
        if (active) setHydrating(false);
      });
    return () => {
      active = false;
    };
  }, [key]);
  const save = React.useCallback(
    async (submit = false) => {
      if (busy.current || !canAnswer() || conflict) return;
      if (submit) {
        const pending = (
          await pendingMedia(ref.current.id).catch(() => [])
        ).filter((p) => {
          const answer = ref.current.answers[p.questionId];
          return (
            !p.sessionId ||
            !answer ||
            typeof answer !== "object" ||
            Array.isArray(answer) ||
            !("files" in answer) ||
            !answer.files.includes(p.sessionId)
          );
        });
        if (pending.length) {
          setConfirm(false);
          setReview(false);
          const index = ref.current.questions.findIndex(
            (q) => q.id === pending[0].questionId,
          );
          if (index >= 0) setIndex(index);
          setErr(
            "An attached response still has a device copy waiting to upload. Resume its upload or discard the device copy before submitting.",
          );
          return;
        }
      }
      busy.current = true;
      if (submit) setSubmitting(true);
      setSaveState(submit ? "Submitting…" : "Saving answers…");
      const snapshot = ref.current;
      const battery = device.payload();
      try {
        const result = await api<Attempt>(
          "/attempts/" + snapshot.id + "/" + (submit ? "submit" : "save"),
          {
            ...(battery ? { battery } : {}),
            revision: snapshot.revision,
            control_revision: snapshot.control_revision || 0,
            after: ref.current.chat?.cursor,
            answers: snapshot.answers,
            flags: snapshot.flags,
            essay_documents: snapshot.essay_documents,
            annotations: snapshot.annotations,
            seb: await sebProof(snapshot.delivery_id),
          },
        );
        device.ack(battery);
        clockOffset.current =
          new Date(result.server_time).getTime() - Date.now();
        const merged = mergeAcknowledgement(ref.current, snapshot, result);
        const next = {
          ...merged.attempt,
          chat: result.chat
            ? {
                ...result.chat,
                older_before:
                  ref.current.chat?.older_before ?? result.chat.older_before,
              }
            : ref.current.chat,
          messages: mergeMessages(
            ref.current.messages || [],
            result.chat?.items || [],
          ),
        };
        replace(next);
        lastLiveContact.current = Date.now();
        dirtyRef.current = merged.dirty;
        setDirty(dirtyRef.current);
        if (merged.pending) await set(key, merged.pending);
        else if (dirtyRef.current) persist(next);
        else await del(key);
        setSaveState(
          result.status === "submitted"
            ? "Submission received"
            : dirtyRef.current
              ? "Changes pending"
              : "All answers saved",
        );
        setErr("");
        if (result.status === "submitted") {
          onUpdate(result);
          setConfirm(false);
        }
      } catch (e) {
        setSaveState("Not saved yet");
        if (e instanceof ApiError && e.status === 423) {
          replace(applyLiveState(ref.current, e.data as LiveAttempt));
          clockOffset.current =
            Date.parse(ref.current.server_time) - Date.now();
          lastLiveContact.current = Date.now();
          setConfirm(false);
          setSaveState("Changes pending");
          return;
        }
        if (e instanceof ApiError && e.status === 403) {
          setLiveError(e.message);
          replace({ ...ref.current, blocked: true });
        }
        if (e instanceof ApiError && e.status === 409) {
          try {
            const pendingAnswers = ref.current.answers;
            const latest = await api<Attempt>(
              "/attempts/" + snapshot.id + "/read",
              { seb: await sebProof(snapshot.delivery_id) },
            );
            if (latest.status === "submitted" || latest.status === "saved") {
              replace(latest);
              onUpdate(latest);
              return;
            }
            replace(latest);
            setConflict({
              answers: pendingAnswers,
              flags: snapshot.flags,
              essay_documents: snapshot.essay_documents,
              annotations: snapshot.annotations,
              revision: snapshot.revision,
            });
          } catch {}
        }
        setErr(errorText(e) + " Your pending answers remain on this device.");
      } finally {
        busy.current = false;
        setSubmitting(false);
      }
    },
    [conflict, key, onUpdate],
  );
  const refreshLive = useCallback(
    async (signal?: AbortSignal, assistance?: Record<string, unknown>) => {
      if (
        busy.current ||
        !["waiting", "running", "saving", "saved"].includes(ref.current.status)
      ) {
        if (assistance)
          throw new Error("The exam is syncing. Please try again.");
        return;
      }
      busy.current = true;
      const snapshot = ref.current;
      const path = "/attempts/" + snapshot.id;
      try {
        const seb = await sebProof(snapshot.delivery_id);
        const battery = device.payload();
        const live = await api<LiveAttempt>(
          path + (assistance?.action ? "/assistance" : "/live"),
          {
            ...assistance,
            ...(battery ? { battery } : {}),
            seb,
            after: assistance?.before ? undefined : ref.current.chat?.cursor,
          },
          undefined,
          signal,
        );
        if (signal?.aborted) return;
        device.ack(battery);
        live.messages = mergeMessages(
          ref.current.messages || [],
          live.chat?.items || [],
        );
        if (live.chat && ref.current.chat)
          live.chat = {
            ...live.chat,
            cursor: assistance?.before
              ? ref.current.chat.cursor
              : live.chat.cursor,
            older_before: assistance?.before
              ? live.chat.older_before
              : ref.current.chat.older_before,
          };
        clockOffset.current = Date.parse(live.server_time) - Date.now();
        lastLiveContact.current = Date.now();
        setDisconnected(false);
        setLiveError("");
        if (
          live.status === "submitted" ||
          (live.status === "saved" &&
            (snapshot.status !== "saved" ||
              live.control_revision !== snapshot.control_revision)) ||
          (live.live_state === "running" && !snapshot.questions.length)
        ) {
          const latest = await api<Attempt>(
            path + "/read",
            { seb },
            undefined,
            signal,
          );
          if (signal?.aborted) return;
          if (latest.status === "submitted" || latest.status === "saved") {
            if (dirtyRef.current) persist(ref.current);
            dirtyRef.current = false;
            setDirty(false);
            replace(latest);
            onUpdate(latest);
            return;
          }
          const local = ref.current;
          if (dirtyRef.current && local.revision !== latest.revision) {
            setConflict({
              answers: local.answers,
              flags: local.flags,
              essay_documents: local.essay_documents,
              annotations: local.annotations,
              revision: local.revision,
            });
          }
          const sameRevision =
            dirtyRef.current && local.revision === latest.revision;
          replace({
            ...latest,
            messages: live.messages,
            chat: live.chat,
            ...(sameRevision
              ? {
                  answers: local.answers,
                  flags: local.flags,
                  essay_documents: local.essay_documents,
                  annotations: local.annotations,
                }
              : {}),
          });
        } else {
          replace(applyLiveState(ref.current, live));
        }
        if (live.live_state !== "running") setConfirm(false);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          setLiveError(
            "This attempt is no longer available. Ask your teacher to restore it if needed.",
          );
          replace({
            ...ref.current,
            status: "unavailable",
            blocked: true,
            questions: [],
          });
        }
        if (error instanceof ApiError && error.status === 403) {
          setLiveError(error.message);
          replace({ ...ref.current, blocked: true });
        }
        if (assistance) throw error;
      } finally {
        busy.current = false;
      }
    },
    [key, onUpdate],
  );

  useEffect(() => {
    if (hydrating) return;
    let stopped = false;
    let timer: number;
    let controller: AbortController | undefined;
    let first = true;
    const poll = () => {
      if (
        stopped ||
        controller ||
        document.hidden ||
        !navigator.onLine ||
        !["waiting", "running", "saving", "saved"].includes(ref.current.status)
      )
        return;
      const wait = refreshInterval(
        ref.current.live_state || ref.current.status,
      );
      if (!first && Date.now() - lastLiveContact.current < wait - 500) {
        timer = window.setTimeout(
          poll,
          wait - (Date.now() - lastLiveContact.current),
        );
        return;
      }
      first = false;
      window.clearTimeout(timer);
      controller = new AbortController();
      const timeout = window.setTimeout(() => controller?.abort(), 4500);
      void refreshLive(controller.signal).finally(() => {
        window.clearTimeout(timeout);
        controller = undefined;
        if (!stopped)
          timer = window.setTimeout(
            poll,
            Math.min(
              60000,
              refreshInterval(ref.current.live_state || ref.current.status) *
                (Date.now() - lastLiveContact.current > 20000 ? 3 : 1),
            ) +
              Math.random() * 500,
          );
      });
    };
    const reconnect = () => {
      lastLiveContact.current = 0;
      poll();
    };
    const visibility = () => {
      if (!document.hidden) reconnect();
    };
    poll();
    // Stagger autosave from status polls so a slow heartbeat does not starve writes.
    const saves = window.setInterval(() => {
      if (dirtyRef.current) void save();
    }, 1700);
    window.addEventListener("online", reconnect);
    const controlsChanged = (event: Event) => {
      if (
        (event as CustomEvent<{ attemptId?: string }>).detail?.attemptId ===
        ref.current.id
      )
        reconnect();
    };
    window.addEventListener("exatest-refresh-controls", controlsChanged);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      stopped = true;
      controller?.abort();
      window.clearTimeout(timer);
      window.clearInterval(saves);
      window.removeEventListener("online", reconnect);
      window.removeEventListener("exatest-refresh-controls", controlsChanged);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [hydrating, refreshLive, save]);

  useEffect(() => {
    function tick() {
      const current = ref.current;
      const seconds =
        current.live_state === "paused" ||
        current.status === "saved" ||
        current.status === "saving"
          ? (current.remaining_seconds ?? Infinity)
          : current.deadline
            ? (Date.parse(current.deadline) -
                Date.now() -
                clockOffset.current) /
              1000
            : Infinity;
      setRemaining(Math.max(0, Math.ceil(seconds)));
      setDisconnected(Date.now() - lastLiveContact.current >= 20000);
      if (
        current.deadline &&
        seconds <= 0 &&
        current.status === "running" &&
        current.live_state === "running" &&
        !document.hidden &&
        navigator.onLine &&
        !busy.current &&
        Date.now() - expiryPoll.current > 8000
      ) {
        expiryPoll.current = Date.now();
        void refreshLive();
      }
    }
    tick();
    const timer = window.setInterval(tick, 250);
    return () => window.clearInterval(timer);
  }, [refreshLive]);
  const checkpoint = useCallback(async () => {
    if (busy.current || ref.current.status !== "saving") return;
    busy.current = true;
    setErr("");
    const snapshot = ref.current;
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 12000);
    try {
      const result = await api<Attempt>(
        "/attempts/" + snapshot.id + "/checkpoint",
        {
          revision: snapshot.revision,
          control_revision: snapshot.control_revision,
          answers: snapshot.answers,
          flags: snapshot.flags,
          essay_documents: snapshot.essay_documents,
          annotations: snapshot.annotations,
          seb: await sebProof(snapshot.delivery_id),
        },
        undefined,
        controller.signal,
      );
      if (result.checkpoint_confirmed) {
        await del(key);
        dirtyRef.current = false;
        setDirty(false);
      }
      replace(result);
      onUpdate(result);
      setErr("");
    } catch (error) {
      persist(snapshot);
      setErr(
        "The final device upload was not confirmed. Your device copy is retained. " +
          errorText(error),
      );
    } finally {
      window.clearTimeout(timeout);
      busy.current = false;
    }
  }, [key, onUpdate]);
  useEffect(() => {
    if (a.status !== "saving" || hydrating) return;
    const timer = window.setTimeout(() => void checkpoint(), 0);
    return () => window.clearTimeout(timer);
  }, [a.status, a.control_revision, checkpoint, hydrating]);
  async function resumeSaved() {
    if (busy.current) return;
    busy.current = true;
    setResumingSaved(true);
    setErr("");
    try {
      const result = await api<Attempt>(
        "/attempts/" + ref.current.id + "/resume",
        { seb: await sebProof(ref.current.delivery_id) },
      );
      const pending = await get<Pending>(key).catch(() => undefined);
      if (pending && !sameWorkingState({ ...result, ...pending }, result)) {
        if (pending.revision === result.revision) {
          Object.assign(result, {
            answers: pending.answers,
            flags: pending.flags,
            essay_documents: pending.essay_documents || result.essay_documents,
            annotations: pending.annotations || result.annotations,
          });
          dirtyRef.current = true;
          setDirty(true);
          setSaveState("Restored pending device work");
        } else setConflict(pending);
      }
      replace(result);
      onUpdate(result);
      lastLiveContact.current = Date.now();
    } catch (error) {
      setErr(errorText(error));
    } finally {
      busy.current = false;
      setResumingSaved(false);
    }
  }
  useEffect(() => {
    const fn = (e: BeforeUnloadEvent) => {
      if (dirtyRef.current) {
        e.preventDefault();
      }
    };
    window.addEventListener("beforeunload", fn);
    return () => window.removeEventListener("beforeunload", fn);
  }, []);
  if (a.status === "submitted") return <Receipt initial={a} />;
  if (a.status === "saved")
    return (
      <StudentFrame title={a.title}>
        <section className="receipt">
          <div className="receipt-check">
            <Check size={34} />
          </div>
          <h1>Answers saved for later</h1>
          <p>Your server-saved answers are safe. Your timer is stopped.</p>
          <p>
            {a.checkpoint_confirmed
              ? "Your device completed its final upload."
              : "The final device upload was not confirmed. Ask your teacher to check your latest saved work; any pending device copy is retained."}
          </p>
          <p>
            {a.resume_released
              ? "Your teacher has released this attempt" +
                (a.resume_available_at
                  ? " for " + formatDate(a.resume_available_at)
                  : "") +
                ". Choose Resume when you are ready."
              : "Wait for your teacher to release this attempt before continuing."}
          </p>
          {a.remaining_seconds != null && (
            <p>{Math.ceil(a.remaining_seconds / 60)} minutes saved</p>
          )}
          <RecoveryDetails attempt={a.id} />
          {err && <Notice>{err}</Notice>}
          {liveError && <Notice>{liveError}</Notice>}
          <div className="uniform-actions">
            <button
              type="button"
              className="primary"
              disabled={
                a.blocked ||
                !a.resume_released ||
                (!!a.resume_available_at &&
                  Date.parse(a.resume_available_at) >
                    Date.now() + clockOffset.current) ||
                resumingSaved
              }
              onClick={() => void resumeSaved()}
            >
              Resume test
            </button>
            <ExitExam delivery={a.delivery_id} label="Quit" />
          </div>
          {resumingSaved && <BusyOverlay label="Restoring your saved test…" />}
        </section>
      </StudentFrame>
    );
  if (a.status === "saving")
    return (
      <StudentFrame title={a.title}>
        <section className="receipt">
          <h1>Saving your answers for later</h1>
          <p>Keep this page open while your device uploads pending work.</p>
          {err && <Notice>{err}</Notice>}
          {err || disconnected ? (
            <>
              <p>
                Your device copy is retained. Retry the final upload or wait for
                the connection to return.
              </p>
              <button
                type="button"
                onClick={() => {
                  setErr("");
                  void checkpoint();
                }}
              >
                Retry final upload
              </button>
            </>
          ) : (
            <BusyOverlay label="Uploading your final checkpoint…" />
          )}
        </section>
      </StudentFrame>
    );
  if (hydrating)
    return (
      <StudentFrame title={a.title}>
        <Loading />
      </StudentFrame>
    );
  const assistance = (
    <StudentChat
      live={{ hand_raised_at: a.hand_raised_at || null, messages: a.messages }}
      send={(body) => refreshLive(undefined, body)}
      older={
        a.chat?.older_before
          ? () => refreshLive(undefined, { before: a.chat!.older_before })
          : undefined
      }
    />
  );
  const cutoffRemaining = a.deadline
    ? Math.max(
        0,
        Math.ceil(
          (Date.parse(a.deadline) - Date.now() - clockOffset.current) / 1000,
        ),
      )
    : Infinity;
  const visibleRemaining =
    a.live_state === "paused"
      ? Math.min(remaining, cutoffRemaining)
      : remaining;
  const mandatoryTimer =
    Number.isFinite(visibleRemaining) &&
    visibleRemaining <= (a.timer_warning_minutes ?? 5) * 60;
  if (!canAnswer() || disconnected) {
    const heading =
      a.status === "not_started"
        ? "The exam closed before you started"
        : a.blocked
          ? "Ask your proctor for assistance"
          : disconnected
            ? "Reconnecting to the exam"
            : a.live_state === "paused"
              ? "Exam paused"
              : "Waiting for the proctor";
    return (
      <StudentFrame
        title={a.title}
        detail={a.first_name + " " + a.last_name}
        tools={
          <>
            <StudentDeviceIndicators
              state={device.state}
              offset={clockOffset.current}
            />
            {mandatoryTimer && !a.blocked ? (
              <span className="timer urgent" role="status">
                {Math.floor(visibleRemaining / 60)}:
                {String(visibleRemaining % 60).padStart(2, "0")} · Final time
                warning
              </span>
            ) : null}
          </>
        }
      >
        <BatteryNotice message={device.warning} dismiss={device.dismiss} />
        {!a.blocked && assistance}
        {!disconnected && a.status === "waiting" && (
          <ExitExam delivery={a.delivery_id} />
        )}
        <section className="student-entry" aria-labelledby="hold-title">
          <h1 id="hold-title" aria-live="polite">
            {heading}
          </h1>
          {a.status === "not_started" ? (
            <>
              <p>No attempt was counted.</p>
              <ExitExam delivery={a.delivery_id} />
            </>
          ) : (
            <>
              <p>
                {a.blocked
                  ? liveError || "Your proctor can unlock the attempt."
                  : disconnected
                    ? "Keep this page open while we check your exam status."
                    : a.live_state === "paused"
                      ? "Your timer is paused. The exam will reopen when the proctor resumes it."
                      : "Your questions and timer will appear when the proctor starts the exam."}
              </p>
              {a.live_state === "paused" && Number.isFinite(remaining) && (
                <p>
                  {Math.floor(remaining / 60)}:
                  {String(remaining % 60).padStart(2, "0")} remaining
                </p>
              )}
              {err && <Notice>{err}</Notice>}
            </>
          )}
        </section>
      </StudentFrame>
    );
  }
  const q = a.questions[index];
  const updateWorking = (values: Partial<Attempt>) => {
    if (!canAnswer()) return;
    const next = { ...ref.current, ...values };
    replace(next);
    dirtyRef.current = true;
    setDirty(true);
    setSaveState("Changes pending");
    persist(next);
  };
  const answered = a.questions.filter(
    (item) =>
      responseCompletion(item, a.answers[item.id], a.response_assets) ===
      "complete",
  ).length;
  const change = (value: Answer) => {
    if (!canAnswer()) return;
    const next = {
      ...ref.current,
      answers: { ...ref.current.answers, [q.id]: value },
    };
    replace(next);
    dirtyRef.current = true;
    setDirty(true);
    setSaveState("Changes pending");
    persist(next);
    if (remaining <= 5) void save();
  };
  const toggleFlag = () => {
    if (!canAnswer()) return;
    const next = {
      ...ref.current,
      flags: ref.current.flags.includes(q.id)
        ? ref.current.flags.filter((id) => id !== q.id)
        : [...ref.current.flags, q.id],
    };
    replace(next);
    dirtyRef.current = true;
    setDirty(true);
    persist(next);
  };
  return (
    <StudentFrame
      title={a.title}
      detail={a.first_name + " " + a.last_name}
      tools={
        <>
          <span
            className={"save-state " + (dirty ? "pending" : "")}
            role="status"
          >
            {saveState}
          </span>
          <StudentDeviceIndicators
            offset={clockOffset.current}
            state={device.state}
          />
          <LineReader />
          {a.deadline && (a.timing_mode !== "untimed" || mandatoryTimer) ? (
            <ExamTimer
              seconds={remaining}
              hidden={timerHidden}
              mandatory={mandatoryTimer}
              toggle={() => setTimerHidden((v) => !v)}
            />
          ) : (
            <span className="badge">Untimed</span>
          )}
        </>
      }
    >
      {assistance}
      <BatteryNotice message={device.warning} dismiss={device.dismiss} />
      {err && (
        <Notice>
          {err}{" "}
          <button type="button" onClick={() => void save()}>
            Retry save
          </button>
        </Notice>
      )}
      {conflict && (
        <section className="conflict">
          <h2>Two answer versions were found</h2>
          <p>
            A previous save may have succeeded while your connection dropped.
            Choose which version to continue with.
          </p>
          <pre>
            {JSON.stringify(
              { device: conflict.answers, server: a.answers },
              null,
              2,
            )}
          </pre>
          <button
            type="button"
            onClick={() => {
              const next = {
                ...ref.current,
                answers: conflict.answers,
                flags: conflict.flags,
                essay_documents: conflict.essay_documents,
                annotations: conflict.annotations,
              };
              replace(next);
              dirtyRef.current = true;
              setDirty(true);
              persist(next);
              setConflict(null);
            }}
          >
            Use device answers
          </button>
          <button
            type="button"
            onClick={() => {
              void del(key);
              dirtyRef.current = false;
              setDirty(false);
              setConflict(null);
            }}
          >
            Use server answers
          </button>
        </section>
      )}
      {review ? (
        <section className="exam-review">
          <div className="review-heading">
            <div>
              <h1>Check your work</h1>
              <p>{a.title}</p>
            </div>
            <div className="review-legend">
              <span>
                <i className="unanswered-key" /> Unanswered
              </span>
              <span>
                <Flag size={18} color="var(--color-error)" /> For review
              </span>
            </div>
          </div>
          <p>
            {answered} of {a.questions.length} answered · {a.flags.length}{" "}
            flagged
          </p>
          <div className="review-grid" aria-label="Question review grid">
            {a.questions.map((item, i) => {
              const response = a.answers[item.id];
              const done =
                responseCompletion(item, response, a.response_assets) ===
                "complete";
              const flagged = a.flags.includes(item.id);
              return (
                <button
                  key={item.id}
                  type="button"
                  className={
                    "review-question " +
                    (done ? "answered " : "") +
                    (flagged ? "flagged" : "")
                  }
                  aria-label={
                    "Question " +
                    (i + 1) +
                    ", " +
                    (done ? "answered" : "unanswered") +
                    (flagged ? ", flagged for review" : "")
                  }
                  onClick={() => {
                    setIndex(i);
                    setReview(false);
                  }}
                >
                  {i + 1}
                  {flagged && <Flag size={16} />}
                </button>
              );
            })}
          </div>
          {a.allow_early_submission === false && (
            <p>
              Submission is automatic when your exam time ends. You can keep
              checking your answers.
            </p>
          )}
          <div className="uniform-actions">
            <button type="button" onClick={() => setReview(false)}>
              Back
            </button>
            <button
              type="button"
              disabled={
                a.allow_early_submission === false || submitting || !!conflict
              }
              onClick={() => setConfirm(true)}
            >
              Submit
            </button>
          </div>
        </section>
      ) : (
        <div className="exam-grid">
          <aside className="exam-rail">
            <h2>Your progress</h2>
            <p>
              {answered} of {a.questions.length} answered
            </p>
            <div className="question-dots">
              {a.questions.map((item, i) => (
                <button
                  type="button"
                  key={item.id}
                  aria-label={
                    "Question " +
                    (i + 1) +
                    (a.flags.includes(item.id) ? ", flagged" : "")
                  }
                  aria-current={index === i ? "step" : undefined}
                  className={
                    (index === i ? "current " : "") +
                    (responseCompletion(
                      item,
                      a.answers[item.id],
                      a.response_assets,
                    ) === "complete"
                      ? "answered "
                      : "") +
                    (a.flags.includes(item.id) ? "flagged" : "")
                  }
                  onClick={() => setIndex(i)}
                >
                  {i + 1}
                  {a.flags.includes(item.id) && <Flag size={10} />}
                </button>
              ))}
            </div>
            <p className="muted">
              Flag a question to return to it before submitting.
            </p>
            <button type="button" onClick={() => setReview(true)}>
              <ClipboardCheck size={17} />
              Review & submit
            </button>
          </aside>
          <section className="exam-question">
            <QuestionAnnotations
              key={q.id}
              annotation={a.annotations?.[q.id] || {}}
              disabled={!!conflict || submitting || remaining === 0}
              change={(value) =>
                updateWorking({
                  annotations: { ...ref.current.annotations, [q.id]: value },
                })
              }
            >
              <div className="question-heading">
                <span>
                  Question {index + 1} of {a.questions.length}
                </span>
                <button
                  type="button"
                  className="review-flag"
                  aria-pressed={a.flags.includes(q.id)}
                  onClick={toggleFlag}
                >
                  <Flag size={16} />
                  {a.flags.includes(q.id)
                    ? "Flagged for review"
                    : "Flag for review"}
                </button>
              </div>
              <div className="question-title-row">
                <h1>
                  <AnnotatedText text={q.prompt} target="prompt" />
                </h1>
                {["mcq", "multiple_select", "true_false"].includes(q.type) && (
                  <EliminationToggle />
                )}
              </div>
              <p className="muted">
                {q.points} {q.points === 1 ? "point" : "points"}
                {q.type === "multiple_select"
                  ? ", select all correct answers"
                  : ""}
              </p>
              <fieldset disabled={remaining === 0 || !!conflict || submitting}>
                <QuestionResponse
                  q={q}
                  seed={a.id}
                  attemptId={a.id}
                  deliveryId={a.delivery_id}
                  controlRevision={a.control_revision}
                  onBusy={(busy) =>
                    setMediaOperations((current) => ({
                      ...current,
                      [q.id]: busy,
                    }))
                  }
                  value={a.answers[q.id]}
                  onChange={change}
                  disabled={remaining === 0 || !!conflict || submitting}
                  essayDocument={a.essay_documents?.[q.id]}
                  onEssayChange={(document, text) =>
                    updateWorking({
                      answers: { ...ref.current.answers, [q.id]: text },
                      essay_documents: {
                        ...ref.current.essay_documents,
                        [q.id]: document,
                      },
                    })
                  }
                />
              </fieldset>
              <div className="exam-bottom">
                <button
                  type="button"
                  disabled={index === 0}
                  onClick={() => setIndex(index - 1)}
                >
                  <ChevronLeft size={17} />
                  Previous
                </button>
                {index < a.questions.length - 1 ? (
                  <button
                    type="button"
                    className="primary"
                    onClick={() => setIndex(index + 1)}
                  >
                    Next question
                    <ChevronRight size={17} />
                  </button>
                ) : (
                  <button
                    type="button"
                    className="primary"
                    onClick={() => setReview(true)}
                  >
                    Review & submit
                  </button>
                )}
              </div>
            </QuestionAnnotations>
          </section>
        </div>
      )}
      {submitting && <BusyOverlay label="Submitting your test…" />}
      {!submitting && Object.values(mediaOperations).some(Boolean) && (
        <BusyOverlay label="Saving your attached response…" />
      )}
      {review && confirm && (
        <section className="submission-panel" aria-label="Review submission">
          <h2>Ready to hand it in?</h2>
          <p>
            {answered} of {a.questions.length} questions answered.{" "}
            {a.flags.length} flagged for review.
          </p>
          {answered < a.questions.length && (
            <p>Unanswered questions will be submitted without an answer.</p>
          )}
          <div className="actions">
            <button type="button" onClick={() => setConfirm(false)}>
              Keep working
            </button>
            <button
              type="button"
              className="primary"
              disabled={
                busy.current ||
                !!conflict ||
                remaining === 0 ||
                a.allow_early_submission === false
              }
              onClick={() => void save(true)}
            >
              Submit test
            </button>
          </div>
        </section>
      )}
    </StudentFrame>
  );
}
function Receipt({
  initial,
  resultsOnly = false,
}: {
  initial: Attempt;
  resultsOnly?: boolean;
}) {
  const [a, setA] = useState(initial);
  const [error, setError] = useState("");
  const [unsent, setUnsent] = useState<Pending | null>(null);
  const [checking, setChecking] = useState(false);
  async function refreshSubmission() {
    setChecking(true);
    try {
      setA(await api("/attempts/" + a.id + "/read", {}));
      setError("");
    } catch (error) {
      setA((old) => ({
        ...old,
        released: false,
        grades: undefined,
        teacher_markings: undefined,
      }));
      setError(errorText(error));
    } finally {
      setChecking(false);
    }
  }
  useEffect(() => {
    const key = "exatest-pending-" + initial.id;
    void get<Pending>(key)
      .then((p) => {
        if (p && !sameWorkingState({ ...initial, ...p }, initial)) setUnsent(p);
        else void del(key);
      })
      .catch(() =>
        setError(
          "Device recovery storage could not be checked. The receipt contains the answers saved by the server.",
        ),
      );
  }, [initial.id]);
  if (a.status !== "submitted")
    return (
      <StudentFrame title={a.title}>
        <section className="receipt">
          <h1>Your submission was reopened</h1>
          <p>
            Your previous submission is preserved. Return to the exam entry page
            to check your teacher's resumption instructions.
          </p>
          <div className="uniform-actions">
            <Link className="button primary" to={"/join/" + a.delivery_id}>
              Return to your test
            </Link>
            {a.status === "saved" && <RecoveryDetails attempt={a.id} />}
            {["saved", "waiting", "not_started"].includes(a.status) && (
              <ExitExam delivery={a.delivery_id} />
            )}
          </div>
        </section>
      </StudentFrame>
    );
  return (
    <StudentFrame title={a.title}>
      <section className="receipt">
        <div className="receipt-check">
          <Check size={34} />
        </div>
        <h1>{resultsOnly ? "Your results" : "Your test is submitted."}</h1>
        <p>
          Thank you, {a.first_name}. Your teacher has received your saved
          answers.
        </p>
        <dl className="details-list">
          <div>
            <dt>Submitted</dt>
            <dd>{formatDate(a.submitted_at)}</dd>
          </div>
          <div>
            <dt>Receipt</dt>
            <dd>
              <code>{a.id}</code>
            </dd>
          </div>
        </dl>
        {error && <Notice>{error}</Notice>}
        {!resultsOnly && <ReceiptRecovery attempt={a} />}
        {unsent && (
          <Notice>
            Some changes did not reach the server before submission. Your device
            copy is retained, but these changes are not part of the submitted
            test. Tell your teacher.
            <button
              type="button"
              onClick={() =>
                downloadCSV("unsent-answers.csv", [
                  ["Question", "Unsent device answer"],
                  ...initial.questions.map((q) => [
                    q.prompt,
                    JSON.stringify(unsent.answers[q.id] ?? ""),
                  ]),
                ])
              }
            >
              Save device copy
            </button>
          </Notice>
        )}
        {resultsOnly && a.released ? (
          <>
            <h2>{a.total > 0 ? `${a.score} / ${a.total}` : "Responses"}</h2>
            <p>
              {a.total === 0
                ? "This test contains ungraded responses."
                : a.grading_complete
                  ? "Final score"
                  : "Provisional score, manual grading is still in progress."}
            </p>
            {a.questions.map((q, i) => (
              <article className="result-question" key={q.id}>
                <h3>
                  {i + 1}. {q.prompt}
                </h3>
                <p>
                  {gradingMode(q) === "ungraded"
                    ? "Ungraded response"
                    : `${a.grades?.[q.id]?.score ?? "Awaiting grading"} / ${q.points}`}
                </p>
                {a.grades?.[q.id]?.feedback && <p>{a.grades[q.id].feedback}</p>}
                <MarkingSurface
                  value={
                    a.teacher_markings?.[q.id] || { anchor: "", strokes: [] }
                  }
                  change={() => {}}
                  enabled={false}
                >
                  <ReadOnlyResponse
                    attempt={a}
                    question={q}
                    correct={
                      !!q.key ||
                      !!q.correct ||
                      !!q.accepted ||
                      q.answer !== undefined
                    }
                  />
                </MarkingSurface>
                {!!a.teacher_markings?.[q.id]?.highlights?.length && (
                  <section className="teacher-text-notes">
                    <h4>Teacher highlights & comments</h4>
                    {a.teacher_markings[q.id].highlights!.map((h) => (
                      <div className="annotation-note" key={h.id}>
                        <mark className={"student-highlight " + h.color}>
                          {Array.from(
                            Array.isArray(a.answers[q.id])
                              ? (a.answers[q.id] as number[])
                                  .map((n) => q.options?.[n])
                                  .join("; ")
                              : String(a.answers[q.id] || ""),
                          )
                            .slice(h.start, h.end)
                            .join("")}
                        </mark>
                        <p>{h.note}</p>
                      </div>
                    ))}
                  </section>
                )}
                {q.correct && (
                  <p>
                    Correct answer:{" "}
                    {q.correct.map((n) => q.options?.[n]).join("; ")}
                  </p>
                )}
                {q.accepted && <p>Accepted answers: {q.accepted.join(", ")}</p>}
                {q.answer !== undefined && <p>Correct answer: {q.answer}</p>}
              </article>
            ))}
          </>
        ) : (
          <Notice kind="info">
            {a.released
              ? "Your results are available. Choose View results to see them."
              : "Your teacher will release scores and feedback after review."}
          </Notice>
        )}
        <div className="uniform-actions">
          {!resultsOnly && (
            <button
              type="button"
              disabled={checking}
              onClick={() => void refreshSubmission()}
            >
              {checking ? "Checking…" : "Check submission status"}
            </button>
          )}
          {resultsOnly ? (
            <>
              <button
                type="button"
                disabled={checking}
                onClick={() => void refreshSubmission()}
              >
                Check for released results
              </button>
              <Link className="button" to={"/take/" + a.delivery_id}>
                Submission receipt
              </Link>
            </>
          ) : (
            <Link
              className="button"
              to={"/take/" + a.delivery_id + "/results/" + a.id}
            >
              View results
            </Link>
          )}
          {!resultsOnly && (
            <Link
              className="button"
              to={"/take/" + a.delivery_id + "?new_attempt=1"}
            >
              Start another attempt
            </Link>
          )}
          <ExitExam delivery={a.delivery_id} label="Finish & exit" primary />
        </div>
      </section>
    </StudentFrame>
  );
}
function AttemptResultsPage() {
  const { id, attemptId } = useParams();
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api<Attempt>("/attempts/" + attemptId + "/read", {})
      .then((a) => {
        if (!active) return;
        if (a.delivery_id !== id || a.status !== "submitted") {
          setError("Only this test’s submitted results can be viewed here.");
          return;
        }
        try {
          sessionStorage.setItem("exatest-attempt-" + id, a.id);
        } catch {}
        setAttempt(a);
      })
      .catch((err) => {
        if (active) setError(errorText(err));
      });
    return () => {
      active = false;
    };
  }, [id, attemptId]);
  return attempt ? (
    <Receipt initial={attempt} resultsOnly />
  ) : (
    <StudentFrame>
      <section className="student-entry">
        {error ? (
          <>
            <Notice>{error}</Notice>
            <Link to={"/results/" + id}>Sign in to results</Link>
          </>
        ) : (
          <Loading />
        )}
      </section>
    </StudentFrame>
  );
}
function ExamExit() {
  return (
    <StudentFrame>
      <section className="receipt">
        <Check size={34} />
        <h1>You can close this window</h1>
        <p>
          To return to your test or view released results, reopen your teacher’s
          test link and sign in or use your recovery code. Exiting does not
          submit unfinished work.
        </p>
      </section>
    </StudentFrame>
  );
}
class ErrorBoundary extends React.Component<
  { children: ReactNode },
  { error: boolean }
> {
  state = { error: false };
  static getDerivedStateFromError() {
    return { error: true };
  }
  render() {
    return this.state.error ? (
      <main className="narrow">
        <h1>This page needs to reload</h1>
        <p>
          Your acknowledged answers are saved on the server. Pending answers may
          be recovered on this device.
        </p>
        <button type="button" onClick={() => location.reload()}>
          Reload page
        </button>
      </main>
    ) : (
      this.props.children
    );
  }
}
function App() {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [codeExecution, setCodeExecution] = useState(true);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    const r = await api<{
      user: User | null;
      code_execution_enabled?: boolean;
    }>("/session");
    setUser(r.user);
    setCodeExecution(r.code_execution_enabled !== false);
    setReady(true);
    setError("");
  }, []);
  useEffect(() => {
    refresh().catch((e) => {
      setError(errorText(e));
      setReady(true);
    });
  }, [refresh]);
  if (!ready)
    return (
      <main className="narrow">
        <Loading />
      </main>
    );
  if (error)
    return (
      <main className="narrow">
        <h1>Cannot connect to ExaTest</h1>
        <Notice>{error}</Notice>
        <button type="button" onClick={() => void refresh()}>
          Try again
        </button>
      </main>
    );
  return (
    <Session.Provider value={{ user, refresh }}>
      <CodeExecution.Provider value={codeExecution}>
        <Routes>
          <Route path="/" element={user ? <Shell /> : <PublicHome />} />
          <Route
            path="/login"
            element={user ? <Navigate to="/" /> : <AuthPage />}
          />
          <Route path="/verify" element={<Verify />} />
          <Route
            path="/account/verify-email"
            element={<ConfirmEmailChange />}
          />
          <Route path="/reset" element={<AuthPage />} />
          <Route path="/join/:id" element={<Join />} />
          <Route
            path="/take/:id/results/:attemptId"
            element={<AttemptResultsPage />}
          />
          <Route path="/take/:id" element={<StudentEntry />} />
          <Route path="/results/:id" element={<StudentResults />} />
          <Route path="/exam-exit/:id" element={<ExamExit />} />
          <Route path="/*" element={<Shell />} />
        </Routes>
      </CodeExecution.Provider>
    </Session.Provider>
  );
}
const router = createBrowserRouter([{ path: "*", element: <App /> }]);
detectFlexGap();
createRoot(document.getElementById("root")!).render(
  <ErrorBoundary>
    <RouterProvider router={router} />
  </ErrorBoundary>,
);
