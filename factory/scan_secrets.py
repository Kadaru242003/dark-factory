"""Find credential-like strings before anything is published. Standard library only.

Usage:
  python3 factory/scan_secrets.py <file-or-folder> [...]          report only
  python3 factory/scan_secrets.py --redact room.json               replace hits with [REDACTED] in place
Exit code 1 when anything is found (in report mode).
Any real key that shows up must also be rotated at its provider.
"""
import pathlib
import re
import sys

PATTERNS = [
    ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("API key prefix", r"\b(?:sk|pk|rk|gsk|ghp|gho|ghs|github_pat|xox[abpr]|AKIA|AIza|hf)_?[A-Za-z0-9_\-]{16,}"),
    ("bearer token", r"(?i)bearer\s+[A-Za-z0-9._\-]{20,}"),
    ("key assignment", r"(?i)\b(?:api[_-]?key|secret|token|password|passwd)\b\s*[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9._\-/+]{12,}"),
    ("JWT", r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
]
RX = [(n, re.compile(p)) for n, p in PATTERNS]
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}


def files(paths):
    for p in map(pathlib.Path, paths):
        if p.is_dir():
            for f in p.rglob("*"):
                if f.is_file() and not (set(f.parts) & SKIP_DIRS) and f.stat().st_size < 50_000_000:
                    yield f
        elif p.is_file():
            yield p


def main(argv):
    redact = "--redact" in argv
    paths = [a for a in argv if a != "--redact"] or ["."]
    hits = 0
    for f in files(paths):
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new = text
        for name, rx in RX:
            for m in rx.finditer(text):
                hits += 1
                line = text.count("\n", 0, m.start()) + 1
                shown = m.group(0)[:6] + "..."
                print(f"{f}:{line}: {name}: {shown}")
            if redact:
                new = rx.sub("[REDACTED]", new)
        if redact and new != text:
            f.write_text(new, encoding="utf-8")
            print(f"redacted {f}")
    if not hits:
        print("no credential-like strings found")
    return 1 if hits and not redact else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
