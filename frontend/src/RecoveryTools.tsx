import { useEffect, useRef, useState } from "react";
import { Camera, LogOut, KeyRound } from "lucide-react";
import type { IScannerControls } from "@zxing/browser";
import { api, sebProof } from "./api";
import { Modal } from "./Modal";
import { Notice } from "./Notice";

export function SecretValue({
  title,
  value,
}: {
  title: string;
  value: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Show {title.toLowerCase()}
      </button>
      {open && (
        <Modal title={title} close={() => setOpen(false)}>
          <section className="secret-card">
            <code className="recovery-value">{value}</code>
            <p>
              Keep this one-time ticket if your SEB client asks for manual
              recovery.
            </p>
          </section>
        </Modal>
      )}
    </>
  );
}

export function parseRecoveryQR(
  text: string,
  delivery: string,
  publicOrigin?: string,
): { kind: "ticket" | "code"; value: string } {
  const input = text.trim();
  if (/^https?:\/\//i.test(input)) {
    const url = new URL(input);
    if (
      ![location.origin, publicOrigin].includes(url.origin) ||
      !["/join/" + delivery, "/take/" + delivery].includes(url.pathname)
    )
      throw new Error("This QR belongs to another exam or installation.");
    const value =
      new URLSearchParams(url.hash.slice(1)).get("recovery_ticket") ||
      url.searchParams.get("recovery_ticket");
    if (!value) throw new Error("This QR does not contain a recovery ticket.");
    return { kind: "ticket", value };
  }
  if (/^\d{6}$/.test(input) || /^[0-9a-f-]{36}\.[0-9a-f]{64}$/.test(input))
    return { kind: "code", value: input };
  if (/^[A-Za-z0-9_-]{40,128}$/.test(input))
    return { kind: "ticket", value: input };
  throw new Error("This is not an ExaTest recovery QR.");
}

export function RecoveryScanner({
  delivery,
  accept,
}: {
  delivery: string;
  accept: (value: {
    kind: "ticket" | "code";
    value: string;
  }) => Promise<void> | void;
}) {
  const [open, setOpen] = useState(false),
    [error, setError] = useState("");
  const publicOrigin = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!open) return;
    let active = true;
    api<{ public_origin?: string }>("/deliveries/" + delivery)
      .then((value) => {
        if (active && value.public_origin)
          publicOrigin.current = new URL(value.public_origin).origin;
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [open, delivery]);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]),
    [camera, setCamera] = useState("");
  const [scanning, setScanning] = useState(false);
  const video = useRef<HTMLVideoElement>(null),
    controls = useRef<IScannerControls | null>(null),
    active = useRef(false);
  const stop = () => {
    controls.current?.stop();
    controls.current = null;
    const stream = video.current?.srcObject;
    if (stream instanceof MediaStream)
      stream.getTracks().forEach((track) => track.stop());
    if (video.current) video.current.srcObject = null;
    setScanning(false);
  };
  useEffect(() => {
    active.current = open;
    const hide = () => {
      if (document.hidden) stop();
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
      active.current = false;
      document.removeEventListener("visibilitychange", hide);
      controls.current?.stop();
    };
  }, [open]);
  async function decoded(text: string) {
    const value = parseRecoveryQR(text, delivery, publicOrigin.current);
    stop();
    await accept(value);
    setOpen(false);
  }
  async function start() {
    stop();
    setError("");
    try {
      if (!navigator.mediaDevices?.getUserMedia)
        throw new Error(
          "Camera access needs a supported browser and HTTPS (or localhost). Use an image or enter the code instead.",
        );
      const { recoveryReader } = await import("./QrDecoder");
      const reader = recoveryReader();
      const control = await reader.decodeFromVideoDevice(
        camera || undefined,
        video.current!,
        (result, _error, control) => {
          if (result && active.current) {
            control.stop();
            void decoded(result.getText()).catch((err) =>
              setError(err.message),
            );
          }
        },
      );
      if (!active.current) {
        control.stop();
        return;
      }
      controls.current = control;
      setScanning(true);
      setDevices(
        (await navigator.mediaDevices.enumerateDevices()).filter(
          (d) => d.kind === "videoinput",
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Camera unavailable. Choose an image or use manual entry.",
      );
    }
  }
  return (
    <>
      <button
        type="button"
        onClick={() => {
          setError("");
          setOpen(true);
        }}
      >
        <Camera size={17} />
        Scan recovery QR
      </button>
      {open && (
        <Modal
          title="Scan recovery QR"
          close={() => {
            stop();
            setOpen(false);
          }}
        >
          <p>
            Scan your teacher’s recovery QR. Images and camera frames are
            decoded on this device.
          </p>
          <video ref={video} className="qr-camera" muted playsInline />
          {devices.length > 1 && (
            <label className="field">
              Camera
              <select
                value={camera}
                onChange={(e) => {
                  stop();
                  setCamera(e.target.value);
                }}
              >
                {devices.map((d, i) => (
                  <option key={d.deviceId} value={d.deviceId}>
                    {d.label || "Camera " + (i + 1)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div className="uniform-actions">
            <button type="button" onClick={() => void start()}>
              {scanning ? "Restart camera" : "Start camera"}
            </button>
            <button type="button" onClick={stop} disabled={!scanning}>
              Stop camera
            </button>
          </div>
          <label className="field">
            Or choose a QR image
            <input
              type="file"
              accept="image/*"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                stop();
                setError("");
                const url = URL.createObjectURL(file);
                try {
                  const { recoveryReader } = await import("./QrDecoder");
                  const result = await recoveryReader().decodeFromImageUrl(url);
                  await decoded(result.getText());
                } catch (err) {
                  setError(
                    err instanceof Error && err.message
                      ? err.message
                      : "No readable recovery QR found. Try a clear image with the full code and white border, or enter the code manually.",
                  );
                } finally {
                  URL.revokeObjectURL(url);
                  e.target.value = "";
                }
              }}
            />
          </label>
          {error && (
            <p className="notice" role="alert">
              {error}
            </p>
          )}
          <p className="muted">
            You can close this dialog and enter the code manually.
          </p>
        </Modal>
      )}
    </>
  );
}

export function ExitExam({
  delivery,
  label = "Exit SEB",
  primary = false,
}: {
  delivery: string;
  label?: string;
  primary?: boolean;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  return (
    <div className="exit-control">
      <button
        className={primary ? "primary" : undefined}
        type="button"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          setError("");
          try {
            const result = await api<{ url: string }>(
              "/deliveries/" + delivery + "/exit",
              { seb: await sebProof(delivery) },
            );
            location.assign(result.url);
          } catch (err) {
            setError(
              err instanceof Error
                ? err.message
                : "Could not confirm exit. Try again.",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <LogOut size={17} />
        {busy ? "Checking…" : label}
      </button>
      {error && (
        <p role="alert" className="notice">
          {error}
        </p>
      )}
    </div>
  );
}

export function RecoveryDetails({
  attempt,
  email = false,
}: {
  attempt: string;
  email?: boolean;
}) {
  const [open, setOpen] = useState(false),
    [data, setData] = useState<{
      recovery_code?: string;
      resume_code?: string;
      image?: string;
      expires_at?: string;
    }>({});
  const [error, setError] = useState(""),
    [address, setAddress] = useState(""),
    [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  async function show() {
    setOpen(true);
    setBusy(true);
    setError("");
    setMessage("");
    setData({});
    try {
      setData(await api("/attempts/" + attempt + "/recovery/code", {}));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load recovery details.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button type="button" onClick={() => void show()}>
        <KeyRound size={17} />
        Recovery codes & QR
      </button>
      {open && (
        <Modal title="Recovery codes & QR" close={() => setOpen(false)}>
          {busy && <p role="status">Loading recovery details…</p>}
          {data.recovery_code && (
            <section className="secret-card">
              <h3>Long recovery code</h3>
              <code className="recovery-value">{data.recovery_code}</code>
              <button
                type="button"
                onClick={() =>
                  navigator.clipboard
                    .writeText(data.recovery_code!)
                    .catch(() =>
                      setError("Select the code and copy it manually."),
                    )
                }
              >
                Copy code
              </button>
            </section>
          )}
          {data.resume_code && (
            <section className="secret-card">
              <h3>Six-digit resume code</h3>
              <strong className="numeric-code">{data.resume_code}</strong>
              <p>
                Usable for 30 minutes after teacher release. Resumption must be
                permitted by your teacher.
              </p>
            </section>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setError("");
              setMessage("");
              try {
                const result = await api<{ image: string; expires_at: string }>(
                  "/attempts/" + attempt + "/recovery/qr",
                  {},
                );
                setData((old) => ({ ...old, ...result }));
              } catch (err) {
                setError(
                  err instanceof Error ? err.message : "Could not generate QR.",
                );
              } finally {
                setBusy(false);
              }
            }}
          >
            Generate fresh QR
          </button>
          {data.image && (
            <section className="qr-card">
              <img src={data.image} width={240} alt="One-use recovery QR" />
              <p>
                One use · expires {new Date(data.expires_at!).toLocaleString()}
              </p>
            </section>
          )}
          {email && (
            <form
              onSubmit={async (event) => {
                event.preventDefault();
                setBusy(true);
                setError("");
                setMessage("");
                try {
                  await api("/attempts/" + attempt + "/recovery/email", {
                    email: address,
                  });
                  setMessage("Recovery email sent.");
                } catch (err) {
                  setError(
                    err instanceof Error
                      ? err.message
                      : "Email could not be sent.",
                  );
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label className="field">
                Email a copy
                <input
                  type="email"
                  value={address}
                  maxLength={254}
                  required
                  onChange={(e) => setAddress(e.target.value)}
                />
              </label>
              <button disabled={busy}>Send recovery email</button>
            </form>
          )}
          {error && <Notice>{error}</Notice>}
          {message && <Notice kind="success">{message}</Notice>}
        </Modal>
      )}
    </>
  );
}
