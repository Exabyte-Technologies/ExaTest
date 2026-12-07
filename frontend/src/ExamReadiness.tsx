import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Mic, ShieldCheck } from "lucide-react";
import type { Delivery } from "./types";
import { Notice } from "./Notice";
import { set, get, del } from "idb-keyval";
import { newId } from "./compatibility";

export function ExamReadiness({
  requirements: req,
  change,
}: {
  requirements: NonNullable<Delivery["requirements"]>;
  change: (ready: boolean) => void;
}) {
  const [checking, setChecking] = useState(false),
    [ready, setReady] = useState(false),
    [message, setMessage] = useState("");
  const [fallback, setFallback] = useState(false),
    current = useRef(change),
    token = useRef(0);
  current.current = change;
  const needed =
    req.microphone || req.camera || req.file_upload || req.pdf || req.coding;
  const mayFallback =
    (req.camera && !req.camera_required) ||
    (req.microphone && !req.microphone_required);
  useEffect(() => {
    setReady(!needed);
    current.current(!needed);
    setMessage("");
    token.current++;
    return () => {
      token.current++;
    };
  }, [JSON.stringify(req), fallback]);
  if (!needed) return null;
  const check = async () => {
    const version = ++token.current;
    setChecking(true);
    setReady(false);
    change(false);
    setMessage("");
    try {
      if (
        (req.file_upload || req.microphone || req.camera) &&
        (typeof File === "undefined" ||
          typeof Blob === "undefined" ||
          !crypto.subtle)
      )
        throw new Error(
          "File uploads need browser file support and a secure connection. Open the approved HTTPS test link or ask your proctor.",
        );
      if (req.file_upload || req.microphone || req.camera) {
        const key = "exatest-storage-check:" + newId();
        try {
          await set(key, new Uint8Array([42]).buffer);
          const saved = await get<ArrayBuffer>(key);
          if (!saved || new Uint8Array(saved)[0] !== 42)
            throw new Error("Storage check failed.");
        } catch {
          throw new Error(
            "Device recovery storage is unavailable. Check browser storage permissions with your proctor before starting this test.",
          );
        } finally {
          await del(key).catch(() => undefined);
        }
      }
      if (
        req.coding &&
        (typeof window.postMessage !== "function" ||
          typeof crypto.getRandomValues !== "function")
      )
        throw new Error(
          "This browser cannot load the code editor. Ask your proctor to check the SEB version.",
        );
      const microphone =
          req.microphone && (req.microphone_required || !fallback),
        camera = req.camera && (req.camera_required || !fallback);
      if (microphone || camera) {
        if (
          !navigator.mediaDevices?.getUserMedia ||
          typeof MediaRecorder === "undefined"
        )
          throw new Error(
            "Recording is unavailable. Check HTTPS and the SEB version, or use the teacher-approved upload fallback if available.",
          );
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: microphone,
          video: camera
            ? { width: { ideal: 640 }, height: { ideal: 480 } }
            : false,
        });
        try {
          const recorder = new MediaRecorder(stream);
          if (!recorder)
            throw new Error(
              "This device cannot record a supported media format.",
            );
        } finally {
          stream.getTracks().forEach((track) => track.stop());
        }
      }
      if (version !== token.current) return;
      setReady(true);
      change(true);
      setMessage(
        fallback
          ? "Device checks passed. Teacher-approved recording uploads are available."
          : "Device checks passed. Camera and microphone access has stopped until you choose to record.",
      );
    } catch (error) {
      if (version === token.current)
        setMessage(
          error instanceof Error
            ? error.message
            : "Device checks failed. Check permissions with your proctor.",
        );
    } finally {
      if (version === token.current) setChecking(false);
    }
  };
  return (
    <section className="exam-readiness">
      <header>
        <ShieldCheck size={20} />
        <h3>Check your device</h3>
      </header>
      <p>
        This test uses{" "}
        {[
          req.microphone && "microphone recording",
          req.camera && "video recording",
          req.file_upload && "file uploads",
          req.pdf && "PDF references",
          req.coding && "a coding editor",
        ]
          .filter(Boolean)
          .join(", ")}
        .
      </p>
      {mayFallback && (
        <label className="checkline">
          <input
            type="checkbox"
            checked={fallback}
            disabled={checking}
            onChange={(e) => setFallback(e.target.checked)}
          />
          Use the teacher-approved upload fallback for optional recording
          requirements
        </label>
      )}
      <button type="button" disabled={checking} onClick={check}>
        {ready ? <CheckCircle2 size={17} /> : <Mic size={17} />}
        {checking ? "Checking…" : ready ? "Check again" : "Check this device"}
      </button>
      {message && (
        <Notice kind={ready ? "success" : "warning"}>{message}</Notice>
      )}
      <small>
        SEB settings and operating-system permissions must allow the required
        devices. This check does not start your exam timer.
      </small>
    </section>
  );
}
