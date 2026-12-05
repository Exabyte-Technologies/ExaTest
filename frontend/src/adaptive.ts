export const refreshInterval = (state: string) =>
  state === "paused" ? 5000 : state === "running" ? 8000 : 10000;

export function mergeMessages<T extends { id: number; deleted?: boolean }>(old: T[], incoming: T[]): T[] {
  const entries = new Map(old.map((item) => [item.id, item]));
  incoming.forEach((item) => entries.set(item.id, item));
  return Array.from(entries.values()).sort((a, b) => a.id - b.id);
}

/** A single recursive timer; failures back off, inactive pages make no requests. */
export function createRefreshLoop({ run, interval, active, jitter = () => Math.random() * 500 }: {
  run: () => Promise<unknown>;
  interval: () => number;
  active: () => boolean;
  jitter?: () => number;
}) {
  let stopped = false;
  let inFlight = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let failures = 0;
  const schedule = () => {
    clearTimeout(timer);
    if (!stopped) timer = setTimeout(() => void tick(),
      Math.min(60000, interval() * 2 ** failures) + jitter());
  };
  const tick = async () => {
    if (stopped || inFlight) return;
    clearTimeout(timer);
    if (!active()) return;
    inFlight = true;
    try { await run(); failures = 0; }
    catch { failures = Math.min(failures + 1, 4); }
    finally { inFlight = false; schedule(); }
  };
  return {
    wake: () => void tick(),
    postpone: schedule,
    stop: () => { stopped = true; clearTimeout(timer); },
  };
}
