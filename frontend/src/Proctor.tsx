import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { newId } from "./compatibility";
import type { Delivery, LiveAttempt, ProctorMessage } from "./types";

type LiveStudent = {
  id: string;
  first_name: string;
  last_name: string;
  live_state: LiveAttempt["live_state"];
  last_contact: string | null;
  hand_raised_at: string | null;
  individually_paused: boolean;
  blocked: boolean;
};
type Monitor = {
  closed: boolean;
  class_paused: boolean;
  unified_started_at: string | null;
  server_time: string;
  attempts: LiveStudent[];
  announcements: ProctorMessage[];
  conversation: ProctorMessage[];
  conversation_attempt: string | null;
};

const labels = {
  waiting: "Waiting", running: "Working", paused: "Paused",
  submitted: "Submitted", not_started: "Did not start",
};

function MessageList({ messages }: { messages: ProctorMessage[] }) {
  if (!messages.length) return null;
  return (
    <ul className="proctor-messages" role="log" aria-label="Proctor messages">
      {messages.map((message) => (
        <li key={message.id}>
          <strong>{message.kind === "announce" ? "Class announcement" :
            message.kind === "teacher_message" ? "Proctor" : "Student"}</strong>
          <p>{message.text}</p>
        </li>
      ))}
    </ul>
  );
}

function MessageForm({ label, send }: {
  label: string;
  send: (body: { text: string; request_id: string }) => Promise<void>;
}) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<{ text: string; request_id: string } | null>(null);
  return (
    <form onSubmit={async (event) => {
      event.preventDefault();
      if (busy || !value.trim()) return;
      setBusy(true);
      setError("");
      const text = value.trim();
      if (pending.current?.text !== text) pending.current = { text, request_id: newId() };
      try {
        await send(pending.current);
        pending.current = null;
        setValue("");
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not send message.");
      } finally {
        setBusy(false);
      }
    }}>
      <label className="field">
        {label}
        <textarea rows={2} maxLength={1000} value={value} disabled={busy}
          onChange={(event) => setValue(event.target.value)} required />
      </label>
      <button disabled={busy || !value.trim()}>Send</button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

export function TeacherProctor({ delivery, onChange }: {
  delivery: Delivery;
  onChange: () => Promise<void>;
}) {
  const [data, setData] = useState<Monitor | null>(null);
  const [studentId, setStudentId] = useState("");
  const [minutes, setMinutes] = useState(5);
  const [busy, setBusy] = useState(false);
  const [pollError, setPollError] = useState("");
  const [actionError, setActionError] = useState("");
  const path = "/deliveries/" + delivery.id + "/proctor";
  const flight = useRef<AbortController | null>(null);
  const pendingExtension = useRef<{ minutes: number; request_id: string } | null>(null);
  const chosenStudent = useRef(studentId);
  chosenStudent.current = studentId;

  const refresh = useCallback(async () => {
    if (flight.current) return;
    const controller = new AbortController();
    flight.current = controller;
    const timeout = window.setTimeout(() => controller.abort(), 4500);
    const selected = chosenStudent.current;
    try {
      const suffix = selected ? "?attempt=" + encodeURIComponent(selected) : "";
      const next = await api<Monitor>(path + suffix, undefined, undefined, controller.signal);
      if (!controller.signal.aborted) {
        setData(next);
        setPollError("");
      }
    } catch (err) {
      if (flight.current === controller)
        setPollError(controller.signal.aborted ? "Trying to reconnect." :
          err instanceof Error ? err.message : "Trying to reconnect.");
    } finally {
      window.clearTimeout(timeout);
      if (flight.current === controller) flight.current = null;
    }
  }, [path]);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 2000);
    return () => {
      window.clearInterval(timer);
      flight.current?.abort();
      flight.current = null;
    };
  }, [refresh]);
  useEffect(() => { void refresh(); }, [studentId, refresh]);

  async function command(action: string, body: Record<string, unknown> = {}) {
    if (busy) throw new Error("Another proctor action is still in progress.");
    setBusy(true);
    setActionError("");
    try {
      await api(path, { request_id: newId(), ...body, action });
      if (action === "extend_class") pendingExtension.current = null;
      flight.current?.abort();
      flight.current = null;
      await refresh();
      if (["start", "close_entry", "open_entry"].includes(action)) void onChange();
    } catch (err) {
      const message = err instanceof Error ? err.message : "Could not update the exam.";
      setActionError(message);
      throw err;
    } finally {
      setBusy(false);
    }
  }

  const act = (action: string, body?: Record<string, unknown>) =>
    void command(action, body).catch(() => {});
  const students = data?.attempts || [];
  const active = students.filter((student) =>
    ["waiting", "running", "paused"].includes(student.live_state));
  const selected = active.find((student) => student.id === studentId);
  const hands = active.filter((student) => student.hand_raised_at).sort((a, b) =>
    a.hand_raised_at!.localeCompare(b.hand_raised_at!));
  const canStart = delivery.start_mode === "unified" && !data?.unified_started_at;
  return (
    <section className="proctor-panel" aria-label="Live proctor controls">
      <h2>Live proctor controls</h2>
      {pollError && <p role="status">Live updates interrupted. {pollError}</p>}
      {actionError && <p role="alert">{actionError}</p>}
      <div className="proctor-counts" aria-label="Class progress">
        {(["waiting", "running", "paused", "submitted"] as const).map((state) => (
          <span key={state}>{labels[state]} <strong>{students.filter((s) => s.live_state === state).length}</strong></span>
        ))}
      </div>
      <div className="actions">
        <button disabled={busy || !data || !!pollError} onClick={() => act(data?.closed ? "open_entry" : "close_entry")}>
          {data?.closed ? "Reopen entry" : "Close entry"}
        </button>
        {canStart ? (
          <button className="primary" disabled={busy || !data || !delivery.ready || !!pollError}
            onClick={() => act("start")}>Start exam and close entry</button>
        ) : (
          <button disabled={busy || !data || !!pollError} onClick={() => act(data?.class_paused ? "resume_class" : "pause_class")}>
            {data?.class_paused ? "Resume exam" : "Pause exam"}
          </button>
        )}
      </div>
      <form className="proctor-extension" onSubmit={(event) => {
        event.preventDefault();
        if (pendingExtension.current?.minutes !== minutes)
          pendingExtension.current = { minutes, request_id: newId() };
        act("extend_class", pendingExtension.current);
      }}>
        <label>Extra minutes <input type="number" min={1} max={1440} step={1}
          value={minutes || ""} onChange={(event) => setMinutes(Number(event.target.value))} required /></label>
        <button disabled={busy || !active.some((s) => s.live_state !== "waiting")}>Give class extra time</button>
      </form>
      <div className="proctor-columns">
        <div>
          <h3>Class announcements</h3>
          <MessageList messages={data?.announcements || []} />
          <MessageForm label="Message for the class" send={(body) => command("announce", body)} />
        </div>
        <div>
          <h3>Student assistance</h3>
          {hands.length > 0 && <ul className="proctor-hands" aria-label="Raised hands">
            {hands.map((student) => <li key={student.id}>
              <button onClick={() => setStudentId(student.id)}>{student.first_name} {student.last_name}</button>
            </li>)}
          </ul>}
          <label className="field">Student
            <select value={selected?.id || ""} onChange={(event) => setStudentId(event.target.value)}>
              <option value="">Choose a student</option>
              {active.map((student) => <option key={student.id} value={student.id}>
                {student.first_name} {student.last_name} · {labels[student.live_state]}
              </option>)}
            </select>
          </label>
          {selected && <>
            <p>
              {selected.blocked ? "SEB blocked" : labels[selected.live_state]} ·{" "}
              {selected.last_contact && data &&
                Date.parse(data.server_time) - Date.parse(selected.last_contact) < 15000
                ? "Connected recently" : "No recent contact"}
              {selected.last_contact && <small>Last contact {new Date(selected.last_contact).toLocaleTimeString()}</small>}
            </p>
            <div className="actions">
              {selected.live_state !== "waiting" && (
                <button disabled={busy || !!pollError} onClick={() => act(
                  selected.individually_paused ? "resume_student" : "pause_student", { attempt_id: selected.id }
                )}>{selected.individually_paused ? "Resume student" : "Pause student"}</button>
              )}
              {selected.hand_raised_at && <button disabled={busy} onClick={() => act("resolve_hand", { attempt_id: selected.id })}>Resolve hand request</button>}
            </div>
            <MessageList messages={data?.conversation_attempt === selected.id ? data.conversation : []} />
            <MessageForm key={selected.id} label="Private reply" send={(body) =>
              command("teacher_message", { ...body, attempt_id: selected.id })} />
          </>}
        </div>
      </div>
    </section>
  );
}

export function StudentAssistance({ live, send }: {
  live: Pick<LiveAttempt, "hand_raised_at" | "messages">;
  send: (body: Record<string, unknown>) => Promise<void>;
}) {
  const [changing, setChanging] = useState(false);
  const [error, setError] = useState("");
  return (
    <section className="student-assistance" aria-label="Proctor assistance">
      <MessageList messages={live.messages || []} />
      <details>
        <summary>Ask the proctor for help{live.hand_raised_at ? " · Hand raised" : ""}</summary>
        <button type="button" disabled={changing} onClick={async () => {
          setChanging(true);
          setError("");
          try {
            await send({ action: "hand", raised: !live.hand_raised_at });
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not update your request.");
          } finally {
            setChanging(false);
          }
        }}>{live.hand_raised_at ? "Lower hand" : "Raise hand"}</button>
        {error && <p role="alert">{error}</p>}
        <MessageForm label="Private message to the proctor" send={(body) => send({ ...body, action: "message" })} />
      </details>
    </section>
  );
}
