import { useCallback, useEffect, useRef, useState } from "react";
import { Inbox as InboxIcon } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { api } from "./api";
import { createRefreshLoop } from "./adaptive";
import { Notice } from "./Notice";
type Item = {
  id: number;
  kind: string;
  title: string;
  body: string;
  read: boolean;
  archived: boolean;
  updated_at: string;
  resource_kind: string;
  resource: string;
  url?: string | null;
  invitation: {
    id: string;
    revision: number;
    status: string;
    permissions: string[];
    shared_by: { name: string; email: string };
  } | null;
};
type Page = { items: Item[]; unread: number; next: string | null };
const event = "exatest-inbox-updated";
const broadcast = (count: number) =>
  window.dispatchEvent(new CustomEvent(event, { detail: count }));
export function InboxButton() {
  const { pathname } = useLocation(),
    [count, setCount] = useState(0);
  const lastFetched = useRef(0),
    fetching = useRef(false);
  useEffect(() => {
    const loop = createRefreshLoop({
      run: async () => {
        if (fetching.current || Date.now() - lastFetched.current < 60000)
          return;
        fetching.current = true;
        try {
          setCount((await api<{ unread: number }>("/inbox?summary=1")).unread);
          lastFetched.current = Date.now();
        } finally {
          fetching.current = false;
        }
      },
      interval: () => 60000,
      active: () => !document.hidden && !pathname.endsWith("/inbox"),
    });
    const changed = (e: Event) => {
        setCount((e as CustomEvent<number>).detail);
        lastFetched.current = Date.now();
      },
      visible = () => {
        if (!document.hidden) loop.wake();
      };
    window.addEventListener(event, changed);
    document.addEventListener("visibilitychange", visible);
    loop.wake();
    return () => {
      loop.stop();
      window.removeEventListener(event, changed);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [pathname]);
  return (
    <Link
      className="icon inbox-button"
      to="/inbox"
      aria-label={"Inbox" + (count ? ", " + count + " unread" : "")}
    >
      <InboxIcon size={20} />
      {count > 0 && (
        <span className="inbox-badge" aria-hidden="true">
          {count > 99 ? "99+" : count}
        </span>
      )}
    </Link>
  );
}
export function InboxPage() {
  const [page, setPage] = useState<Page | null>(null),
    [filter, setFilter] = useState("all"),
    [archived, setArchived] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const view = filter + ":" + archived;
  const currentView = useRef(view);
  currentView.current = view;
  const busyRef = useRef(busy);
  busyRef.current = busy;
  const load = useCallback(
    (cursor?: string) => {
      const requestedView = filter + ":" + archived;
      const task = queue.current
        .catch(() => {})
        .then(async () => {
          if (currentView.current !== requestedView) return;
          const result = await api<Page>(
            "/inbox?" +
              new URLSearchParams({
                filter,
                archived: archived ? "1" : "0",
                ...(cursor ? { cursor } : {}),
              }),
          );
          if (currentView.current !== requestedView) return;
          setPage((old) =>
            cursor && old
              ? {
                  ...result,
                  items: [
                    ...old.items,
                    ...result.items.filter(
                      (item) =>
                        !old.items.some((previous) => previous.id === item.id),
                    ),
                  ],
                }
              : result,
          );
          broadcast(result.unread);
          setError("");
        });
      queue.current = task;
      return task;
    },
    [filter, archived],
  );
  useEffect(() => {
    setPage(null);
    const loop = createRefreshLoop({
      run: () =>
        load().catch((err) => {
          if (currentView.current === view) setError(err.message);
          throw err;
        }),
      interval: () => 30000,
      active: () => !document.hidden && !busyRef.current,
    });
    const visible = () => {
      if (!document.hidden) loop.wake();
    };
    document.addEventListener("visibilitychange", visible);
    loop.wake();
    return () => {
      loop.stop();
      document.removeEventListener("visibilitychange", visible);
    };
  }, [load]);
  async function act(fn: () => Promise<unknown>, refresh = true) {
    setBusy(true);
    setError("");
    try {
      await fn();
      if (refresh) await load();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not update the inbox.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Inbox</h1>
          <p>
            Sharing invitations and grouped updates that need your attention.
          </p>
        </div>
        <div className="actions">
          <button disabled={busy} onClick={() => void act(() => load(), false)}>
            Refresh
          </button>
          <button
            disabled={busy || !page?.unread}
            onClick={() =>
              void act(() => api("/inbox", { action: "read_all" }))
            }
          >
            Mark all read
          </button>
        </div>
      </div>
      <div className="toolbar">
        <div className="tabs">
          {[
            ["all", "All"],
            ["unread", "Unread"],
            ["invitations", "Invitations"],
            ["exam", "Exam alerts"],
          ].map(([key, label]) => (
            <button
              className={filter === key ? "selected" : ""}
              key={key}
              onClick={() => setFilter(key)}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={archived}
            onChange={(e) => setArchived(e.target.checked)}
          />
          Include archived
        </label>
      </div>
      {error && <Notice>{error}</Notice>}
      {!page && !error && <p role="status">Loading inbox…</p>}
      {page && !page.items.length && (
        <div className="empty">
          <InboxIcon size={32} />
          <h2>You’re all caught up</h2>
          <p>No notifications in this view.</p>
        </div>
      )}
      <div className="inbox-list">
        {page?.items.map((item) => (
          <article
            key={item.id}
            className={"inbox-item " + (!item.read ? "unread" : "")}
          >
            <header>
              <h2>{item.title}</h2>
              <time dateTime={item.updated_at}>
                {new Date(item.updated_at).toLocaleString()}
              </time>
            </header>
            <p>{item.body}</p>
            {item.invitation && (
              <div className="invitation-summary">
                <strong>
                  {item.invitation.shared_by.name ||
                    item.invitation.shared_by.email}
                </strong>
                <small>{item.invitation.shared_by.email}</small>
                <p className="badge">{item.invitation.status}</p>
                <details>
                  <summary>Offered permissions</summary>
                  <ul>
                    {item.invitation.permissions.map((p) => (
                      <li key={p}>{p.replace(/_/g, " ")}</li>
                    ))}
                  </ul>
                </details>
              </div>
            )}
            <div className="actions">
              {item.invitation?.status === "pending" &&
                ["accept", "decline"].map((action) => (
                  <button
                    key={action}
                    className={action === "accept" ? "primary" : ""}
                    disabled={busy}
                    onClick={() =>
                      void act(() =>
                        api(
                          "/invitations/" + item.invitation!.id + "/decision",
                          { action, revision: item.invitation!.revision },
                        ),
                      )
                    }
                  >
                    {action === "accept" ? "Accept access" : "Decline"}
                  </button>
                ))}
              {item.url && (
                <Link
                  className="button"
                  to={item.url}
                  onClick={() => {
                    void api("/inbox/" + item.id, { action: "read" }, "PATCH")
                      .then(() =>
                        broadcast(
                          Math.max(
                            0,
                            (page?.unread || 0) - (item.read ? 0 : 1),
                          ),
                        ),
                      )
                      .catch(() => {});
                  }}
                >
                  Open{" "}
                  {item.resource_kind === "deliveries"
                    ? "delivery"
                    : item.resource_kind === "tests"
                      ? "test"
                      : "roster"}
                </Link>
              )}
              {!item.read && (
                <button
                  disabled={busy}
                  onClick={() =>
                    void act(() =>
                      api("/inbox/" + item.id, { action: "read" }, "PATCH"),
                    )
                  }
                >
                  Mark read
                </button>
              )}
              <button
                disabled={busy}
                onClick={() =>
                  void act(() =>
                    api(
                      "/inbox/" + item.id,
                      { action: item.archived ? "unarchive" : "archive" },
                      "PATCH",
                    ),
                  )
                }
              >
                {item.archived ? "Unarchive" : "Archive"}
              </button>
            </div>
          </article>
        ))}
      </div>
      {page?.next && (
        <button
          disabled={busy}
          onClick={() => void act(() => load(page.next!), false)}
        >
          Load older notifications
        </button>
      )}
    </>
  );
}
