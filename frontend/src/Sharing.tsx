import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "./api";
import { Notice, type Feedback } from "./Notice";
import { togglePermission } from "./access";
type Grant = {
  id: string;
  name: string;
  teacher__email: string;
  shared_by: { name: string; email: string };
  active: boolean;
  permissions: string[];
  can_manage: boolean;
  can_leave: boolean;
  invitation: { status: string; permissions: string[] } | null;
};
type SharingData = {
  catalog: Record<string, string>;
  presets: Record<string, string[]>;
  prerequisites: Record<string, string[]>;
  permissions: string[];
  owner: { name: string; email: string };
  shares: Grant[];
};
const presetNames: Record<string, string> = {
  view: "Viewer",
  edit: "Editor",
  manage: "Manage students",
  manager: "Co-manager",
  observer: "Observer",
  proctor: "Proctor",
  grader: "Grader",
};
const groups: Record<string, string[]> = {
  "Viewing and grading": ["view", "view_progress", "view_work", "grade_work"],
  "Test and roster actions": [
    "edit",
    "copy",
    "archive",
    "publish",
    "use",
    "add_students",
    "reset_passwords",
  ],
  "Exam controls": [
    "open_entry",
    "close_entry",
    "start_exam",
    "pause_class",
    "pause_student",
    "add_time",
    "remove_time",
    "set_timing",
    "accommodations",
    "submission_policy",
  ],
  "Student attempts": [
    "force_submit",
    "save_later",
    "release_saved",
    "revoke_release",
    "replace_code",
    "unblock",
    "retake",
    "trash",
    "restore",
    "reopen",
  ],
  "Communication, results and exports": [
    "announce",
    "delete_announcement",
    "assist_students",
    "recovery",
    "release_results",
    "release_result",
    "show_answers",
    "export_reports",
    "export_recovery",
    "receive_alerts",
  ],
  "Settings and delegation": [
    "edit_settings",
    "configure_seb",
    "manage_sharing",
  ],
};
export function Sharing({
  kind,
  id,
  onChange,
}: {
  kind: string;
  id: string | number;
  onChange: () => Promise<void>;
  owner?: boolean;
  shares?: unknown[];
}) {
  const [data, setData] = useState<SharingData | null>(null),
    [email, setEmail] = useState(""),
    [preset, setPreset] = useState(kind === "deliveries" ? "observer" : "view"),
    [advanced, setAdvanced] = useState(false),
    [permissions, setPermissions] = useState<string[]>([]),
    [busy, setBusy] = useState(false),
    [feedback, setFeedback] = useState<Feedback | null>(null);
  const navigate = useNavigate(),
    path = "/" + kind + "/" + id + "/shares";
  const load = useCallback(async () => {
    setData(await api<SharingData>(path));
  }, [path]);
  useEffect(() => {
    void load().catch((err) =>
      setFeedback({ kind: "error", text: err.message }),
    );
  }, [load]);
  const choose = (key: string) => {
    setPreset(key);
    setPermissions(data?.presets[key] || []);
  };
  if (!data)
    return feedback ? (
      <Notice>{feedback.text}</Notice>
    ) : (
      <p role="status">Loading sharing permissions…</p>
    );
  const selected = permissions.length
      ? permissions
      : data.presets[preset] || [],
    base = kind === "deliveries" ? "view_progress" : "view";
  const received = data.shares.find((row) => row.can_leave);
  async function remove(row: Grant, leave = false) {
    if (
      !window.confirm(
        leave
          ? "Leave this shared resource? Access granted through you will also end."
          : "Remove this access and any access delegated through it?",
      )
    )
      return;
    setBusy(true);
    setFeedback(null);
    try {
      await api(
        path,
        leave ? { leave: true } : { email: row.teacher__email },
        "DELETE",
      );
      if (leave) navigate("/" + kind);
      else {
        await load();
        await onChange();
      }
    } catch (err) {
      setFeedback({
        kind: "error",
        text: err instanceof Error ? err.message : "Could not remove access.",
      });
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="sharing-panel">
      <header className="section-heading">
        <div>
          <h2>Sharing and access</h2>
          <p>
            Owned by <strong>{data.owner.name || data.owner.email}</strong> ·{" "}
            {data.owner.email}
          </p>
        </div>
      </header>
      {received && (
        <section className="received-access">
          <h3>
            Shared with you by{" "}
            {received.shared_by.name || received.shared_by.email}
          </h3>
          <p>{received.shared_by.email}</p>
          <p>{received.permissions.map((p) => data.catalog[p]).join(" · ")}</p>
          <button
            type="button"
            disabled={busy}
            onClick={() => void remove(received, true)}
          >
            Leave shared access
          </button>
        </section>
      )}
      {data.permissions.includes("manage_sharing") && (
        <form
          className="share-invitation-form"
          onSubmit={async (e) => {
            e.preventDefault();
            if (busy) return;
            setBusy(true);
            setFeedback(null);
            try {
              const result = await api<{ status: string }>(path, {
                email,
                permissions: selected,
              });
              setFeedback({
                kind: "success",
                text:
                  result.status === "pending"
                    ? "Invitation sent. New access starts after the teacher accepts it in their inbox."
                    : "Permissions updated.",
              });
              setEmail("");
              await load();
              await onChange();
            } catch (err) {
              setFeedback({
                kind: "error",
                text:
                  err instanceof Error
                    ? err.message
                    : "Could not invite this teacher.",
              });
            } finally {
              setBusy(false);
            }
          }}
        >
          <h3>Invite a teacher</h3>
          <div className="form-row">
            <label className="field">
              Registered teacher’s email
              <input
                type="email"
                required
                value={email}
                maxLength={254}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>
            <label className="field">
              Access preset
              <select value={preset} onChange={(e) => choose(e.target.value)}>
                {Object.entries(data.presets).map(([key, values]) => (
                  <option
                    key={key}
                    value={key}
                    disabled={
                      !values.every((p) => data.permissions.includes(p))
                    }
                  >
                    {kind === "rosters" && key === "view"
                      ? "Use roster"
                      : presetNames[key]}
                  </option>
                ))}
                <option value="custom" disabled>
                  Custom permissions
                </option>
              </select>
            </label>
          </div>
          <label className="checkline">
            <input
              type="checkbox"
              checked={advanced}
              onChange={(e) => setAdvanced(e.target.checked)}
            />
            Advanced permissions
          </label>
          {advanced && (
            <div className="permission-groups">
              {Object.entries(groups).map(([label, keys]) => {
                const shown = keys.filter((key) => key in data.catalog);
                return shown.length ? (
                  <fieldset key={label}>
                    <legend>{label}</legend>
                    {shown.map((key) => (
                      <label className="checkbox" key={key}>
                        <input
                          type="checkbox"
                          checked={selected.includes(key)}
                          disabled={
                            busy ||
                            key === base ||
                            !data.permissions.includes(key)
                          }
                          onChange={(e) => {
                            setPermissions(
                              togglePermission(
                                selected,
                                key,
                                e.target.checked,
                                data.prerequisites,
                                base,
                              ),
                            );
                            setPreset("custom");
                          }}
                        />
                        {data.catalog[key]}
                      </label>
                    ))}
                  </fieldset>
                ) : null;
              })}
            </div>
          )}
          <p className="muted">
            New sharing and permission increases require acceptance. Reductions
            apply immediately. Delegated access cannot exceed your own access.
          </p>
          <button className="primary" disabled={busy}>
            {busy ? "Saving…" : "Send invitation / update access"}
          </button>
        </form>
      )}
      {feedback && <Notice kind={feedback.kind}>{feedback.text}</Notice>}
      <div className="sharing-grants">
        {data.shares
          .filter((row) => !row.can_leave)
          .map((row) => (
            <article key={row.id}>
              <div>
                <h3>{row.name || row.teacher__email}</h3>
                <p>{row.teacher__email}</p>
                <span
                  className={
                    "badge " +
                    (row.invitation ? "warning" : row.active ? "success" : "")
                  }
                >
                  {row.invitation
                    ? "Acceptance pending"
                    : row.active
                      ? "Accepted"
                      : "Access removed"}
                </span>
                <small>
                  Shared by {row.shared_by.name || row.shared_by.email}
                </small>
                <details>
                  <summary>Permissions</summary>
                  <ul>
                    {(row.invitation?.permissions || row.permissions).map(
                      (p) => (
                        <li key={p}>{data.catalog[p]}</li>
                      ),
                    )}
                  </ul>
                </details>
              </div>
              {row.can_manage && (
                <div className="uniform-actions">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      setEmail(row.teacher__email);
                      setPermissions(
                        row.invitation?.permissions || row.permissions,
                      );
                      setPreset("custom");
                      setAdvanced(true);
                    }}
                  >
                    Edit permissions
                  </button>
                  {row.active && row.invitation && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={async () => {
                        setBusy(true);
                        setFeedback(null);
                        try {
                          await api(
                            path,
                            {
                              email: row.teacher__email,
                              action: "cancel_invitation",
                            },
                            "PATCH",
                          );
                          await load();
                          setFeedback({
                            kind: "success",
                            text: "Pending invitation cancelled. Accepted access remains unchanged.",
                          });
                        } catch (err) {
                          setFeedback({
                            kind: "error",
                            text:
                              err instanceof Error
                                ? err.message
                                : "Could not cancel the invitation.",
                          });
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      Cancel pending change
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void remove(row)}
                  >
                    {row.active ? "Remove access" : "Cancel invitation"}
                  </button>
                </div>
              )}
            </article>
          ))}
      </div>
    </section>
  );
}
