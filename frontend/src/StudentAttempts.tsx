import { can, commandPermission } from "./access";
import { useCallback, useEffect, useRef, useState } from "react";
import { X, Search, Trash2, RefreshCw, ShieldCheck } from "lucide-react";
import { api, ApiError } from "./api";
import { newId } from "./compatibility";
import { BusyOverlay } from "./BusyOverlay";
import { Link } from "react-router-dom";
import { RecoveryDetails } from "./RecoveryTools";
import { ExportPanel } from "./ExportPanel";
import { questionNames } from "./types";
import {
  responseCompletion,
  responseSummary,
  gradingMode,
} from "./question-system";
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
      ["reopen", "Unsubmit / reopen"],
      ["release_result", "Release revised result"],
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
          battery_level: progress[a.id].battery_level,
          battery_charging: progress[a.id].battery_charging,
          battery_seen_at: progress[a.id].battery_seen_at,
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
        <ExportPanel
          delivery={delivery.id}
          permissions={delivery.permissions}
          attempts={selected.length ? selected : undefined}
        />
        <label className="field">
          <span className="search-label">
            <Search size={17} /> Search student responses
          </span>
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Name or username"
          />
        </label>
        <button
          type="button"
          hidden={!can(delivery, "trash") && !can(delivery, "restore")}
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
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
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
                      a.answered_count ??
                      a.questions.filter(
                        (q) =>
                          responseCompletion(
                            q,
                            a.answers[q.id],
                            a.response_assets,
                          ) === "complete",
                      ).length}{" "}
                    / {delivery.question_count} answered
                  </small>
                  <small
                    title={
                      progress[a.id]?.battery_seen_at || a.battery_seen_at
                        ? "Reported " +
                          date(
                            progress[a.id]?.battery_seen_at ||
                              a.battery_seen_at,
                          )
                        : "Battery reporting is unavailable"
                    }
                  >
                    {(progress[a.id]?.battery_level ?? a.battery_level) == null
                      ? "Battery unavailable"
                      : "Battery " +
                        (progress[a.id]?.battery_level ?? a.battery_level) +
                        "%" +
                        ((progress[a.id]?.battery_charging ??
                        a.battery_charging)
                          ? " · charging"
                          : "")}
                  </small>
                </td>
                <td data-label="Last saved">
                  {date(progress[a.id]?.last_seen || a.last_seen)}
                </td>
                <td data-label="Marks">
                  {!can(delivery, "view_work")
                    ? "—"
                    : a.status === "submitted"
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
  useEffect(() => {
    if (!can(delivery, commandPermission[action])) {
      const first = Object.entries(commandPermission).find(([, permission]) =>
        can(delivery, permission),
      );
      if (first) setAction(first[0]);
    }
  }, [delivery.permissions?.join(","), action]);
  const [minutes, setMinutes] = useState(5);
  const [reopenUntimed, setReopenUntimed] = useState(false);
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
      ...(action === "reopen" ? { untimed: reopenUntimed } : {}),
      ...(["add_time", "remove_time", "set_timed", "reopen"].includes(action)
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
          if (
            (e.target as HTMLElement).closest('[role="dialog"]') !==
            panel.current
          )
            return;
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
                    ...(can(delivery, "view_work") ? ["responses"] : []),
                    ...(can(delivery, "recovery") ? ["recovery"] : []),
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
                  <Overview attempt={current} delivery={delivery} />
                )}
                {tab === "responses" && (
                  <section className="response-tab">
                    <div className="response-summary">
                      <strong>{current.questions.length} questions</strong>
                      <span>{current.flags.length} student review flags</span>
                      <span>
                        {current.grading_complete
                          ? "Grading complete"
                          : "Grading pending"}
                      </span>
                    </div>
                    <div className="uniform-actions">
                      <Link
                        className="button primary"
                        target="_blank"
                        rel="noopener"
                        to={"/review/" + current.id + "?mode=student"}
                      >
                        View as student & mark
                      </Link>
                      <Link
                        className="button"
                        target="_blank"
                        rel="noopener"
                        to={"/review/" + current.id + "?mode=sheet"}
                      >
                        Open answer sheet & mark
                      </Link>
                    </div>
                    <ExportPanel
                      delivery={delivery.id}
                      permissions={delivery.permissions}
                      attempts={[current.id]}
                    />
                    <div className="response-card-list">
                      {current.questions.map((q, i) => {
                        const value = current.answers[q.id],
                          state = responseCompletion(
                            q,
                            value,
                            current.response_assets,
                          ),
                          answered = state === "complete";
                        return (
                          <article className="response-summary-card" key={q.id}>
                            <span className="question-chip">{i + 1}</span>
                            <div>
                              <small>
                                {questionNames[q.type]} ·{" "}
                                {gradingMode(q) === "ungraded"
                                  ? "Ungraded"
                                  : q.points + " points"}
                              </small>
                              <h4>{q.prompt}</h4>
                              <p>
                                {responseSummary(q, value).slice(0, 180) ||
                                  "No response"}
                              </p>
                            </div>
                            <span
                              className={
                                "badge " +
                                (answered ? "status-ready" : "status-waiting")
                              }
                            >
                              {gradingMode(q) === "ungraded"
                                ? "Ungraded"
                                : current.grades?.[q.id]?.score != null
                                  ? current.grades[q.id].score +
                                    " / " +
                                    q.points
                                  : answered
                                    ? "Answered"
                                    : state === "partial"
                                      ? "Partly answered"
                                      : "Unanswered"}
                            </span>
                          </article>
                        );
                      })}
                    </div>
                  </section>
                )}
                {tab === "recovery" && (
                  <section className="recovery-actions-card">
                    <h4>Help this student return</h4>
                    <p>
                      Open codes or generate a one-use QR. Access is recorded.
                    </p>
                    <div className="uniform-actions">
                      <RecoveryDetails attempt={current.id} />
                      <ExportPanel
                        delivery={delivery.id}
                        permissions={delivery.permissions}
                        attempts={[current.id]}
                      />
                    </div>
                  </section>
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
        <section
          className="student-command-panel"
          hidden={
            !Object.values(commandPermission).some((permission) =>
              can(delivery, permission),
            )
          }
        >
          {action === "reopen" && (
            <p className="notice warning" role="status">
              This preserves the submitted work in history, withdraws this
              student's results, and saves the attempt for teacher release.
              Assign remaining time. Previously seen answer keys cannot be
              withdrawn from the student's memory.
            </p>
          )}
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
                    {items
                      .filter(([key]) => can(delivery, commandPermission[key]))
                      .map(([key, label]) => (
                        <option key={key} value={key}>
                          {label}
                        </option>
                      ))}
                  </optgroup>
                ))}
              </select>
            </label>
            {["add_time", "remove_time", "set_timed", "reopen"].includes(
              action,
            ) && (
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
            {action === "reopen" && (
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={reopenUntimed}
                  onChange={(e) => {
                    setReopenUntimed(e.target.checked);
                    setConfirm(false);
                  }}
                />
                Reopen without a timed countdown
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
                (["add_time", "remove_time", "set_timed", "reopen"].includes(
                  action,
                ) &&
                  !(action === "reopen" && reopenUntimed) &&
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
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
        </section>
        {busy && <BusyOverlay label="Applying student action…" />}
      </div>
    </div>
  );
}

function Overview({
  attempt: a,
  delivery: d,
}: {
  attempt: Attempt;
  delivery: Delivery;
}) {
  const groups: [string, [string, string][]][] = [
    [
      "Student identity",
      [
        ["Name", a.first_name + " " + a.last_name],
        ["Username", a.username || "Name entry"],
        ...Object.entries(a.information || {}).map(
          ([key, value]): [string, string] => [
            d.fields.find((f) => f.id === key)?.label || key,
            value,
          ],
        ),
      ],
    ],
    [
      "Exam status",
      [
        ["Status", status(a)],
        [
          "Marks",
          a.status === "submitted"
            ? `${a.score ?? "—"} / ${a.total}`
            : "Not submitted",
        ],
        ["Grading", a.grading_complete ? "Complete" : "Pending"],
        [
          "Results",
          a.results_withheld
            ? "Revised results held"
            : d.released
              ? "Released"
              : "Held",
        ],
        ["Submission", String(a.submission_version || 1)],
        ["Review flags", String(a.flags.length)],
      ],
    ],
    [
      "Timing & continuation",
      [
        ["Timing mode", a.timing_mode || "timed"],
        ["Deadline", date(a.deadline)],
        [
          "Saved time",
          a.remaining_seconds == null
            ? "No timed countdown"
            : Math.ceil(a.remaining_seconds / 60) + " minutes",
        ],
        ["Individual pause", a.individually_paused ? "On" : "Off"],
        ["Class pause", d.class_paused ? "On" : "Off"],
        [
          "Resume",
          a.resume_released
            ? date(a.resume_available_at)
            : "Teacher release required",
        ],
      ],
    ],
    [
      "Activity",
      [
        ["Started", date(a.started_at)],
        ["Submitted", date(a.submitted_at)],
        ["Last answer save", date(a.last_seen)],
        ["Last contact", date(a.last_contact)],
        ["Saved for later", date(a.saved_at)],
        [
          "Checkpoint",
          a.checkpoint_confirmed
            ? "Confirmed"
            : a.saved_at
              ? "Unconfirmed; server copy retained"
              : "Not applicable",
        ],
      ],
    ],
  ];
  return (
    <div className="overview-cards">
      {groups.map(([title, rows]) => (
        <section key={title}>
          <h4>{title}</h4>
          <dl>
            {rows.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
      <details className="technical-details">
        <summary>Technical details</summary>
        <dl>
          <dt>Attempt ID</dt>
          <dd>{a.id}</dd>
          <dt>Control revision</dt>
          <dd>{a.control_revision || 0}</dd>
          <dt>Short code expiry</dt>
          <dd>{date(a.resume_expires_at)}</dd>
        </dl>
      </details>
    </div>
  );
}
