import assert from "node:assert/strict";
import test from "node:test";
import { latestResearchTask, pollResearchTask } from "../src/research-task.ts";

type Task = { status: string; id: string };
const pending: Task = { status: "pending", id: "run-1" };

test("a broken status poll recovers only the submitted Run from the task center", async () => {
  const other = { id: "run-2", status: "success" };
  const cancelled = { ...pending, status: "cancelled" };
  await assert.rejects(pollResearchTask(pending, async () => { throw new Error("offline"); },
    () => assert.fail("no response"), () => true, async () => undefined), /offline/);
  assert.equal(latestResearchTask(pending, [other], false), pending);
  assert.equal(latestResearchTask(pending, [other, cancelled], false), cancelled);
  assert.equal(latestResearchTask(null, [other, cancelled], false), null);
});

test("an older task list cannot regress a live poll or a terminal result", () => {
  const running = { ...pending, status: "running" };
  const completed = { ...pending, status: "success" };
  assert.equal(latestResearchTask(running, [pending], true), running);
  assert.equal(latestResearchTask(running, [pending], false), running);
  assert.equal(latestResearchTask(completed, [pending], false), completed);
});

test("polling publishes only current-session updates until completion", async () => {
  const updates: string[] = [];
  const states: Task[] = [{ ...pending, status: "running" }, { ...pending, status: "success" }];
  const result = await pollResearchTask(pending, async () => states.shift()!, task => updates.push(task.status), () => true, async () => undefined);
  assert.equal(result?.status, "success");
  assert.deepEqual(updates, ["running", "success"]);
});

test("session invalidated during delay makes no more requests", async () => {
  let current = true;
  let requests = 0;
  const result = await pollResearchTask(pending, async () => { requests += 1; return pending; }, () => assert.fail("stale update"), () => current, async () => { current = false; });
  assert.equal(result, null);
  assert.equal(requests, 0);
});

test("session invalidated during request discards late response", async () => {
  let current = true;
  let release!: (task: Task) => void;
  let requestStarted!: () => void;
  const started = new Promise<void>(resolve => { requestStarted = resolve; });
  const response = new Promise<Task>(resolve => { release = resolve; });
  const resultPromise = pollResearchTask(pending, () => { requestStarted(); return response; }, () => assert.fail("stale update"), () => current, async () => undefined);
  await started;
  current = false;
  release({ ...pending, status: "success" });
  assert.equal(await resultPromise, null);
});
