#!/usr/bin/env python3
"""PreToolUse guard for Bash.

A tripwire against agent mistakes, not a sandbox: it reads the command text, so a script file the agent wrote and
then runs, or a path built at run time, is not seen. Limits are listed in docs/ENFORCEMENT.md.

Decisions: deny > ask > allow. An ask becomes a deny when nobody would see the prompt (wf.emit).
"""
import fnmatch
import glob
import os
import posixpath
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wf  # noqa: E402

wf.fail_closed()

ROOT = wf.repo_root()
POL = wf.policy()

OPS = sorted(["&>>", ";;&", "<<<", "&&", "||", ";;", ";&", "|&", ">>", ">|", "&>", ">&", "<&", "<>", "<<", ">(", "<(",
              "$(", ";", "&", "|", "(", ")", "<", ">", "\n", "`"], key=len, reverse=True)
SEPS = {";", "&&", "||", "|", "&", "(", ")", "\n", "|&", ";;", ";&", ";;&", "$(", ">(", "<(", "`"}
WRITE_REDIRS = {">", ">>", ">|", "&>", "&>>", "<>", ">&"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
KEYWORDS = {"if", "then", "do", "else", "elif", "while", "until", "{", "}", "!", "fi", "done", "esac"}
WRAPPERS_SIMPLE = {"nohup", "command", "exec", "builtin", "caffeinate"}
# A heredoc delimiter is one shell word, which can mix quoted and unquoted parts: `E"OF"` and `'E'OF` end at EOF.
HD_RE = re.compile(r"<<(?!<)(-?)[ \t]*((?:[^\s;&|<>()'\"\\`$]|\\.|'[^'\n]*'|\"[^\"\n]*\")+)")


def heredoc_word(word):
    """(delimiter, quoted) for a heredoc word: quotes and backslashes are removed, and any of them makes the body
    literal (no expansion)."""
    quoted = any(c in word for c in "'\"\\")
    return re.sub(r"\\(.)|'([^']*)'|\"([^\"]*)\"", lambda m: m.group(1) or m.group(2) or m.group(3) or "", word), quoted
RANK = {"user": 4, "hard": 4, "secret": 3, "ai": 2, "gated": 1, None: 0}
OPENERS = {"(", "$(", ">(", "<("}

CODE_FLAGS = {"python": {"-c"}, "node": {"-e", "--eval", "-p", "--print"}, "perl": {"-e", "-E"},
              "ruby": {"-e"}, "php": {"-r"}, "generic": {"-e"}}
WRITE_MECH = {
    "python": r"open\([^)]*(['\"])[rbt]*[wax+][rbt+]*\1|mode\s*=\s*['\"][^'\"]*[wax+]|\.write_(text|bytes)\(|"
              r"\.writelines?\(|\bshutil\b|\bos\.(remove|unlink|rename|renames|replace|rmdir|removedirs|makedirs|mkdir|"
              r"truncate|chmod|open|system|popen|link|symlink|exec\w*|spawn\w*)\b|\bsubprocess\b|\bpty\b|"
              r"\.(unlink|rename|replace|touch|mkdir|rmdir|symlink_to|hardlink_to|chmod)\(",
    "node": r"\bwrite(File|FileSync|Sync|v|vSync)?\b|appendFile|createWriteStream|\b(rm|rmSync|rmdir|rmdirSync|unlink|"
            r"unlinkSync|rename|renameSync|copyFile|copyFileSync|cp|cpSync|truncate|truncateSync|mkdir|mkdirSync|symlink|"
            r"symlinkSync|chmod|chmodSync|open|openSync)\b|child_process|\bexec(Sync|File|FileSync)?\b|"
            r"\bspawn(Sync)?\b|Bun\.(write|spawn|\$)|Deno\.(write\w*|remove|rename|run|Command)",
    "perl": r"\bopen\b|\bsysopen\b|\bunlink\b|\brename\b|\bsystem\b|\bexec\b|`|\bqx\b|\bmkdir\b|\brmdir\b|"
            r"\bchmod\b|\btruncate\b|\bFile::(Copy|Path)\b|\$\^I",
    "ruby": r"\bFile\.(write|open|delete|rename|unlink|truncate|chmod|symlink)|\bIO\.(write|popen)|\bFileUtils\b|"
            r"\bsystem\b|\bexec\b|`|%x|\.write\(|\bPathname\b.*\.(write|delete|rename|unlink)|\bspawn\b|"
            r"['\"][wa]\+?['\"]",
    "php": r"file_put_contents|\bfopen\b|\bfwrite\b|\bunlink\b|\brename\b|\bcopy\b|\bsystem\b|\bexec\b|shell_exec|"
           r"passthru|proc_open|popen|`",
    "awk": r"\bprint[^;}]*>|\bprintf[^;}]*>|\bsystem\s*\(|\|\s*getline|\|&|\bclose\s*\(",
}
WRITE_MECH["generic"] = "|".join(f"(?:{v})" for v in WRITE_MECH.values())

findings = []  # (decision, reason)


def add(decision, reason):
    if (decision, reason) not in findings:
        findings.append((decision, reason))


# --- paths -----------------------------------------------------------------------------------------------------

def expand(word, cwd):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=ROOT, PWD=cwd, HOME=os.path.expanduser("~"))
    out = re.sub(r"\$\{?(\w+)\}?", lambda m: env.get(m.group(1), m.group(0)), word)
    return os.path.expanduser(out)


def path_class(rel):
    """Class of one repo-relative path, including the bash-only `.ai/` rule."""
    if rel is None:
        return None
    cls = wf.classify(rel, POL)
    if cls in ("hard", "secret"):
        return cls
    if wf.match(rel, POL["bash_edit_only"]) and not wf.match(rel, POL["bash_edit_ok"]):
        return "ai"
    return cls


def strongest(classes):
    best = None
    for c in classes:
        if RANK[c] > RANK[best]:
            best = c
    return best


def protected_patterns():
    for key, cls in (("hard", "hard"), ("secrets", "secret"), ("bash_edit_only", "ai"), ("gated", "gated"),
                     ("append_only", "ai")):
        for p in POL[key]:
            yield p, cls


def reach(rel):
    """Strongest class of anything at or under rel (a directory reaches the protected paths inside it)."""
    if rel is None:
        return None
    classes = [path_class(rel)]
    if rel.lower().rstrip("/") == ".worktrees":
        rel = ""
    rel = wf.checkout_rel(rel)
    prefix = "" if rel == "" else rel.lower().rstrip("/") + "/"
    for p, cls in protected_patterns():
        q = p.lower()
        if any(c in q for c in "*?["):
            continue
        if q.startswith(prefix):
            classes.append(cls)
    return strongest(classes)


def target_class(word, cwd, recursive=False):
    """Class of a write target word: literal path, glob, or directory. Returns (class, label)."""
    w = expand(word, cwd)
    full = w if os.path.isabs(w) else os.path.join(cwd, w)
    if any(c in w for c in "*?["):
        classes = ["user"] if wf.user_safety_glob(full) else []
        for hit in glob.glob(full):
            if wf.user_safety_path(hit):
                classes.append("user")
                continue
            classes.append(reach(wf.rel_path(hit, ROOT)) if os.path.isdir(hit) else path_class(wf.rel_path(hit, ROOT)))
        base_rel = wf.rel_path(os.path.dirname(full) or cwd, ROOT)
        if base_rel is not None:
            pat = os.path.basename(full)
            for p, cls in protected_patterns():
                pp = p.rstrip("/")
                first = pp.split("/")[0] if base_rel == "" else None
                cands = [pp, os.path.basename(pp)] + ([first] if first else [])
                if any(fnmatch.fnmatchcase(c.lower(), pat.lower()) for c in cands if c):
                    if base_rel == "" or pp.lower().startswith(base_rel.lower() + "/"):
                        classes.append(cls)
        return strongest(classes), word
    rel = wf.rel_path(w, ROOT, cwd)
    real = os.path.realpath(full)
    if rel is None:
        if wf.user_safety_path(full):
            return "user", word
        if recursive and (real == "/" or ROOT.startswith(real.rstrip("/") + "/")):
            return "hard", word
        return None, word
    if rel == "" or os.path.isdir(real):
        return reach(rel), word
    return path_class(rel), word


def class_reason(cls, label):
    return {
        "user": f"`{label}` is the user's own Claude Code or git configuration: no agent changes it, by any route.",
        "hard": f"`{label}` is written only by scripts/verify.sh or by git itself, never by an agent.",
        "secret": f"`{label}` may hold secrets: agents never read or write it. Ask the human for what you need.",
        "ai": f"`{label}`: edit `.ai/` files with the Edit or Write tool so the file guard can check ledgers and ticks "
              "(only `.ai/evidence/` takes shell writes).",
        "gated": f"`{label}` is workflow configuration (gate 5): it needs the human's approval and an "
                 "`.ai/APPROVALS.md` row.",
    }[cls]


def apply_write(word, cwd, recursive=False, what="write"):
    cls, label = target_class(word, cwd, recursive)
    if cls is None:
        return
    add("ask" if cls == "gated" else "deny", f"Shell {what} to {class_reason(cls, label)}")


def secret_name(path, exists):
    """A secret by name. Dotfile and exact names (`.env`, `.npmrc`, `credentials.json`) always count; loose patterns
    (`*.key`, `id_rsa*`) only for a file that exists, so text like "event.key" is not a secret."""
    rel = wf.rel_path(path, ROOT)
    names = [os.path.basename(path.rstrip("/"))] + ([rel] if rel else [])
    if any(wf.match(n, POL["secret_ok"]) for n in names):
        return False
    for p in POL["secrets"]:
        loose = any(c in p for c in "*?[") and not p.startswith(".")
        if any(wf.match(n, [p]) for n in names) and (exists or not loose):
            return True
    return False


def secret_words(words, cwd):
    for w in words:
        for part in [w] + ([w.split("=", 1)[1]] if "=" in w else []):
            if not part or len(part) > 300 or "\n" in part:
                continue
            full = os.path.join(cwd, expand(part, cwd))
            if any(c in part for c in "*?["):
                hit = any(secret_name(h, True) for h in glob.glob(full))
            elif re.search(r"\s", part) and not os.path.lexists(full):
                hit = False
            else:
                hit = secret_name(full, os.path.lexists(full))
            if hit:
                add("deny", f"The command names `{part}`, which may hold secrets: agents never read or write it. "
                            "Ask the human for the value you need.")


# --- code inside interpreters ------------------------------------------------------------------------------------

def name_classes():
    names = {"verify.json": "hard"}
    for p, cls in protected_patterns():
        pp = p.rstrip("/")
        if any(c in pp for c in "*?["):
            continue
        base = os.path.basename(pp)
        if p.endswith("/"):
            if base.startswith(".") or "/" in pp:
                names[pp if "/" in pp else base] = max(cls, names.get(pp if "/" in pp else base), key=lambda c: RANK[c])
        else:
            names[base] = max(cls, names.get(base), key=lambda c: RANK[c])
    ai = os.path.join(ROOT, ".ai")
    if os.path.isdir(ai):
        for n in os.listdir(ai):
            if n.endswith(".md"):
                names.setdefault(n, "ai")
    return names


NAMES = name_classes()
LIT_RE = re.compile(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"")


def code_check(code, lang, cwd, label):
    """Interpreter code that names a protected path and has a write mechanism gets that path's class."""
    lits = [a or b for a, b in LIT_RE.findall(code)]
    classes = []
    for lit in lits + ["/".join(p) for p in zip(lits, lits[1:])] + ["/".join(p) for p in zip(lits, lits[1:], lits[2:])]:
        if lit and len(lit) < 300:
            cls, _ = target_class(lit, cwd)
            classes.append((cls, lit))
    for name, cls in NAMES.items():
        for m in re.finditer(r"(?<![\w.-])" + re.escape(name) + r"(?![\w-])(?!\.\w)", code):
            # `.ai/evidence/M1.md` names a file that takes shell writes, not the protected `.ai/` around it.
            token = posixpath.normpath(code[m.start():m.end() + len(re.match(r"[\w./-]*", code[m.end():]).group(0))])
            if not wf.match(token, POL["bash_edit_ok"]) or wf.match(token, POL["hard"]):
                classes.append((cls, name))
                break
    secret_words(re.findall(r"[\w./~-]+", code), cwd)
    hit = max(classes, key=lambda c: RANK[c[0]], default=(None, ""))
    if hit[0] is None:
        return
    if re.search(WRITE_MECH.get(lang, WRITE_MECH["generic"]), code):
        add("ask" if hit[0] == "gated" else "deny",
            f"{label} code names a protected path and can write files. {class_reason(hit[0], hit[1])} "
            "To only read it, use the Read tool.")


def lang_of(cmd):
    if re.fullmatch(r"python[\d.]*|pypy3?", cmd):
        return "python"
    if cmd in ("node", "deno", "bun", "tsx", "ts-node"):
        return "node"
    if cmd in ("perl", "ruby", "php"):
        return cmd
    if cmd in ("awk", "gawk", "mawk", "nawk"):
        return "awk"
    if cmd in ("osascript", "Rscript", "lua", "luajit", "tclsh", "jshell", "irb", "julia"):
        return "generic"
    return None


# --- lexing -------------------------------------------------------------------------------------------------------

def heredoc_substitutions(body):
    """The shell runs `$( )` and backticks inside an unquoted heredoc as it reads it, whatever command takes the
    text. A backslash-escaped `\\$` or `` \\` `` stays literal."""
    return inner_substitutions(re.sub(r"\\[\\$`]", "_", body))


def split_heredocs(text):
    """Replaces each heredoc with a `<< __HD<n>__` placeholder and returns the bodies, plus the command
    substitutions found in unquoted ones. Scans with quote state, so a `<<WORD` inside quotes, a comment or
    `$(( ))` is text, not a heredoc that would hide the lines after it."""
    out, bodies, subs, pending, quote, i, n = [], [], [], [], None, 0, len(text)
    while i < n:
        c = text[i]
        if quote == "'":
            quote = None if c == "'" else quote
            out.append(c)
            i += 1
        elif c == "\\" and i + 1 < n:
            out.append(text[i:i + 2])
            i += 2
        elif quote:  # '"' or "$'"
            if (c == '"' and quote == '"') or (c == "'" and quote == "$'"):
                quote = None
            out.append(c)
            i += 1
        elif text.startswith("$'", i):
            quote = "$'"
            out.append("$'")
            i += 2
        elif c in "'\"":
            quote = c
            out.append(c)
            i += 1
        elif c == "#" and (i == 0 or text[i - 1] in " \t\n;&|()"):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(text[i:j])
            i = j
        elif text.startswith("$((", i):
            depth, j = 0, i + 1
            while j < n:
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                j += 1
                if depth == 0:
                    break
            out.append(text[i:j])
            i = j
        elif c == "<" and (m := HD_RE.match(text, i)) and (i == 0 or text[i - 1] != "<"):
            delim, quoted = heredoc_word(m.group(2))
            pending.append((delim, bool(m.group(1)), quoted))
            out.append(f"<< __HD{len(bodies) + len(pending) - 1}__")
            i = m.end()
        elif c == "\n" and pending:
            out.append("\n")
            i += 1
            for delim, strip, quoted in pending:
                body = []
                while i < n:
                    j = text.find("\n", i)
                    line, i = (text[i:j], j + 1) if j >= 0 else (text[i:], n)
                    if (line.lstrip("\t") if strip else line) == delim:
                        break
                    body.append(line)
                bodies.append("\n".join(body))
                if not quoted:
                    subs.extend(heredoc_substitutions(bodies[-1]))
            pending = []
        else:
            out.append(c)
            i += 1
    bodies.extend("" for _ in pending)
    return "".join(out), bodies, subs


def expand_braces(word):
    """Bash brace expansion for an unquoted `{a,b}` word: `{git,push}` runs `git push`."""
    m = re.search(r"\{([^{}]*,[^{}]*)\}", word)
    if not m:
        return [word]
    return [w for alt in m.group(1).split(",") for w in expand_braces(word[:m.start()] + alt + word[m.end():])]


def substitution_end(s, start):
    """Index just past the `)` that closes a `$(` whose body starts at `start`. Parentheses inside quotes, after a
    backslash or in a `#` comment do not count, as in the shell: `$(printf \\); rm x)` runs `rm x`. Between `case`
    and `esac` a `)` ends a pattern, not the substitution."""
    depth, cases, j, n = 1, 0, start, len(s)
    while j < n:
        c = s[j]
        word = re.match(r"(case|esac)(?![\w-])", s[j:j + 5]) if (j == start or s[j - 1] in " \t\n;&|(") else None
        if word:
            cases += 1 if word.group(1) == "case" else -1 if cases else 0
            j += 4
            continue
        if cases and c in "()":
            j += 1
            continue
        if c == "\\":
            j += 2
            continue
        if c == "'":
            k = s.find("'", j + 1)
            j = n if k < 0 else k + 1
            continue
        if c == '"':
            k = j + 1
            while k < n and s[k] != '"':
                k += 2 if s[k] == "\\" else 1
            j = k + 1
            continue
        if c == "#" and (j == start or s[j - 1] in " \t\n;&|("):
            k = s.find("\n", j)
            j = n if k < 0 else k
            continue
        depth += {"(": 1, ")": -1}.get(c, 0)
        j += 1
        if depth == 0:
            return j
    return n + 1


def inner_substitutions(s):
    """Commands inside $( ... ) and backticks within a double-quoted string."""
    found, i = [], 0
    while i < len(s):
        if s.startswith("$(", i):
            j = substitution_end(s, i + 2)
            found.append(s[i + 2:j - 1])
            i = j
        elif s[i] == "`":
            j = s.find("`", i + 1)
            if j < 0:
                break
            found.append(s[i + 1:j])
            i = j + 1
        else:
            i += 1
    return found


def lex(s):
    toks, subs, cur, has, brace, i, n = [], [], [], False, False, 0, len(s)

    def flush():
        nonlocal cur, has, brace
        if has:
            word = "".join(cur)
            toks.extend((w, False) for w in (expand_braces(word) if brace else [word]))
        cur, has, brace = [], False, False
    while i < n:
        c = s[i]
        if c in " \t\r":
            flush()
            i += 1
        elif c == "\\" and i + 1 < n:
            if s[i + 1] != "\n":
                cur.append(s[i + 1])
                has = True
            i += 2
        elif c == "$" and s.startswith("$'", i):
            j, buf = i + 2, []
            while j < n and s[j] != "'":
                if s[j] == "\\" and j + 1 < n:
                    buf.append({"n": "\n", "t": "\t"}.get(s[j + 1], s[j + 1]))
                    j += 2
                    continue
                buf.append(s[j])
                j += 1
            if j >= n:
                raise ValueError("unbalanced $'...' quote")
            cur.append("".join(buf))
            has, i = True, j + 1
        elif c == "{" and not brace and not (cur and cur[-1] == "$") and re.match(r"\{[^{}\s'\"]*,[^{}\s]*\}", s[i:]):
            brace = True
            cur.append(c)
            has = True
            i += 1
        elif c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                raise ValueError("unbalanced single quote")
            cur.append(s[i + 1:j])
            has, i = True, j + 1
        elif c == '"':
            j, buf = i + 1, []
            while j < n and s[j] != '"':
                if s[j] == "\\" and j + 1 < n and s[j + 1] in '"\\$`\n':
                    buf.append(s[j + 1])
                    j += 2
                    continue
                buf.append(s[j])
                j += 1
            if j >= n:
                raise ValueError("unbalanced double quote")
            text = "".join(buf)
            subs.extend(inner_substitutions(text))
            cur.append(text)
            has, i = True, j + 1
        elif c == "#" and not has:
            while i < n and s[i] != "\n":
                i += 1
        else:
            op = next((o for o in OPS if s.startswith(o, i)), None)
            if op:
                if (op[0] in "<>" or op.startswith("&>")) and has and "".join(cur).isdigit():
                    cur, has = [], False
                flush()
                toks.append((op, True))
                i += len(op)
            else:
                cur.append(c)
                has = True
                i += 1
    flush()
    return toks, subs


# --- commands -----------------------------------------------------------------------------------------------------

def env_assign(a):
    """An environment assignment that switches off the git hooks: HUSKY=0, a hooksPath, or git config passed through
    the environment (`GIT_CONFIG_COUNT`/`KEY_n`/`VALUE_n`, `GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_GLOBAL`)."""
    name, _, val = a.partition("=")
    if (name.upper() == "HUSKY" and val.strip() == "0" or "hookspath" in a.lower()
            or re.match(r"GIT_CONFIG(_|$)", name.upper())):
        add("deny", f"`{a}` switches off or reroutes the git hooks that check every commit.")


def strip_prefix(argv):
    """Drop env assignments, wrappers and shell keywords in front of the real command."""
    i = 0
    while i < len(argv):
        a = argv[i]
        base = os.path.basename(a)
        if re.match(r"^[A-Za-z_]\w*=", a):
            env_assign(a)
            i += 1
        elif a in KEYWORDS:
            i += 1
        elif base == "sudo":
            add("deny", "No sudo: the agent works inside the project with the user's own rights.")
            return []
        elif base == "env":
            i += 1
            while i < len(argv) and (argv[i].startswith("-") or re.match(r"^[A-Za-z_]\w*=", argv[i])):
                a = argv[i]
                split = (argv[i + 1] if a in ("-S", "--split-string") and i + 1 < len(argv) else
                         a[2:] if a.startswith("-S") and len(a) > 2 else
                         a.split("=", 1)[1] if a.startswith("--split-string=") else None)
                if split is not None:
                    # `env -S 'git push'` runs the string as a command line: check it as one.
                    argv = argv[:i] + split.split() + argv[i + (2 if a in ("-S", "--split-string") else 1):]
                    continue
                if a in ("-u", "--unset", "-C", "--chdir"):
                    i += 1
                elif re.match(r"^[A-Za-z_]\w*=", argv[i]):
                    env_assign(argv[i])
                i += 1
        elif base in ("time", "nice", "ionice", "timeout", "stdbuf", "xargs", "arch") or base in WRAPPERS_SIMPLE:
            i += 1
            takes = {"nice": {"-n"}, "ionice": {"-c", "-n"}, "timeout": {"-s", "-k", "--signal", "--kill-after"},
                     "xargs": {"-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a"}, "arch": {"-e"}}.get(base, set())
            while i < len(argv) and argv[i].startswith("-") and argv[i] != "-":
                i += 2 if argv[i] in takes else 1
            if base == "timeout" and i < len(argv) and re.match(r"^\d+(\.\d+)?[smhd]?$", argv[i]):
                i += 1
            if base == "nice" and i < len(argv) and re.match(r"^-?\d+$", argv[i]):
                i += 1
        else:
            break
    return argv[i:]


def nonopts(args, takes=()):
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a == "--":
            out.extend(args[i + 1:])
            break
        if a.startswith("-") and a != "-":
            i += 2 if a in takes else 1
            continue
        out.append(a)
        i += 1
    return out


def opt_values(args, short, longs):
    """Values of a short option (`-o x`, `-ox`, a cluster `-sLo x`) and of long options (`--output x`, `--output=x`)."""
    out = []
    for k, a in enumerate(args):
        if a == "--":
            break
        if a.startswith("--"):
            name, eq, val = a.partition("=")
            if name in longs:
                out.extend([val] if eq else args[k + 1:k + 2])
        elif short and a.startswith("-") and len(a) > 1:
            body = a[1:]
            p = body.find(short)
            if p >= 0 and (p == 0 or body[:p].isalpha()):
                out.extend([body[p + 1:]] if body[p + 1:] else args[k + 1:k + 2])
    return out


def longopt(a, full, least):
    """git takes any unambiguous prefix of a long option: `--har` is `--hard`."""
    a = a.split("=", 1)[0]
    return len(a) >= least and full.startswith(a)


INCLUDE_KEY = re.compile(r"(include|includeif\..*)\.path$", re.I)
INCLUDE_MSG = ("No git config includes: an included file can set core.hooksPath or aliases that this guard never "
               "sees. Ask the human.")


def git_c(value):
    low = value.lower()
    if "hookspath" in low:
        add("deny", "Never point git at other hooks: `.githooks/` checks every commit.")
    if low.startswith("alias."):
        add("deny", "No git aliases from the command line: an alias can run any git command (`-c alias.p=push`).")
    if INCLUDE_KEY.match(low.split("=", 1)[0]):
        add("deny", INCLUDE_MSG)


COMMIT_ALL = "`git commit -a` stages every tracked change: stage explicit paths with `git add`, then commit."
CONFIG_VALUE_OPTS = ("-f", "--file", "--blob", "-t", "--type", "--default", "--comment", "--value")


def git_config(args, joined):
    vals = nonopts(args, CONFIG_VALUE_OPTS)
    verb = vals[0] if vals[:1] and vals[0] in ("set", "get", "unset", "list", "edit", "remove-section",
                                                  "rename-section") else None
    vals = vals[1:] if verb else vals
    # `--get <key> <value-pattern>` only reads: the second word filters values, it does not set one.
    reads = verb in ("get", "list") or any(a in ("-l", "--list") or longopt(a, "--get", 5) or
                                             longopt(a, "--get-all", 6) or longopt(a, "--get-regexp", 6) or
                                             longopt(a, "--get-urlmatch", 6) for a in args)
    if "hookspath" in joined.lower() and not reads and (len(vals) > 1 or re.search(r"--(unset|replace-all|add)",
                                                                                     joined) or verb == "unset"):
        add("deny", "Never point git at other hooks: `.githooks/` checks every commit.")
    if verb == "edit" or any(a == "-e" or longopt(a, "--edit", 4) for a in args):
        add("deny", "`git config --edit` changes the config in an editor the guard cannot see. Ask the human.")
    sections = verb in ("remove-section", "rename-section") or any(
        longopt(a, "--remove-section", 5) or longopt(a, "--rename-section", 5) for a in args)
    if sections and vals and vals[0].lower().split(".")[0] == "core":
        add("deny", "Removing or renaming the `core` config section drops core.hooksPath, the hooks that check "
                    "every commit.")
    if sections and len(vals) > 1 and re.match(r"(core|alias|include|includeif)(\.|$)", vals[1].lower()):
        add("deny", f"Renaming a config section to `{vals[1]}` turns its keys into hooks settings, aliases or "
                    "includes this guard never sees. Ask the human.")
    writes = not reads and (len(vals) > 1 or verb == "set" or any(a in ("--add", "--replace-all") for a in args))
    if vals and vals[0].lower().startswith("alias.") and writes:
        add("deny", "No new git aliases: an alias hides the command it runs from this guard. Use the full command.")
    if vals and INCLUDE_KEY.match(vals[0]) and writes:
        add("deny", INCLUDE_MSG)


def git_cmd(argv, cwd):
    i = 1
    while i < len(argv) and argv[i].startswith("-"):
        a = argv[i]
        if a in ("-c", "--config-env") and i + 1 < len(argv):
            git_c(argv[i + 1])
            i += 2
        elif a.startswith("-c") and len(a) > 2:  # git also takes the value attached: `-ccore.hooksPath=x`
            git_c(a[2:])
            i += 1
        elif a.startswith("--config-env="):
            git_c(a.split("=", 1)[1])
            i += 1
        elif a == "-C" and i + 1 < len(argv):
            cwd = os.path.join(cwd, expand(argv[i + 1], cwd))
            i += 2
        elif a in ("--git-dir", "--work-tree", "--namespace", "--exec-path", "--attr-source", "--super-prefix") \
                and i + 1 < len(argv):
            i += 2
        else:
            i += 1
    if i >= len(argv):
        return
    sub, args = argv[i], argv[i + 1:]
    if sub == "stage":
        sub = "add"
    joined = " ".join(args)
    for k, a in enumerate(args):
        if a.startswith(("--output=", "--output-directory=")):
            apply_write(a.split("=", 1)[1], cwd, recursive=True, what="git output")
        elif (a in ("--output", "--output-directory") or (a == "-o" and sub in ("format-patch", "archive"))) \
                and k + 1 < len(args):
            apply_write(args[k + 1], cwd, recursive=True, what="git output")
    if sub in ("push", "send-pack", "http-push"):
        add("deny", "Pushing is the human's action. Tell them the exact `git push` command.")
    elif sub == "reset" and any(longopt(a, o, 4) for a in args for o in ("--hard", "--merge", "--keep")):
        add("deny", "`git reset --hard` throws away work. Ask the human.")
    elif sub == "clean" and any(re.match(r"^-[a-zA-Z]*f", a) or longopt(a, "--force", 4) for a in args):
        add("deny", "`git clean -f` deletes untracked files for good. Ask the human.")
    elif sub == "stash" and (not args or args[0] not in ("list", "show")):
        add("deny", "No stash: it hides work from the verify stamp and from the human. Commit or leave it in place.")
    elif sub == "add":
        if any(a in ("-A", ".", "-u", ":/", "*", "./") or re.match(r"^-[a-zA-Z]*[Au]", a)
               or longopt(a, "--all", 3) or longopt(a, "--update", 3) or longopt(a, "--no-ignore-removal", 12)
               or longopt(a, "--pathspec-from-file", 11) for a in args) or any(
                a.startswith(":") or wf.rel_path(expand(a, cwd), ROOT, cwd) == "" for a in nonopts(args)):
            add("deny", "Stage explicit paths (`git add path/a path/b`), never everything: a stray file must not "
                        "ride along.")
        elif any(a == "-f" or longopt(a, "--force", 3) for a in args):
            add("ask", "`git add -f` stages an ignored file.")
    elif sub == "commit":
        j = 0
        while j < len(args):
            a = args[j]
            if longopt(a, "--no-verify", 9):
                add("deny", "Never skip the commit hooks.")
            elif a == "--all":
                add("deny", COMMIT_ALL)
            elif re.match(r"^-[a-zA-Z]+$", a):
                for ch in a[1:]:
                    if ch == "n":
                        add("deny", "Never skip the commit hooks (`-n` is `--no-verify`).")
                    if ch == "a":
                        add("deny", COMMIT_ALL)
                    if ch in "mFCct":
                        if ch == a[-1]:
                            j += 1
                        break
            elif a in ("--message", "--file", "--reuse-message", "--reedit-message", "--template"):
                j += 1
            j += 1
        add("ask", "Commits need the human's explicit approval of the files and message.")
    elif sub == "config":
        git_config(args, joined)
    elif sub in ("checkout", "restore"):
        if sub == "restore" and ("--staged" in args or "-S" in args) and not ({"--worktree", "-W"} & set(args)):
            return  # only the index changes; the working copy keeps the edit
        for p in nonopts(args, ("-s", "--source", "-b", "-B", "--orphan", "--conflict", "--pathspec-from-file")):
            cls, label = target_class(p, cwd)
            if cls in ("hard", "ai", "secret", "user"):
                add("deny", f"Restoring over {class_reason(cls, label)}")
        if sub == "restore" or "--" in args or "." in args or {"-f", "--force", "-p", "--patch"} & set(args):
            add("ask", f"`git {sub}` over files discards uncommitted work.")
    elif (sub == "switch" and ({"-f", "--force"} & set(args) or any(longopt(a, "--discard-changes", 4) for a in args))
          or sub == "checkout-index" and any(a == "--force" or re.match(r"^-[a-zA-Z]*f", a) for a in args)):
        add("ask", f"`git {sub}` with force discards uncommitted work.")
    elif sub == "branch" and ({"-D"} & set(args) or ("--delete" in args and {"-f", "--force"} & set(args))):
        add("ask", "Force-deleting a branch can lose commits.")
    elif sub in ("rm", "mv"):
        for p in nonopts(args):
            apply_write(p, cwd, recursive="-r" in args, what="delete" if sub == "rm" else "move")
    elif sub in ("filter-branch", "filter-repo") or (
            sub == "reflog" and args[:1] in (["expire"], ["delete"])) or (sub == "gc" and "--prune=now" in joined):
        add("deny", f"`git {sub}` rewrites or drops history. Ask the human.")
    elif sub in ("commit-tree", "update-ref", "fast-import", "replace"):
        add("deny", f"`git {sub}` writes history directly, around the commit hooks. Ask the human.")
    elif sub == "merge" and not ({"--abort", "--quit"} & set(args)):
        add("deny", "Merging is the human's action. Tell them the exact `git merge` command.")
    elif sub in ("pull", "cherry-pick", "revert", "am"):
        add("ask", f"`git {sub}` brings other commits into this branch; the human approves it.")
    elif sub == "rebase":
        add("ask", "Rebasing rewrites history.")


def codex_cmd(argv):
    args = argv[1:]
    joined = " ".join(args)
    if re.search(r"--(full-auto|dangerously-bypass-approvals-and-sandbox|yolo)\b", joined):
        add("deny", "Codex runs only read-only here: `codex exec -s read-only \"...\"`.")
        return
    if args and args[0] in ("exec", "e"):
        if not re.search(r"(^|\s)(-s|--sandbox)(\s+|=)read-only(\s|$)", joined):
            add("deny", "Codex runs only read-only here: `codex exec -s read-only \"...\"`.")
    elif not args or args[0] not in ("--version", "-V", "--help", "-h", "login", "logout", "completion"):
        add("deny", "Interactive codex would hang this session: use `codex exec -s read-only \"...\"`.")


def code_from_flags(argv, flags):
    codes, rest, i = [], [], 1
    while i < len(argv):
        a = argv[i]
        hit = next((f for f in flags if a == f), None)
        if hit and i + 1 < len(argv):
            codes.append(argv[i + 1])
            i += 2
            continue
        short = next((f for f in flags if len(f) == 2 and a.startswith(f) and len(a) > 2 and not a.startswith("--")), None)
        if short:
            codes.append(a[2:])
        elif re.match(r"^-[a-zA-Z]+$", a) and any(f[1] == a[-1] for f in flags if len(f) == 2) and i + 1 < len(argv):
            codes.append(argv[i + 1])
            i += 2
            continue
        else:
            rest.append(a)
        i += 1
    return codes, rest


NPX_VALUE_FLAGS = {"-p", "--package", "-c", "--call", "--cache", "--registry", "--userconfig"}


def package_runner(name, args):
    """`npx <bin>` runs a project dependency when node_modules/.bin has it; otherwise it downloads the newest
    published package and runs it, unpinned. `npm exec` behaves like npx; `bunx` and `pnpm|yarn dlx` always fetch."""
    shown = name
    if name == "npm" and args[:1] in (["exec"], ["x"]):
        shown, name, args = f"npm {args[0]}", "npx", args[1:]
    if name in ("pnpm", "yarn") and args[:1] == ["dlx"] or fetch_runner(name, args):
        shown = " ".join([name] + args[:1]) if name in ("bun", "pipx", "uv") else shown
        fetched = True
    elif name == "npx":
        pkgs, binary, i = [], None, 0
        while i < len(args):
            a = args[i]
            if a in ("-p", "--package"):
                pkgs.append(args[i + 1] if i + 1 < len(args) else "")
                i += 2
                continue
            if a.startswith("--package="):
                pkgs.append(a.split("=", 1)[1])
            elif a in NPX_VALUE_FLAGS:
                i += 2
                continue
            elif not a.startswith("-"):
                binary = a
                break
            i += 1
        bins = os.path.join(ROOT, "node_modules", ".bin")
        local = binary is not None and not pkgs and os.path.isfile(os.path.join(bins, binary))
        fetched = not local and (binary is not None or bool(pkgs))
    else:
        return
    if fetched:
        add("ask", f"`{shown}` would download and run a package that is not a project dependency, at whatever version "
                   "is newest (gate 1). Add it as a pinned dependency, or get the human's approval for this run.")


def fetch_runner(name, args):
    """Runners that always fetch the package they run: `bunx`/`bun x`, `pnpx`, `uvx`/`uv tool run`, `pipx run`."""
    return (name in ("bunx", "pnpx", "uvx") or name == "bun" and args[:1] == ["x"]
            or name == "pipx" and args[:1] == ["run"] or name == "uv" and args[:2] == ["tool", "run"])


def runner_inner(name, args):
    """The command a package runner runs (`npx --yes vercel deploy` runs `vercel deploy`), so it is checked too."""
    if name in ("pnpm", "yarn") and args[:1] in (["dlx"], ["exec"]) or name == "npm" and args[:1] in (["exec"], ["x"]) \
            or name in ("bun", "pipx") and fetch_runner(name, args):
        args = args[1:]
    elif name == "uv" and fetch_runner(name, args):
        args = args[2:]
    elif name not in ("npx", "bunx", "pnpx", "uvx"):
        return []
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] == "--":
            i += 1
            break
        i += 2 if args[i] in NPX_VALUE_FLAGS else 1
    return args[i:]


SED_W_RE = re.compile(r"(?:^|[;{}\n]|[\d$]|/[gpIiMme0-9]*)\s*[wW]\s+(\S[^;\n}]*)")
EDITORS = {"ed": ("-p",), "ex": ("-c", "-u", "-s", "-i", "-S"), "vi": ("-c", "--cmd", "-u", "-U", "-i", "-S", "-s"),
           "vim": ("-c", "--cmd", "-u", "-U", "-i", "-S", "-s", "-T", "-w", "-W", "-t", "-q"),
           "nvim": ("-c", "--cmd", "-u", "-i", "-S", "-s", "-w", "-W", "-t", "-q"), "sponge": ()}


def sed_cmd(args, cwd):
    """`sed -i` edits its files; a `w file` command (`sed -n 'w out'`, `s/a/b/w out`) writes, with or without -i."""
    inplace = any(re.match(r"^-[a-zA-Z]*i", a) or a.startswith("--in-place") for a in args)
    scripts, files, has_script, k = [], [], False, 0
    while k < len(args):
        a = args[k]
        if a == "--":
            files.extend(args[k + 1:])
            break
        if a in ("--expression", "--file"):
            has_script = True
            if a == "--expression" and k + 1 < len(args):
                scripts.append(args[k + 1])
            k += 2
            continue
        if re.match(r"^-[^-]", a):
            # Short flags combine and take their value attached or as the next word: `-ne'w f'` is -n -e 'w f'.
            step, j = 1, 1
            while j < len(a):
                c = a[j]
                if c in "ef":
                    has_script = True
                    val = a[j + 1:]
                    if not val and k + 1 < len(args):
                        val, step = args[k + 1], 2
                    if c == "e":
                        scripts.append(val)
                    break
                if c == "i":
                    break
                if c == "l":
                    step = 2 if j + 1 == len(a) else 1
                    break
                j += 1
            k += step
            continue
        if a.startswith("--expression="):
            has_script = True
            scripts.append(a.split("=", 1)[1])
        elif a.startswith("--file="):
            has_script = True
        elif not (a.startswith("-") and a != "-"):
            files.append(a)
        k += 1
    if not has_script and files:
        scripts.append(files.pop(0))
    for s in scripts:
        for m in SED_W_RE.finditer(s):
            apply_write(m.group(1).strip(), cwd, what="sed write")
    if inplace:
        for f in files:
            apply_write(f, cwd, what="in-place edit")


def copy_cmd(name, args, cwd):
    """cp/mv/install/rsync/scp: into an existing directory the target is dir/<source name>; mv also removes each
    source; a source ending in `/` (rsync) or `/.` copies its contents into the destination itself."""
    t = next((args[k + 1] for k, a in enumerate(args[:-1]) if a in ("-t", "--target-directory")), None)
    t = t or next((a.split("=", 1)[1] for a in args if a.startswith("--target-directory=")), None)
    files = nonopts(args, ("-t", "--target-directory", "-S", "--suffix", "-m", "--mode", "-o", "-g", "-e"))
    srcs, dest = (files, t) if t else (files[:-1], files[-1]) if len(files) > 1 else (files, None)
    what = "move" if name == "mv" else "copy"
    if dest:
        no_t = "-T" in args or "--no-target-directory" in args
        into = t or (not no_t and os.path.isdir(os.path.join(cwd, expand(dest, cwd))))
        for s in srcs if into else [None]:
            if s is None or s.endswith(("/", "/.")) and name in ("rsync", "cp"):
                apply_write(dest, cwd, recursive=True, what=what)
            else:
                apply_write(os.path.join(dest, os.path.basename(s.rstrip("/"))), cwd, recursive=True, what=what)
    if name == "mv":
        for s in srcs:
            apply_write(s, cwd, what="move")


def find_cmd(args, cwd, depth):
    starts = []
    for a in args:
        if a.startswith("-") or a in ("(", "!"):
            break
        starts.append(a)
    starts = starts or ["."]
    if "-delete" in args:
        for s in starts:
            apply_write(s, cwd, recursive=True, what="find -delete")
    for k, a in enumerate(args):
        if a in ("-fprint", "-fprint0", "-fprintf", "-fls") and k + 1 < len(args):
            apply_write(args[k + 1], cwd, what="find output")
        elif a in ("-exec", "-execdir", "-ok", "-okdir"):
            inner = []
            for b in args[k + 1:]:
                if b in (";", "+"):
                    break
                inner.append(b)
            for s in starts:  # `{}` can be the start path itself, or anything under it
                if inner:
                    command([b.replace("{}", s) for b in inner], cwd, [], False, depth + 1)


def command(argv, cwd, stdin_bodies, piped_in, depth):
    argv = strip_prefix(argv)
    if not argv:
        return
    name = os.path.basename(argv[0])
    args = argv[1:]
    simple = " ".join([name] + args)

    for rule in POL["deny_commands"]:
        if re.search(rule["match"], simple):
            add("deny", rule["reason"] + f" Tell the human the exact command: `{simple}`.")
    for rule in POL["ask_commands"]:
        if re.search(rule["match"], simple):
            add("ask", rule["reason"])
    package_runner(name, args)
    inner = runner_inner(name, args)
    if inner:
        command(inner, cwd, [], False, depth + 1)

    if not (name == "git" and args[:1] == ["check-ignore"]):
        secret_words(args, cwd)
    if name in ("export", "declare", "typeset", "readonly", "local"):
        for a in args:
            if re.match(r"^[A-Za-z_]\w*=", a):
                env_assign(a)

    if name == "git":
        git_cmd(argv, cwd)
    elif name == "codex":
        codex_cmd(argv)
    elif name == "eval":
        analyze(" ".join(args), cwd, depth + 1)
    elif name in SHELLS:
        codes, rest = code_from_flags(argv, {"-c"})
        for c in codes:
            analyze(c, cwd, depth + 1)
        for b in stdin_bodies:
            analyze(b, cwd, depth + 1)
        if piped_in and not codes and not nonopts(rest):
            add("ask", f"Code piped into `{name}` cannot be checked. Write it to a file, read it, then run the file.")
    elif lang_of(name):
        lang = lang_of(name)
        if lang == "awk":
            progs = []
            i = 0
            while i < len(args):
                if args[i] in ("-F", "-v", "-f"):
                    i += 2
                    continue
                if args[i] in ("-i", "--include") and i + 1 < len(args):
                    if args[i + 1] == "inplace":
                        for f in nonopts(args[i + 2:], ("-F", "-v", "-f"))[1:]:
                            apply_write(f, cwd, what="in-place edit")
                    i += 2
                    continue
                if not args[i].startswith("-"):
                    progs.append(args[i])
                    break
                i += 1
            for p in progs:
                code_check(p, "awk", cwd, name)
        else:
            flags = CODE_FLAGS.get(lang, CODE_FLAGS["generic"])
            if name == "deno" and args[:1] == ["eval"]:
                codes, rest = args[1:2], args[2:]
            else:
                codes, rest = code_from_flags(argv, flags)
            for c in codes + stdin_bodies:
                code_check(c, lang, cwd, name)
            if lang in ("perl", "ruby") and any(re.match(r"^-[a-zA-Z]*i", a) for a in args):
                for f in [a for a in rest if not a.startswith("-")]:
                    apply_write(f, cwd, what="in-place edit")
            if piped_in and not codes and (not [a for a in rest if not a.startswith("-")] or "-" in rest):
                add("ask", f"Code piped into `{name}` cannot be checked. Write it to a file, read it, then run the file.")
    elif name in ("sed", "gsed"):
        sed_cmd(args, cwd)
    elif name == "tee":
        for f in nonopts(args):
            apply_write(f, cwd)
    elif name in EDITORS:
        for f in nonopts(args, EDITORS[name]):
            if not f.startswith("+"):
                apply_write(f, cwd, what="editor write")
    elif name == "sort":
        for f in opt_values(args, "o", ("--output",)):
            apply_write(f, cwd, what="sort output")
    elif name == "ln":  # a link to a protected path is a way to write it later
        for f in nonopts(args, ("-t", "--target-directory", "-S", "--suffix")) + opt_values(args, "t", ("--target-directory",)):
            apply_write(f, cwd, what="link")
    elif name in ("cp", "install", "rsync", "scp", "mv"):
        copy_cmd(name, args, cwd)
    elif name in ("rm", "unlink", "rmdir", "shred", "srm", "trash"):
        rec = any(re.match(r"^-[a-zA-Z]*[rR]", a) or a == "--recursive" for a in args)
        for f in nonopts(args):
            apply_write(f, cwd, recursive=rec, what="delete")
    elif name in ("truncate", "touch", "mkdir", "chmod", "chown", "chgrp", "chflags", "xattr", "setfacl", "mkfifo"):
        if name == "chmod":  # the mode can look like an option: `chmod -x file`
            mode = next((k for k, a in enumerate(args) if re.fullmatch(
                r"[ugoa]*[-+=][rwxXst]*(,[ugoa]*[-+=][rwxXst]*)*|\d{3,4}", a)), None)
            files = [a for k, a in enumerate(args) if k != mode and not (a.startswith("-") and a != "-")]
        else:
            files = nonopts(args, ("-s", "--size", "-r", "--reference", "-t", "-d", "-m", "--mode"))
            files = files[1:] if name in ("chown", "chgrp", "chflags") else files
        for f in files:
            apply_write(f, cwd, what="change")
    elif name == "dd":
        for a in args:
            if a.startswith("of="):
                apply_write(a[3:], cwd)
    elif name == "curl":
        for f in opt_values(args, "o", ("--output",)) + opt_values(args, "D", ("--dump-header",)) + opt_values(
                args, "c", ("--cookie-jar",)) + opt_values(args, "", ("--trace", "--trace-ascii", "--stderr",
                                                                     "--libcurl", "--etag-save")):
            apply_write(f, cwd, what="download")
        for d in opt_values(args, "", ("--output-dir",)):
            apply_write(d, cwd, recursive=True, what="download")
    elif name == "wget":
        for f in opt_values(args, "O", ("--output-document",)) + opt_values(args, "o", ("--output-file",)) + \
                opt_values(args, "a", ("--append-output",)):
            apply_write(f, cwd, what="download")
        for d in opt_values(args, "P", ("--directory-prefix",)):
            apply_write(d, cwd, recursive=True, what="download")
    elif name == "find":
        find_cmd(args, cwd, depth)


def analyze(text, cwd, depth=0):
    if depth > 6:
        add("deny", "The command nests shells too deeply to check. Write it to a script file instead.")
        return cwd
    text = text.replace("\\\n", " ")
    text, bodies, hd_subs = split_heredocs(text)
    try:
        toks, subs = lex(text)
    except ValueError as e:
        add("deny", f"The guard could not parse this command ({e}). Simplify it or write it to a script file.")
        return cwd
    for s in hd_subs + subs:
        analyze(s, cwd, depth + 1)

    segments, cur, prev_sep = [], [], None
    for t, is_op in toks + [("\n", True)]:
        if is_op and t in SEPS:
            segments.append((cur, prev_sep, t))
            cur, prev_sep = [], t
        else:
            cur.append((t, is_op))
    whole = text
    saved, dirstack, oldpwd = [], [], cwd
    for seg, before, after in segments:
        if before in OPENERS:  # a subshell: a cd inside it ends at its `)`
            saved.append(cwd)
        cwd, oldpwd = segment(seg, before, after, cwd, oldpwd, dirstack, bodies, whole, depth)
        if after == ")" and saved:
            cwd = saved.pop()
    return cwd


def segment(seg, before, after, cwd, oldpwd, dirstack, bodies, whole, depth):
    """Checks one simple command; returns the (cwd, OLDPWD) the next command runs with."""
    argv, writes, reads, stdin = [], [], [], []
    k = 0
    while k < len(seg):
        t, is_op = seg[k]
        nxt = seg[k + 1][0] if k + 1 < len(seg) and not seg[k + 1][1] else None
        if is_op and t in WRITE_REDIRS:
            if nxt is not None and not (t == ">&" and (nxt.isdigit() or nxt == "-")):
                writes.append(nxt)
            k += 2 if nxt is not None else 1
        elif is_op and t == "<":
            if nxt is not None:
                reads.append(nxt)
            k += 2
        elif is_op and t == "<<":
            m = re.fullmatch(r"__HD(\d+)__", nxt or "")
            if m and int(m.group(1)) < len(bodies):
                stdin.append(bodies[int(m.group(1))])
            k += 2
        elif is_op and t == "<<<":
            if nxt is not None:
                stdin.append(nxt)
            k += 2
        elif is_op:
            k += 1 + (1 if t == "<&" and nxt is not None else 0)
        else:
            argv.append(t)
            k += 1
    for w in writes:
        apply_write(w, cwd, what="redirect")
    secret_words(reads, cwd)
    core = strip_prefix(list(argv)) if argv else []
    name = os.path.basename(core[0]) if core else ""
    if name in ("cd", "pushd", "popd"):
        rest = [a for a in core[1:] if a not in ("-P", "-L", "-e", "-@", "--", "-n")]
        if name == "popd":
            new = dirstack[-1] if dirstack else cwd
        else:
            dest = rest[0] if rest else "~"
            new = oldpwd if dest == "-" else os.path.normpath(os.path.join(cwd, expand(dest, cwd)))
        if before in ("|", "|&") or after in ("|", "|&"):  # each pipeline part runs in its own subshell
            return cwd, oldpwd
        if name == "pushd":
            dirstack.append(cwd)
        elif name == "popd" and dirstack:
            dirstack.pop()
        return new, cwd
    if stdin and name in ("cat", "tee") and after not in ("|", "|&"):
        targets = writes + nonopts(core[1:])
        if any(os.path.basename(t) and whole.count(os.path.basename(t)) > 1 for t in targets):
            for b in stdin:
                analyze(b, cwd, depth + 1)
                code_check(b, "generic", cwd, "Heredoc")
        stdin = []
    elif stdin and name and name not in SHELLS and not lang_of(name):
        stdin = []
    command(argv, cwd, stdin, before in ("|", "|&"), depth)
    return cwd, oldpwd


def main():
    event = wf.read_event()
    cmd = (event.get("tool_input") or {}).get("command", "")
    cwd = os.path.realpath(event.get("cwd") or ROOT)
    analyze(cmd, cwd)
    denies = [r for d, r in findings if d == "deny"]
    asks = [r for d, r in findings if d == "ask"]
    if denies:
        wf.emit(event, "deny", " ".join(denies))
    if asks:
        wf.emit(event, "ask", " ".join(asks))
    sys.exit(0)


if __name__ == "__main__":
    main()
