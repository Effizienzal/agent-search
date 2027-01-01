#!/bin/sh
# Claude Code PreToolUse hook: rewrite simple grep/find/rg/fd Bash calls to
# ags and ask the user to confirm. Never auto-approves; complex shell
# commands are left completely untouched (exit 0, no output).
exec python3 -c '
import json, shlex, sys

def emit(cmd):
    out = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "updatedInput": {"command": cmd},
        }
    }
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")

def has_shell_meta(s):
    q = None
    i = 0
    while i < len(s):
        c = s[i]
        if q:
            if c == "\\" and q == "\"":
                i += 2
                continue
            if c == q:
                q = None
        else:
            if c in ("\"", "\x27"):
                q = c
            elif c in "|><;&`$()\n":
                return True
        i += 1
    return q is not None

def rewrite_grep(args):
    out = []
    for a in args:
        if a in ("-r", "-R", "-n", "--recursive", "--line-number"):
            continue
        if a in ("-l", "-c", "-o", "--json", "--files", "-0"):
            return None
        out.append(a)
    return "ags grep " + " ".join(shlex.quote(a) for a in out)

def rewrite_fd(args):
    out = []
    pattern = None
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-e", "--extension") and i + 1 < len(args):
            out += ["--ext", args[i + 1]]
            i += 2
        elif a in ("-d", "--max-depth") and i + 1 < len(args):
            v = args[i + 1]
            if not v.isdigit():
                return None
            out += ["--depth", ".." + v]
            i += 2
        elif a in ("-H", "--hidden"):
            out.append("--hidden")
            i += 1
        elif a in ("-I", "--no-ignore"):
            out.append("--no-ignore")
            i += 1
        elif a.startswith("-"):
            return None
        elif pattern is None:
            pattern = a
            i += 1
        else:
            out.append(a)
            i += 1
    if pattern is None:
        out.append("**")
    else:
        if any(ch in pattern for ch in "*?[]"):
            out.append(pattern)
        else:
            out.append("*" + pattern + "*")
    return "ags glob " + " ".join(shlex.quote(a) for a in out)

def rewrite_find(args):
    out = []
    i = 0
    min_d = None
    max_d = None
    while i < len(args):
        a = args[i]
        if a in ("-name", "-iname") and i + 1 < len(args):
            out += ["--name", args[i + 1]]
            i += 2
        elif a == "-type" and i + 1 < len(args):
            if args[i + 1] == "f":
                pass
            else:
                return None
            i += 2
        elif a in ("-maxdepth", "-mindepth") and i + 1 < len(args):
            v = args[i + 1]
            if not v.isdigit():
                return None
            if a == "-maxdepth":
                max_d = v
            else:
                min_d = v
            i += 2
        elif a.startswith("-"):
            return None
        elif not any(x == "--root" for x in out):
            out += ["--root", a]
            i += 1
        else:
            i += 1
    if min_d is not None or max_d is not None:
        if min_d is not None and max_d is not None:
            depth = min_d + ".." + max_d
        elif max_d is not None:
            depth = ".." + max_d
        else:
            depth = min_d + ".."
        out += ["--depth", depth]
    return "ags find " + " ".join(shlex.quote(a) for a in out)

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

if not isinstance(data, dict) or data.get("tool_name") != "Bash":
    sys.exit(0)
tool_input = data.get("tool_input")
if not isinstance(tool_input, dict):
    sys.exit(0)
cmd = tool_input.get("command")
if not isinstance(cmd, str):
    sys.exit(0)
stripped = cmd.strip()
if not stripped or has_shell_meta(stripped):
    sys.exit(0)
try:
    tokens = shlex.split(stripped)
except Exception:
    sys.exit(0)
if not tokens:
    sys.exit(0)
base = tokens[0].rsplit("/", 1)[-1]
rest = tokens[1:]
if base in ("grep", "rg"):
    new = rewrite_grep(rest)
elif base in ("fd", "fdfind"):
    new = rewrite_fd(rest)
elif base == "find":
    new = rewrite_find(rest)
else:
    sys.exit(0)
if not new:
    sys.exit(0)
emit(new)
'
