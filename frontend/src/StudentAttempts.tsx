import { useCallback, useEffect, useRef, useState } from "react";
import { X, Search, Trash2, RefreshCw, ShieldCheck } from "lucide-react";
import { api, ApiError } from "./api";
import { newId } from "./compatibility";
import { BusyOverlay } from "./BusyOverlay";
import { RichContent } from "./EssayEditor";
import type { Attempt, Delivery } from "./types";
import type { LiveStudent } from "./Proctor";

const actions = [
  [
    "Timing",
    [
      ["add_time", "Add time"],
      ["remove_time", "Remove time"],
      ["pause", "Pause test"],
      ["resume", "Resume test"],
      ["set_untimed", "Make untimed"],
      ["set_timed", "Assign remaining time"],
    ],
  ],
  [
    "Attempt",
    [
      ["save_later", "Save test for later"],
      ["force_submit", "Force submit saved answers"],
      ["unblock", "Allow SEB continuation"],
      ["retake", "Grant another attempt"],
    ],
  ],
  [
    "Saved attempt",
    [
      ["release_saved", "Release / schedule resumption"],
      ["revoke_release", "Revoke resumption"],
      ["replace_code", "Replace code / renew 30-minute window"],
    ],
  ],
  [
    "Trash",
    [
      ["trash", "Move responses to Trash"],
      ["restore", "Restore from Trash"],
    ],
  ],
] as const;
const date = (value?: string | null) =>
  value ? new Date(value).toLocaleString() : "—";
const status = (a: Attempt) =>
  a.deleted_at
    ? "In Trash"
    : a.blocked
      ? "SEB blocked"
      : (
          {
            waiting: "Waiting",
            running: "Working",
            paused: "Paused",
            saving: "Saving checkpoint",
            saved: "Saved for later",
            submitted: "Submitted",
            not_started: "Did not start",
          } as Record<string, string>
        )[a.live_state || a.status] || a.status;

export function StudentAttempts({
  attempts,
  delivery,
  progress,
  reload,
  grade,
}: {
  attempts: Attempt[];
  delivery: Delivery;
  progress: Record<string, LiveStudent>;
  reload: () => Promise<void>;
  grade: (a: Attempt) => void;
}) {
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [trash, setTrash] = useState<Attempt[] | null>(null);
  const [error, setError] = useState("");
  const [dialog, setDialog] = useState<{
    ids: string[];
    active: string;
  } | null>(null);
  const rows = trash || attempts;
  useEffect(() => {
    setSelected((old) => old.filter((id) => rows.some((a) => a.id === id)));
  }, [rows]);
  const visible = rows.filter((a) =>
    [a.first_name, a.last_name, a.username || ""]
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase()),
  );
  const tableRows = rows.map((a) =>
    !trash &&
    progress[a.id] &&
    (progress[a.id].control_revision || 0) >= (a.control_revision || 0)
      ? {
          ...a,
          live_state: progress[a.id].live_state,
          control_revision: progress[a.id].control_revision,
          last_seen: progress[a.id].last_seen,
        }
      : a,
  );
  const changed = async () => {
    await reload();
    if (trash)
      setTrash(
        (
          await api<{ attempts: Attempt[] }>(
            "/deliveries/" + delivery.id + "/monitor?trash=1",
          )
        ).attempts,
      );
  };
  return (
    <section className="student-attempts" aria-label="Student attempts">
      <div className="student-list-toolbar">
        <label className="field">
          <Search size={17} /> Search student responses
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Name or username"
          />
        </label>
        <button
          type="button"
          aria-pressed={!!trash}
          onClick={async () => {
            setSelected([]);
            setError("");
            if (trash) {
              setTrash(null);
              return;
            }
            try {
              setTrash(
                (
                  await api<{ attempts: Attempt[] }>(
                    "/deliveries/" + delivery.id + "/monitor?trash=1",
                  )
                ).attempts,
              );
            } catch (err) {
              setError(
                err instanceof Error ? err.message : "Could not load Trash.",
              );
            }
          }}
        >
          <Trash2 size={17} />
          {trash ? "Active responses" : "Trash"}
        </button>
        {selected.length > 0 && (
          <>
            <strong>
              {selected.length} selected
              {selected.some((id) => !visible.some((a) => a.id === id))
                ? " (including hidden rows)"
                : ""}
            </strong>
            <button type="button" onClick={() => setSelected([])}>
              Clear selection
            </button>
            <button
              type="button"
              onClick={() => setDialog({ ids: selected, active: selected[0] })}
            >
              Bulk actions
            </button>
          </>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      {!visible.length ? (
        <p>
          {trash
            ? "Trash is empty or no students match your search."
            : "Students appear here after joining. Search matches names and usernames."}
        </p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>
                <input
                  type="checkbox"
                  aria-label="Select all filtered students"
                  checked={
                    visible.length > 0 &&
                    visible.every((a) => selected.includes(a.id))
                  }
                  onChange={(e) =>
                    setSelected(
                      e.target.checked
                        ? Array.from(
                            new Set([...selected, ...visible.map((a) => a.id)]),
                          )
                        : selected.filter(
                            (id) => !visible.some((a) => a.id === id),
                          ),
                    )
                  }
                />
              </th>
              <th>Student</th>
              <th>Progress</th>
              <th>Last saved</th>
              <th>Marks</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((a) => (
              <tr key={a.id}>
                <td>
                  <input
                    type="checkbox"
                    aria-label={"Select " + a.first_name + " " + a.last_name}
                    checked={selected.includes(a.id)}
                    onChange={(e) =>
                      setSelected(
                        e.target.checked
                          ? [...selected, a.id]
                          : selected.filter((id) => id !== a.id),
                      )
                    }
                  />
                </td>
                <td data-label="Student">
                  <strong>
                    {a.first_name} {a.last_name}
                  </strong>
                  <small>{a.username || "Name entry"}</small>
                </td>
                <td data-label="Progress">
                  <span
                    className={
                      "badge status-" +
                      (progress[a.id]?.live_state || a.live_state || a.status)
                    }
                  >
                    {status(tableRows.find((row) => row.id === a.id) || a)}
                  </span>
                  <small>
                    {progress[a.id]?.answered_count ??
                      Object.values(a.answers).filter((v) =>
                        Array.isArray(v) ? v.length : v.trim(),
                      ).length}{" "}
                    / {delivery.question_count} answered
                  </small>
                </td>
                <td data-label="Last saved">
                  {date(progress[a.id]?.last_seen || a.last_seen)}
                </td>
                <td data-label="Marks">
                  {a.status === "submitted"
                    ? `${a.score ?? "—"} / ${a.total}${a.grading_complete ? "" : " (needs grading)"}`
                    : "In progress"}
                </td>
                <td data-label="Actions">
                  <button
                    type="button"
                    className="student-action-button"
                    onClick={() =>
                      setDialog({
                        ids: selected.length > 1 ? selected : [a.id],
                        active:
                          selected.length > 1 && !selected.includes(a.id)
                            ? selected[0]
                            : a.id,
                      })
                    }
                  >
                    {selected.length > 1 ? "Bulk actions" : "Actions"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {dialog && (
        <StudentActionDialog
          records={tableRows.filter((a) => dialog.ids.includes(a.id))}
          activeId={dialog.active}
          delivery={delivery}
          close={() => setDialog(null)}
          updated={changed}
          grade={(a) => {
            setDialog(null);
            grade(a);
          }}
        />
      )}
    </section>
  );
}

function StudentActionDialog({
  records: initialRecords,
  activeId,
  delivery,
  close,
  updated,
  grade,
}: {
  records: Attempt[];
  activeId: string;
  delivery: Delivery;
  close: () => void;
  updated: () => Promise<void>;
  grade: (a: Attempt) => void;
}) {
  const [records] = useState(initialRecords);
  const [active, setActive] = useState(activeId);
  const [details, setDetails] = useState<Record<string, Attempt>>(
    Object.fromEntries(records.map((a) => [a.id, a])),
  );
  const [tab, setTab] = useState("overview");
  const [action, setAction] = useState("pause");
  const [minutes, setMinutes] = useState(5);
  const [schedule, setSchedule] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState("");
  const [outcomes, setOutcomes] = useState<
    { id: string; applied: boolean; detail: string }[]
  >([]);
  const [recovery, setRecovery] = useState<{
    recovery_code?: string;
    resume_code?: string;
    image?: string;
    url?: string;
  } | null>(null);
  const selectedRef = useRef(active);
  selectedRef.current = active;
  const panel = useRef<HTMLDivElement>(null);
  const pending = useRef<{ fingerprint: string; body: unknown } | null>(null);
  const refresh = useCallback(async (id: string) => {
    setLoading(true);
    try {
      const value = await api<Attempt>("/attempts/" + id + "/information");
      setDetails((old) => ({ ...old, [id]: value }));
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    setRecovery(null);
    void refresh(active).catch((err) => setError(err.message));
  }, [active, refresh]);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    return () => previous?.focus();
  }, []);
  const current = details[active];
  const targets = records.map((a) => details[a.id] || a);
  const eligible = targets.filter((a) => !a.eligible_actions?.[action]);
  async function apply() {
    if (schedule && !Number.isFinite(new Date(schedule).getTime())) {
      setError("Choose a valid resume date and time.");
      return;
    }
    setBusy(true);
    setError("");
    const params = {
      ...(["add_time", "remove_time", "set_timed"].includes(action)
        ? { minutes }
        : {}),
      ...(action === "release_saved" && schedule
        ? { available_at: new Date(schedule).toISOString() }
        : {}),
    };
    const body = {
      action,
      attempt_ids: records.map((a) => a.id),
      expected: Object.fromEntries(
        targets.map((a) => [a.id, a.control_revision || 0]),
      ),
      params,
    };
    const fingerprint = JSON.stringify(body);
    if (pending.current?.fingerprint !== fingerprint)
      pending.current = { fingerprint, body: { ...body, request_id: newId() } };
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 20000);
    try {
      const result = await api<{ outcomes: typeof outcomes }>(
        "/deliveries/" + delivery.id + "/commands",
        pending.current.body,
        undefined,
        controller.signal,
      );
      setOutcomes(result.outcomes);
      pending.current = null;
      setConfirm(false);
      await updated();
      await refresh(active);
      // Refresh lightweight records once after a bulk command, rather than polling details.
      const monitor = await api<{ attempts: Attempt[] }>(
        "/deliveries/" +
          delivery.id +
          "/monitor" +
          (action === "trash" ? "?trash=1" : ""),
      );
      setDetails((old) => ({
        ...old,
        ...Object.fromEntries(monitor.attempts.map((a) => [a.id, a])),
      }));
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 409
          ? err.message + " Use Refresh details before confirming again."
          : err instanceof Error
            ? err.message
            : "The action could not be confirmed. Retry safely using the same command.",
      );
    } finally {
      window.clearTimeout(timeout);
      setBusy(false);
    }
  }
  return (
    <div className="dialog-backdrop">
      <div
        ref={panel}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby="student-actions-title"
        className="student-action-dialog"
        onKeyDown={(e) => {
          if (e.key === "Escape" && !busy) close();
          if (e.key === "Tab") {
            const nodes = Array.from(
              panel.current?.querySelectorAll<HTMLElement>(
                "button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href]",
              ) || [],
            ).filter((el) => el.getClientRects().length);
            if (e.shiftKey && document.activeElement === nodes[0]) {
              e.preventDefault();
              nodes[nodes.length - 1]?.focus();
            } else if (
              !e.shiftKey &&
              document.activeElement === nodes[nodes.length - 1]
            ) {
              e.preventDefault();
              nodes[0]?.focus();
            }
          }
        }}
      >
        <header className="dialog-heading">
          <div>
            <h2 id="student-actions-title">
              {records.length > 1
                ? `Bulk actions · ${records.length} students`
                : "Student information and actions"}
            </h2>
            <p>
              Actions apply to{" "}
              {records.length > 1
                ? "all selected students"
                : current?.first_name + " " + current?.last_name}
              .
            </p>
          </div>
          <button
            className="icon-plain"
            type="button"
            aria-label="Close student actions"
            disabled={busy}
            onClick={close}
          >
            <X />
          </button>
        </header>
        <div className="student-dialog-layout">
          {records.length > 1 && (
            <aside aria-label="Selected students">
              {records.map((a) => (
                <button
                  type="button"
                  key={a.id}
                  className={active === a.id ? "selected" : ""}
                  onClick={() => setActive(a.id)}
                >
                  {a.first_name} {a.last_name}
                  <small>{status(details[a.id] || a)}</small>
                </button>
              ))}
            </aside>
          )}
          <div className="student-detail-content">
            {current && (
              <>
                <h3>
                  {current.first_name} {current.last_name}
                </h3>
                <div className="tabs student-detail-tabs">
                  {[
                    "overview",
                    "responses",
                    "annotations",
                    "recovery",
                    "activity",
                  ].map((name) => (
                    <button
                      type="button"
                      className={tab === name ? "selected" : ""}
                      key={name}
                      onClick={() => setTab(name)}
                    >
                      {name[0].toUpperCase() + name.slice(1)}
                    </button>
                  ))}
                </div>
                {loading && <p role="status">Loading student details…</p>}
                {tab === "overview" && (
                  <dl className="student-information">
                    {[
                      ["Status", status(current)],
                      ["Attempt", current.id],
                      [
                        "Individual pause",
                        current.individually_paused ? "On" : "Off",
                      ],
                      ["Class pause", delivery.class_paused ? "On" : "Off"],
                      ["Review flags", String(current.flags.length)],
                      [
                        "Current marks",
                        current.status === "submitted"
                          ? `${current.score ?? "—"} / ${current.total}`
                          : "Not submitted",
                      ],
                      [
                        "Saved remaining time",
                        current.remaining_seconds == null
                          ? "Untimed or not saved"
                          : `${Math.ceil(current.remaining_seconds / 60)} minutes`,
                      ],
                      ["Username", current.username || "Name entry"],
                      ["Started", date(current.started_at)],
                      ["Last answer save", date(current.last_seen)],
                      [
                        "Last contact",
                        date(
                          (current as Attempt & { last_contact?: string })
                            .last_contact,
                        ),
                      ],
                      ["Timing", current.timing_mode || "timed"],
                      ["Deadline", date(current.deadline)],
                      ["Saved for later", date(current.saved_at)],
                      [
                        "Device checkpoint",
                        current.checkpoint_confirmed
                          ? "Uploaded"
                          : current.saved_at
                            ? "Not confirmed; server-saved work retained"
                            : "—",
                      ],
                      [
                        "Resume available",
                        current.resume_released
                          ? date(current.resume_available_at)
                          : "Teacher release required",
                      ],
                      ["Numeric code expires", date(current.resume_expires_at)],
                      ...Object.entries(current.information || {}).map(
                        ([id, value]) => [
                          delivery.fields.find((f) => f.id === id)?.label || id,
                          value,
                        ],
                      ),
                    ].map(([label, value]) => (
                      <div key={label}>
                        <dt>{label}</dt>
                        <dd>{value}</dd>
                      </div>
                    ))}
                  </dl>
                )}
                {tab === "responses" && (
                  <>
                    <p>{current.flags.length} questions flagged.</p>
                    {current.status === "submitted" && (
                      <button type="button" onClick={() => grade(current)}>
                        Review & grade
                      </button>
                    )}
                    {current.questions.map((q, i) => (
                      <article key={q.id}>
                        <h4>
                          {i + 1}. {q.prompt}
                        </h4>
                        <RichContent
                          document={current.essay_documents?.[q.id]}
                          plain={
                            Array.isArray(current.answers[q.id])
                              ? (current.answers[q.id] as number[])
                                  .map((n) => q.options?.[n])
                                  .join("; ")
                              : String(current.answers[q.id] || "")
                          }
                        />
                      </article>
                    ))}
                  </>
                )}
                {tab === "annotations" && (
                  <>
                    {!Object.keys(current.annotations || {}).length && (
                      <p>No student annotations.</p>
                    )}
                    {Object.entries(current.annotations || {}).map(
                      ([id, note]) => (
                        <article key={id}>
                          <h4>
                            {current.questions.find((q) => q.id === id)
                              ?.prompt || "Question notes"}
                          </h4>
                          <p className="plain-response">
                            {note.note || "No general note"}
                          </p>
                          <p>
                            Eliminated options:{" "}
                            {note.eliminated
                              ?.map((i) => String.fromCharCode(65 + i))
                              .join(", ") || "None"}
                          </p>
                          {note.highlights?.map((h) => {
                            const q = current.questions.find(
                              (q) => q.id === id,
                            );
                            const text =
                              h.target === "prompt"
                                ? q?.prompt
                                : q?.options?.[Number(h.target.split(":")[1])];
                            return (
                              <div key={h.id}>
                                <mark
                                  className={"student-highlight " + h.color}
                                >
                                  {Array.from(text || "")
                                    .slice(h.start, h.end)
                                    .join("")}
                                </mark>
                                <p>{h.note}</p>
                              </div>
                            );
                          })}
                        </article>
                      ),
                    )}
                  </>
                )}
                {tab === "recovery" && (
                  <>
                    <p>
                      Recovery details are fetched on demand and access is
                      recorded.
                    </p>
                    <div className="uniform-actions">
                      {["code", "qr"].map((kind) => (
                        <button
                          type="button"
                          key={kind}
                          onClick={async () => {
                            const id = active;
                            try {
                              const result = await api<typeof recovery>(
                                "/attempts/" + id + "/recovery/" + kind,
                                {},
                              );
                              if (selectedRef.current === id)
                                setRecovery(result);
                            } catch (err) {
                              setError(
                                err instanceof Error
                                  ? err.message
                                  : "Recovery unavailable.",
                              );
                            }
                          }}
                        >
                          {kind === "code"
                            ? "Show recovery codes"
                            : "Generate recovery QR"}
                        </button>
                      ))}
                    </div>
                    {recovery?.recovery_code && (
                      <>
                        <h4>Long recovery code</h4>
                        <code className="recovery-value">
                          {recovery.recovery_code}
                        </code>
                      </>
                    )}
                    {recovery?.resume_code && (
                      <>
                        <h4>Six-digit resume code</h4>
                        <code>{recovery.resume_code}</code>
                      </>
                    )}
                    {recovery?.image && (
                      <div>
                        <img
                          src={recovery.image}
                          width={220}
                          alt="One-time recovery QR"
                        />
                        <a href={recovery.url}>Open recovery link</a>
                      </div>
                    )}
                  </>
                )}
                {tab === "activity" && (
                  <ul>
                    {current.activity?.map((entry, i) => (
                      <li key={i}>
                        {entry.action} · {date(entry.created_at)}
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </div>
        </div>
        <section className="student-command-panel">
          <h3>Apply an action</h3>
          <div className="form-row">
            <label className="field">
              Student action
              <select
                value={action}
                disabled={busy}
                onChange={(e) => {
                  setAction(e.target.value);
                  setConfirm(false);
                  setOutcomes([]);
                }}
              >
                {actions.map(([group, items]) => (
                  <optgroup key={group} label={group}>
                    {items.map(([key, label]) => (
                      <option key={key} value={key}>
                        {label}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </label>
            {["add_time", "remove_time", "set_timed"].includes(action) && (
              <label className="field">
                Minutes
                <input
                  type="number"
                  min={1}
                  max={1440}
                  value={minutes}
                  onChange={(e) => {
                    setMinutes(Number(e.target.value));
                    setConfirm(false);
                  }}
                />
              </label>
            )}
            {action === "release_saved" && (
              <label className="field">
                Schedule resumption (optional)
                <input
                  type="datetime-local"
                  value={schedule}
                  onChange={(e) => {
                    setSchedule(e.target.value);
                    setConfirm(false);
                  }}
                />
              </label>
            )}
          </div>
          <p>
            {eligible.length} of {targets.length} selected attempts currently
            eligible. Ineligible attempts will be reported and skipped.
          </p>
          <details>
            <summary>Review selected students and eligibility</summary>
            <ul>
              {targets.map((student) => (
                <li key={student.id}>
                  {student.first_name} {student.last_name}:{" "}
                  {student.eligible_actions?.[action] || "Eligible"}
                </li>
              ))}
            </ul>
          </details>
          {confirm && (
            <div className="command-confirmation">
              <strong>
                Confirm {action.replace(/_/g, " ")} for {targets.length}{" "}
                selected student{targets.length === 1 ? "" : "s"}?
              </strong>
              {["force_submit", "remove_time"].includes(action) && (
                <p>
                  This can end an attempt using its last server-saved answers.
                </p>
              )}
              {action === "save_later" && (
                <p>
                  The student app has up to 20 seconds to upload pending work.
                  An unreachable device is flagged for your review.
                </p>
              )}
            </div>
          )}
          <div className="uniform-actions">
            <button
              type="button"
              disabled={busy}
              onClick={async () => {
                setError("");
                setConfirm(false);
                pending.current = null;
                try {
                  const monitor = await api<{ attempts: Attempt[] }>(
                    "/deliveries/" +
                      delivery.id +
                      "/monitor" +
                      (current?.deleted_at ? "?trash=1" : ""),
                  );
                  setDetails((old) => ({
                    ...old,
                    ...Object.fromEntries(
                      monitor.attempts.map((a) => [a.id, a]),
                    ),
                  }));
                  await refresh(active);
                } catch (err) {
                  setError(
                    err instanceof Error
                      ? err.message
                      : "Could not refresh details.",
                  );
                }
              }}
            >
              <RefreshCw size={16} />
              Refresh details
            </button>
            <button
              type="button"
              disabled={
                busy ||
                !eligible.length ||
                (["add_time", "remove_time", "set_timed"].includes(action) &&
                  (!Number.isInteger(minutes) || minutes < 1 || minutes > 1440))
              }
              className={
                ["trash", "force_submit", "remove_time"].includes(action)
                  ? "danger"
                  : "primary"
              }
              onClick={() => (confirm ? void apply() : setConfirm(true))}
            >
              <ShieldCheck size={16} />
              {confirm ? "Confirm action" : "Review action"}
            </button>
          </div>
          {outcomes.length > 0 && (
            <ul role="status">
              {outcomes.map((item) => (
                <li key={item.id}>
                  {records.find((a) => a.id === item.id)?.first_name}{" "}
                  {records.find((a) => a.id === item.id)?.last_name}:{" "}
                  {item.detail}
                </li>
              ))}
            </ul>
          )}
          {error && <p role="alert">{error}</p>}
        </section>
        {busy && <BusyOverlay label="Applying student action…" />}
      </div>
    </div>
  );
}
