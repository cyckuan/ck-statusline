#!/usr/bin/env python3
"""Tests for ck-statusline's three scripts: statusline.js, set-mode.js, uninstall.js.

Run:  python3 tests/test_scripts.py

Each check prints "ok" or "FAIL"; the script exits non-zero if any check fails.
Everything runs in a temporary directory: CLAUDE_PLUGIN_ROOT points at a copy of
config/, HOME points at a fake home, and the git repo used for the branch/remote
checks is a throwaway local repo (no network).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(REPO, "scripts")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
failures = 0


def check(name, cond, detail=""):
    global failures
    if cond:
        print(f"ok   {name}")
    else:
        failures += 1
        print(f"FAIL {name}" + (f"  -- {detail}" if detail else ""))


def plain(s):
    return ANSI.sub("", s)


def make_root(tmp):
    """A copy of the plugin config in a temp dir, with fresh state files."""
    root = os.path.join(tmp, "plugin")
    shutil.copytree(os.path.join(REPO, "config"), os.path.join(root, "config"))
    with open(os.path.join(root, "config", "cumulative-tokens.json"), "w") as f:
        json.dump({"input": 0, "output": 0}, f)
    with open(os.path.join(root, "config", "sparkline.json"), "w") as f:
        json.dump({"cpu": [], "mem": []}, f)
    return root


def env_for(tmp, root):
    env = dict(os.environ)
    env["HOME"] = os.path.join(tmp, "home")
    env["CLAUDE_PLUGIN_ROOT"] = root
    env["GIT_CONFIG_GLOBAL"] = os.path.join(tmp, "gitconfig")
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["CK_BUTTONS"] = "0"  # the X C A buttons lead the line inside tmux; tests of the rest run without them
    os.makedirs(env["HOME"], exist_ok=True)
    open(env["GIT_CONFIG_GLOBAL"], "a").close()
    return env


def run_node(script, env, args=(), stdin=""):
    return subprocess.run(["node", os.path.join(SCRIPTS, script), *args], input=stdin,
                          capture_output=True, text=True, env=env, timeout=20)


def statusline(env, data):
    return run_node("statusline.js", env, stdin=json.dumps(data) if not isinstance(data, str) else data)


def git(cwd, env, *args):
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)


def write_transcript(path, start):
    ts = start.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    lines = [
        {"timestamp": ts, "message": {"role": "user", "content": "hi"}},
        {"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Agent"}],
                     "usage": {"input_tokens": 1000, "cache_creation_input_tokens": 2000,
                               "cache_read_input_tokens": 3000, "output_tokens": 500}}},
        {"message": {"role": "user", "content": "next"}},
        {"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Agent"}],
                     "usage": {"input_tokens": 1000, "cache_creation_input_tokens": 0,
                               "cache_read_input_tokens": 0, "output_tokens": 500}}},
        {"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Agent"}]}},
        {"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Bash"}]}},
    ]
    with open(path, "w") as f:
        for line in lines:
            f.write(json.dumps(line, separators=(",", ":")) + "\n")


def test_statusline(tmp):
    root = make_root(tmp)
    env = env_for(tmp, root)

    # A local git repo with an origin remote and a tracking ref one commit ahead.
    repo = os.path.join(tmp, "myrepo")
    os.makedirs(repo)
    git(repo, env, "init", "-q", "-b", "main")
    git(repo, env, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "a")
    git(repo, env, "remote", "add", "origin", "git@github.com:someone/myrepo.git")
    git(repo, env, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "b")
    git(repo, env, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(repo, env, "reset", "-q", "--hard", "HEAD~1")

    transcript = os.path.join(tmp, "session.jsonl")
    write_transcript(transcript, datetime.now(timezone.utc) - timedelta(minutes=75))

    data = {
        "model": {"id": "claude-opus-4-6", "display_name": "Opus 4.6"},
        "workspace": {"current_dir": repo},
        "transcript_path": transcript,
        "context_window": {"remaining_percentage": 100},
        "cost": {"total_cost_usd": 1.234},
    }
    r = statusline(env, data)
    out = plain(r.stdout)
    check("statusline: exits 0 on valid input", r.returncode == 0, r.stderr)
    check("statusline: model id formatted as 'opus 4.6'", "opus 4.6" in out, out)
    check("statusline: context bar 0% when 100% remaining", "░" * 10 + " 0%" in out, out)
    check("statusline: harness cost shown as $1.23", "$1.23" in out, out)
    check("statusline: agents turn/total is 2/3", "2/3 agents" in out, out)
    check("statusline: 4 tool calls counted", "4t" in out, out)
    check("statusline: elapsed is 1h15m", "1h15m" in out, out)
    check("statusline: session tokens 8.0k", "ses 8.0k" in out, out)
    check("statusline: i:o ratio 7", "i:o 7" in out, out)
    check("statusline: cwd basename shown", "myrepo" in out, out)
    check("statusline: branch shown", "| main" in out, out)
    check("statusline: ssh remote turned into https url", "https://github.com/someone/myrepo" in out, out)
    check("statusline: 1 behind origin", "1 behind" in out, out)
    check("statusline: cpu and mem shown", "cpu " in out and "mem " in out, out)
    check("statusline: badge first", out.startswith(" 88 "), repr(out[:10]))

    cum = json.load(open(os.path.join(root, "config", "cumulative-tokens.json")))
    check("statusline: cumulative tokens persisted", cum["input"] + cum["output"] == 8000, cum)
    statusline(env, data)
    cum2 = json.load(open(os.path.join(root, "config", "cumulative-tokens.json")))
    check("statusline: same session not double-counted", cum2["input"] + cum2["output"] == 8000, cum2)
    spark = json.load(open(os.path.join(root, "config", "sparkline.json")))
    check("statusline: sparkline history recorded", len(spark["cpu"]) == 2 and len(spark["mem"]) == 2, spark)

    # Context bar: 58.25% remaining -> half of usable context used.
    r = statusline(env, {**data, "context_window": {"remaining_percentage": 58.25}})
    check("statusline: context bar 50% at 58.25% remaining", "█████░░░░░ 50%" in plain(r.stdout), plain(r.stdout))

    # Context window in brackets after the model: the window the session really has. context_window_size is the
    # model's full window (1M even when the session is held to 400k); used_percentage is of the real window, so the
    # real window is worked out from total_input_tokens and used_percentage.
    def cw(tokens, used, size=1_000_000):
        return {"remaining_percentage": None if used is None else 100 - used, "context_window_size": size,
                "total_input_tokens": tokens, "used_percentage": used}
    check("statusline: no size bracket without context_window", "opus 4.6 [" not in out, out)
    cases = (
        ("real session: 179941 tokens at 45% of a 1M model", cw(179_941, 45), "[400k]"),
        ("1M window really in use", cw(500_000, 50), "[1M]"),
        ("200k window", cw(100_000, 50, 200_000), "[200k]"),
        ("low use still resolves (4000 at 1%)", cw(4_000, 1), "[400k]"),
        ("a window not in the usual set (150000 at 50%)", cw(150_000, 50), "[300k]"),
    )
    for i, (name, ctx, shown) in enumerate(cases):
        r = statusline(env, {**data, "session_id": f"s{i}", "context_window": ctx})
        check(f"statusline: {name} shown as 'opus 4.6 {shown}'", f"opus 4.6 {shown}" in plain(r.stdout), plain(r.stdout))
    r = statusline(env, {**data, "session_id": "fresh", "context_window": cw(0, None)})
    check("statusline: no bracket before the first reply (never the model's full window)", "opus 4.6 [" not in plain(r.stdout), plain(r.stdout))
    r = statusline(env, {**data, "session_id": "s0", "context_window": cw(0, None)})
    check("statusline: the last known window is kept for the same session", "opus 4.6 [400k]" in plain(r.stdout), plain(r.stdout))
    r = statusline(env, {k: v for k, v in data.items() if k != "model"} | {"session_id": "s0b", "context_window": cw(179_941, 45)})
    check("statusline: window shown alone when there is no model", "[400k]" in plain(r.stdout), plain(r.stdout))

    # Cost estimated from transcript tokens when the harness gives none (opus rates).
    nocost = {k: v for k, v in data.items() if k != "cost"}
    r = statusline(env, nocost)
    # opus: 2000*15 + 2000*18.75 + 3000*1.5 + 1000*75 = 147000 / 1e6 = $0.147
    check("statusline: cost estimated from tokens ($0.15)", "$0.15" in plain(r.stdout), plain(r.stdout))

    # Cost notification thresholds.
    r = statusline(env, {**data, "cost": {"total_cost_usd": 25}})
    check("statusline: critical cost blinks red", "\x1b[5;1;31m$25.0" in r.stdout, repr(r.stdout))

    # Stop tag (agent-gm stoptag.py) shown first, in its colour, for this session only.
    wl = os.path.join(env["HOME"], ".claude", "worklog")
    os.makedirs(wl, exist_ok=True)
    with open(os.path.join(wl, "stoptag.json"), "w") as f:
        json.dump({"sess-1": {"tag": "WAITING FOR DECISION", "ansi": "1;38;5;208"},
                   "sess-2": {"tag": "BLOCKED", "ansi": "1m;rm -rf"}}, f)
    r = statusline(env, {**data, "session_id": "sess-1"})
    check("statusline: stop tag first, an orange square without words", r.stdout.startswith("\x1b[1;38;5;208m■\x1b[0m ") and "WAITING" not in r.stdout, repr(r.stdout[:60]))
    r = statusline(env, {**data, "session_id": "other"})
    check("statusline: no stop tag for another session", "■" not in r.stdout, repr(r.stdout[:60]))
    r = statusline(env, {**data, "session_id": "sess-2"})
    check("statusline: stop tag with a bad colour code is dropped", "■" not in r.stdout, repr(r.stdout[:60]))

    # Compact mode hides tokens and remote.
    layout_path = os.path.join(root, "config", "layout.json")
    layout = json.load(open(layout_path))
    layout["mode"] = "compact"
    json.dump(layout, open(layout_path, "w"))
    out = plain(statusline(env, data).stdout)
    check("statusline: compact mode hides tokens", "ses " not in out and "opus 4.6" in out, out)
    check("statusline: compact mode hides remote", "https://github.com" not in out, out)

    # Model ids with a date suffix and no minor version.
    r = statusline(env, {**data, "model": {"id": "claude-sonnet-4-20250514", "display_name": "Sonnet 4"}})
    out = plain(r.stdout)
    check("statusline: dated model id shows 'sonnet 4', not the date", "sonnet 4" in out and "20250514" not in out, out)
    r = statusline(env, {**data, "model": {"id": "something-else", "display_name": "Custom Model"}})
    check("statusline: unknown model id falls back to display name", "custom model" in plain(r.stdout), plain(r.stdout))

    # Edge cases: bad input, missing fields, transcript that is not .jsonl.
    r = statusline(env, "not json{")
    check("statusline: invalid JSON -> exit 0, no output", r.returncode == 0 and r.stdout == "", repr(r.stdout))
    r = statusline(env, {"workspace": {"current_dir": tmp}})
    out = plain(r.stdout)
    check("statusline: minimal input still renders cpu/mem/cwd", r.returncode == 0 and "cpu " in out and os.path.basename(tmp) in out, out)
    check("statusline: minimal input has no model/context/tokens", "ses " not in out and "%" in out and "░" not in out, out)
    bad = os.path.join(tmp, "secret.txt")
    with open(bad, "w") as f:
        f.write('{"type":"tool_use"}\n{"output_tokens":99}\n')
    r = statusline(env, {**nocost, "transcript_path": bad})
    out = plain(r.stdout)
    check("statusline: non-.jsonl transcript ignored", "t |" not in out and "ses " not in out, out)
    r = statusline(env, {**nocost, "transcript_path": os.path.join(tmp, "missing.jsonl")})
    check("statusline: missing transcript -> no crash", r.returncode == 0 and "ses " not in plain(r.stdout), plain(r.stdout))
    # A transcript path with a quote must not break the shell commands.
    odd = os.path.join(tmp, "it's; echo pwned.jsonl")
    write_transcript(odd, datetime.now(timezone.utc))
    out = plain(statusline(env, {**data, "transcript_path": odd}).stdout)
    check("statusline: quoted path is shell-escaped", "2/3 agents" in out and "4t" in out and "pwned" not in out, out)

    # Missing config files fall back to built-in defaults.
    for name in ("colors.json", "layout.json", "modelcost.json"):
        os.remove(os.path.join(root, "config", name))
    r = statusline(env, data)
    out = plain(r.stdout)
    check("statusline: works with config files missing", r.returncode == 0 and "opus 4.6" in out and "ACME" in out, out)


def test_set_mode(tmp):
    root = make_root(tmp)
    env = env_for(tmp, root)
    layout_path = os.path.join(root, "config", "layout.json")

    r = run_node("set-mode.js", env, ["less"])
    layout = json.load(open(layout_path))
    check("set-mode: 'less' -> compact", r.returncode == 0 and layout["mode"] == "compact", r.stdout + r.stderr)
    check("set-mode: keeps other layout keys", "order" in layout and layout["notifications"]["cost_warn"] == 5)
    r = run_node("set-mode.js", env, [" MORE "])
    check("set-mode: ' MORE ' -> verbose", r.returncode == 0 and json.load(open(layout_path))["mode"] == "verbose", r.stdout + r.stderr)
    check("set-mode: prints the new mode", "Statusline mode: verbose" in r.stdout, r.stdout)

    r = run_node("set-mode.js", env, ["bogus"])
    check("set-mode: bad argument -> exit 1 with usage", r.returncode == 1 and "Usage" in r.stderr, r.stderr)
    r = run_node("set-mode.js", env, [])
    check("set-mode: no argument -> exit 1", r.returncode == 1)
    check("set-mode: bad argument leaves layout alone", json.load(open(layout_path))["mode"] == "verbose")

    with open(layout_path, "w") as f:
        f.write("{broken")
    r = run_node("set-mode.js", env, ["less"])
    check("set-mode: corrupt layout -> exit 1", r.returncode == 1 and "Failed to update layout" in r.stderr, r.stderr)


def test_uninstall(tmp):
    root = make_root(tmp)
    env = env_for(tmp, root)
    claude_dir = os.path.join(env["HOME"], ".claude")
    settings_path = os.path.join(claude_dir, "settings.json")

    r = run_node("uninstall.js", env)
    check("uninstall: missing settings.json -> exit 1", r.returncode == 1 and "Failed to uninstall" in r.stderr, r.stderr)

    os.makedirs(claude_dir)
    with open(settings_path, "w") as f:
        json.dump({"statusLine": {"type": "command", "command": "node x"}, "model": "opus", "hooks": {"a": 1}}, f)
    r = run_node("uninstall.js", env)
    settings = json.load(open(settings_path))
    check("uninstall: exits 0", r.returncode == 0, r.stderr)
    check("uninstall: statusLine removed", "statusLine" not in settings, settings)
    check("uninstall: other settings kept", settings == {"model": "opus", "hooks": {"a": 1}}, settings)
    r = run_node("uninstall.js", env)
    check("uninstall: second run is harmless", r.returncode == 0 and json.load(open(settings_path)) == settings)

    with open(settings_path, "w") as f:
        f.write("{not json")
    r = run_node("uninstall.js", env)
    check("uninstall: corrupt settings -> exit 1, file untouched",
          r.returncode == 1 and open(settings_path).read() == "{not json", r.stderr)


def test_model_costs(tmp):
    """Rates come from ck-costmanager, the master table; this plugin's copy is only the fallback and must match it."""
    own = json.load(open(os.path.join(REPO, "config", "modelcost.json")))
    master = os.environ.get("CK_COSTMANAGER_ROOT") or os.path.expanduser("~/cc/tools/ck-costmanager")
    master_table = os.path.join(master, "config", "modelcost.json")
    if os.path.exists(master_table):
        check("modelcost: own copy matches ck-costmanager's master", own == json.load(open(master_table)),
              "update config/modelcost.json from " + master_table)
    else:
        print("skip modelcost: ck-costmanager is not on this machine")

    def load(env_extra):
        env = {k: v for k, v in os.environ.items() if k != "CK_COSTMANAGER_ROOT"}
        env.update(HOME=os.path.join(tmp, "home"), CLAUDE_PLUGIN_ROOT=REPO, **env_extra)
        r = subprocess.run(["node", "-e", "process.stdout.write(JSON.stringify(require(process.argv[1]).loadModelCosts()))",
                            os.path.join(SCRIPTS, "statusline.js")], env=env, capture_output=True, text=True)
        return json.loads(r.stdout or "null")

    os.makedirs(os.path.join(tmp, "home"), exist_ok=True)
    check("modelcost: without ck-costmanager, the own copy is used", load({}) == own)
    cm = os.path.join(tmp, "cm")
    os.makedirs(os.path.join(cm, "config"))
    fake = {"opus": {"input": 1, "output": 2, "cacheWrite": 3, "cacheRead": 4}}
    json.dump(fake, open(os.path.join(cm, "config", "modelcost.json"), "w"))
    check("modelcost: ck-costmanager's table is preferred", load({"CK_COSTMANAGER_ROOT": cm}) == fake)
    open(os.path.join(cm, "config", "modelcost.json"), "w").write("{broken")
    check("modelcost: a broken master falls back to the own copy", load({"CK_COSTMANAGER_ROOT": cm}) == own)


def test_focus(tmp):
    """The pane's focus (@focus) names the session; the folder is shown only when it differs (9 December 2026)."""
    root = make_root(tmp)
    env = env_for(tmp, root)
    bindir = os.path.join(tmp, "bin")
    os.makedirs(bindir)
    with open(os.path.join(bindir, "tmux"), "w") as f:
        f.write("#!/bin/sh\ncat \"$FAKE_FOCUS\" 2>/dev/null\n")
    os.chmod(os.path.join(bindir, "tmux"), 0o755)
    focus_file = os.path.join(tmp, "focus")
    env.update(PATH=bindir + os.pathsep + env["PATH"], TMUX_PANE="%2", FAKE_FOCUS=focus_file)
    work = os.path.join(tmp, "agent-gm")
    os.makedirs(work)
    data = {"workspace": {"current_dir": work}, "model": {"display_name": "Opus"}}
    plain = lambda: re.sub(r"\x1b\[[0-9;]*m", "", statusline(env, data).stdout)  # noqa: E731
    with open(focus_file, "w") as f:
        f.write("agent-md\n")
    check("focus differs from the folder: the focus, then the folder in brackets", "agent-md (in agent-gm)" in plain())
    with open(focus_file, "w") as f:
        f.write("agent-gm\n")
    out = plain()
    check("focus equals the folder: the name once", "agent-gm" in out and "(in " not in out)
    os.remove(focus_file)
    out = plain()
    check("no focus: the folder, as before", "agent-gm" in out and "(in " not in out)
    with open(focus_file, "w") as f:
        f.write("bad; rm -rf x\n")
    check("a focus that is not a plain name is ignored", "rm -rf" not in plain())
    env.pop("CK_BUTTONS")
    check("in tmux: buttons X | C | A come first, without brackets", plain().startswith("X | C | A | "), repr(plain()[:20]))
    env["CK_BUTTONS"] = "0"
    check("CK_BUTTONS=0 hides the buttons", "X | C | A" not in plain())
    env.pop("TMUX_PANE")
    check("outside tmux: the folder", "(in " not in plain())


def main():
    if shutil.which("node") is None:
        print("FAIL node is not installed")
        return 1
    for test in (test_statusline, test_set_mode, test_uninstall, test_model_costs, test_focus):
        with tempfile.TemporaryDirectory() as tmp:
            test(tmp)
    print(f"\n{'all checks passed' if failures == 0 else f'{failures} check(s) failed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
