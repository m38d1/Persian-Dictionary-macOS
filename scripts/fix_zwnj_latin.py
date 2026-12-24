#!/usr/bin/env python3
"""Insert a ZWNJ between a Persian letter and an adjacent Latin letter.

Legacy data has glued mixes like «شخصیIBM», «ویتامینC», «کشورAbyssinia».
Modern Persian orthography (and the persian skill lint) wants a half-space:
«شخصی‌IBM». Only text nodes are touched.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, read_blocks, write_document, entry_digest, write_manifest  # noqa: E402

ZWNJ = "\u200c"
FA = "\u0600-\u06FF"
TEXT_NODE_RE = re.compile(r"(<[^>]+>)|([^<]+)")
MIX_RE = re.compile(rf"([{FA}A-Za-z])(?=[{FA}A-Za-z])")


def fix_text(text: str) -> str:
    # only touch pairs where exactly one side is Persian and the other Latin
    out = []
    for i in range(len(text) - 1):
        a, b = text[i], text[i + 1]
        if (FA[0] <= a <= FA[-1]) != (FA[0] <= b <= FA[-1]):
            if a.isalpha() and b.isalpha() and a != ZWNJ and b != ZWNJ:
                out.append(a)
                out.append(ZWNJ)
                continue
        out.append(a)
    out.append(text[-1] if text else "")
    return "".join(out)


def fix_block(block: str) -> str:
    def repl(m: re.Match) -> str:
        if m.group(1):
            return m.group(1)
        return fix_text(m.group(2))

    return TEXT_NODE_RE.sub(repl, block)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", default=str(DATA_DIR))
    ap.add_argument("--check", action="store_true", help="report only")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    changed = 0
    all_blocks = []
    for path in sorted(data_dir.glob("*.xml")):
        if path.name == "MANIFEST":
            continue
        blocks = read_blocks(path)
        new_blocks = [fix_block(b) for b in blocks]
        if any(a != b for a, b in zip(blocks, new_blocks)):
            changed += 1
            if not args.check:
                write_document(path, new_blocks)
        all_blocks.extend(new_blocks)

    print(f"files changed: {changed}")
    count, digest = entry_digest(all_blocks)
    print(f"entries: {count} sha256 {digest}")
    if not args.check:
        write_manifest(count, digest)
        print("MANIFEST updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())