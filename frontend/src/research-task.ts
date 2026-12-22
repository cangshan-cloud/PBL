export type PollableTask = { status: string };

// A failed status request can leave the last observed Run pending even after it finishes.
export function latestResearchTask<T extends PollableTask & { id: string }>(
  submitted: T | null, tasks: readonly T[], polling: boolean,
): T | null {
  if (!submitted || polling || !["pending", "running"].includes(submitted.status)) return submitted;
  const match = tasks.find(item => item.id === submitted.id);
  if (!match || (submitted.status === "running" && match.status === "pending")) return submitted;
  return match;
}

export async function pollResearchTask<T extends PollableTask>(
  initial: T,
  load: () => Promise<T>,
  onUpdate: (task: T) => void,
  isCurrent: () => boolean,
  delay: () => Promise<void>,
): Promise<T | null> {
  let task = initial;
  while (task.status === "pending" || task.status === "running") {
    await delay();
    if (!isCurrent()) return null;
    const next = await load();
    if (!isCurrent()) return null;
    task = next;
    onUpdate(task);
  }
  return task;
}
