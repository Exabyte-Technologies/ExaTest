import { useEffect, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "./api";
import { BusyOverlay } from "./BusyOverlay";
type Account = { name: string; email: string; pending_email: string };
function SettingsForm({
  title,
  children,
  save,
}: {
  title: string;
  children: ReactNode;
  save: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false),
    [message, setMessage] = useState("");
  return (
    <form
      className="settings-card"
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        setMessage("");
        try {
          await save();
          setMessage("Changes saved.");
        } catch (err) {
          setMessage(
            err instanceof Error ? err.message : "Could not save changes.",
          );
        } finally {
          setBusy(false);
        }
      }}
    >
      <h2>{title}</h2>
      {children}
      <button className="primary" disabled={busy}>
        Save changes
      </button>
      {message && (
        <p role="status" className="notice">
          {message}
        </p>
      )}
      {busy && <BusyOverlay label="Updating your account…" />}
    </form>
  );
}
export function AccountSettings({ refresh }: { refresh: () => Promise<void> }) {
  const [account, setAccount] = useState<Account | null>(null),
    [error, setError] = useState("");
  const [name, setName] = useState(""),
    [email, setEmail] = useState(""),
    [emailPassword, setEmailPassword] = useState(""),
    [current, setCurrent] = useState(""),
    [password, setPassword] = useState(""),
    [confirmation, setConfirmation] = useState("");
  useEffect(() => {
    api<Account>("/account")
      .then((a) => {
        setAccount(a);
        setName(a.name);
      })
      .catch((err) => setError(err.message));
  }, []);
  if (!account)
    return <p role="status">{error || "Loading account settings…"}</p>;
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Account settings</h1>
          <p>Manage your teacher profile and sign-in details.</p>
        </div>
      </div>
      <div className="account-settings-grid">
        <SettingsForm
          title="Your profile"
          save={async () => {
            setAccount(
              await api("/account", { action: "name", name }, "PATCH"),
            );
            await refresh();
          }}
        >
          <label className="field">
            Display name
            <input
              value={name}
              required
              maxLength={100}
              autoComplete="name"
              onChange={(e) => setName(e.target.value)}
            />
          </label>
        </SettingsForm>
        <SettingsForm
          title="Email address"
          save={async () => {
            setAccount(
              await api(
                "/account",
                { action: "email", email, current_password: emailPassword },
                "PATCH",
              ),
            );
            setEmailPassword("");
          }}
        >
          <div className="info-pair">
            <span>Current login</span>
            <strong>{account.email}</strong>
          </div>
          {account.pending_email && (
            <div className="notice">
              <strong>Verification pending</strong>
              <p>
                Open the confirmation sent to {account.pending_email}. Your
                current email still works.
              </p>
              <button
                type="button"
                onClick={async () => {
                  try {
                    setAccount(
                      await api(
                        "/account",
                        {
                          action: "cancel_email",
                          current_password: emailPassword,
                        },
                        "PATCH",
                      ),
                    );
                    setError("");
                  } catch (err) {
                    setError(
                      err instanceof Error ? err.message : "Could not cancel.",
                    );
                  }
                }}
              >
                Cancel pending change
              </button>
            </div>
          )}
          <label className="field">
            New email
            <input
              type="email"
              required
              maxLength={254}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label className="field">
            Current password
            <input
              type="password"
              required
              autoComplete="current-password"
              value={emailPassword}
              onChange={(e) => setEmailPassword(e.target.value)}
            />
          </label>
          <p className="muted">Your login changes only after verification.</p>
        </SettingsForm>
        <SettingsForm
          title="Password"
          save={async () => {
            await api(
              "/account",
              {
                action: "password",
                current_password: current,
                password,
                confirmation,
              },
              "PATCH",
            );
            setCurrent("");
            setPassword("");
            setConfirmation("");
          }}
        >
          <label className="field">
            Current password
            <input
              type="password"
              required
              autoComplete="current-password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
            />
          </label>
          <label className="field">
            New password
            <input
              type="password"
              required
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <label className="field">
            Confirm new password
            <input
              type="password"
              required
              autoComplete="new-password"
              value={confirmation}
              onChange={(e) => setConfirmation(e.target.value)}
            />
          </label>
          <p className="muted">
            Other signed-in sessions will need to sign in again.
          </p>
        </SettingsForm>
      </div>
      {error && (
        <p role="alert" className="notice">
          {error}
        </p>
      )}
    </>
  );
}
export function ConfirmEmailChange() {
  const [params] = useSearchParams();
  const [message, setMessage] = useState(""),
    [busy, setBusy] = useState(false);
  return (
    <main className="narrow settings-card">
      <h1>Confirm your new email</h1>
      <p>Confirm this request to update your teacher login email.</p>
      <button
        className="primary"
        disabled={busy || message.startsWith("Email updated")}
        onClick={async () => {
          setBusy(true);
          try {
            await api("/account/confirm-email", { token: params.get("token") });
            setMessage("Email updated. Sign in with your new address.");
          } catch (err) {
            setMessage(
              err instanceof Error ? err.message : "Could not verify email.",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        Confirm email change
      </button>
      {message && (
        <p role="status" className="notice">
          {message}
        </p>
      )}
      <Link to="/login">Go to sign in</Link>
    </main>
  );
}
