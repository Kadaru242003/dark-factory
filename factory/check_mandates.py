"""Offline lint for seat mandates. Standard library only.

Checks each mandates/*.md for:
  - first lines "Harness:" and "Model:" with a value
  - the four sections: Owns, Picks up work, Passes work on, Says no when
  - task-specific detail that makes a mandate non-generic: endpoint paths,
    HTTP status codes, code-style field names, superlatives
Exit code 1 if any mandate fails.

Usage: python3 factory/check_mandates.py [mandates_dir | file.md ...] [--extra-words word1,word2]
Pass --extra-words with the track's own vocabulary after kickoff, so a
mandate that names it is caught before judges see it.
"""
import pathlib
import re
import sys

SECTIONS = ["## Owns", "## Picks up work", "## Passes work on", "## Says no when"]
REQUIRED_TASK_RULES = [
    "compare its deliverable with this mandate's Owns section",
    "mark the task Blocked with the exact mismatch and @mention its creator; include @planner only when @planner created the task",
    "acceptance message that @mentions both the task creator and @planner before starting work",
    "verify that its assignee's Owns section includes the deliverable",
    "Never leave accepted work silently In Progress.",
    "Do not use no-reply while accepted work lacks an outcome.",
    "Never ends a turn while a job it started is still running",
    "runs in the foreground with its command time limit set explicitly",
    "is never started with &, nohup or a background option",
]
SUPERLATIVES = r"\b(best|fastest|most|perfect|flawless|ultimate|greatest|optimal|world-class)\b"
CHECKS = [
    ("endpoint path", re.compile(r"(?<![\w.])/(?:v\d+|api|[a-z]+/\{?[\w-]+\}?)(?:/[\w{}-]*)*")),
    ("HTTP status code", re.compile(r"\b[1-5]\d\d\b")),
    ("code field name", re.compile(r"`[a-z]+(?:_[a-z0-9]+)+`|\b[a-z]+(?:[A-Z][a-z0-9]+)+\b")),
    ("superlative", re.compile(SUPERLATIVES, re.I)),
]
# Factory-level names that are part of this factory, not of any task.
ALLOWED = {"BASE_URL", "VERIFY PASS", "VERIFY FAIL"}


def lint(path, extra):
    text = path.read_text(encoding="utf-8")
    problems = []
    lines = text.splitlines()
    head = [l for l in lines[:4] if l.strip()]
    if not head or not re.match(r"^Harness:\s*\S", head[0]):
        problems.append("first line must be 'Harness: <harness>'")
    if len(head) < 2 or not re.match(r"^Model:\s*\S", head[1]):
        problems.append("second line must be 'Model: <exact model id>'")
    for s in SECTIONS:
        if not re.search(r"^" + re.escape(s) + r"\s*$", text, re.M):
            problems.append(f"missing section '{s}'")
    for rule in REQUIRED_TASK_RULES:
        if rule not in text:
            problems.append(f"missing task-outcome rule: '{rule}'")
    body = "\n".join(lines[3:])
    for label, rx in CHECKS:
        for m in rx.finditer(body):
            if m.group(0) not in ALLOWED:
                problems.append(f"{label}: '{m.group(0)}'")
    for w in extra:
        if re.search(r"\b" + re.escape(w) + r"\b", body, re.I):
            problems.append(f"track word: '{w}'")
    return problems


def main(argv):
    extra = []
    args = []
    i = 0
    while i < len(argv):
        if argv[i] == "--extra-words":
            extra = [w.strip() for w in argv[i + 1].split(",") if w.strip()]
            i += 2
        else:
            args.append(argv[i]); i += 1
    files = []
    for a in (args or ["mandates"]):
        p = pathlib.Path(a)
        files.extend(sorted(p.glob("*.md")) if p.is_dir() else [p])
    files = sorted(set(files))
    if len(files) < 3:
        print(f"FAIL: {len(files)} mandates given, at least 3 needed")
        return 1
    bad = 0
    for f in files:
        p = lint(f, extra)
        print(("ok   " if not p else "FAIL ") + f.name)
        for x in p:
            print("     - " + x)
        bad += bool(p)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
