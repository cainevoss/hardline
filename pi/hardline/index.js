"use strict";
/**
 * hardline for pi: the checks of hooks/discipline_stop.py, asked when the agent is about to settle.
 *
 * pi calls `agent_before_settle` at its last actionable boundary (pi 0.87.0 or later). This file rewrites
 * the session into the step shape that script already reads, runs it once, and hands a finding back as
 * one message with one continuation. The script itself keeps the "at most once per turn" promise: it
 * finds its own tag in that message. Whatever goes wrong here means no nudge, never a blocked agent.
 *
 * Install: copy this directory to ~/.pi/agent/extensions/hardline/. It runs the discipline_stop.py beside
 * it, or else the one in ~/.gemini/config/. Disable: create ~/.gemini/config/DISCIPLINE_HOOK_OFF.
 */
const { execFile } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const KIND = "hardline";
const TIMEOUT_MS = 8000; // pi puts no time limit on handlers, so the script gets one here
const hookCandidates = () => [
  path.join(__dirname, "discipline_stop.py"),
  path.join(os.homedir(), ".gemini", "config", "discipline_stop.py"),
];

function text(content) {
  if (typeof content === "string") return content;
  return (Array.isArray(content) ? content : []).filter((b) => b && b.type === "text").map((b) => b.text).join("\n");
}

/**
 * A pi tool call in the shape the hook reads, or null for an edit that failed and so changed nothing.
 * Apart from pi's own edit and write, tools are told apart by their arguments, not their names, so tools
 * that other extensions add are covered as well. A call the hook has no use for passes through unchanged.
 */
function toolCall(name, input, failed) {
  const a = input && typeof input === "object" ? input : {};
  if (name === "edit" || name === "write") {
    if (failed) return null;
    if (name === "write") return { name: "write_file", args: { Path: a.path, Content: a.content || "" } };
    const edits = Array.isArray(a.edits) ? a.edits : [{ oldText: a.oldText, newText: a.newText }];
    const pairs = edits.map((e) => ({ Target: (e && e.oldText) || "", Replacement: (e && e.newText) || "" }));
    return { name: "edit_file", args: { Path: a.path, Edits: pairs } };
  }
  if (/subagent|delegate/.test(name)) {
    // one agent, or several under tasks/chain; a call that names none only lists or manages agents
    const named = [a, ...(Array.isArray(a.tasks) ? a.tasks : []), ...(Array.isArray(a.chain) ? a.chain : [])]
      .map((t) => (t && (t.agent || t.name)) || "").filter((n) => typeof n === "string" && n);
    return named.length ? { name: "invoke_subagent", args: { TypeName: named.join(" "), Role: "" } } : { name, args: a };
  }
  if (typeof a.command === "string") return { name: "run_command", args: { CommandLine: a.command } };
  // a look-up, by search pattern or by a script that calls other tools: what it prints is first-hand, but it is not a
  // run of anything, so unlike a command it does not count as verification (the calls a script makes are followed one by one)
  const asked = typeof a.pattern === "string" ? a.pattern : typeof a.code === "string" ? a.code : null;
  if (asked !== null) return { name: "grep_search", args: { Query: asked, SearchPath: typeof a.path === "string" ? a.path : "" } };
  if (typeof a.path === "string") return { name: "read_file", args: { Path: a.path } };
  return { name, args: a };
}

/** Session entries on the current branch -> transcript steps, each result right after the call it answers. */
function toSteps(entries) {
  const list = (Array.isArray(entries) ? entries : []).filter(Boolean);
  const results = new Map();
  for (const entry of list) {
    if (entry.type === "message" && entry.message && entry.message.role === "toolResult") results.set(entry.message.toolCallId, entry.message);
  }
  const steps = [];
  for (const entry of list) {
    if (entry.type === "custom_message") {
      // only this extension's own nudge marks a turn as nudged; what other extensions say is not the hook's business
      if (entry.customType === KIND) steps.push({ type: "SYSTEM_MESSAGE", content: text(entry.content) });
      continue;
    }
    const message = entry.type === "message" ? entry.message : null;
    if (!message) continue;
    if (message.role === "user") steps.push({ type: "USER_INPUT", content: text(message.content) });
    if (message.role !== "assistant") continue;
    const calls = [];
    const outputs = [];
    for (const block of Array.isArray(message.content) ? message.content : []) {
      if (!block || block.type !== "toolCall") continue;
      const result = results.get(block.id);
      // calls a tool made on its own (a script calling edit or bash) are in the result's record, without their output
      const nested = result && result.nestedCalls && Array.isArray(result.nestedCalls.calls) ? result.nestedCalls.calls : [];
      const made = [[block, Boolean(result && result.isError), result ? text(result.content) : ""]];
      for (const call of nested) if (call) made.push([call, call.status === "error", ""]);
      for (const [call, failed, output] of made) {
        const mapped = toolCall(call.name, call.arguments, failed);
        if (!mapped) continue;
        calls.push(mapped);
        outputs.push(output);
      }
    }
    const step = { type: "PLANNER_RESPONSE", content: text(message.content) };
    if (calls.length) step.tool_calls = calls;
    steps.push(step);
    for (const output of outputs) steps.push({ type: "GENERIC", content: output });
  }
  return steps;
}

/** The hook's answer to one payload; an empty object when there is no script, no answer, or no answer in time. */
function runHook(payload, timeoutMs = TIMEOUT_MS) {
  const hook = hookCandidates().find((candidate) => fs.existsSync(candidate));
  if (!hook) return Promise.resolve({});
  return new Promise((resolve) => {
    const child = execFile("python3", [hook], { timeout: timeoutMs }, (error, stdout) => {
      try {
        resolve(error ? {} : JSON.parse(stdout));
      } catch {
        resolve({});
      }
    });
    child.stdin.on("error", () => {});
    child.stdin.end(JSON.stringify(payload));
  });
}

function hardline(pi) {
  pi.on("agent_before_settle", async (event, ctx) => {
    let dir;
    try {
      if (event.outcome && event.outcome !== "completed") return undefined; // a failed run gets no extra request
      const proposed = event.entries || [];
      if (proposed.some((e) => e && e.type === "custom_message" && e.customType === KIND)) return undefined; // a second copy already spoke
      if (!ctx.sessionManager.getSessionFile()) return undefined; // an unsaved child run, such as a subagent
      dir = fs.mkdtempSync(path.join(os.tmpdir(), "hardline-"));
      const transcript = path.join(dir, "transcript.jsonl");
      fs.writeFileSync(transcript, toSteps(ctx.sessionManager.getBranch()).map((step) => JSON.stringify(step)).join("\n") + "\n");
      const result = await runHook({ terminationReason: "NO_TOOL_CALL", fullyIdle: true, transcriptPath: transcript, cwd: ctx.cwd });
      if (result.decision !== "continue" || typeof result.reason !== "string") return undefined;
      return { entries: [...proposed, { type: "custom_message", customType: KIND, content: result.reason, display: true }], continue: true };
    } catch {
      return undefined;
    } finally {
      if (dir) fs.rmSync(dir, { recursive: true, force: true });
    }
  });
}

module.exports = hardline;
module.exports.toSteps = toSteps;
module.exports.runHook = runHook;
