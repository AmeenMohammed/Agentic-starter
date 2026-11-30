#!/usr/bin/env python3
"""PreToolUse guard for Bash.

A tripwire against agent mistakes, not a sandbox: it reads the command text, so a script file the agent wrote and
then runs, or a path built at run time, is not seen. Limits are listed in docs/ENFORCEMENT.md.

Decisions: deny > ask > allow. An ask becomes a deny when nobody would see the prompt (wf.emit).
"""
import fnmatch
import glob
import os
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
HD_RE = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(['\"]?)([A-Za-z_][\w.-]*)\2")
RANK = {"hard": 4, "secret": 3, "ai": 2, "gated": 1, None: 0}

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
        classes = []
        for hit in glob.glob(full):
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
        if recursive and (real == "/" or ROOT.startswith(real.rstrip("/") + "/")):
            return "hard", word
        return None, word
    if rel == "" or os.path.isdir(real):
        return reach(rel), word
    return path_class(rel), word


def class_reason(cls, label):
    return {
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


def secret_words(words, cwd):
    for w in words:
        for part in [w] + ([w.split("=", 1)[1]] if "=" in w else []):
            if not part or len(part) > 300 or "\n" in part:
                continue
            rel = wf.rel_path(expand(part, cwd), ROOT, cwd)
            name = os.path.basename(part.rstrip("/"))
            if (rel is not None and wf.classify(rel, POL) == "secret") or (
                    wf.match(name, POL["secrets"]) and not wf.match(name, POL["secret_ok"])):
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
        if re.search(r"(?<![\w.-])" + re.escape(name) + r"(?![\w-])(?!\.\w)", code):
            classes.append((cls, name))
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

def split_heredocs(text):
    lines, out, bodies, i = text.split("\n"), [], [], 0
    while i < len(lines):
        pending = []

        def repl(m):
            pending.append((m.group(3), bool(m.group(1))))
            return f"<< __HD{len(bodies) + len(pending) - 1}__"
        out.append(HD_RE.sub(repl, lines[i]))
        i += 1
        for delim, strip in pending:
            body = []
            while i < len(lines):
                line = lines[i]
                i += 1
                if (line.lstrip("\t") if strip else line) == delim:
                    break
                body.append(line)
            bodies.append("\n".join(body))
    return "\n".join(out), bodies


def inner_substitutions(s):
    """Commands inside $( ... ) and backticks within a double-quoted string."""
    found, i = [], 0
    while i < len(s):
        if s.startswith("$(", i):
            depth, j = 1, i + 2
            while j < len(s) and depth:
                depth += {"(": 1, ")": -1}.get(s[j], 0)
                j += 1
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
    toks, subs, cur, has, i, n = [], [], [], False, 0, len(s)

    def flush():
        nonlocal cur, has
        if has:
            toks.append(("".join(cur), False))
        cur, has = [], False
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

def strip_prefix(argv):
    """Drop env assignments, wrappers and shell keywords in front of the real command."""
    i = 0
    while i < len(argv):
        a = argv[i]
        base = os.path.basename(a)
        if re.match(r"^[A-Za-z_]\w*=", a):
            name, val = a.split("=", 1)
            if name.upper() == "HUSKY" and val.strip() == "0" or "hookspath" in a.lower():
                add("deny", f"`{a}` switches off the git hooks that check every commit.")
            i += 1
        elif a in KEYWORDS:
            i += 1
        elif base == "sudo":
            add("deny", "No sudo: the agent works inside the project with the user's own rights.")
            return []
        elif base == "env":
            i += 1
            while i < len(argv) and (argv[i].startswith("-") or re.match(r"^[A-Za-z_]\w*=", argv[i])):
                if argv[i] in ("-u", "--unset", "-C", "--chdir", "-S", "--split-string"):
                    i += 1
                elif re.match(r"^[A-Za-z_]\w*=", argv[i]) and (
                        argv[i].upper().startswith("HUSKY=0") or "hookspath" in argv[i].lower()):
                    add("deny", f"`{argv[i]}` switches off the git hooks that check every commit.")
                i += 1
        elif base in ("time", "nice", "ionice", "timeout", "stdbuf", "xargs") or base in WRAPPERS_SIMPLE:
            i += 1
            takes = {"nice": {"-n"}, "ionice": {"-c", "-n"}, "timeout": {"-s", "-k", "--signal", "--kill-after"},
                     "xargs": {"-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a"}}.get(base, set())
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


def git_cmd(argv, cwd):
    i = 1
    while i < len(argv) and argv[i].startswith("-"):
        a = argv[i]
        if a == "-c" and i + 1 < len(argv):
            if "hookspath" in argv[i + 1].lower():
                add("deny", "Never point git at other hooks: `.githooks/` checks every commit.")
            i += 2
        elif a == "-C" and i + 1 < len(argv):
            cwd = os.path.join(cwd, expand(argv[i + 1], cwd))
            i += 2
        elif a in ("--git-dir", "--work-tree", "--namespace", "--exec-path") and i + 1 < len(argv):
            i += 2
        else:
            if "hookspath" in a.lower():
                add("deny", "Never point git at other hooks: `.githooks/` checks every commit.")
            i += 1
    if i >= len(argv):
        return
    sub, args = argv[i], argv[i + 1:]
    joined = " ".join(args)
    if sub == "push":
        add("deny", "Pushing is the human's action. Tell them the exact `git push` command.")
    elif sub == "reset" and re.search(r"(^|\s)--(hard|merge|keep)\b", joined):
        add("deny", "`git reset --hard` throws away work. Ask the human.")
    elif sub == "clean" and any(re.match(r"^-[a-zA-Z]*f", a) or a == "--force" for a in args):
        add("deny", "`git clean -f` deletes untracked files for good. Ask the human.")
    elif sub == "stash" and (not args or args[0] not in ("list", "show")):
        add("deny", "No stash: it hides work from the verify stamp and from the human. Commit or leave it in place.")
    elif sub == "add":
        if any(a in ("-A", "--all", ".", "-u", "--update", ":/", "*", "--no-ignore-removal", "./")
               or re.match(r"^-[a-zA-Z]*[Au]", a) for a in args) or any(
                wf.rel_path(expand(a, cwd), ROOT, cwd) == "" for a in nonopts(args)):
            add("deny", "Stage explicit paths (`git add path/a path/b`), never everything: a stray file must not "
                        "ride along.")
        elif any(a in ("-f", "--force") for a in args):
            add("ask", "`git add -f` stages an ignored file.")
    elif sub == "commit":
        j = 0
        while j < len(args):
            a = args[j]
            if a == "--no-verify":
                add("deny", "Never skip the commit hooks.")
            elif re.match(r"^-[a-zA-Z]+$", a):
                for ch in a[1:]:
                    if ch == "n":
                        add("deny", "Never skip the commit hooks (`-n` is `--no-verify`).")
                    if ch in "mFCct":
                        if ch == a[-1]:
                            j += 1
                        break
            elif a in ("--message", "--file", "--reuse-message", "--reedit-message", "--template"):
                j += 1
            j += 1
        add("ask", "Commits need the human's explicit approval of the files and message.")
    elif sub == "config":
        if "hookspath" in joined.lower() and (len(nonopts(args)) > 1 or re.search(r"--(unset|replace-all|add)", joined)):
            add("deny", "Never point git at other hooks: `.githooks/` checks every commit.")
    elif sub in ("checkout", "restore"):
        paths = nonopts(args[args.index("--") + 1:]) if "--" in args else []
        for p in paths:
            cls, label = target_class(p, cwd)
            if cls in ("hard", "ai", "secret"):
                add("deny", f"Restoring over {class_reason(cls, label)}")
        if sub == "restore" and ("--staged" in args or "-S" in args) and not ({"--worktree", "-W"} & set(args)):
            return
        if sub == "restore" or "--" in args or "." in args or {"-f", "--force", "-p", "--patch"} & set(args):
            add("ask", f"`git {sub}` over files discards uncommitted work.")
    elif sub == "branch" and ({"-D"} & set(args) or ("--delete" in args and {"-f", "--force"} & set(args))):
        add("ask", "Force-deleting a branch can lose commits.")
    elif sub in ("rm", "mv"):
        for p in nonopts(args):
            apply_write(p, cwd, recursive="-r" in args, what="delete" if sub == "rm" else "move")
    elif sub in ("filter-branch", "filter-repo") or (sub == "update-ref" and "-d" in args) or (
            sub == "reflog" and args[:1] in (["expire"], ["delete"])) or (sub == "gc" and "--prune=now" in joined):
        add("deny", f"`git {sub}` rewrites or drops history. Ask the human.")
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
    published package and runs it, unpinned. `bunx` and `pnpm|yarn dlx` always fetch."""
    if name in ("pnpm", "yarn") and args[:1] == ["dlx"]:
        fetched = True
    elif name == "bunx":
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
        add("ask", f"`{name}` would download and run a package that is not a project dependency, at whatever version "
                   "is newest (gate 1). Add it as a pinned dependency, or get the human's approval for this run.")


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

    if not (name == "git" and args[:1] == ["check-ignore"]):
        secret_words(args, cwd)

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
        inplace = any(re.match(r"^-[a-zA-Z]*i", a) or a.startswith("--in-place") for a in args)
        if inplace:
            has_script = any(a in ("-e", "-f", "--expression", "--file") or re.match(r"^-[a-zA-Z]*[ef]$", a) for a in args)
            files = nonopts(args, ("-e", "-f", "--expression", "--file", "-l"))
            for f in files if has_script else files[1:]:
                apply_write(f, cwd, what="in-place edit")
    elif name == "tee":
        for f in nonopts(args):
            apply_write(f, cwd)
    elif name in ("cp", "install", "ln", "rsync", "scp"):
        t = next((args[k + 1] for k, a in enumerate(args[:-1]) if a in ("-t", "--target-directory")), None)
        t = t or next((a.split("=", 1)[1] for a in args if a.startswith("--target-directory=")), None)
        files = nonopts(args, ("-t", "--target-directory", "-S", "--suffix", "-m", "--mode", "-o", "-g", "-e"))
        dest = t or (files[-1] if len(files) > 1 else None)
        if dest:
            apply_write(dest, cwd, recursive=True, what="copy")
    elif name == "mv":
        for f in nonopts(args, ("-t", "--target-directory", "-S", "--suffix")):
            apply_write(f, cwd, what="move")
    elif name in ("rm", "unlink", "rmdir", "shred", "srm", "trash"):
        rec = any(re.match(r"^-[a-zA-Z]*[rR]", a) or a == "--recursive" for a in args)
        for f in nonopts(args):
            apply_write(f, cwd, recursive=rec, what="delete")
    elif name in ("truncate", "touch", "mkdir", "chmod", "chown", "chgrp", "chflags", "xattr", "setfacl", "mkfifo"):
        files = nonopts(args, ("-s", "--size", "-r", "--reference", "-t", "-d", "-m", "--mode"))
        if name in ("chmod", "chown", "chgrp", "chflags"):
            files = files[1:]
        for f in files:
            apply_write(f, cwd, what="change")
    elif name == "dd":
        for a in args:
            if a.startswith("of="):
                apply_write(a[3:], cwd)
    elif name in ("curl", "wget"):
        for k, a in enumerate(args):
            if a in ("-o", "--output", "-O" if name == "wget" else "\0", "--output-document") and k + 1 < len(args):
                apply_write(args[k + 1], cwd, what="download")
            elif a.startswith(("--output=", "--output-document=")):
                apply_write(a.split("=", 1)[1], cwd, what="download")
    elif name == "find" and any(a in ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fls") for a in args):
        starts = []
        for a in args:
            if a.startswith("-") or a in ("(", "!"):
                break
            starts.append(a)
        for s in starts or ["."]:
            apply_write(s, cwd, recursive=True, what="find -delete/-exec")
        if "-exec" in args or "-execdir" in args:
            k = args.index("-exec") if "-exec" in args else args.index("-execdir")
            inner = []
            for a in args[k + 1:]:
                if a in (";", "+", "\\;"):
                    break
                inner.append(a)
            if inner:
                command(inner, cwd, [], False, depth + 1)


def analyze(text, cwd, depth=0):
    if depth > 6:
        add("deny", "The command nests shells too deeply to check. Write it to a script file instead.")
        return cwd
    text = text.replace("\\\n", " ")
    text, bodies = split_heredocs(text)
    try:
        toks, subs = lex(text)
    except ValueError as e:
        add("deny", f"The guard could not parse this command ({e}). Simplify it or write it to a script file.")
        return cwd
    for s in subs:
        analyze(s, cwd, depth + 1)

    segments, cur, prev_sep = [], [], None
    for t, is_op in toks + [("\n", True)]:
        if is_op and t in SEPS:
            segments.append((cur, prev_sep, t))
            cur, prev_sep = [], t
        else:
            cur.append((t, is_op))
    whole = text
    for seg, before, after in segments:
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
        if name in ("cd", "pushd"):
            dest = core[1] if len(core) > 1 else "~"
            cwd = os.path.normpath(os.path.join(cwd, expand(dest, cwd))) if dest != "-" else cwd
            continue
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
    return cwd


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
