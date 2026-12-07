import { useEffect, useRef, useState } from "react";
import { get, set, del, keys, update } from "idb-keyval";
import { FileUp, Mic, Video, Square, X } from "lucide-react";
import { api, ApiError, sebProof } from "./api";
import { newId, blobBuffer } from "./compatibility";
import type { Question } from "./types";
import "./media-answer.css";
import { PdfViewer } from "./PdfReference";

export type ResponseAsset = {
  id: string;
  question_id: string;
  kind: string;
  name: string;
  state: string;
  received: number;
  byte_limit: number;
  next_part: number;
  duration: number | null;
  mime: string;
  url: string | null;
  playback_url: string | null;
  error: string;
};
type PendingMedia = {
  id: string;
  attemptId: string;
  questionId: string;
  kind: "file_upload" | "audio" | "video";
  name: string;
  mime: string;
  source: "upload" | "recording";
  blob: Blob;
  closed: boolean;
  sessionId?: string;
};
// Some WebKit/SEB storage implementations reject Blob/File records. Persist
// structured-clone-safe binary buffers and rebuild Blobs only at the API boundary.
type StoredMedia = Omit<PendingMedia, "blob"> & {
  chunks: ArrayBuffer[];
  blob?: Blob;
};
function restore(
  stored: StoredMedia | PendingMedia | undefined,
): PendingMedia | undefined {
  if (!stored) return;
  if (stored.blob) return stored as PendingMedia; // Earlier device copies remain readable.
  const { chunks, ...metadata } = stored as StoredMedia;
  return { ...metadata, blob: new Blob(chunks || [], { type: stored.mime }) };
}
async function readPending(
  key: IDBValidKey,
): Promise<PendingMedia | undefined> {
  return restore(await get<StoredMedia>(key));
}
async function writePending(entry: PendingMedia) {
  const { blob, ...metadata } = entry;
  await set(storageKey(entry), {
    ...metadata,
    chunks: [await blobBuffer(blob)],
  } satisfies StoredMedia);
}
type Access = {
  attemptId: string;
  deliveryId: string;
  controlRevision: number;
};
const prefix = "exatest-media:";
const jobs = new Map<string, Promise<ResponseAsset | undefined>>();
export async function pendingMedia(attemptId: string): Promise<PendingMedia[]> {
  const ids = (await keys()).filter(
    (k) => typeof k === "string" && k.startsWith(prefix + attemptId + ":"),
  );
  return (await Promise.all(ids.map((k) => readPending(k)))).filter(
    (v): v is PendingMedia => !!v,
  );
}
const storageKey = (entry: PendingMedia) =>
  prefix + entry.attemptId + ":" + entry.id;

async function sendPending(
  entry: PendingMedia,
  access: () => Access,
  progress: (saved: number, total: number) => void,
): Promise<ResponseAsset | undefined> {
  const key = storageKey(entry),
    previous = jobs.get(key);
  if (previous) {
    await previous;
    const pending = await readPending(key);
    return pending ? sendPending(pending, access, progress) : undefined;
  }
  const job = (async () => {
    let current = await readPending(key);
    if (!current) return;
    const live = access(),
      proof = await sebProof(live.deliveryId);
    let session: ResponseAsset;
    if (!current.sessionId) {
      session = await api<ResponseAsset>(
        `/attempts/${live.attemptId}/uploads`,
        {
          upload_id: current.id,
          question_id: current.questionId,
          name: current.name,
          mime: current.mime,
          source: current.source,
          size: current.source === "upload" ? current.blob.size : null,
          control_revision: live.controlRevision,
          seb: proof,
        },
      );
      await update<StoredMedia>(key, (old) => {
        if (!old) throw new Error("This retained upload was removed.");
        return { ...old, sessionId: session.id };
      });
    } else session = await api<ResponseAsset>(`/uploads/${current.sessionId}`);
    if (["failed", "cancelled"].includes(session.state))
      throw new Error(
        session.error ||
          "This upload could not be completed. Remove it and choose the file again.",
      );
    if (["ready", "processing", "validating"].includes(session.state)) {
      await del(key);
      return session;
    }
    while ((current = await readPending(key))) {
      if (session.received < current.blob.size) {
        const chunk = current.blob.slice(
            session.received,
            Math.min(session.received + 1024 * 1024, current.blob.size),
          ),
          digest = await crypto.subtle.digest(
            "SHA-256",
            await blobBuffer(chunk),
          );
        const data = new FormData();
        data.append("file", chunk, "part");
        data.append("part", String(session.next_part));
        data.append("control_revision", String(access().controlRevision));
        data.append("seb", JSON.stringify(proof));
        data.append(
          "sha256",
          Array.from(new Uint8Array(digest), (b) =>
            b.toString(16).padStart(2, "0"),
          ).join(""),
        );
        session = await api<ResponseAsset>(`/uploads/${session.id}`, data);
        progress(session.received, current.blob.size);
        continue;
      }
      if (!current.closed) return;
      session = await api<ResponseAsset>(`/uploads/${session.id}`, {
        action: "complete",
        control_revision: access().controlRevision,
        seb: proof,
      });
      if (session.state === "failed")
        throw new Error(
          session.error || "The uploaded file failed validation.",
        );
      await del(key);
      return session;
    }
  })();
  jobs.set(key, job);
  try {
    return await job;
  } finally {
    if (jobs.get(key) === job) jobs.delete(key);
  }
}

export function MediaAnswer({
  q,
  files,
  change,
  disabled,
  attemptId,
  deliveryId,
  controlRevision = 0,
  onBusy,
}: {
  q: Question;
  files: string[];
  change: (files: string[]) => void;
  disabled: boolean;
  attemptId?: string;
  deliveryId?: string;
  controlRevision?: number;
  onBusy?: (busy: boolean) => void;
}) {
  const cfg = q.config || {},
    [assets, setAssets] = useState<Record<string, ResponseAsset>>({}),
    [pending, setPending] = useState<PendingMedia[]>([]),
    [error, setError] = useState(""),
    [uploadProgress, setUploadProgress] = useState({ saved: 0, total: 0 }),
    [recording, setRecording] = useState(false),
    [elapsed, setElapsed] = useState(0),
    [localPreview, setLocalPreview] = useState(""),
    [devices, setDevices] = useState<MediaDeviceInfo[]>([]),
    [device, setDevice] = useState("");
  const [confirmRetake, setConfirmRetake] = useState(false);
  const [startingCapture, setStartingCapture] = useState(false);
  const captureStarting = useRef(false);
  const [discard, setDiscard] = useState<PendingMedia | null>(null),
    [captureWarning, setCaptureWarning] = useState("");
  const input = useRef<HTMLInputElement>(null),
    preview = useRef<HTMLVideoElement>(null),
    recorder = useRef<MediaRecorder | null>(null),
    stream = useRef<MediaStream | null>(null),
    mounted = useRef(true),
    active = useRef<PendingMedia | null>(null),
    writes = useRef<Promise<void>>(Promise.resolve()),
    timer = useRef<ReturnType<typeof setInterval> | null>(null),
    networkBusy = useRef(0);
  const live = useRef({
    files,
    change,
    disabled,
    attemptId,
    deliveryId,
    controlRevision,
    onBusy,
  });
  live.current = {
    files,
    change,
    disabled,
    attemptId,
    deliveryId,
    controlRevision,
    onBusy,
  };
  const access = (): Access => ({
    attemptId: live.current.attemptId!,
    deliveryId: live.current.deliveryId!,
    controlRevision: live.current.controlRevision,
  });
  const busy = (value: boolean) => {
    networkBusy.current += value ? 1 : -1;
    live.current.onBusy?.(networkBusy.current > 0);
  };
  const loadPending = async () => {
    try {
      if (attemptId && mounted.current)
        setPending(
          (await pendingMedia(attemptId)).filter((p) => p.questionId === q.id),
        );
    } catch {
      if (mounted.current)
        setError(
          "Device recovery storage is unavailable. Ask your proctor before recording or uploading.",
        );
    }
  };
  const bind = (asset: ResponseAsset) => {
    if (attemptId)
      window.dispatchEvent(
        new CustomEvent("exatest-asset-updated", {
          detail: { attemptId, asset },
        }),
      );
    if (mounted.current) setAssets((old) => ({ ...old, [asset.id]: asset }));
    if (live.current.disabled) return;
    const current = live.current.files,
      max = cfg.max_files || 1;
    live.current.change(
      q.type !== "file_upload" || max === 1
        ? [asset.id]
        : [...current.filter((id) => id !== asset.id), asset.id].slice(0, max),
    );
  };
  const upload = async (entry: PendingMedia, final = true) => {
    if (!attemptId || !deliveryId || live.current.disabled) return;
    if (final) busy(true);
    try {
      const result = await sendPending(entry, access, (saved, total) => {
        if (mounted.current) setUploadProgress({ saved, total });
      });
      if (result) bind(result);
      if (mounted.current) setError("");
    } catch (error) {
      if (
        error instanceof ApiError &&
        ([403, 423].includes(error.status) ||
          error.message.includes("Exam controls changed"))
      ) {
        stop();
        window.dispatchEvent(
          new CustomEvent("exatest-refresh-controls", {
            detail: { attemptId },
          }),
        );
      }
      if (mounted.current)
        setError(
          (error instanceof Error ? error.message : "Upload failed.") +
            " The device copy is retained. Resume or retry when your exam is running.",
        );
    } finally {
      if (final) busy(false);
      await loadPending();
    }
  };
  const stop = () => {
    if (recorder.current?.state !== "inactive") recorder.current?.stop();
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    if (timer.current) clearInterval(timer.current);
    timer.current = null;
    if (mounted.current) setRecording(false);
  };
  useEffect(() => {
    mounted.current = true;
    void loadPending();
    return () => {
      mounted.current = false;
      stop();
    };
  }, []);
  useEffect(() => {
    if (disabled) stop();
  }, [disabled]);
  useEffect(() => {
    if (preview.current && stream.current) {
      preview.current.srcObject = stream.current;
      void preview.current.play().catch(() => undefined);
    }
  }, [recording]);
  useEffect(
    () => () => {
      if (localPreview) URL.revokeObjectURL(localPreview);
    },
    [localPreview],
  );
  useEffect(() => {
    if (!files.length) return;
    let cancelled = false,
      timer: ReturnType<typeof setTimeout> | undefined,
      delay = 4000;
    const refresh = async () => {
      if (document.hidden || !navigator.onLine) {
        timer = setTimeout(refresh, 15000);
        return;
      }
      try {
        const records = await Promise.all(
          files.map((id) => api<ResponseAsset>(`/uploads/${id}`)),
        );
        if (cancelled) return;
        setAssets(Object.fromEntries(records.map((v) => [v.id, v])));
        if (attemptId)
          for (const asset of records)
            window.dispatchEvent(
              new CustomEvent("exatest-asset-updated", {
                detail: { attemptId, asset },
              }),
            );
        if (
          records.some((v) => ["processing", "validating"].includes(v.state))
        ) {
          timer = setTimeout(refresh, delay);
          delay = Math.min(20000, delay * 1.6);
        }
      } catch (error) {
        if (!cancelled)
          setError(
            error instanceof Error
              ? error.message
              : "Attachment details could not be loaded.",
          );
      }
    };
    void refresh();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [files.join(",")]);
  const chooseFiles = async (chosen: FileList | null) => {
    if (!chosen) return;
    setError("");
    const maximum = cfg.max_files || 1,
      available =
        q.type === "file_upload" && maximum > 1 ? maximum - files.length : 1;
    for (const file of Array.from(chosen).slice(0, available)) {
      if (
        file.size >
        (cfg.max_size_mb || (q.type === "video" ? 100 : 25)) * 1024 * 1024
      ) {
        setError("This file exceeds the question's size limit.");
        continue;
      }
      if (!attemptId) {
        setLocalPreview(URL.createObjectURL(file));
        setError(
          "Preview only. Student attachments are saved inside an active attempt.",
        );
        continue;
      }
      const entry: PendingMedia = {
        id: newId(),
        attemptId,
        questionId: q.id,
        kind: q.type as PendingMedia["kind"],
        name: file.name,
        mime: file.type,
        source: "upload",
        blob: file,
        closed: true,
      };
      try {
        await writePending(entry);
        await upload(entry);
      } catch {
        setError(
          "Device storage is unavailable. Ask your proctor before continuing; the file was not confirmed saved.",
        );
      }
    }
  };
  const startRecording = async () => {
    if (disabled || recording || captureStarting.current) return;
    captureStarting.current = true;
    setStartingCapture(true);
    setError("");
    try {
      if (
        !navigator.mediaDevices?.getUserMedia ||
        typeof MediaRecorder === "undefined"
      )
        throw new Error(
          "Recording is not supported on this device. Check permissions and the SEB capture settings, or ask your proctor.",
        );
      const video = q.type === "video",
        constraints: MediaStreamConstraints = {
          audio: !video && device ? { deviceId: { exact: device } } : true,
          video: video
            ? {
                ...(device ? { deviceId: { exact: device } } : {}),
                width: { ideal: 640 },
                height: { ideal: 480 },
                frameRate: { ideal: 24 },
              }
            : false,
        };
      stream.current = await navigator.mediaDevices.getUserMedia(constraints);
      if (live.current.disabled || !mounted.current) {
        stream.current.getTracks().forEach((t) => t.stop());
        return;
      }
      setDevices(
        (await navigator.mediaDevices.enumerateDevices()).filter(
          (d) => d.kind === (video ? "videoinput" : "audioinput"),
        ),
      );
      const candidates = video
        ? ["video/webm;codecs=vp8,opus", "video/mp4", "video/webm"]
        : ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];
      const mime =
        typeof MediaRecorder.isTypeSupported === "function"
          ? candidates.find((m) => MediaRecorder.isTypeSupported(m))
          : undefined;
      const instance = new MediaRecorder(stream.current, {
        ...(mime ? { mimeType: mime } : {}),
        audioBitsPerSecond: 64000,
        ...(video ? { videoBitsPerSecond: 600000 } : {}),
      });
      recorder.current = instance;
      const extension = instance.mimeType.includes("mp4")
        ? "mp4"
        : instance.mimeType.includes("ogg")
          ? "ogg"
          : "webm";
      const entry: PendingMedia = {
        id: newId(),
        attemptId: attemptId || "preview",
        questionId: q.id,
        kind: video ? "video" : "audio",
        name: "response." + extension,
        mime: instance.mimeType,
        source: "recording",
        blob: new Blob([], { type: instance.mimeType }),
        closed: false,
      };
      active.current = entry;
      if (attemptId && deliveryId) {
        await writePending(entry);
        await sendPending(entry, access, () => undefined);
        active.current = (await readPending(storageKey(entry))) || entry;
      }
      instance.ondataavailable = (event) => {
        if (!event.data.size) return;
        writes.current = writes.current
          .then(async () => {
            let next: PendingMedia | undefined;
            const bytes = await blobBuffer(event.data);
            const append = (
              stored: StoredMedia | undefined,
            ): StoredMedia | undefined => {
              if (!stored) return;
              const size =
                stored.chunks.reduce((n, chunk) => n + chunk.byteLength, 0) +
                bytes.byteLength;
              if (
                size >
                (cfg.max_size_mb || (video ? 100 : 25)) * 1024 * 1024
              ) {
                if (mounted.current)
                  setCaptureWarning(
                    "The size limit stopped this recording. Only the saved prefix is retained; review it or record a shorter replacement.",
                  );
                stop();
                return stored;
              }
              const updated = { ...stored, chunks: [...stored.chunks, bytes] };
              next = restore(updated);
              return updated;
            };
            if (attemptId)
              await update<StoredMedia | undefined>(storageKey(entry), append);
            else {
              const current = active.current || entry;
              const blob = new Blob([current.blob, bytes], {
                type: entry.mime,
              });
              if (
                blob.size <=
                (cfg.max_size_mb || (video ? 100 : 25)) * 1024 * 1024
              )
                next = { ...current, blob };
              else {
                setCaptureWarning(
                  "The preview recording reached its size limit.",
                );
                stop();
              }
            }
            if (next) {
              active.current = next;
              if (attemptId) void upload(next, false);
            }
          })
          .catch(() => {
            if (mounted.current)
              setError(
                "The recording could not be saved to device storage. Stop and ask the proctor.",
              );
            stop();
          });
      };
      instance.onstop = () => {
        writes.current = writes.current
          .then(async () => {
            let next: PendingMedia | undefined;
            if (attemptId) {
              await update<StoredMedia | undefined>(
                storageKey(entry),
                (stored) => (stored ? { ...stored, closed: true } : undefined),
              );
              next = await readPending(storageKey(entry));
            } else if (active.current)
              next = { ...active.current, closed: true };
            if (!next) return;
            active.current = next;
            if (attemptId) await upload(next);
            else if (mounted.current)
              setLocalPreview(URL.createObjectURL(next.blob));
          })
          .catch(() => {
            if (mounted.current)
              setError(
                "The final recording could not be stored. Your earlier saved device copy is retained; ask your proctor.",
              );
          });
      };
      instance.onerror = () => {
        if (mounted.current)
          setError(
            "Recording was interrupted. Your saved device copy is retained.",
          );
        stop();
      };
      setElapsed(0);
      setRecording(true);
      const began = performance.now();
      if (live.current.disabled || !mounted.current)
        throw new Error("Recording was cancelled before capture started.");
      instance.start(3000);
      timer.current = setInterval(() => {
        const seconds = Math.floor((performance.now() - began) / 1000);
        if (mounted.current) setElapsed(seconds);
        if (seconds >= (cfg.max_seconds || 300)) stop();
      }, 200);
    } catch (error) {
      stop();
      const empty = active.current;
      if (attemptId && deliveryId && empty && !empty.blob.size) {
        await api(
          `/uploads/${empty.sessionId || empty.id}`,
          {
            control_revision: live.current.controlRevision,
            seb: await sebProof(deliveryId),
          },
          "DELETE",
        ).catch(() => undefined);
        await del(storageKey(empty)).catch(() => undefined);
        active.current = null;
        await loadPending();
      }
      setError(
        error instanceof Error
          ? error.message
          : "Camera or microphone access could not be started.",
      );
    } finally {
      captureStarting.current = false;
      if (mounted.current) setStartingCapture(false);
    }
  };
  return (
    <section className="media-answer">
      <header>
        <strong>
          {q.type === "file_upload"
            ? "Your files"
            : q.type === "video"
              ? "Video response"
              : "Audio response"}
        </strong>
        <small>
          {q.type !== "file_upload" && `${cfg.max_seconds || 300} seconds · `}
          {cfg.max_size_mb || (q.type === "video" ? 100 : 25)} MB maximum
        </small>
      </header>
      {!disabled && q.type !== "file_upload" && (
        <div className="recording-controls">
          {devices.length > 1 && (
            <label>
              {q.type === "video" ? "Camera" : "Microphone"}
              <select
                value={device}
                disabled={recording}
                onChange={(e) => setDevice(e.target.value)}
              >
                <option value="">Default device</option>
                {devices.map((d) => (
                  <option key={d.deviceId} value={d.deviceId}>
                    {d.label || "Device"}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button
            type="button"
            className={recording ? "danger" : "primary"}
            disabled={startingCapture}
            onClick={() =>
              recording
                ? stop()
                : files.length
                  ? setConfirmRetake(true)
                  : void startRecording()
            }
          >
            {recording ? (
              <Square size={16} />
            ) : q.type === "video" ? (
              <Video size={18} />
            ) : (
              <Mic size={18} />
            )}
            {startingCapture
              ? "Starting…"
              : recording
                ? "Stop recording"
                : files.length
                  ? "Record a replacement"
                  : "Start recording"}
          </button>
          {recording && (
            <span role="status" className="recording-indicator">
              ● Recording {Math.floor(elapsed / 60)}:
              {String(elapsed % 60).padStart(2, "0")}
            </span>
          )}
        </div>
      )}
      {recording && q.type === "video" && (
        <video
          ref={preview}
          autoPlay
          playsInline
          muted
          className="recording-preview"
        />
      )}
      {!disabled && (q.type === "file_upload" || cfg.allow_upload) && (
        <>
          <input
            type="file"
            ref={input}
            hidden
            multiple={q.type === "file_upload" && (cfg.max_files || 1) > 1}
            accept={
              q.type === "file_upload"
                ? cfg.accepted_types?.map((t) => "." + t).join(",")
                : q.type + "/*"
            }
            onChange={(e) => {
              const selected = e.target.files;
              void chooseFiles(selected);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            disabled={
              startingCapture ||
              recording ||
              (q.type === "file_upload" &&
                (cfg.max_files || 1) > 1 &&
                files.length >= (cfg.max_files || 1))
            }
            onClick={() => input.current?.click()}
          >
            <FileUp size={17} />
            {q.type === "file_upload"
              ? "Choose files"
              : "Upload a recording instead"}
          </button>
        </>
      )}
      {uploadProgress.total > 0 &&
        uploadProgress.saved < uploadProgress.total && (
          <div className="upload-progress" role="status">
            <progress value={uploadProgress.saved} max={uploadProgress.total} />
            {Math.round((uploadProgress.saved / uploadProgress.total) * 100)}%
            uploaded
          </div>
        )}
      {files.map((id) => {
        const asset = assets[id];
        return (
          <article className="response-attachment" data-asset-id={id} key={id}>
            <FileUp size={19} />
            <div>
              <strong>{asset?.name || "Loading attachment…"}</strong>
              <small>
                {asset?.state === "ready"
                  ? "Saved and validated"
                  : asset?.state || "Loading"}
                {asset?.duration
                  ? ` · ${Math.round(asset.duration)} seconds`
                  : ""}
              </small>
              {asset?.error && <p role="alert">{asset.error}</p>}
              {asset?.playback_url &&
                (q.type === "video" ? (
                  <video controls playsInline src={asset.playback_url} />
                ) : (
                  <audio controls src={asset.playback_url} />
                ))}
              {asset?.url &&
                asset.state === "ready" &&
                asset.mime.startsWith("image/") && (
                  <img
                    className="response-image-preview"
                    src={asset.url}
                    alt={asset.name}
                  />
                )}
              {asset?.url &&
                asset.state === "ready" &&
                asset.mime === "application/pdf" && (
                  <PdfViewer url={asset.url} />
                )}
              {asset?.url &&
                asset.state === "ready" &&
                !asset.mime.startsWith("image/") &&
                asset.mime !== "application/pdf" &&
                q.type === "file_upload" && (
                  <a href={asset.url} target="_blank" rel="noreferrer">
                    View saved file
                  </a>
                )}
            </div>
            {!disabled && (
              <button
                type="button"
                className="icon"
                aria-label="Remove attachment"
                onClick={() => change(files.filter((v) => v !== id))}
              >
                <X size={16} />
              </button>
            )}
          </article>
        );
      })}
      {pending
        .filter((p) => p.closed || p.id !== active.current?.id)
        .map((p) => (
          <div key={p.id} className="pending-attachment">
            <span>Device copy retained: {p.name}</span>
            {!disabled && (
              <div className="button-row">
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      if (!p.closed)
                        await update<StoredMedia | undefined>(
                          storageKey(p),
                          (stored) =>
                            stored ? { ...stored, closed: true } : undefined,
                        );
                      const retained = await readPending(storageKey(p));
                      if (retained) void upload(retained);
                    } catch {
                      setError(
                        "The retained device copy could not be read. Ask your proctor before continuing.",
                      );
                    }
                  }}
                >
                  Resume upload
                </button>
                <button type="button" onClick={() => setDiscard(p)}>
                  Discard device copy
                </button>
              </div>
            )}
          </div>
        ))}
      {localPreview &&
        (q.type === "video" ? (
          <video controls playsInline src={localPreview} />
        ) : q.type === "audio" ? (
          <audio controls src={localPreview} />
        ) : (
          <a href={localPreview} target="_blank" rel="noreferrer">
            Preview selected file
          </a>
        ))}
      {captureWarning && (
        <p role="alert" className="error">
          {captureWarning}
        </p>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {discard && (
        <div className="dialog-backdrop">
          <section
            className="dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="discard-media-title"
          >
            <h3 id="discard-media-title">Discard retained upload?</h3>
            <p>
              This removes the device copy and cancels any unfinished server
              upload. Your previously submitted response stays saved.
            </p>
            <div className="button-row">
              <button type="button" onClick={() => setDiscard(null)}>
                Keep copy
              </button>
              <button
                type="button"
                className="danger"
                onClick={async () => {
                  busy(true);
                  try {
                    await jobs.get(storageKey(discard))?.catch(() => undefined);
                    const current = await readPending(storageKey(discard));
                    if (current?.sessionId) {
                      const asset = await api<ResponseAsset>(
                        `/uploads/${current.sessionId}`,
                      );
                      if (asset.state === "uploading")
                        await api(
                          `/uploads/${asset.id}`,
                          {
                            control_revision: live.current.controlRevision,
                            seb: await sebProof(deliveryId!),
                          },
                          "DELETE",
                        );
                    }
                    await del(storageKey(discard));
                    await loadPending();
                    setDiscard(null);
                  } catch (e) {
                    setError(
                      e instanceof Error
                        ? e.message
                        : "The upload could not be cancelled. Your device copy was kept.",
                    );
                  } finally {
                    busy(false);
                  }
                }}
              >
                Discard upload
              </button>
            </div>
          </section>
        </div>
      )}
      {confirmRetake && (
        <div className="dialog-backdrop">
          <section
            className="dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="retake-recording-title"
          >
            <h3 id="retake-recording-title">Record a replacement?</h3>
            <p>
              Your current response stays saved until the new recording has
              uploaded.
            </p>
            <div className="button-row">
              <button type="button" onClick={() => setConfirmRetake(false)}>
                Keep current recording
              </button>
              <button
                type="button"
                onClick={() => {
                  setConfirmRetake(false);
                  void startRecording();
                }}
              >
                Record replacement
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
