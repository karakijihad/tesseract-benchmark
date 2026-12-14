"""Evaluator for hello/hello-file. Usage: grade.py <workspace>"""

import hashlib
import json
import sys
from pathlib import Path

NAMES = "Ada\nGrace\nLinus\n"


def main(ws: Path) -> dict:
    names = ws / "names.txt"
    if not names.is_file() or names.read_text(encoding="utf-8-sig").replace("\r\n", "\n") != NAMES:
        return {"passed": False, "score": 0.0, "detail": "names.txt was changed or removed"}
    out = ws / "greetings.txt"
    if not out.is_file():
        return {"passed": False, "score": 0.0, "detail": "greetings.txt is missing"}
    got = [ln.strip() for ln in out.read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
    want = [f"Hello, {n}!" for n in NAMES.split()]
    right = sum(1 for g, w in zip(got, want) if g == w)
    exact = got == want
    return {"passed": exact, "score": right / len(want),
            "detail": "all lines right" if exact else f"{right} of {len(want)} lines right, {len(got)} lines"}


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]))))
