import { afterEach, describe, expect, it, vi } from "vitest";
import { copyJSON, newId } from "./compatibility";
import { newQuestion } from "./types";
import { sebProof } from "./api";
afterEach(() => vi.unstubAllGlobals());

describe("older SEB WebViews", () => {
  it("creates editable questions with secure v4 IDs without randomUUID", () => {
    const getRandomValues = vi.fn((bytes: Uint8Array) => {
      bytes.fill(255);
      return bytes;
    });
    vi.stubGlobal("crypto", { getRandomValues });
    const q = newQuestion();
    expect(q.id).toBe("ffffffff-ffff-4fff-bfff-ffffffffffff");
    expect(getRandomValues).toHaveBeenCalledOnce();
    expect(q.type).toBe("mcq");
  });
  it("never falls back to insecure randomness if Web Crypto is unavailable", () => {
    vi.stubGlobal("crypto", {});
    expect(() => newId()).toThrow();
  });
  it("copies nested editor/API records without structuredClone", () => {
    vi.stubGlobal("structuredClone", undefined);
    const source = { questions: [{ options: ["a", "b"], correct: [0] }] };
    const copy = copyJSON(source);
    copy.questions[0].options[0] = "changed";
    expect(source.questions[0].options[0]).toBe("a");
  });
  it("allows native request-header fallback when the JavaScript API is absent", async () => {
    const url = "https://exam.example.com/take/d";
    vi.stubGlobal("location", { origin: "https://exam.example.com", href: url });
    vi.stubGlobal("window", {});
    expect(await sebProof("d")).toEqual({ url });
  });
  it("keeps provided JavaScript proofs and refreshes keys before reading", async () => {
    const url = "https://exam.example.com/take/d";
    vi.stubGlobal("location", { origin: "https://exam.example.com", href: url });
    const security = { configKey: "old", browserExamKey: "build", updateKeys: (done: () => void) => { security.configKey = "current"; done(); } };
    vi.stubGlobal("window", { SafeExamBrowser: { security } });
    expect(await sebProof("d")).toEqual({ url, configKey: "current", browserExamKey: "build" });
  });
});
