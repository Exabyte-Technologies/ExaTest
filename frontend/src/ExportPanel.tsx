import { useEffect, useState } from "react";
import { api } from "./api";
import { Modal } from "./Modal";
type Job = {
  id: string;
  status: string;
  processed: number;
  total: number;
  error: string;
  expires_at: string;
  created_at: string;
  format: string;
  kind: string;
  download_url?: string;
};
export function ExportPanel({
  delivery,
  attempts,
  session,
  anonymous = false,
  version,
  permissions,
}: {
  delivery: string;
  attempts?: string[];
  session?: string;
  anonymous?: boolean;
  version?: number;
  permissions?: string[];
}) {
  const [includeQR, setIncludeQR] = useState(false);
  const [recent, setRecent] = useState<Job[]>([]);
  const [open, setOpen] = useState(false),
    [kind, setKind] = useState(
      permissions && !permissions.includes("export_reports")
        ? "recovery"
        : "reports",
    ),
    [format, setFormat] = useState("combined"),
    [job, setJob] = useState<Job | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    if (permissions && !permissions.includes("export_" + kind)) {
      setKind(permissions.includes("export_reports") ? "reports" : "recovery");
      setJob(null);
      setRecent([]);
    }
  }, [permissions, kind]);
  useEffect(() => {
    if (job)
      setRecent((entries) =>
        entries.map((entry) => (entry.id === job.id ? job : entry)),
      );
  }, [job]);
  useEffect(() => {
    if (!open) return;
    let active = true;
    api<Job[]>(
      "/deliveries/" +
        delivery +
        "/exports" +
        (session ? "?session=" + session : ""),
    )
      .then((entries) => {
        if (active) {
          setRecent(entries);
          setJob((old) =>
            old ? entries.find((entry) => entry.id === old.id) || null : null,
          );
        }
      })
      .catch((err) => {
        if (active)
          setError(
            err instanceof Error
              ? err.message
              : "Could not load recent exports.",
          );
      });
    return () => {
      active = false;
    };
  }, [open, delivery, session]);
  useEffect(() => {
    if (!open || !job || !["queued", "rendering"].includes(job.status)) return;
    let stopped = false,
      timer = 0,
      count = 0;
    async function poll() {
      if (stopped) return;
      if (!document.hidden)
        try {
          const next = await api<Job>("/exports/" + job!.id);
          if (!stopped) setJob(next);
          if (!["queued", "rendering"].includes(next.status)) return;
        } catch (err) {
          if (!stopped)
            setError(
              err instanceof Error
                ? err.message
                : "Could not check export status.",
            );
        }
      if (!stopped)
        timer = window.setTimeout(
          poll,
          ++count < 3 ? 2000 : count < 10 ? 5000 : 10000,
        );
    }
    timer = window.setTimeout(poll, 2000);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [open, job?.id, job?.status]);
  if (
    permissions &&
    !permissions.some((p) => ["export_reports", "export_recovery"].includes(p))
  )
    return null;
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Reports & recovery exports
      </button>
      {open && (
        <Modal title="Reports & recovery exports" close={() => setOpen(false)}>
          {!!recent.length && (
            <details className="recent-exports">
              <summary>Recent exports for this delivery</summary>
              <label className="field">
                Resume or download an existing export
                <select
                  value={job?.id || ""}
                  onChange={(e) =>
                    setJob(
                      recent.find((item) => item.id === e.target.value) || null,
                    )
                  }
                >
                  <option value="">Choose an export</option>
                  {recent.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.kind} · {item.format} · {item.total} attempts ·{" "}
                      {item.status} ·{" "}
                      {new Date(item.created_at).toLocaleString()}
                    </option>
                  ))}
                </select>
              </label>
              <small>
                The selection below applies when generating a new export.
              </small>
            </details>
          )}
          <p>
            {attempts?.length
              ? `${attempts.length} selected attempt${attempts.length === 1 ? "" : "s"}`
              : "All non-Trash attempts"}
            {anonymous ? " · Candidate labels; identities hidden" : ""}
          </p>
          <label className="field">
            Content
            <select value={kind} onChange={(e) => setKind(e.target.value)}>
              {(!permissions || permissions.includes("export_reports")) && (
                <option value="reports">
                  Student reports with marked work
                </option>
              )}
              {!anonymous &&
                (!permissions || permissions.includes("export_recovery")) && (
                  <option value="recovery">Recovery codes</option>
                )}
            </select>
          </label>
          <label className="field">
            Format
            <select value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="combined">Combined PDF / print</option>
              <option value="zip">ZIP of individual PDFs</option>
              <option value="csv">
                {kind === "recovery" ? "Code list CSV" : "Score-summary CSV"}
              </option>
              {attempts?.length === 1 && (
                <option value="individual">Individual PDF</option>
              )}
            </select>
          </label>
          {kind === "recovery" && (
            <label className="checkbox">
              <input
                type="checkbox"
                checked={includeQR}
                onChange={(e) => setIncludeQR(e.target.checked)}
              />
              Include one-use QR tickets in PDF cards
            </label>
          )}
          {kind === "recovery" && (
            <p className="notice warning" role="status">
              These files contain recovery credentials. QR tickets remain
              one-use and expire after ten minutes when included.
            </p>
          )}
          <button
            type="button"
            className="primary"
            disabled={
              busy || (!!job && ["queued", "rendering"].includes(job.status))
            }
            onClick={async () => {
              setBusy(true);
              setError("");
              try {
                const created = await api<Job>(
                  "/deliveries/" + delivery + "/exports",
                  {
                    kind,
                    format,
                    include_qr: includeQR,
                    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                    ...(version ? { version } : {}),
                    ...(attempts?.length ? { attempt_ids: attempts } : {}),
                    ...(session ? { session } : {}),
                  },
                );
                setJob(created);
                setRecent((old) => [
                  created,
                  ...old.filter((item) => item.id !== created.id),
                ]);
              } catch (err) {
                setError(
                  err instanceof Error
                    ? err.message
                    : "Could not generate export.",
                );
              } finally {
                setBusy(false);
              }
            }}
          >
            Generate export
          </button>
          {job && (
            <section className="export-progress" aria-live="polite">
              <h3>
                {job.status === "ready"
                  ? "Your export is ready"
                  : "Export " + job.status}
              </h3>
              <progress max={job.total || 1} value={job.processed} />
              <p>
                {job.processed} / {job.total} attempts processed
              </p>
              {job.error && <p role="alert">{job.error}</p>}
              <div className="uniform-actions">
                {job.download_url && (
                  <a className="button primary" href={job.download_url}>
                    Download{" "}
                    {job.format === "csv"
                      ? "CSV"
                      : job.format === "zip"
                        ? "ZIP"
                        : "PDF"}
                  </a>
                )}
                {["queued", "rendering"].includes(job.status) && (
                  <button
                    onClick={async () => {
                      try {
                        setJob(
                          await api("/exports/" + job.id, { action: "cancel" }),
                        );
                      } catch (err) {
                        setError(String(err));
                      }
                    }}
                  >
                    Cancel export
                  </button>
                )}
                {["failed", "cancelled"].includes(job.status) && (
                  <button
                    onClick={async () => {
                      try {
                        setJob(
                          await api("/exports/" + job.id, { action: "retry" }),
                        );
                      } catch (err) {
                        setError(String(err));
                      }
                    }}
                  >
                    Retry export
                  </button>
                )}
              </div>
              <small>
                Private download expires{" "}
                {new Date(job.expires_at).toLocaleString()}. Open a downloaded
                PDF to print it.
              </small>
            </section>
          )}
          {error && (
            <p className="notice" role="alert">
              {error}
            </p>
          )}
        </Modal>
      )}
    </>
  );
}
