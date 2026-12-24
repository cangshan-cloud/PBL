export type RefreshableTask = { status: string };

export const ACTIVE_TASK_REFRESH_MS = 2_000;
export const IDLE_TASK_REFRESH_MS = 30_000;

export function taskRefreshDelay(tasks: readonly RefreshableTask[] | null): number {
  return tasks?.some(task => task.status === "pending" || task.status === "running")
    ? ACTIVE_TASK_REFRESH_MS
    : IDLE_TASK_REFRESH_MS;
}

export type TaskPollClock = {
  schedule(callback: () => void, delayMs: number): number;
  cancel(handle: number): void;
  hidden?(): boolean;
  watchVisibility?(change: () => void): () => void;
};

const browserClock: TaskPollClock = {
  schedule: (callback, delayMs) => window.setTimeout(callback, delayMs),
  cancel: handle => window.clearTimeout(handle),
  hidden: () => document.hidden,
  watchVisibility(change) {
    document.addEventListener("visibilitychange", change);
    return () => document.removeEventListener("visibilitychange", change);
  },
};

function startPolling<T>(
  load: () => Promise<T | null>,
  nextDelay: (value: T | null, failed: boolean) => number,
  onError: (error: unknown) => void,
  onSettled: () => void,
  clock: TaskPollClock,
): () => void {
  let active = true;
  let timer: number | undefined;
  let busy = false;
  const refresh = async () => {
    if (!active || busy || clock.hidden?.()) return;
    busy = true;
    let latest: T | null = null;
    let failed = false;
    try { latest = await load(); }
    catch (error) { failed = true; if (active) onError(error); }
    busy = false;
    if (!active) return;
    onSettled();
    if (clock.hidden?.()) return;
    timer = clock.schedule(() => { timer = undefined; void refresh(); }, nextDelay(latest, failed));
  };
  const clear = () => {
    if (timer !== undefined) clock.cancel(timer);
    timer = undefined;
  };
  const unsubscribe = clock.watchVisibility?.(() => { clear(); void refresh(); });
  void refresh();
  return () => { active = false; clear(); unsubscribe?.(); };
}

export function startTaskPolling(
  load: () => Promise<readonly RefreshableTask[] | null>,
  onError: (error: unknown) => void,
  onSettled: () => void = () => undefined,
  clock: TaskPollClock = browserClock,
): () => void {
  return startPolling(load, (latest, failed) => failed ? IDLE_TASK_REFRESH_MS : taskRefreshDelay(latest), onError, onSettled, clock);
}

export function startReportPolling(
  load: () => Promise<unknown>,
  onError: (error: unknown) => void,
  onSettled: () => void = () => undefined,
  clock: TaskPollClock = browserClock,
): () => void {
  return startPolling(load, () => IDLE_TASK_REFRESH_MS, onError, onSettled, clock);
}
