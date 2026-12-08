#!/usr/bin/env python3
"""hardline doctor: is the Stop hook mounted wherever your Antigravity sessions run, and in pi?

  python3 discipline_doctor.py          report: install, T3 Code profiles, pi, nudges recorded so far
  python3 discipline_doctor.py --fix    also create the T3 Code links that are missing

Registered as a SessionStart hook (--hook) it stays silent while everything is in place.
When the Stop hook's script has gone missing, a T3 Code profile is not linked to your
hooks, or a rule file is larger than Antigravity reads, it shows the user, not the model,
a one-line warning. It can only speak in sessions that load your hooks: a session inside
an unlinked T3 Code profile has none and stays silent, so run the report yourself after
changing your T3 Code setup. Nothing is ever changed unless you pass --fix.
"""
import glob, json, os, re, shlex, sys, time

CONFIG_DIR = os.path.expanduser("~/.gemini/config")
OFF_FILE = os.path.join(CONFIG_DIR, "DISCIPLINE_HOOK_OFF")
STOP_HOOK = "discipline_stop.py"
NUDGE_TAG = "[DISCIPLINE_CHECK]"
# What the Stop hook takes for its own nudge: not a relayed report (a subagent's, or a background task's result) that
# quotes the tag without the hook's framing. The same test as in discipline_stop.py, which this script does not import.
NUDGE_FRAME = "Stop hook blocked termination: " + NUDGE_TAG
RELAYED_RE = re.compile(r"<SYSTEM_MESSAGE>\s*\[Message\] ")
# What the Stop hook can say, and a phrase of each message, for the breakdown in the report
NUDGE_KINDS = (("verification", "No verification command"), ("review", "major threshold"),
               ("second-hand", "not opened yourself"), ("self-challenge", "challenge it once"))
REPORT_DAYS = 14
RULE_FILES = ("AGENTS.md", "GEMINI.md")
RULE_FILE_LIMIT = 24000  # bytes of one rule file that Antigravity loads; the rest is cut off
# T3 Code gives Antigravity a private profile per provider instance and does not share hooks with it.
T3_PROFILES = os.path.expanduser("~/.t3/userdata/providers/antigravity/*/config")
TRANSCRIPTS = {
    "Antigravity CLI": "~/.gemini/antigravity-cli/brain",
    "Antigravity app": "~/.gemini/antigravity/brain",
    "T3 Code": "~/.t3/userdata/providers/antigravity/*/antigravity-acp/brain",
}
# pi asks the same Stop hook script through the extension in pi/hardline
PI_EXTENSION = os.path.expanduser("~/.pi/agent/extensions/hardline")
PI_SESSIONS = os.path.expanduser("~/.pi/agent/sessions")


def read_hooks():
    with open(os.path.join(CONFIG_DIR, "hooks.json"), encoding="utf-8") as f:
        return json.load(f)


def commands(hooks, event=None):
    """Every command of every enabled hook (optionally of one event), whatever shape the file has."""
    out = []
    for spec in hooks.values() if isinstance(hooks, dict) else []:
        if not isinstance(spec, dict) or spec.get("enabled", True) is False:
            continue
        for name, handlers in spec.items():
            if (event and name != event) or not isinstance(handlers, list):
                continue
            for h in handlers:  # a flat handler, or a {"matcher": ..., "hooks": [...]} group
                group = h.get("hooks") if isinstance(h, dict) and isinstance(h.get("hooks"), list) else [h]
                out += [g["command"] for g in group if isinstance(g, dict) and isinstance(g.get("command"), str)]
    return out


def words(command):
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def stop_command(hooks):
    """The enabled Stop command that runs the hook, or '' when there is none."""
    return next((c for c in commands(hooks, "Stop") if STOP_HOOK in c), "")


def script_path(command):
    """Where the Stop command expects the hook script, resolved the way the hook runner would."""
    word = next((w for w in words(command) if w.endswith(STOP_HOOK)), STOP_HOOK)
    return os.path.normpath(os.path.join(CONFIG_DIR, os.path.expandvars(os.path.expanduser(word))))


def shared_files(hooks):
    """hooks.json plus every file inside the config dir that an enabled command names by relative path."""
    found = set()
    for command in commands(hooks):
        for word in words(command):
            rel = os.path.normpath(word)
            if os.path.isabs(word) or word.startswith(("~", "$", "-")) or rel.startswith(".."):
                continue
            if os.path.isfile(os.path.join(CONFIG_DIR, rel)):
                found.add(rel)
    return ["hooks.json"] + sorted(found - {"hooks.json"})


def install_problems():
    try:
        hooks = read_hooks()
    except Exception:
        return [f"hooks.json is missing or not valid JSON in {CONFIG_DIR}"]
    command = stop_command(hooks)
    if not command:
        return [f"hooks.json does not run {STOP_HOOK} on Stop (not registered, or disabled)"]
    if not os.path.isfile(script_path(command)):
        return [f"{STOP_HOOK} is missing: {script_path(command)}"]
    return []


def t3_state():
    """(profile config dir, file, state) for each file a T3 Code profile should share with the install."""
    try:
        names = shared_files(read_hooks())
    except Exception:
        return []  # no usable hooks.json to share
    rows = []
    for d in sorted(glob.glob(T3_PROFILES)):
        for name in names:
            link, target = os.path.join(d, name), os.path.join(CONFIG_DIR, name)
            if os.path.exists(link) and os.path.samefile(link, target):
                state = "ok"
            elif os.path.islink(link) and not os.path.exists(link):
                state = "broken"  # a link whose target is gone
            elif os.path.lexists(link):
                state = "other"  # a real file, or a link to another existing file: yours, left alone
            else:
                state = "missing"
            rows.append((d, name, state))
    return rows


def fix_t3():
    """Create the missing links and re-point the broken ones. Returns (links made, failures)."""
    made, failed = [], []
    for d, name, state in t3_state():
        if state not in ("missing", "broken"):
            continue
        link = os.path.join(d, name)
        try:
            if state == "broken":
                os.remove(link)
            os.makedirs(os.path.dirname(link), exist_ok=True)
            os.symlink(os.path.join(CONFIG_DIR, name), link)
            made.append(link)
        except OSError as e:
            failed.append(f"{link}: {e.strerror or e}")
    return made, failed


def oversized_rules(workspaces):
    """Rule files Antigravity will cut off: the global ones and each workspace's, up to its repository root."""
    dirs = [os.path.dirname(CONFIG_DIR), CONFIG_DIR]
    for ws in workspaces:
        if not isinstance(ws, str) or not ws:
            continue
        chain, d = [], os.path.realpath(ws)
        while len(chain) < 12:
            chain.append(d)
            if os.path.exists(os.path.join(d, ".git")) or os.path.dirname(d) == d:
                break
            d = os.path.dirname(d)
        if not os.path.exists(os.path.join(chain[-1], ".git")):
            chain = chain[:1]  # not inside a repository: only the directory itself is read
        dirs += chain
    found, seen = [], set()
    for d in dirs:
        for name in RULE_FILES:
            path = os.path.join(d, name)
            try:
                real, size = os.path.realpath(path), os.path.getsize(path)
            except OSError:
                continue
            if size > RULE_FILE_LIMIT and real not in seen:
                seen.add(real)
                found.append((path, size))
    return found


def truncation_notice(path, size):
    return f"{path} is {size:,} bytes, but Antigravity reads only the first {RULE_FILE_LIMIT:,} of a rule file; the rest never reaches the model"


def profile_name(config_dir):
    return os.path.basename(os.path.dirname(config_dir))[:8]


def warnings(workspaces=()):
    """What a session is told at start: losses that happen silently, never your own deliberate choices.

    Switching the hook off or keeping your own files in a profile is your choice; the report covers those.
    """
    out = []
    try:
        command = stop_command(read_hooks())
    except Exception:
        command = ""
    if command and not os.path.isfile(script_path(command)):
        out.append(f"{STOP_HOOK} is missing, so the Stop hook cannot run")
    unlinked = sorted({profile_name(d) for d, _, state in t3_state() if state in ("missing", "broken")})
    if unlinked:
        out.append("T3 Code profile%s not linked to your hooks; run: python3 %s --fix" % (
            "s " + ", ".join(unlinked) + " are" if len(unlinked) > 1 else " " + unlinked[0] + " is",
            shlex.quote(os.path.join(CONFIG_DIR, "discipline_doctor.py"))))
    out += [truncation_notice(path, size) for path, size in oversized_rules(workspaces)]
    return out


def self_test():
    """Run the registered Stop command on a made-up unverified edit; a working hook must nudge.

    Returns (True, False, or None when it cannot be judged; detail).
    """
    import subprocess, tempfile  # only the report needs these, not every session start
    if os.path.exists(OFF_FILE):
        return None, "skipped while the kill switch is on"
    command = stop_command(read_hooks())
    with tempfile.TemporaryDirectory() as tmp:
        ws, transcript = os.path.join(tmp, "ws"), os.path.join(tmp, "transcript_full.jsonl")
        os.makedirs(ws)
        steps = [
            {"type": "USER_INPUT", "content": "self-test"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [
                {"name": "write_file", "args": {"Path": os.path.join(ws, "a.py"), "Content": "x = 1\n" * 8}}]},
            {"type": "PLANNER_RESPONSE", "content": "Done."},
        ]
        with open(transcript, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(s) + "\n" for s in steps))
        payload = {"hookEventName": "Stop", "terminationReason": "NO_TOOL_CALL", "fullyIdle": True, "continuationActive": False,
                   "conversationId": "self-test", "rootConversationId": "self-test", "transcriptPath": transcript,
                   "artifactDirectoryPath": "", "cwd": ws, "workspacePaths": [ws]}
        try:
            r = subprocess.run(command, shell=True, cwd=CONFIG_DIR, input=json.dumps(payload).encode("utf-8"),
                               capture_output=True, timeout=20)
            answer = json.loads(r.stdout.decode("utf-8", "replace") or "null")
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"
    if isinstance(answer, dict) and answer.get("decision") == "continue" and NUDGE_TAG in str(answer.get("reason", "")):
        return True, "nudged as expected"
    return False, "exit %s, answered %s %s" % (r.returncode, r.stdout.decode("utf-8", "replace").strip()[:80] or "nothing",
                                               r.stderr.decode("utf-8", "replace").strip()[-120:])


def is_nudge(line):
    """Whether a recorded SYSTEM_MESSAGE step carrying the tag is the hook's own nudge; one that cannot be read counts."""
    try:
        text = str(json.loads(line).get("content", ""))
    except (ValueError, AttributeError):
        return True
    return NUDGE_FRAME in text or not RELAYED_RE.search(text)


def nudge_report():
    """Per product: sessions touched in the window, their user turns, and the nudges recorded in them."""
    cut, rows = time.time() - REPORT_DAYS * 86400, []
    for label, root in TRANSCRIPTS.items():
        sessions = turns = nudges = 0
        kinds = [0] * len(NUDGE_KINDS)
        for path in glob.glob(os.path.join(os.path.expanduser(root), "*", ".system_generated", "logs", "transcript_full.jsonl")):
            t, n, k = 0, 0, [0] * len(NUDGE_KINDS)
            try:
                if os.path.getmtime(path) < cut:
                    continue
                with open(path, encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        head = line[:200].replace('": "', '":"')
                        if '"type":"USER_INPUT"' in head:
                            t += 1
                        elif '"type":"SYSTEM_MESSAGE"' in head and NUDGE_TAG in line and is_nudge(line):
                            n, k = n + 1, [count + (marker in line) for count, (_, marker) in zip(k, NUDGE_KINDS)]
            except OSError:
                continue
            if t:  # sessions without a user turn are subagents, where the hook stays out
                sessions, turns, nudges, kinds = sessions + 1, turns + t, nudges + n, [a + b for a, b in zip(kinds, k)]
        rows.append((label, sessions, turns, nudges, kinds))
    return rows


def pi_state():
    """(mark, text) for the pi extension, or None where pi is not set up."""
    if not os.path.isdir(os.path.dirname(os.path.dirname(PI_EXTENSION))):
        return None
    if not os.path.exists(os.path.join(PI_EXTENSION, "index.js")):
        return "--", "extension not installed (see the README to add it)"
    own, shared = (os.path.join(d, STOP_HOOK) for d in (PI_EXTENSION, CONFIG_DIR))
    if not os.path.exists(own) and not os.path.exists(shared):
        return "!!", f"extension has no {STOP_HOOK} to run"
    try:  # the extension prefers the script beside it, so an old copy there would hide updates to the shared one
        with open(own, "rb") as a, open(shared, "rb") as b:
            if a.read() != b.read():
                return "--", f"extension in place, but its own {STOP_HOOK} differs from the one in {CONFIG_DIR}"
    except OSError:
        pass
    return "ok", "extension in place"


def pi_nudge_report():
    """The same counts as nudge_report, from pi's session files, where a nudge is a `hardline` custom message."""
    cut, sessions, turns, nudges, kinds = time.time() - REPORT_DAYS * 86400, 0, 0, 0, [0] * len(NUDGE_KINDS)
    for path in glob.glob(os.path.join(PI_SESSIONS, "*", "*.jsonl")):
        t = 0
        try:
            if os.path.getmtime(path) < cut:
                continue
            with open(path, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(entry, dict):
                        continue
                    message = entry.get("message")
                    if entry.get("type") == "message" and isinstance(message, dict) and message.get("role") == "user":
                        t += 1
                    elif entry.get("type") == "custom_message" and entry.get("customType") == "hardline":
                        text = str(entry.get("content"))
                        nudges, kinds = nudges + 1, [count + (marker in text) for count, (_, marker) in zip(kinds, NUDGE_KINDS)]
        except OSError:
            continue
        sessions, turns = sessions + bool(t), turns + t
    return "pi", sessions, turns, nudges, kinds


def hook_main():
    """SessionStart: say nothing when healthy, otherwise show the user one line the model never reads.

    errorMessage is the step type that Antigravity delivers to the user without sending it to the model.
    """
    result = {}
    try:
        try:
            d = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
        except ValueError:
            d = {}  # the check does not depend on the payload
        d = d if isinstance(d, dict) else {}
        subagent = d.get("conversationId") and d.get("rootConversationId") and d["conversationId"] != d["rootConversationId"]
        workspaces = [d.get("cwd")] + (d["workspacePaths"] if isinstance(d.get("workspacePaths"), list) else [])
        found = [] if subagent else warnings(workspaces)
        if found:
            result = {"injectSteps": [{"errorMessage": {"userMessage": "hardline: " + "; ".join(found) + "."}}]}
    except Exception as e:  # a broken check must never hold up a session
        sys.stderr.write(f"discipline_doctor: {type(e).__name__}: {e}\n")
        result = {}
    sys.stdout.write(json.dumps(result) + "\n")
    return 0


def main(argv):
    if "--hook" in argv:
        return hook_main()
    if set(argv) - {"--fix"}:
        print(__doc__.strip())
        return 0 if set(argv) <= {"-h", "--help"} else 2
    made, failed = fix_t3() if "--fix" in argv else ([], [])
    install = install_problems()
    cut_off = [truncation_notice(path, size) for path, size in oversized_rules([os.getcwd()])]
    problems = install + [f"could not link {f}" for f in failed] + cut_off
    print(f"hardline doctor - install: {CONFIG_DIR}")
    for p in problems:
        print(f"  [!!] {p}")
    if not install:
        ok, detail = self_test()
        problems += ["self-test failed"] if ok is False else []
        print(f"  [{'ok' if ok else '--' if ok is None else '!!'}] Stop hook through its registered command: {detail}")
    print("  [--] kill switch is ON: the hook is disabled" if os.path.exists(OFF_FILE) else "  [ok] kill switch is off")
    rows = t3_state()
    print("T3 Code profiles: %d" % len({d for d, _, _ in rows}))
    for link in made:
        print(f"  [ok] linked {link}")
    for d in sorted({d for d, _, _ in rows}):
        mine = [(name, state) for dd, name, state in rows if dd == d]
        for name, state in mine:
            if state in ("missing", "broken"):
                problems.append(f"T3 Code profile {profile_name(d)}: {name} {state}")
                print(f"  [!!] {profile_name(d)}: {name} is {state} (run with --fix)")
            elif state == "other":
                print(f"  [--] {profile_name(d)}: has its own {name}, left alone")
        if all(state == "ok" for _, state in mine):
            print(f"  [ok] {profile_name(d)}: shares {', '.join(name for name, _ in mine)}")
    pi = pi_state()
    if pi:
        problems += [f"pi: {pi[1]}"] if pi[0] == "!!" else []
        print(f"pi:\n  [{pi[0]}] {pi[1]}")
    print(f"Nudges recorded in sessions active in the last {REPORT_DAYS} days:")
    for label, sessions, turns, nudges, kinds in nudge_report() + ([pi_nudge_report()] if pi else []):
        found = ", ".join(f"{name} {count}" for (name, _), count in zip(NUDGE_KINDS, kinds))
        print(f"  {label:16s} sessions {sessions:4d}  turns {turns:5d}  nudges {nudges:4d}  ({found})")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
