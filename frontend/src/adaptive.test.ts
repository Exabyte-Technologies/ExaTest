import { describe, expect, it } from "vitest";
import { mergeMessages, refreshInterval } from "./adaptive";

describe("adaptive refresh and incremental chat", () => {
  it("reduces quiet active-exam refresh requests by 75 percent", () => {
    const previousRequests = 60_000 / 2000;
    const revisedRequests = 60_000 / refreshInterval("running");
    expect(1 - revisedRequests / previousRequests).toBeGreaterThanOrEqual(0.7);
    expect(refreshInterval("waiting")).toBe(10000);
    expect(refreshInterval("paused")).toBe(5000);
  });

  it("retains loaded history, applies deletion, and deduplicates retried messages", () => {
    const messages = [{ id: 1, text: "First" }, { id: 2, text: "Second" }];
    const merged = mergeMessages(messages, [
      { id: 2, text: "", deleted: true }, { id: 3, text: "New" },
    ]);
    expect(merged.map((m) => m.id)).toEqual([1, 2, 3]);
    expect(merged[1].deleted).toBe(true);
    expect(mergeMessages(merged, [{ id: 3, text: "New" }])).toHaveLength(3);
  });
});

import { afterEach, vi } from "vitest";
import { createRefreshLoop } from "./adaptive";

afterEach(() => vi.useRealTimers());

describe("refresh scheduler", () => {
  it("runs at most eight requests in a quiet minute and pauses while hidden", async () => {
    vi.useFakeTimers();
    let visible = true;
    const run = vi.fn(async () => {});
    const loop = createRefreshLoop({ run, interval: () => 8000, active: () => visible, jitter: () => 0 });
    loop.wake();
    await vi.advanceTimersByTimeAsync(60000);
    expect(run).toHaveBeenCalledTimes(8);
    visible = false;
    await vi.advanceTimersByTimeAsync(60000);
    expect(run).toHaveBeenCalledTimes(8);
    visible = true;
    loop.wake();
    await vi.advanceTimersByTimeAsync(0);
    expect(run).toHaveBeenCalledTimes(9);
    loop.stop();
    await vi.advanceTimersByTimeAsync(60000);
    expect(run).toHaveBeenCalledTimes(9);
  });

  it("never overlaps requests and lets a successful action postpone polling", async () => {
    vi.useFakeTimers();
    let finish!: () => void;
    const run = vi.fn(() => new Promise<void>((resolve) => { finish = resolve; }));
    const loop = createRefreshLoop({ run, interval: () => 10000, active: () => true, jitter: () => 0 });
    loop.wake(); loop.wake();
    await vi.advanceTimersByTimeAsync(30000);
    expect(run).toHaveBeenCalledTimes(1);
    finish();
    await vi.advanceTimersByTimeAsync(5000);
    loop.postpone();
    await vi.advanceTimersByTimeAsync(9999);
    expect(run).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(run).toHaveBeenCalledTimes(2);
    loop.stop(); finish();
  });

  it("backs off after failures and resets after a successful reconnect", async () => {
    vi.useFakeTimers();
    const run = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValue(undefined);
    const loop = createRefreshLoop({ run, interval: () => 10000, active: () => true, jitter: () => 0 });
    loop.wake();
    await vi.advanceTimersByTimeAsync(19999);
    expect(run).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(run).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(10000);
    expect(run).toHaveBeenCalledTimes(3);
    loop.stop();
  });
});
