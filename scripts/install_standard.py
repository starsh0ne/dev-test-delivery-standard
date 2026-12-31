#!/usr/bin/env python3
"""Install dev-test-delivery-standard across WorkBuddy, Claude Code and Codex.

Pure Python 3 standard library, ASCII-only source. Copies the skill package
idempotently and merges a pointer line into global agent instruction files
without overwriting existing user content.
"""
import argparse
import os
import shutil
import sys

SKILL_NAME = "dev-test-delivery-standard"
MARKER = "<!-- DEV-TEST-DELIVERY-STANDARD -->"
END_MARKER = "<!-- /DEV-TEST-DELIVERY-STANDARD -->"
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache"}
SKIP_FILES = {".gitignore"}


def home_dir(override=None):
    if override:
        return os.path.abspath(override)
    if os.name == "nt" and os.environ.get("USERPROFILE"):
        return os.path.abspath(os.environ["USERPROFILE"])
    return os.path.abspath(os.path.expanduser("~"))


def planned_targets(home, agent):
    wb = os.path.join(home, ".workbuddy-ai", "skills", SKILL_NAME)
    wb_alt = os.path.join(home, ".workbuddy", "skills", SKILL_NAME)
    claude = os.path.join(home, ".claude", "skills", SKILL_NAME)
    codex = os.path.join(home, ".codex", SKILL_NAME)
    wb_base = os.path.join(home, ".workbuddy-ai")
    wb_dst = wb
    if not os.path.isdir(wb_base) and os.path.isdir(os.path.join(home, ".workbuddy")):
        wb_base = os.path.join(home, ".workbuddy")
        wb_dst = wb_alt
    all_targets = [
        ("workbuddy", wb_dst, wb_base, None, None),
        ("claude", claude, os.path.join(home, ".claude"),
         os.path.join(home, ".claude", "CLAUDE.md"),
         "Load and follow " + claude + "/SKILL.md before developing, testing or delivering software."),
        ("codex", codex, os.path.join(home, ".codex"),
         os.path.join(home, ".codex", "AGENTS.md"),
         "Load and follow " + codex + "/SKILL.md before developing, testing or delivering software."),
    ]
    if agent == "all":
        present = [t for t in all_targets if os.path.isdir(os.path.dirname(os.path.dirname(t[1])))]
        if not present:
            present = [all_targets[0]]
        return present
    return [t for t in all_targets if t[0] == agent]


def merge_pointer(path, text, dry_run, log):
    block = MARKER + "\n" + text + "\n" + END_MARKER + "\n"
    old = ""
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            old = f.read()
    if MARKER in old and END_MARKER in old:
        start = old.index(MARKER)
        end = old.index(END_MARKER) + len(END_MARKER)
        new = old[:start] + block.rstrip("\n") + old[end:]
    else:
        prefix = "" if not old or old.endswith("\n") else "\n"
        new = old + prefix + "\n" + block
    if new == old:
        log.append("SKIP pointer " + path)
        return
    log.append(("DRY pointer " if dry_run else "WRITE pointer ") + path)
    if dry_run:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)


def copy_package(src, dst, dry_run, log):
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if fn in SKIP_FILES:
                continue
            s = os.path.join(dirpath, fn)
            rel = os.path.relpath(s, src)
            d = os.path.join(dst, rel)
            if os.path.isfile(d):
                with open(s, "rb") as f1, open(d, "rb") as f2:
                    if f1.read() == f2.read():
                        continue
            log.append(("DRY copy " if dry_run else "WRITE copy ") + d)
            if dry_run:
                continue
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy2(s, d)


def install(home, agent, dry_run):
    src = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    log = []
    for name, dst, base, pointer, text in planned_targets(home, agent):
        if agent == "all" and not os.path.isdir(base):
            continue
        log.append("AGENT " + name + " -> " + dst)
        copy_package(src, dst, dry_run, log)
        if pointer and text:
            merge_pointer(pointer, text, dry_run, log)
    return log


def self_test():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="install-standard-test-")
    home = os.path.join(tmp, "home")
    for d in [".workbuddy-ai", ".claude", ".codex"]:
        os.makedirs(os.path.join(home, d))
    with open(os.path.join(home, ".claude", "CLAUDE.md"), "w", encoding="utf-8") as f:
        f.write("# existing user content\n")
    try:
        dry = install(home, "all", True)
        assert not os.path.exists(os.path.join(home, ".claude", "skills")), "dry-run wrote files"
        assert any(x.startswith("DRY ") for x in dry)
        install(home, "all", False)
        for p in [
            os.path.join(home, ".workbuddy-ai", "skills", SKILL_NAME, "SKILL.md"),
            os.path.join(home, ".claude", "skills", SKILL_NAME, "SKILL.md"),
            os.path.join(home, ".codex", SKILL_NAME, "SKILL.md"),
        ]:
            assert os.path.isfile(p), "missing " + p
        claude_md = open(os.path.join(home, ".claude", "CLAUDE.md"), encoding="utf-8").read()
        codex_md = open(os.path.join(home, ".codex", "AGENTS.md"), encoding="utf-8").read()
        assert claude_md.startswith("# existing user content\n"), "overwrote user content"
        assert MARKER in claude_md and MARKER in codex_md, "pointer missing"
        install(home, "all", False)  # idempotent
        assert open(os.path.join(home, ".claude", "CLAUDE.md"), encoding="utf-8").read().count(MARKER) == 1
        print("SELF TEST PASS (3 agents, dry-run, merge, idempotency)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="Install dev-test-delivery-standard skill")
    ap.add_argument("--agent", choices=["all", "workbuddy", "claude", "codex"], default="all")
    ap.add_argument("--home", help="override home directory (for testing)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    for line in install(home_dir(args.home), args.agent, args.dry_run):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
