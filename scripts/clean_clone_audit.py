#!/usr/bin/env python3
"""Clean-clone acceptance gate for any Git-delivered project.

Pure Python 3 standard library, ASCII-only source. Exports ONLY git-tracked
files at HEAD into an isolated directory, runs static delivery checks, then
optionally executes the given acceptance commands in that clean directory.

Exit codes: 0 = pass, 2 = gate failure, 1 = usage/environment error.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

TEXT_EXTS = {
    ".md", ".json", ".mjs", ".js", ".cjs", ".ts", ".tsx", ".jsx",
    ".py", ".sh", ".bat", ".ps1", ".yml", ".yaml", ".html", ".htm",
    ".css", ".txt", ".toml", ".ini", ".cfg", ".env", ".example",
}
ASCII_SOURCE_EXTS = {".mjs", ".js", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".sh", ".bat", ".ps1"}
MAX_TEXT_BYTES = 5 * 1024 * 1024

RE_ABS_PATH = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\s\"'`]{2,}"
    r"|(?:/(?:Users|home)/[A-Za-z0-9_.-]+/)"
    r"|(?:\\\\[A-Za-z0-9_.-]+\\[A-Za-z0-9_.-]+)"
)
RE_SECRET_FILE = re.compile(
    r"(?:^|[._-])(?:session|cookies?|token|secret|credential)(?:[._-]|$)",
    re.IGNORECASE,
)
RE_SECRET_NAME_EXTRA = re.compile(
    r"^(?:\.env.*|id_rsa.*|.*\.pem|.*\.key|.*\.log|.*\.sqlite\d*|.*\.db)$",
    re.IGNORECASE,
)
RE_SECRET_VALUE = re.compile(
    r"(?:sk-[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|Bearer\s+[A-Za-z0-9._-]{20,}"
    r"|(?:password|token|secret|api_key)\s*[=:]\s*['\"]?[A-Za-z0-9._-]{12,})",
    re.IGNORECASE,
)
RE_ALLZERO_ID = re.compile(r"\b0{10,}\b")
RE_LONG_ID = re.compile(r"\b\d{12,}\b")
RE_SYNTHETIC = re.compile(
    r"mock|fake|dummy|placeholder|REPLACE_WITH|__missing__|<[^>]+>"
    r"|v5-csrf-token|0123456789|test[-_]?token|example[-_]?token",
    re.IGNORECASE,
)
# Inline suppression for intentional synthetic fixtures in tests/docs.
RE_NOQA = re.compile(r"NOQA_ABS_PATH|#\s*noqa:\s*ABS_PATH", re.IGNORECASE)


def run(cmd, cwd=None, timeout=900, binary=False):
    return subprocess.run(
        cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=True,
        text=not binary, encoding=None if binary else "utf-8",
        errors=None if binary else "replace", timeout=timeout,
    )


def is_template(path):
    low = path.lower()
    return ("example" in low or "template" in low or "sample" in low)


def export_clean_tree(repo, out):
    """Export HEAD tracked files only; refuse to work outside a git repo."""
    if os.path.exists(out) and os.listdir(out):
        raise RuntimeError("output directory must not exist or must be empty: " + out)
    chk = run(["git", "-C", repo, "rev-parse", "--is-inside-work-tree"])
    if chk.returncode != 0 or chk.stdout.strip() != "true":
        raise RuntimeError("not a git work tree; clean-clone gate requires a git repository")
    os.makedirs(out, exist_ok=True)
    arc = run(["git", "-C", repo, "archive", "HEAD"], binary=True)
    if arc.returncode == 0 and arc.stdout:
        try:
            with tarfile.open(fileobj=io.BytesIO(arc.stdout), mode="r:") as tf:
                for m in tf.getmembers():
                    if not (m.isfile() or m.isdir()):
                        continue
                    dest = os.path.realpath(os.path.join(out, m.name))
                    if not dest.startswith(os.path.realpath(out) + os.sep) and dest != os.path.realpath(out):
                        raise RuntimeError("unsafe archive member: " + m.name)
                    if m.isdir():
                        os.makedirs(dest, exist_ok=True)
                    else:
                        os.makedirs(os.path.dirname(dest), exist_ok=True)
                        f = tf.extractfile(m)
                        if f:
                            with open(dest, "wb") as w:
                                w.write(f.read())
            return
        except (tarfile.TarError, UnicodeEncodeError, TypeError):
            shutil.rmtree(out, ignore_errors=True)
            os.makedirs(out, exist_ok=True)
    # Fallback: copy only files listed by git ls-files (never untracked/ignored).
    ls = run(["git", "-C", repo, "-c", "core.quotePath=false", "ls-files", "-z"])
    if ls.returncode != 0:
        raise RuntimeError("git ls-files failed")
    count = 0
    for rel in ls.stdout.split("\0"):
        if not rel:
            continue
        src = os.path.join(repo, rel)
        dest = os.path.join(out, rel)
        if not os.path.isfile(src):
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(src, dest)
        count += 1
    if count == 0:
        raise RuntimeError("no tracked files exported")


def static_audit(root, allow_patterns, ascii_source=False):
    findings = []
    allow = [re.compile(p) for p in allow_patterns]
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for fn in filenames:
            files.append(os.path.join(dirpath, fn))
    for full in sorted(files):
        rel = os.path.relpath(full, root).replace("\\", "/")
        base = os.path.basename(rel)
        ext = os.path.splitext(base)[1].lower()
        if RE_SECRET_FILE.search(base) or RE_SECRET_NAME_EXTRA.match(base):
            findings.append({"level": "FAIL", "kind": "SECRET_FILE", "file": rel, "detail": base})
        try:
            size = os.path.getsize(full)
            if size > MAX_TEXT_BYTES:
                continue
            with open(full, "rb") as f:
                raw = f.read()
            if b"\x00" in raw:
                continue
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if ext not in TEXT_EXTS and not is_template(rel):
            continue
        # Lockfiles contain upstream registry URLs and integrity hashes.
        if base in {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock"}:
            continue
        for pat in allow:
            text = pat.sub("<ALLOWED>", text)
        for i, line in enumerate(text.splitlines(), 1):
            if RE_ABS_PATH.search(line) and not RE_NOQA.search(line):
                findings.append({
                    "level": "FAIL", "kind": "ABS_PATH", "file": rel,
                    "line": i, "detail": line.strip()[:160],
                })
            if RE_SECRET_VALUE.search(line) and not RE_SYNTHETIC.search(line):
                findings.append({
                    "level": "FAIL", "kind": "SECRET_VALUE", "file": rel,
                    "line": i, "detail": "[redacted]",
                })
            if is_template(rel):
                if RE_ALLZERO_ID.search(line):
                    findings.append({
                        "level": "WARN", "kind": "TEMPLATE_ALLZERO_ID", "file": rel,
                        "line": i, "detail": "all-zero placeholder; verify lazy derived-field repair",
                    })
                elif RE_LONG_ID.search(line):
                    findings.append({
                        "level": "WARN", "kind": "TEMPLATE_LONG_ID", "file": rel,
                        "line": i, "detail": "[redacted]",
                    })
            elif (".test." in rel or ext == ".md") and RE_LONG_ID.search(line) and not RE_ALLZERO_ID.search(line):
                findings.append({
                    "level": "WARN", "kind": "LONG_ID_IN_TEST_OR_DOC", "file": rel,
                    "line": i, "detail": "[redacted]",
                })
        if ascii_source and ext in ASCII_SOURCE_EXTS:
            bad = sum(1 for c in text if ord(c) > 127)
            if bad:
                findings.append({
                    "level": "FAIL", "kind": "NON_ASCII_SOURCE", "file": rel,
                    "detail": "non_ascii_chars=" + str(bad),
                })
    return findings


def run_commands(root, cmds):
    results = []
    for cmd in cmds:
        r = run(cmd, cwd=root)
        ok = r.returncode == 0
        results.append({
            "cmd": cmd, "ok": ok, "returncode": r.returncode,
            "stdout_tail": r.stdout[-1500:], "stderr_tail": r.stderr[-1500:],
        })
    return results


def self_test():
    tmp = tempfile.mkdtemp(prefix="clean-clone-audit-")
    repo = os.path.join(tmp, "repo")
    out = os.path.join(tmp, "export")
    os.makedirs(repo)
    try:
        run(["git", "-C", repo, "init", "-q"])
        run(["git", "-C", repo, "config", "user.email", "test@example.local"])
        run(["git", "-C", repo, "config", "user.name", "Test"])
        good = os.path.join(repo, "README.md")
        with open(good, "w", encoding="utf-8") as f:
            f.write("# sample\n\nRun npm ci.\n")
        with open(os.path.join(repo, ".gitignore"), "w", encoding="utf-8") as f:
            f.write("publish-session.json\n")
        bad = os.path.join(repo, "config.example.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write('{"id": "0000000000000000000", "path": "D:/Users/alice/chapters"}  # NOQA_ABS_PATH\n')
        bad2 = os.path.join(repo, "notes.md")
        with open(bad2, "w", encoding="utf-8") as f:
            # Split literal so this source line stays clean while the fixture is not.
            f.write("See " + "D:" + "/Users/ali" + "ce/chapters for details.\n")
        run(["git", "-C", repo, "add", "-A"])
        run(["git", "-C", repo, "commit", "-q", "-m", "init"])
        # Ignored local file must never be exported.
        with open(os.path.join(repo, "publish-session.json"), "w", encoding="utf-8") as f:
            f.write('{"cookie":"secret"}\n')
        export_clean_tree(repo, out)
        assert not os.path.exists(os.path.join(out, "publish-session.json")), "ignored file leaked"
        f1 = static_audit(out, [])
        kinds = {x["kind"] for x in f1}
        assert "ABS_PATH" in kinds and "TEMPLATE_ALLZERO_ID" in kinds, str(kinds)
        abs_hits = [x for x in f1 if x["kind"] == "ABS_PATH"]
        assert len(abs_hits) == 1 and abs_hits[0]["file"] == "notes.md", str(abs_hits)
        assert any(x["level"] == "FAIL" for x in f1)
        # Clean commit -> pass.
        out2 = os.path.join(tmp, "export2")
        os.remove(bad)
        os.remove(bad2)
        with open(good, "a", encoding="utf-8") as f:
            f.write("Portable by default.\n")
        run(["git", "-C", repo, "add", "-A"])
        run(["git", "-C", repo, "commit", "-q", "-m", "clean"])
        export_clean_tree(repo, out2)
        f2 = static_audit(out2, [])
        assert not f2, str(f2)
        print("SELF TEST PASS (export isolation + static checks)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Clean-clone delivery gate")
    ap.add_argument("--repo", default=".", help="git repository root")
    ap.add_argument("--out", help="empty or non-existent directory for clean export")
    ap.add_argument("--cmd", action="append", default=[], help="acceptance command (repeatable)")
    ap.add_argument("--allow-pattern", action="append", default=[], help="regex to allow in static checks")
    ap.add_argument("--ascii-source", action="store_true", help="require ASCII-only source files")
    ap.add_argument("--strict", action="store_true", help="treat WARN as failure")
    ap.add_argument("--report", help="write JSON report to this path")
    ap.add_argument("--json", action="store_true", help="print JSON report to stdout")
    ap.add_argument("--self-test", action="store_true", help="run built-in synthetic self test")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if not args.out:
        print("ERROR: --out is required (or use --self-test)", file=sys.stderr)
        return 1
    try:
        export_clean_tree(os.path.abspath(args.repo), os.path.abspath(args.out))
    except Exception as e:
        print("ERROR export: " + str(e), file=sys.stderr)
        return 1
    findings = static_audit(os.path.abspath(args.out), args.allow_pattern, args.ascii_source)
    cmds = run_commands(os.path.abspath(args.out), args.cmd)
    fails = [f for f in findings if f["level"] == "FAIL"]
    warns = [f for f in findings if f["level"] == "WARN"]
    cmd_fails = [c for c in cmds if not c["ok"]]
    passed = not fails and not cmd_fails and (not warns or not args.strict)
    report = {
        "out": os.path.abspath(args.out),
        "passed": passed,
        "fail_count": len(fails) + len(cmd_fails),
        "warn_count": len(warns),
        "findings": findings,
        "commands": cmds,
    }
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("CLEAN EXPORT:", report["out"])
        print("STATIC: FAIL=" + str(len(fails)) + " WARN=" + str(len(warns)))
        for f in findings[:40]:
            print("  " + f["level"] + " " + f["kind"] + " " + f["file"]
                  + (":" + str(f["line"]) if "line" in f else ""))
        for c in cmds:
            print("CMD " + ("PASS" if c["ok"] else "FAIL") + " " + c["cmd"])
            if not c["ok"]:
                print((c["stderr_tail"] or c["stdout_tail"])[-600:])
        print("GATE: " + ("PASS" if passed else "FAIL"))
    return 0 if passed else 2


if __name__ == "__main__":
    sys.exit(main())
