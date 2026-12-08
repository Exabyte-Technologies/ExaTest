import { useContext, useEffect, useRef, useState } from "react";
import { CodeExecution } from "./CodeExecution";
import { Play, RotateCcw } from "lucide-react";
import { api, sebProof } from "./api";
import { newId } from "./compatibility";
import type { Question } from "./types";

export function CodeEditor({
  source,
  language,
  disabled,
  change,
}: {
  source: string;
  language: string;
  disabled: boolean;
  change: (source: string) => void;
}) {
  const channel = useRef(newId()),
    frame = useRef<HTMLIFrameElement>(null),
    [ready, setReady] = useState(false),
    [plain, setPlain] = useState(false),
    [fallback, setFallback] = useState(false);
  const current = useRef({ source, language, disabled, change });
  current.current = { source, language, disabled, change };
  const configure = () =>
    frame.current?.contentWindow?.postMessage(
      {
        type: "configure",
        channel: channel.current,
        source: current.current.source,
        language: current.current.language,
        readOnly: current.current.disabled,
      },
      location.origin,
    );
  useEffect(() => {
    const receive = (event: MessageEvent) => {
      if (
        event.origin !== location.origin ||
        event.source !== frame.current?.contentWindow ||
        !event.data ||
        typeof event.data !== "object"
      )
        return;
      if (event.data.type === "code-editor-loaded") {
        configure();
        return;
      }
      if (event.data.channel !== channel.current) return;
      if (
        event.data.type === "change" &&
        !current.current.disabled &&
        typeof event.data.source === "string" &&
        event.data.source.length <= 100000 &&
        event.data.source !== current.current.source
      )
        current.current.change(event.data.source);
      if (event.data.type === "ready") {
        setReady(true);
        setPlain(!event.data.highlighting);
      }
    };
    window.addEventListener("message", receive);
    return () => window.removeEventListener("message", receive);
  }, []);
  useEffect(() => {
    configure();
  }, [source, language, disabled]);
  useEffect(() => {
    if (ready) return;
    const timer = setTimeout(() => setFallback(true), 10000);
    return () => clearTimeout(timer);
  }, [ready]);
  return (
    <div className="code-editor-shell">
      {fallback ? (
        <>
          <textarea
            aria-label="Source code (compatible editor)"
            className="compatible-code-editor"
            value={source}
            disabled={disabled}
            spellCheck={false}
            maxLength={100000}
            onChange={(e) => change(e.target.value)}
          />
          <small>
            Using the compatible text editor. Your source saves with your
            answers.
          </small>
        </>
      ) : (
        <iframe
          title="Source code editor"
          ref={frame}
          src="/code-editor.html"
          onLoad={configure}
          onError={() => setFallback(true)}
        />
      )}
      {!ready && !fallback && <small role="status">Loading code editor…</small>}
      {plain && !fallback && (
        <small>Plain text highlighting for this language.</small>
      )}
    </div>
  );
}

type Run = {
  id: string;
  state: string;
  stdout?: string;
  stderr?: string;
  compile_output?: string;
  detail?: string;
  status?: string;
  source_hash?: string;
  time?: string | number | null;
  memory?: number | null;
};
export function CodeQuestion({
  q,
  source,
  change,
  disabled,
  attemptId,
  deliveryId,
  controlRevision = 0,
  testId,
}: {
  q: Question;
  source?: string;
  change: (source: string) => void;
  disabled: boolean;
  attemptId?: string;
  deliveryId?: string;
  controlRevision?: number;
  testId?: string | number;
}) {
  const executionEnabled = useContext(CodeExecution);
  const cfg = q.config || {},
    code = source ?? cfg.starter_code ?? "";
  const [stdin, setStdin] = useState(cfg.stdin || ""),
    [run, setRun] = useState<Run | null>(null),
    [error, setError] = useState(""),
    [running, setRunning] = useState(false),
    [runSource, setRunSource] = useState(""),
    [reset, setReset] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  const context = `${q.id}:${cfg.language?.id}:${cfg.language?.version}:${controlRevision}`;
  const previousContext = useRef(context);
  useEffect(() => {
    if (disabled || !executionEnabled || previousContext.current !== context) {
      request.current?.abort();
      setRunning(false);
      setRun(null);
      if (!executionEnabled) setError("");
    }
    previousContext.current = context;
  }, [disabled, context, executionEnabled]);
  const execute = async () => {
    if (disabled || !executionEnabled || running) return;
    change(code);
    setError("");
    setRunning(true);
    setRunSource(code);
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const timeout = setTimeout(() => {
      controller.abort();
      setRunning(false);
      setRun(null);
      setError(
        "This run timed out. Your source is retained; check your connection or ask your teacher before retrying.",
      );
    }, 180000);
    try {
      const path = attemptId
        ? `/attempts/${attemptId}/code-runs`
        : `/tests/${testId}/code-runs`;
      let result = await api<Run>(
        path,
        {
          source: code,
          stdin,
          question_id: q.id,
          question: attemptId ? undefined : q,
          control_revision: controlRevision,
          ...(deliveryId ? { seb: await sebProof(deliveryId) } : {}),
        },
        undefined,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setRun(result);
      let delay = 1000;
      while (
        ["queued", "running"].includes(result.state) &&
        !controller.signal.aborted
      ) {
        await new Promise<void>((resolve) => {
          const finish = () => {
            clearTimeout(timer);
            controller.signal.removeEventListener("abort", finish);
            resolve();
          };
          const timer = setTimeout(
            finish,
            document.hidden || !navigator.onLine ? 15000 : delay,
          );
          controller.signal.addEventListener("abort", finish, { once: true });
        });
        if (controller.signal.aborted) break;
        if (document.hidden || !navigator.onLine) continue;
        result = await api<Run>(
          `/code-runs/${result.id}`,
          undefined,
          undefined,
          controller.signal,
        );
        if (controller.signal.aborted) break;
        setRun(result);
        delay = Math.min(5000, delay * 1.5);
      }
    } catch (error) {
      if (!controller.signal.aborted)
        setError(
          error instanceof Error
            ? error.message
            : "The isolated runner is unavailable. Your source is still saved.",
        );
    } finally {
      clearTimeout(timeout);
      if (request.current === controller) setRunning(false);
    }
  };
  return (
    <section className="code-question">
      <header className="code-question-header">
        <strong>
          {cfg.language
            ? `${cfg.language.name} ${cfg.language.version}`
            : "Choose a language in the question settings"}
        </strong>
        <small>Source saves with your answers</small>
      </header>
      <CodeEditor
        source={code}
        language={cfg.language?.name || ""}
        disabled={disabled}
        change={change}
      />
      {!disabled && (
        <>
          {executionEnabled && (
            <label>
              Standard input
              <textarea
                rows={3}
                value={stdin}
                maxLength={16000}
                onChange={(e) => setStdin(e.target.value)}
                spellCheck={false}
              />
            </label>
          )}
          <div className="button-row">
            {executionEnabled && (
              <button
                type="button"
                className="primary"
                disabled={running || !cfg.language || (!attemptId && !testId)}
                onClick={execute}
              >
                <Play size={16} />
                {running ? "Running…" : "Run code"}
              </button>
            )}
            <button
              type="button"
              disabled={running}
              onClick={() => setReset(true)}
            >
              <RotateCcw size={16} />
              Reset starter code
            </button>
          </div>
          <p className="code-grading-help">
            {executionEnabled
              ? "Run checks execution. Your teacher grades the submitted source."
              : "Code execution is disabled on this server. You can still write and submit code for teacher marking."}
          </p>
        </>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {run && (
        <section
          className="code-console"
          aria-label="Run output"
          aria-live="polite"
        >
          <header>
            <strong>
              {run.status === "Accepted"
                ? "Finished successfully"
                : run.status || run.state}
            </strong>
            {(run.time != null || run.memory != null) && (
              <small>
                {run.time != null ? `${run.time} s CPU` : ""}
                {run.time != null && run.memory != null ? " · " : ""}
                {run.memory != null
                  ? `${Math.round(run.memory / 1024)} MB`
                  : ""}
              </small>
            )}
            {code !== runSource && (
              <small>Output from an earlier version of your code</small>
            )}
          </header>
          {run.detail && <p>{run.detail}</p>}
          {run.compile_output && (
            <>
              <h4>Compiler output</h4>
              <pre>{run.compile_output}</pre>
            </>
          )}
          <h4>Standard output</h4>
          <pre>
            {run.stdout ||
              (running ? "Waiting for the isolated runner…" : "No output")}
          </pre>
          {run.stderr && (
            <>
              <h4>Standard error</h4>
              <pre>{run.stderr}</pre>
            </>
          )}
        </section>
      )}
      {reset && (
        <div className="dialog-backdrop">
          <section
            className="dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="reset-code-title"
          >
            <h3 id="reset-code-title">
              Replace your code with the starter code?
            </h3>
            <p>Your current source will be replaced.</p>
            <div className="button-row">
              <button type="button" onClick={() => setReset(false)}>
                Keep my code
              </button>
              <button
                type="button"
                onClick={() => {
                  change(cfg.starter_code || "");
                  setReset(false);
                }}
              >
                Reset code
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
