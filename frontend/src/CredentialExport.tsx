import { useState } from "react";
import { api, downloadCSV } from "./api";
import { Modal } from "./Modal";
import { BusyOverlay } from "./BusyOverlay";
import type { Student } from "./types";
export type Credential = {
  id?: string;
  first_name?: string;
  last_name?: string;
  username: string;
  password: string;
};
export function CredentialCards({
  rows,
  close,
}: {
  rows: Credential[];
  close: () => void;
}) {
  return (
    <Modal title="Student login cards" close={close} wide>
      <p>
        Passwords appear only in this session. Print or export them before
        closing.
      </p>
      <div className="uniform-actions print-hide">
        <button
          className="primary"
          onClick={() => {
            document.body.classList.add("printing-cards");
            const done = () => {
              document.body.classList.remove("printing-cards");
              window.removeEventListener("afterprint", done);
            };
            window.addEventListener("afterprint", done);
            window.print();
          }}
        >
          Print login cards
        </button>
        <button
          onClick={() =>
            downloadCSV("student-logins.csv", [
              ["First name", "Last name", "Username", "Password"],
              ...rows.map((c) => [
                c.first_name || "",
                c.last_name || "",
                c.username,
                c.password,
              ]),
            ])
          }
        >
          Export CSV
        </button>
      </div>
      <div className="credential-cards">
        {rows.map((c) => (
          <article className="login-card" key={c.id || c.username}>
            <h3>
              {c.first_name} {c.last_name}
            </h3>
            <dl>
              <dt>Username</dt>
              <dd>{c.username}</dd>
              <dt>Password</dt>
              <dd>
                <code>{c.password}</code>
              </dd>
            </dl>
          </article>
        ))}
      </div>
      <button className="print-hide" onClick={close}>
        I’ve saved these logins
      </button>
    </Modal>
  );
}
export function RosterCredentialTools({
  roster,
  students,
}: {
  roster: string;
  students: Student[];
}) {
  const [open, setOpen] = useState(false),
    [selected, setSelected] = useState<string[]>([]),
    [query, setQuery] = useState(""),
    [confirm, setConfirm] = useState(false),
    [rows, setRows] = useState<Credential[]>([]),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const visible = students.filter((s) =>
    (s.first_name + " " + s.last_name + " " + s.username)
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Print / export student passwords
      </button>
      {open && !rows.length && (
        <Modal
          title="Replace passwords & export"
          close={() => setOpen(false)}
          busy={busy}
        >
          <p>
            Existing passwords cannot be recovered. Generate replacements for
            selected students, then print or export their new logins.
          </p>
          <p className="notice warning" role="status">
            These accounts may be shared with other teachers. Replacement
            passwords affect every roster using them.
          </p>
          <label className="field">
            Search students
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <div className="uniform-actions">
            <button
              onClick={() =>
                setSelected(
                  Array.from(
                    new Set([...selected, ...visible.map((s) => s.id)]),
                  ),
                )
              }
            >
              Select filtered
            </button>
            <button onClick={() => setSelected([])}>Clear selection</button>
          </div>
          <div className="credential-selection">
            {visible.map((s) => (
              <label className="checkbox" key={s.id}>
                <input
                  type="checkbox"
                  checked={selected.includes(s.id)}
                  onChange={(e) =>
                    setSelected((old) =>
                      e.target.checked
                        ? [...old, s.id]
                        : old.filter((id) => id !== s.id),
                    )
                  }
                />
                {s.first_name} {s.last_name}
                <small>{s.username}</small>
              </label>
            ))}
          </div>
          <p>{selected.length} selected · Maximum 200 per replacement batch</p>
          <label className="checkbox">
            <input
              type="checkbox"
              checked={confirm}
              onChange={(e) => setConfirm(e.target.checked)}
            />
            I understand that existing shared-account passwords will change.
          </label>
          <button
            className="danger"
            disabled={
              !confirm || !selected.length || selected.length > 200 || busy
            }
            onClick={async () => {
              setBusy(true);
              setError("");
              try {
                const result = await api<{ credentials: Credential[] }>(
                  "/rosters/" + roster + "/reset-batch",
                  { student_ids: selected, confirm_shared_reset: true },
                );
                setRows(result.credentials);
              } catch (err) {
                setError(
                  err instanceof Error
                    ? err.message
                    : "Could not replace passwords.",
                );
              } finally {
                setBusy(false);
              }
            }}
          >
            Generate replacement passwords
          </button>
          {error && (
            <p className="notice" role="alert">
              {error}
            </p>
          )}
          {busy && <BusyOverlay label="Replacing selected passwords…" />}
        </Modal>
      )}
      {rows.length > 0 && (
        <CredentialCards
          rows={rows}
          close={() => {
            setRows([]);
            setOpen(false);
            setConfirm(false);
          }}
        />
      )}
    </>
  );
}
