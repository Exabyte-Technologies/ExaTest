import { useEffect, useRef, useState } from "react";
import { MessageCircle, X, Hand, MoveDiagonal2 } from "lucide-react";
import type { LiveAttempt, ProctorMessage } from "./types";

export type ChatPage = {
  items: ProctorMessage[];
  older_before: number | null;
  cursor?: number;
};

export function ChatHistory({
  messages,
  self,
  remove,
  older,
}: {
  messages: ProctorMessage[];
  self: "teacher" | "student";
  remove?: (id: number) => void;
  older?: () => Promise<void>;
}) {
  const box = useRef<HTMLDivElement>(null);
  const nearBottom = useRef(true);
  const previous = useRef<number | undefined>(undefined);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const latest = messages[messages.length - 1]?.id;
    if (nearBottom.current && latest !== previous.current && box.current)
      box.current.scrollTop = box.current.scrollHeight;
    previous.current = latest;
  }, [messages]);
  return (
    <div
      className="chat-history"
      ref={box}
      role="log"
      aria-label="Message history"
      onScroll={() => {
        const el = box.current;
        if (el)
          nearBottom.current =
            el.scrollHeight - el.scrollTop - el.clientHeight < 60;
      }}
    >
      {older && (
        <button
          disabled={loading}
          onClick={async () => {
            const el = box.current;
            const height = el?.scrollHeight || 0;
            const top = el?.scrollTop || 0;
            setLoading(true);
            setError("");
            try {
              await older();
              requestAnimationFrame(() => {
                if (el) el.scrollTop = top + el.scrollHeight - height;
              });
            } catch (err) {
              setError(
                err instanceof Error
                  ? err.message
                  : "Could not load older messages.",
              );
            } finally {
              setLoading(false);
            }
          }}
        >
          Load older messages
        </button>
      )}
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {!messages.some((m) => !m.deleted) && (
        <p className="muted">No messages yet.</p>
      )}
      {messages
        .filter((m) => !m.deleted)
        .map((message) => (
          <article
            key={message.id}
            className={
              "chat-bubble " +
              (message.kind === "announce"
                ? "chat-announcement"
                : (self === "student") === (message.kind === "student_message")
                  ? "chat-own"
                  : "")
            }
          >
            <strong>
              {message.kind === "announce"
                ? "Announcement"
                : message.kind === "teacher_message"
                  ? "Proctor"
                  : "Student"}
            </strong>
            <p>{message.text}</p>
            <small>{new Date(message.created_at).toLocaleTimeString()}</small>
            {remove && (
              <button
                type="button"
                onClick={() => {
                  if (window.confirm("Delete this announcement for the class?"))
                    remove(message.id);
                }}
              >
                Delete
              </button>
            )}
          </article>
        ))}
    </div>
  );
}

export function StudentChat({
  live,
  send,
  older,
}: {
  live: Pick<LiveAttempt, "hand_raised_at" | "messages">;
  send: (body: Record<string, unknown>) => Promise<void>;
  older?: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<"announcements" | "private">("announcements");
  const [unread, setUnread] = useState({
    announcements: false,
    private: false,
  });
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const latest = useRef<number | null>(null);
  const request = useRef<{ text: string; request_id: string } | null>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState({ x: 16, y: 90 });
  const resizing = useRef<{
    x: number;
    y: number;
    width: number;
    height: number;
  } | null>(null);
  const drag = useRef<{
    x: number;
    y: number;
    left: number;
    top: number;
  } | null>(null);
  const incoming = live.messages || [];
  useEffect(() => {
    if (live.messages === undefined) return;
    if (latest.current === null) {
      latest.current = Math.max(0, ...incoming.map((m) => m.id));
      return;
    }
    const arrivals = incoming.filter(
      (m) =>
        m.id > latest.current! && !m.deleted && m.kind !== "student_message",
    );
    latest.current = Math.max(latest.current, ...incoming.map((m) => m.id));
    if (!arrivals.length) return;
    const last = arrivals[arrivals.length - 1];
    const destination = last.kind === "announce" ? "announcements" : "private";
    setUnread((old) => ({
      announcements:
        old.announcements || arrivals.some((m) => m.kind === "announce"),
      private:
        old.private || arrivals.some((m) => m.kind === "teacher_message"),
      [destination]: false,
    }));
    setTab(destination);
    setOpen(true);
  }, [incoming]);
  useEffect(() => {
    const clamp = () =>
      setPosition((old) => ({
        x: Math.max(
          8,
          Math.min(
            old.x,
            document.documentElement.clientWidth -
              (panel.current?.offsetWidth || 340) -
              22,
          ),
        ),
        y: Math.max(
          8,
          Math.min(
            old.y,
            window.innerHeight -
              Math.min(panel.current?.offsetHeight || 450, window.innerHeight) -
              22,
          ),
        ),
      }));
    window.addEventListener("resize", clamp);
    const observer =
      typeof ResizeObserver !== "undefined" ? new ResizeObserver(clamp) : null;
    if (panel.current) observer?.observe(panel.current);
    if (open) clamp();
    return () => {
      window.removeEventListener("resize", clamp);
      observer?.disconnect();
    };
  }, [open]);
  async function act(body: Record<string, unknown>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await send(body);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Please try again.");
      throw err;
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        type="button"
        className="chat-launch"
        aria-label="Chat"
        aria-expanded={open}
        onClick={() => setOpen((old) => !old)}
      >
        <MessageCircle size={20} /> Chat
        {(unread.announcements || unread.private) && (
          <span> · New message</span>
        )}
      </button>
      {open && (
        <div
          role="dialog"
          aria-modal="false"
          aria-label="Chat"
          className="student-chat-window"
          ref={panel}
          style={{ left: position.x, top: position.y }}
        >
          <header className="chat-title">
            <button
              type="button"
              className="chat-drag icon-plain"
              aria-label="Move chat window with arrow keys"
              onKeyDown={(event) => {
                const moves: Record<string, [number, number]> = {
                  ArrowLeft: [-10, 0],
                  ArrowRight: [10, 0],
                  ArrowUp: [0, -10],
                  ArrowDown: [0, 10],
                };
                const move = moves[event.key];
                if (move) {
                  event.preventDefault();
                  setPosition((old) => ({
                    x: Math.max(
                      8,
                      Math.min(
                        document.documentElement.clientWidth -
                          (panel.current?.offsetWidth || 340) -
                          22,
                        old.x + move[0],
                      ),
                    ),
                    y: Math.max(
                      8,
                      Math.min(
                        window.innerHeight -
                          (panel.current?.offsetHeight || 450) -
                          22,
                        old.y + move[1],
                      ),
                    ),
                  }));
                }
              }}
              onPointerDown={(event) => {
                drag.current = {
                  x: event.clientX,
                  y: event.clientY,
                  left: position.x,
                  top: position.y,
                };
                event.currentTarget.setPointerCapture(event.pointerId);
              }}
              onPointerMove={(event) => {
                if (!drag.current) return;
                setPosition({
                  x: Math.max(
                    8,
                    Math.min(
                      document.documentElement.clientWidth -
                        (panel.current?.offsetWidth || 340) -
                        22,
                      drag.current.left + event.clientX - drag.current.x,
                    ),
                  ),
                  y: Math.max(
                    8,
                    Math.min(
                      window.innerHeight -
                        (panel.current?.offsetHeight || 450) -
                        22,
                      drag.current.top + event.clientY - drag.current.y,
                    ),
                  ),
                });
              }}
              onPointerUp={() => {
                drag.current = null;
              }}
              onPointerCancel={() => {
                drag.current = null;
              }}
            >
              Chat
            </button>
            <button
              type="button"
              className="icon-plain"
              aria-label="Close chat"
              onClick={() => setOpen(false)}
            >
              <X size={18} />
            </button>
          </header>
          <div role="tablist" className="tabs">
            {(["announcements", "private"] as const).map((key) => (
              <button
                key={key}
                role="tab"
                aria-selected={tab === key}
                onClick={() => {
                  setTab(key);
                  setUnread((old) => ({ ...old, [key]: false }));
                }}
              >
                {key === "announcements" ? "Announcements" : "Proctor chat"}
                {unread[key] ? " · New" : ""}
              </button>
            ))}
          </div>
          <ChatHistory
            messages={incoming.filter(
              (m) => (m.kind === "announce") === (tab === "announcements"),
            )}
            self="student"
            older={older}
          />
          {tab === "private" && (
            <>
              <form
                className="chat-composer"
                onSubmit={async (event) => {
                  event.preventDefault();
                  if (busy || !draft.trim()) return;
                  const text = draft.trim();
                  if (request.current?.text !== text)
                    request.current = { text, request_id: cryptoId() };
                  try {
                    await act({ ...request.current, action: "message" });
                    setDraft("");
                    request.current = null;
                  } catch {}
                }}
              >
                <textarea
                  aria-label="Message to proctor"
                  value={draft}
                  maxLength={1000}
                  rows={2}
                  onChange={(event) => setDraft(event.target.value)}
                />
                <div className="composer-controls">
                  <button
                    type="button"
                    className={
                      "hand-button icon-plain " +
                      (live.hand_raised_at ? "hand-raised" : "")
                    }
                    disabled={busy}
                    aria-label={
                      live.hand_raised_at ? "Lower hand" : "Raise hand"
                    }
                    aria-pressed={!!live.hand_raised_at}
                    title={live.hand_raised_at ? "Lower hand" : "Raise hand"}
                    onClick={() =>
                      void act({
                        action: "hand",
                        raised: !live.hand_raised_at,
                      }).catch(() => {})
                    }
                  >
                    <Hand size={20} />
                  </button>
                  <button disabled={busy || !draft.trim()}>Send</button>
                </div>
              </form>
            </>
          )}
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
          <button
            className="chat-resize"
            type="button"
            aria-label="Resize chat window; drag or use arrow keys"
            onPointerDown={(event) => {
              if (!panel.current) return;
              resizing.current = {
                x: event.clientX,
                y: event.clientY,
                width: panel.current.offsetWidth,
                height: panel.current.offsetHeight,
              };
              event.currentTarget.setPointerCapture(event.pointerId);
            }}
            onPointerMove={(event) => {
              const start = resizing.current;
              const el = panel.current;
              if (!start || !el) return;
              el.style.width =
                Math.max(
                  280,
                  Math.min(
                    document.documentElement.clientWidth - position.x - 22,
                    start.width + event.clientX - start.x,
                  ),
                ) + "px";
              el.style.height =
                Math.max(
                  300,
                  Math.min(
                    window.innerHeight - position.y - 22,
                    start.height + event.clientY - start.y,
                  ),
                ) + "px";
            }}
            onPointerUp={() => {
              resizing.current = null;
            }}
            onPointerCancel={() => {
              resizing.current = null;
            }}
            onKeyDown={(event) => {
              if (!event.key.startsWith("Arrow") || !panel.current) return;
              event.preventDefault();
              const el = panel.current;
              el.style.width =
                Math.max(
                  280,
                  Math.min(
                    document.documentElement.clientWidth - position.x - 22,
                    el.offsetWidth +
                      (event.key === "ArrowLeft"
                        ? -20
                        : event.key === "ArrowRight"
                          ? 20
                          : 0),
                  ),
                ) + "px";
              el.style.height =
                Math.max(
                  300,
                  Math.min(
                    window.innerHeight - position.y - 22,
                    el.offsetHeight +
                      (event.key === "ArrowUp"
                        ? -20
                        : event.key === "ArrowDown"
                          ? 20
                          : 0),
                  ),
                ) + "px";
            }}
          >
            <MoveDiagonal2 size={16} />
          </button>
        </div>
      )}
    </>
  );
}
import { newId as cryptoId } from "./compatibility";
