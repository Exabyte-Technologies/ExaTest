import { can } from "./access";
import { BusyOverlay } from "./BusyOverlay";
import { Users, Search } from "lucide-react";
import { ChatHistory, type ChatPage } from "./Chat";
import { createRefreshLoop, mergeMessages } from "./adaptive";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { newId } from "./compatibility";
import type { Delivery, LiveAttempt, ProctorMessage } from "./types";

export type LiveStudent = {
  id: string;
  first_name: string;
  last_name: string;
  username: string;
  started_at: string;
  last_seen: string;
  answered_count: number;
  battery_level?: number | null;
  battery_charging?: boolean | null;
  battery_seen_at?: string | null;
  control_revision?: number;
  timing_mode?: string;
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
  announcements: ChatPage;
  conversation: ChatPage;
  allow_early_submission: boolean;
  conversation_attempt: string | null;
};

const labels = {
  waiting: "Waiting",
  running: "Working",
  paused: "Paused",
  submitted: "Submitted",
  not_started: "Did not start",
  saving: "Saving",
  saved: "Saved for later",
};

function MessageForm({
  label,
  send,
}: {
  label: string;
  send: (body: { text: string; request_id: string }) => Promise<void>;
}) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<{ text: string; request_id: string } | null>(null);
  return (
    <form
      className="chat-composer"
      onSubmit={async (event) => {
        event.preventDefault();
        if (busy || !value.trim()) return;
        setBusy(true);
        setError("");
        const text = value.trim();
        if (pending.current?.text !== text)
          pending.current = { text, request_id: newId() };
        try {
          await send(pending.current);
          pending.current = null;
          setValue("");
        } catch (err) {
          setError(
            err instanceof Error ? err.message : "Could not send message.",
          );
        } finally {
          setBusy(false);
        }
      }}
    >
      <label className="field">
        {label}
        <textarea
          rows={2}
          maxLength={1000}
          value={value}
          disabled={busy}
          onChange={(event) => setValue(event.target.value)}
          required
        />
      </label>
      <button disabled={busy || !value.trim()}>Send</button>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

export function TeacherProctor({
  delivery,
  onChange,
  onProgress,
}: {
  delivery: Delivery;
  onChange: () => Promise<void>;
  onProgress: (attempts: LiveStudent[]) => void;
}) {
  const [data, setData] = useState<Monitor | null>(null);
  const [studentId, setStudentId] = useState("");
  const [search, setSearch] = useState("");
  const [studentMode, setStudentMode] = useState<"choose" | "search">("choose");
  const [announcements, setAnnouncements] = useState<ProctorMessage[]>([]);
  const [conversation, setConversation] = useState<ProctorMessage[]>([]);
  const [announcementOlder, setAnnouncementOlder] = useState<number | null>(
    null,
  );
  const [conversationOlder, setConversationOlder] = useState<number | null>(
    null,
  );
  const rosterSignature = useRef<string | undefined>(undefined);
  const selectedBefore = useRef(studentId);
  const loopRef = useRef<ReturnType<typeof createRefreshLoop> | null>(null);
  const announcementCursor = useRef<number | undefined>(undefined);
  const conversationCursor = useRef<number | undefined>(undefined);
  const announcementRef = useRef<ProctorMessage[]>([]);
  const conversationRef = useRef<ProctorMessage[]>([]);
  const [recovery, setRecovery] = useState<{
    recovery_code?: string;
    image?: string;
    url?: string;
  } | null>(null);
  const [minutes, setMinutes] = useState(5);
  const [busy, setBusy] = useState(false);
  const [pollError, setPollError] = useState("");
  const [actionError, setActionError] = useState("");
  const path = "/deliveries/" + delivery.id + "/proctor";
  const flight = useRef<AbortController | null>(null);
  const pendingExtension = useRef<{
    minutes: number;
    request_id: string;
  } | null>(null);
  const chosenStudent = useRef(studentId);
  chosenStudent.current = studentId;

  const refresh = useCallback(async () => {
    if (flight.current) return;
    const controller = new AbortController();
    flight.current = controller;
    const timeout = window.setTimeout(() => controller.abort(), 4500);
    const selected = chosenStudent.current;
    try {
      const query = new URLSearchParams({
        ...(announcementCursor.current === undefined
          ? {}
          : { announcements_after: String(announcementCursor.current) }),
        ...(conversationCursor.current === undefined
          ? {}
          : { conversation_after: String(conversationCursor.current) }),
      });
      if (selected) query.set("attempt", selected);
      const suffix = "?" + query.toString();
      const next = await api<Monitor>(
        path + suffix,
        undefined,
        undefined,
        controller.signal,
      );
      if (!controller.signal.aborted) {
        setData(next);
        onProgress(next.attempts);
        const signature = JSON.stringify([
          next.closed,
          next.unified_started_at,
          next.allow_early_submission,
          next.attempts.map((a) => [a.id, a.live_state, a.blocked]),
        ]);
        if (
          rosterSignature.current !== undefined &&
          rosterSignature.current !== signature
        )
          void onChange().catch(() => {});
        rosterSignature.current = signature;
        if (announcementCursor.current === undefined)
          setAnnouncementOlder(next.announcements.older_before);
        if (conversationCursor.current === undefined)
          setConversationOlder(next.conversation.older_before);
        announcementCursor.current = next.announcements.cursor;
        announcementRef.current = mergeMessages(
          announcementRef.current,
          next.announcements.items,
        );
        setAnnouncements(announcementRef.current);
        if (chosenStudent.current === selected) {
          conversationCursor.current = next.conversation.cursor;
          conversationRef.current = mergeMessages(
            conversationRef.current,
            next.conversation.items,
          );
          setConversation(conversationRef.current);
        }
        setPollError("");
      }
    } catch (err) {
      if (flight.current === controller)
        setPollError(
          controller.signal.aborted
            ? "Trying to reconnect."
            : err instanceof Error
              ? err.message
              : "Trying to reconnect.",
        );
      throw err;
    } finally {
      window.clearTimeout(timeout);
      if (flight.current === controller) flight.current = null;
    }
  }, [path, onChange, onProgress]);

  useEffect(() => {
    const loop = createRefreshLoop({
      run: refresh,
      interval: () => 10000,
      active: () => !document.hidden && navigator.onLine,
    });
    loopRef.current = loop;
    const wake = () => loop.wake();
    loop.wake();
    window.addEventListener("online", wake);
    document.addEventListener("visibilitychange", wake);
    return () => {
      loop.stop();
      window.removeEventListener("online", wake);
      document.removeEventListener("visibilitychange", wake);
      flight.current?.abort();
      flight.current = null;
    };
  }, [refresh]);
  useEffect(() => {
    if (selectedBefore.current === studentId) return;
    selectedBefore.current = studentId;
    conversationRef.current = [];
    conversationCursor.current = undefined;
    setConversation([]);
    setConversationOlder(null);
    setRecovery(null);
    flight.current?.abort();
    flight.current = null;
    void refresh()
      .catch(() => {})
      .finally(() => loopRef.current?.postpone());
  }, [studentId, refresh]);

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
      loopRef.current?.postpone();
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Could not update the exam.";
      setActionError(message);
      throw err;
    } finally {
      setBusy(false);
    }
  }

  async function older(channel: "announcements" | "conversation") {
    const history =
      channel === "announcements"
        ? announcementRef.current
        : conversationRef.current;
    if (!history.length) return;
    const selectedId = chosenStudent.current;
    const query = new URLSearchParams({
      [channel + "_before"]: String(Math.min(...history.map((m) => m.id))),
    });
    if (selectedId) query.set("attempt", selectedId);
    const result = await api<Monitor>(path + "?" + query);
    if (channel === "announcements") {
      announcementRef.current = mergeMessages(
        announcementRef.current,
        result.announcements.items,
      );
      setAnnouncements(announcementRef.current);
      setAnnouncementOlder(result.announcements.older_before);
    } else if (chosenStudent.current === selectedId) {
      conversationRef.current = mergeMessages(
        conversationRef.current,
        result.conversation.items,
      );
      setConversation(conversationRef.current);
      setConversationOlder(result.conversation.older_before);
    }
    loopRef.current?.postpone();
  }

  const act = (action: string, body?: Record<string, unknown>) =>
    void command(action, body).catch(() => {});
  const students = data?.attempts || [];
  const active = students.filter((student) =>
    ["waiting", "running", "paused"].includes(student.live_state),
  );
  const filtered = students.filter(
    (student) =>
      student.id === studentId ||
      [student.first_name, student.last_name, student.username]
        .join(" ")
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  const selected = students.find((student) => student.id === studentId);
  const hands = active
    .filter((student) => student.hand_raised_at)
    .sort((a, b) => a.hand_raised_at!.localeCompare(b.hand_raised_at!));
  const canStart =
    delivery.start_mode === "unified" && !data?.unified_started_at;
  return (
    <section className="proctor-panel" aria-label="Live proctor controls">
      <h2>Live proctor controls</h2>
      {pollError && (
        <p className="notice warning" role="status">
          Live updates interrupted. {pollError}
        </p>
      )}
      {actionError && (
        <p className="notice error" role="alert">
          {actionError}
        </p>
      )}
      {busy && <BusyOverlay label="Updating exam controls…" />}
      <div className="proctor-counts" aria-label="Class progress">
        {(
          [
            "waiting",
            "running",
            "paused",
            "saving",
            "saved",
            "submitted",
          ] as const
        ).map((state) => (
          <span key={state}>
            {labels[state]}{" "}
            <strong>
              {students.filter((s) => s.live_state === state).length}
            </strong>
          </span>
        ))}
      </div>
      <div className="proctor-control-groups">
        <section aria-label="Admission controls">
          <h3>Admission</h3>
          <div className="uniform-actions">
            <button
              hidden={
                !can(delivery, data?.closed ? "open_entry" : "close_entry")
              }
              className={data?.closed ? "positive" : "danger"}
              disabled={busy || !data || !!pollError}
              onClick={() => act(data?.closed ? "open_entry" : "close_entry")}
            >
              {data?.closed ? "Reopen entry" : "Close entry"}
            </button>
          </div>
          <p className="muted">
            Entry controls do not interrupt students already testing.
          </p>
        </section>
        <section aria-label="Exam controls">
          <h3>Exam controls</h3>
          <div className="uniform-actions">
            {canStart ? (
              <button
                className="positive"
                hidden={!can(delivery, "start_exam")}
                disabled={busy || !data || !delivery.ready || !!pollError}
                onClick={() => act("start")}
              >
                Start exam and close entry
              </button>
            ) : (
              <button
                hidden={!can(delivery, "pause_class")}
                className={data?.class_paused ? "positive" : "warning-button"}
                disabled={busy || !data || !!pollError}
                onClick={() =>
                  act(data?.class_paused ? "resume_class" : "pause_class")
                }
              >
                {data?.class_paused ? "Resume exam" : "Pause exam"}
              </button>
            )}
          </div>
          <label
            className="checkline"
            hidden={!can(delivery, "submission_policy")}
          >
            <input
              type="checkbox"
              checked={
                delivery.timing_mode === "untimed" ||
                (data?.allow_early_submission ?? true)
              }
              disabled={busy || !data || delivery.timing_mode === "untimed"}
              onChange={(event) =>
                act("submission_policy", { allowed: event.target.checked })
              }
            />
            Allow early submission
          </label>
        </section>
        <section aria-label="Class timing controls">
          <h3>Timing</h3>
          <form
            className="proctor-extension"
            hidden={!can(delivery, "add_time")}
            onSubmit={(event) => {
              event.preventDefault();
              if (pendingExtension.current?.minutes !== minutes)
                pendingExtension.current = { minutes, request_id: newId() };
              act("extend_class", pendingExtension.current);
            }}
          >
            <label className="field">
              Extra minutes
              <input
                type="number"
                min={1}
                max={1440}
                step={1}
                value={minutes || ""}
                onChange={(event) => setMinutes(Number(event.target.value))}
                required
              />
            </label>
            <button
              disabled={
                busy ||
                !active.some(
                  (student) =>
                    student.live_state !== "waiting" &&
                    student.timing_mode !== "untimed",
                )
              }
            >
              Give class extra time
            </button>
          </form>
        </section>
      </div>
      <div className="proctor-columns">
        <div>
          <h3>Class announcements</h3>
          <ChatHistory
            messages={announcements}
            self="teacher"
            older={
              announcementOlder !== null
                ? () => older("announcements")
                : undefined
            }
            remove={
              can(delivery, "delete_announcement")
                ? (message_id) => act("delete_announcement", { message_id })
                : undefined
            }
          />
          {can(delivery, "announce") && (
            <MessageForm
              label="Message for the class"
              send={(body) => command("announce", body)}
            />
          )}
        </div>
        <div hidden={!can(delivery, "assist_students")}>
          <h3>Student assistance</h3>
          {hands.length > 0 && (
            <ul className="proctor-hands" aria-label="Raised hands">
              {hands.map((student) => (
                <li key={student.id}>
                  <button onClick={() => setStudentId(student.id)}>
                    {student.first_name} {student.last_name}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="student-switcher">
            <button
              type="button"
              className={
                studentMode === "choose" ? "mode-active" : "icon-plain"
              }
              aria-label="Choose a student"
              onClick={() => setStudentMode("choose")}
            >
              <Users size={18} />
            </button>
            {studentMode === "choose" ? (
              <label className="field">
                <span className="sr-only">Student</span>
                <select
                  aria-label="Student"
                  value={selected?.id || ""}
                  onChange={(e) => setStudentId(e.target.value)}
                >
                  <option value="">Choose a student</option>
                  {students.map((student) => (
                    <option key={student.id} value={student.id}>
                      {student.first_name} {student.last_name} ·{" "}
                      {student.username || "Name entry"} ·{" "}
                      {labels[student.live_state]} ·{" "}
                      {new Date(student.started_at).toLocaleTimeString()}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <div className="student-search">
                <input
                  type="search"
                  autoFocus
                  aria-label="Search students for assistance"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search names or usernames"
                />
                <div
                  className="student-search-results"
                  role="listbox"
                  aria-label="Matching students"
                >
                  {filtered.map((student) => (
                    <button
                      type="button"
                      role="option"
                      aria-selected={studentId === student.id}
                      key={student.id}
                      onClick={() => {
                        setStudentId(student.id);
                        setStudentMode("choose");
                      }}
                    >
                      {student.first_name} {student.last_name}
                      <small>
                        {student.username || "Name entry"} ·{" "}
                        {labels[student.live_state]} ·{" "}
                        {new Date(student.started_at).toLocaleTimeString()}
                      </small>
                    </button>
                  ))}
                  {!filtered.length && <p>No matching students.</p>}
                </div>
              </div>
            )}
            <button
              type="button"
              className="icon-plain"
              aria-label="Search students"
              onClick={() => setStudentMode("search")}
            >
              <Search size={18} />
            </button>
          </div>
          {selected && (
            <>
              <p>
                {selected.blocked ? "SEB blocked" : labels[selected.live_state]}{" "}
                ·{" "}
                {selected.last_contact &&
                data &&
                Date.parse(data.server_time) -
                  Date.parse(selected.last_contact) <
                  15000
                  ? "Connected recently"
                  : "No recent contact"}
                {selected.last_contact && (
                  <small>
                    Last contact{" "}
                    {new Date(selected.last_contact).toLocaleTimeString()}
                  </small>
                )}
              </p>
              <div className="actions">
                {["running", "paused"].includes(selected.live_state) && (
                  <button
                    disabled={busy || !!pollError}
                    onClick={() =>
                      act(
                        selected.individually_paused
                          ? "resume_student"
                          : "pause_student",
                        { attempt_id: selected.id },
                      )
                    }
                  >
                    {selected.individually_paused
                      ? "Resume student"
                      : "Pause student"}
                  </button>
                )}
                {selected.hand_raised_at && (
                  <button
                    disabled={busy}
                    onClick={() =>
                      act("resolve_hand", { attempt_id: selected.id })
                    }
                  >
                    Resolve hand request
                  </button>
                )}
              </div>
              <div className="actions">
                {(["code", "qr"] as const).map((action) => (
                  <button
                    key={action}
                    type="button"
                    onClick={async () => {
                      try {
                        const result = await api<{
                          recovery_code?: string;
                          image?: string;
                          url?: string;
                        }>(
                          "/attempts/" + selected.id + "/recovery/" + action,
                          {},
                        );
                        if (chosenStudent.current === selected.id)
                          setRecovery(result);
                      } catch (err) {
                        setActionError(
                          err instanceof Error
                            ? err.message
                            : "Could not load recovery.",
                        );
                      }
                    }}
                  >
                    {action === "code"
                      ? "Show recovery code"
                      : "Generate recovery QR"}
                  </button>
                ))}
              </div>
              {recovery?.recovery_code && (
                <code className="recovery-value">{recovery.recovery_code}</code>
              )}
              {recovery?.image && (
                <div>
                  <img
                    width={220}
                    src={recovery.image}
                    alt="One-time recovery QR"
                  />
                  <a href={recovery.url}>Open recovery link</a>
                  <small>Expires in 10 minutes.</small>
                </div>
              )}
              <ChatHistory
                messages={conversation}
                self="teacher"
                older={
                  conversationOlder !== null
                    ? () => older("conversation")
                    : undefined
                }
              />
              <MessageForm
                key={selected.id}
                label="Private reply"
                send={(body) =>
                  command("teacher_message", {
                    ...body,
                    attempt_id: selected.id,
                  })
                }
              />
            </>
          )}
        </div>
      </div>
    </section>
  );
}
