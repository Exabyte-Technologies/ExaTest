import { afterEach, describe, it, expect, vi } from "vitest";
import { api, ApiError } from "./api";
import {
  mergeAcknowledgement,
  mergeDraftAcknowledgement,
  sameAnswers,
} from "./sync";
import type { Attempt } from "./types";
afterEach(() => vi.unstubAllGlobals());
function globals() {
  vi.stubGlobal("document", { cookie: "csrftoken=example-csrf" });
  return vi.fn();
}
describe("API transport", () => {
  it("sends cookies and CSRF on anonymous entry", async () => {
    globals();
    const fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 201,
      json: async () => ({ id: "attempt" }),
    });
    vi.stubGlobal("fetch", fetch);
    await api("/deliveries/example/enter", { mode: "name" });
    const [url, options] = fetch.mock.calls[0];
    expect(url).toBe("/api/v1/deliveries/example/enter");
    expect(options.credentials).toBe("same-origin");
    expect(options.headers["X-CSRFToken"]).toBe("example-csrf");
    expect(JSON.parse(options.body).mode).toBe("name");
  });
  it("preserves conflict status for reconciliation instead of treating save as success", async () => {
    globals();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        json: async () => ({ detail: "A newer save exists", revision: 2 }),
      }),
    );
    await expect(api("/attempts/a/save", {})).rejects.toMatchObject({
      status: 409,
      message: "A newer save exists",
    });
  });
  it("handles non-JSON server failures without a false success", async () => {
    globals();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 502,
        json: async () => {
          throw new Error("HTML");
        },
      }),
    );
    await expect(api("/tests")).rejects.toBeInstanceOf(ApiError);
  });
});
function attempt(values: Partial<Attempt> = {}): Attempt {
  return {
    id: "a",
    delivery_id: "d",
    title: "Test",
    first_name: "A",
    last_name: "B",
    status: "running",
    blocked: false,
    revision: 0,
    started_at: "",
    deadline: "",
    last_seen: "",
    submitted_at: null,
    answers: { q: "First answer" },
    flags: [],
    questions: [],
    released: false,
    total: 1,
    server_time: "",
    ...values,
  };
}
describe("answer acknowledgement reconciliation", () => {
  it("keeps edits typed while an earlier save is in flight", () => {
    const snapshot = attempt();
    const current = { ...snapshot, answers: { q: "New answer" } };
    const server = { ...snapshot, revision: 1 };
    const result = mergeAcknowledgement(current, snapshot, server);
    expect(result.attempt.answers.q).toBe("New answer");
    expect(result.attempt.revision).toBe(1);
    expect(result.dirty).toBe(true);
  });
  it("marks an unchanged acknowledged snapshot clean", () => {
    const snapshot = attempt();
    const result = mergeAcknowledgement(snapshot, snapshot, {
      ...snapshot,
      revision: 1,
    });
    expect(result.dirty).toBe(false);
  });
  it("uses server state after the deadline has finalized the attempt", () => {
    const snapshot = attempt();
    const current = { ...snapshot, answers: { q: "Late answer" } };
    const server = { ...snapshot, status: "submitted", revision: 2 };
    const result = mergeAcknowledgement(current, snapshot, server);
    expect(result.dirty).toBe(false);
    expect(result.attempt.answers.q).toBe("First answer");
    expect(result.pending?.answers.q).toBe("Late answer");
  });
});

describe("draft and recovery safety", () => {
  it("preserves teacher edits made after the submitted snapshot", () => {
    const submitted = { title: "Original", updated_at: "v1" };
    const current = { ...submitted, title: "New edits" };
    const result = mergeDraftAcknowledgement(current, submitted, {
      ...submitted,
      updated_at: "v2",
    });
    expect(result).toEqual({ title: "New edits", updated_at: "v2" });
  });
  it("uses the accepted teacher draft when no newer edits exist", () => {
    const submitted = { title: "Original", updated_at: "v1" };
    expect(
      mergeDraftAcknowledgement(submitted, submitted, {
        title: "Saved",
        updated_at: "v2",
      }),
    ).toEqual({ title: "Saved", updated_at: "v2" });
  });
  it("does not mistake PostgreSQL JSON key order for unsaved answers", () => {
    expect(sameAnswers({ a: "yes", b: [1, 2] }, { b: [1, 2], a: "yes" })).toBe(
      true,
    );
    expect(sameAnswers({ a: "new" }, { a: "old" })).toBe(false);
  });
});
