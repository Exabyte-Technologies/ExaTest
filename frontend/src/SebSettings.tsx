import { useEffect, useState } from "react";
import { api } from "./api";
import type { Delivery } from "./types";

export type SebMode = "config" | "strict";
export type SebOptions = {
  settings: Record<string, unknown>;
  advanced: Record<string, unknown>;
  allowed_urls: string[];
  blocked_urls: string[];
};
export type SebDraft = {
  mode: SebMode;
  options: SebOptions;
  advancedText: string;
};
export type SebSpec = {
  key: string;
  label: string;
  type: "boolean" | "integer" | "dimension" | "resources";
  default: unknown;
  group: string;
  platforms: string[];
  values: number[] | null;
  minimum: number | null;
  maximum: number | null;
  help: string;
  guided: boolean;
};
type Schema = {
  version: number;
  source: string;
  settings: SebSpec[];
  protected_keys: string[];
  defaults: SebOptions;
};
export const emptySebDraft = (): SebDraft => ({
  mode: "config",
  options: { settings: {}, advanced: {}, allowed_urls: [], blocked_urls: [] },
  advancedText: "{}",
});
export function draftFromDelivery(delivery: Delivery): SebDraft {
  const options = { ...emptySebDraft().options, ...delivery.seb_options };
  return {
    mode: delivery.seb_verification_mode || "strict",
    options,
    advancedText: JSON.stringify(options.advanced || {}, null, 2),
  };
}
export function configurationPayload(draft: SebDraft) {
  let advanced: unknown;
  try {
    advanced = JSON.parse(draft.advancedText);
  } catch {
    throw new Error(
      "Advanced settings must be valid JSON. Your changes have not been saved.",
    );
  }
  if (!advanced || typeof advanced !== "object" || Array.isArray(advanced))
    throw new Error(
      'Advanced settings must be a JSON object, for example {"enableZoomPage": true}.',
    );
  return {
    seb_verification_mode: draft.mode,
    seb_options: {
      ...draft.options,
      advanced,
      allowed_urls: draft.options.allowed_urls
        .map((s) => s.trim())
        .filter(Boolean),
      blocked_urls: draft.options.blocked_urls
        .map((s) => s.trim())
        .filter(Boolean),
    },
  };
}
const lines = (text: string) => text.split("\n");

export function SebConfigurationFields({
  value,
  onChange,
  disabled = false,
}: {
  value: SebDraft;
  onChange: (next: SebDraft) => void;
  disabled?: boolean;
}) {
  const [schema, setSchema] = useState<Schema | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [search, setSearch] = useState("");
  useEffect(() => {
    let active = true;
    api<Schema>("/seb/settings-schema")
      .then((data) => {
        if (active) {
          setSchema(data);
          setError("");
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [retry]);
  const change = (key: string, next: unknown) =>
    onChange({
      ...value,
      options: {
        ...value.options,
        settings: { ...value.options.settings, [key]: next },
      },
    });
  let advanced: Record<string, unknown> = {};
  try {
    const parsed = JSON.parse(value.advancedText);
    if (parsed && !Array.isArray(parsed) && typeof parsed === "object")
      advanced = parsed;
  } catch {}
  return (
    <fieldset disabled={disabled} className="seb-controls">
      <label className="field">
        <span>SEB verification</span>
        <select
          value={value.mode}
          onChange={(e) =>
            onChange({ ...value, mode: e.target.value as SebMode })
          }
        >
          <option value="config">Automatic, no manual keys</option>
          <option value="strict">Strict, approved client builds</option>
        </select>
        <small>
          {value.mode === "config"
            ? "ExaTest generates and checks the Config Key automatically. This verifies settings, not a particular SEB build."
            : "Config Key plus approved Browser Exam Keys. Register client keys after saving the configuration."}
        </small>
      </label>
      {error && (
        <div className="notice" role="alert">
          Could not load supported SEB settings. {error}
          <button type="button" onClick={() => setRetry(retry + 1)}>
            Retry settings
          </button>
        </div>
      )}
      {!schema && !error && (
        <p role="status">Loading supported SEB settings…</p>
      )}
      {schema &&
        Array.from(
          new Set(schema.settings.filter((s) => s.guided).map((s) => s.group)),
        ).map((group) => (
          <section className="seb-group" key={group}>
            <h3>{group}</h3>
            {schema.settings
              .filter((s) => s.guided && s.group === group)
              .map((spec) => (
                <label
                  className={spec.type === "boolean" ? "checkline" : "field"}
                  key={spec.key}
                >
                  {spec.type === "boolean" ? (
                    <input
                      type="checkbox"
                      checked={Boolean(
                        value.options.settings[spec.key] ?? spec.default,
                      )}
                      onChange={(e) => change(spec.key, e.target.checked)}
                    />
                  ) : null}
                  <span>
                    {spec.label}
                    <small>
                      {spec.platforms.join(", ")}
                      {spec.help ? " — " + spec.help : ""}
                    </small>
                    {spec.key in advanced && (
                      <small className="seb-override">
                        Overridden by advanced settings:{" "}
                        {JSON.stringify(advanced[spec.key])}
                      </small>
                    )}
                  </span>
                  {spec.type === "integer" && (
                    <input
                      type="number"
                      required
                      min={spec.minimum ?? undefined}
                      max={spec.maximum ?? undefined}
                      value={Number(
                        value.options.settings[spec.key] ?? spec.default,
                      )}
                      onChange={(e) => change(spec.key, Number(e.target.value))}
                    />
                  )}
                </label>
              ))}
          </section>
        ))}
      <section className="seb-group">
        <h3>Allowed websites</h3>
        <p>ExaTest’s exam pages and required resources are always allowed.</p>
        <label className="field">
          <span>Additional allowed website URLs</span>
          <textarea
            rows={3}
            value={value.options.allowed_urls.join("\n")}
            placeholder="https://reference.example.com/*"
            onChange={(e) =>
              onChange({
                ...value,
                options: {
                  ...value.options,
                  allowed_urls: lines(e.target.value),
                },
              })
            }
          />
          <small>
            One http:// or https:// pattern per line. Wildcards are supported.
          </small>
        </label>
        <label className="field">
          <span>Blocked website URLs</span>
          <textarea
            rows={3}
            value={value.options.blocked_urls.join("\n")}
            placeholder="https://reference.example.com/answers/*"
            onChange={(e) =>
              onChange({
                ...value,
                options: {
                  ...value.options,
                  blocked_urls: lines(e.target.value),
                },
              })
            }
          />
          <small>Blocked rules cannot match the ExaTest host.</small>
        </label>
      </section>
      <details className="seb-advanced">
        <summary>Advanced SEB settings</summary>
        <p>
          JSON values override the guided settings. Platform-specific options
          only apply where SEB supports them. Changing kiosk controls changes
          what students can do.
        </p>
        <label className="field">
          <span>Advanced settings JSON</span>
          <textarea
            className="code-editor"
            rows={9}
            spellCheck={false}
            value={value.advancedText}
            onChange={(e) =>
              onChange({ ...value, advancedText: e.target.value })
            }
          />
          <small>
            Use documented keys from the supported settings reference below.
            Unknown keys and managed exam settings are rejected.
          </small>
        </label>
        {schema && (
          <>
            <label className="field">
              <span>Search supported settings</span>
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search by name or key"
              />
            </label>
            <div className="seb-reference">
              <table>
                <thead>
                  <tr>
                    <th>Setting key</th>
                    <th>Type / values</th>
                    <th>Applies to</th>
                  </tr>
                </thead>
                <tbody>
                  {schema.settings
                    .filter((s) =>
                      (s.key + " " + s.label)
                        .toLowerCase()
                        .includes(search.toLowerCase()),
                    )
                    .map((spec) => (
                      <tr key={spec.key}>
                        <td>
                          <code>{spec.key}</code>
                          <small>
                            {spec.label}
                            {spec.help ? " — " + spec.help : ""}
                          </small>
                        </td>
                        <td>
                          {spec.type}
                          {spec.values
                            ? " " + spec.values.join(", ")
                            : spec.minimum !== null
                              ? " " + spec.minimum + "–" + spec.maximum
                              : ""}
                        </td>
                        <td>{spec.platforms.join(", ")}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
            <p>
              <a
                className="text-link"
                href={schema.source}
                target="_blank"
                rel="noreferrer"
              >
                Official SEB settings specification
              </a>
            </p>
          </>
        )}
      </details>
    </fieldset>
  );
}

export function SebDeliverySettings({
  delivery,
  onSaved,
  onPassword,
}: {
  delivery: Delivery;
  onSaved: () => Promise<void>;
  onPassword: (password: string) => void;
}) {
  const [draft, setDraft] = useState(() => draftFromDelivery(delivery));
  const [revision, setRevision] = useState(delivery.seb_config_revision || 1);
  const [keys, setKeys] = useState(delivery.browser_keys?.join("\n") || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [dirty, setDirty] = useState(false);
  const stale = revision !== delivery.seb_config_revision;
  const locked = Boolean(delivery.seb_locked);
  const change = (next: SebDraft) => {
    setDraft(next);
    setDirty(true);
    setMessage("");
  };
  const update = async (body: Record<string, unknown>) => {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api<Delivery & { quit_password?: string }>(
        "/deliveries/" + delivery.id,
        { ...body, seb_config_revision: revision },
        "PATCH",
      );
      setDraft(draftFromDelivery(result));
      setRevision(result.seb_config_revision!);
      setKeys(result.browser_keys?.join("\n") || "");
      setDirty(false);
      if (result.quit_password) onPassword(result.quit_password);
      await onSaved();
      setMessage(
        "SEB configuration saved. " +
          (result.seb_verification_mode === "config"
            ? "Ready to share; no manual keys are needed."
            : result.ready
              ? "Approved client builds are ready."
              : "Register Browser Exam Keys for this saved configuration."),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save SEB settings.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="reading seb-settings">
      <h2>SEB configuration</h2>
      {locked && (
        <p className="notice info" role="status">
          Settings are locked because a student attempt has started. Create a
          new delivery to change the SEB configuration.
        </p>
      )}
      {stale && (
        <div className="notice" role="alert">
          <span>
            Another session changed the saved configuration. Reload before
            saving.
          </span>
          <button
            type="button"
            onClick={() => {
              setDraft(draftFromDelivery(delivery));
              setRevision(delivery.seb_config_revision!);
              setKeys(delivery.browser_keys?.join("\n") || "");
              setDirty(false);
              setError("");
            }}
          >
            Discard local changes and reload settings
          </button>
        </div>
      )}
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="notice success" role="status">
          {message}
        </p>
      )}
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await update(configurationPayload(draft));
          } catch (e) {
            setError(e instanceof Error ? e.message : "Invalid configuration.");
          }
        }}
      >
        <SebConfigurationFields
          value={draft}
          onChange={change}
          disabled={locked || busy}
        />
        {!locked && (
          <>
            <p className="muted">
              Saving changed settings replaces the downloadable configuration.
              In Strict mode, approved Browser Exam Keys are cleared and must be
              registered again.
            </p>
            <button type="submit" className="primary" disabled={busy || stale}>
              {busy ? "Saving…" : "Save SEB settings"}
            </button>
          </>
        )}
      </form>
      <div className="actions seb-download">
        <a className="button" href={delivery.config_url}>
          Download saved .seb configuration
        </a>
        <span className="muted">
          Revision {delivery.seb_config_revision}
          {dirty ? ", unsaved changes are not included" : ""}
        </span>
      </div>
      {delivery.seb_verification_mode === "strict" && (
        <form
          className="seb-strict"
          onSubmit={async (e) => {
            e.preventDefault();
            await update({ browser_keys: keys.split(/\s+/).filter(Boolean) });
          }}
        >
          <h3>Approved Browser Exam Keys</h3>
          <p>
            Strict mode additionally verifies approved SEB client builds. This
            step requires keys from the official SEB clients.
          </p>
          <label className="field">
            <span>Browser Exam Keys, one per line</span>
            <textarea
              rows={4}
              value={keys}
              disabled={locked || busy}
              onChange={(e) => setKeys(e.target.value)}
              spellCheck={false}
            />
          </label>
          {!locked && (
            <button type="submit" disabled={busy || stale || dirty}>
              Save approved keys
            </button>
          )}
        </form>
      )}
      <details>
        <summary>Effective saved configuration</summary>
        <p>
          This is read-only. Password hashes and salts are managed by ExaTest
          and hidden in this preview.
        </p>
        <pre className="seb-json">
          {JSON.stringify(delivery.seb_effective_settings, null, 2)}
        </pre>
      </details>
      <details>
        <summary>Reset supervisor password</summary>
        <p>
          Resetting before the first attempt creates a new configuration
          revision and clears Strict-mode keys. Save the replacement password
          when it is shown.
        </p>
        <button
          type="button"
          disabled={locked || busy || stale || dirty}
          onClick={() => void update({ reset_quit_password: true })}
        >
          Generate a new supervisor password
        </button>
      </details>
    </section>
  );
}
