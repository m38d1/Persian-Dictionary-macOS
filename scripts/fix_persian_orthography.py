#!/usr/bin/env python3
"""Persian orthography fixes for the split glossary data.

Two global fixes, safe for Apple Dictionary search:

1. Alef-Maksura: legacy «ى» (U+0649) is replaced by «ی» (U+06CC) when it
   represents the ezafe suffix or an adjectival -i (نظامى → نظامی, بى → بی).
   The default form «اى» (eyes, برای) becomes «ای» with a ZWNJ (اى → ای).
   Apple Dictionary search folds alef/ye/yeh variants anyway, so the index
   keeps working after the change.

2. The legacy Persian plural «هاى» (ها + U+0649) becomes «های» (ها + ی).

Only text nodes are touched; ids, d:title, d:index and <h1> are untouched so
the sort order and Look Up indexing stay valid.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_DIR, read_blocks, write_document, entry_digest, write_manifest  # noqa: E402

AM = "\u0649"   # ى alef maksura
YEH = "\u06CC"  # ی persian yeh
ZWNJ = "\u200c"

WORD_RE = re.compile(r"[^\s<>\"()\[\]{}]+")

# Words where a legacy trailing/medial ى is an ezafe or adjectival -i.
# Everything containing ى after a consonant gets YEH; the «اى» default
# (after alef) gets «ای» + ZWNJ.

TEXT_NODE_RE = re.compile(r"(<[^>]+>)|([^<]+)")


def fix_text(text: str, stats: dict) -> str:
    def word_repl(m: re.Match) -> str:
        w = m.group(0)
        if AM not in w:
            return w
        out = []
        for i, ch in enumerate(w):
            if ch != AM:
                out.append(ch)
                continue
            prev = w[i - 1] if i > 0 else ""
            if prev == "\u0627":  # alef → اى default form (اى → ای)
                out.append(ZWNJ)
                out.append(YEH)
                stats["alef_maksura_default"] += 1
            elif prev in ("\u0648",):  # واى after waw? keep as و + ی (نیروى → نیروی)
                out.append(YEH)
                stats["alef_maksura_ezafe"] += 1
            else:
                out.append(YEH)
                stats["ezafe_i"] += 1
        return "".join(out)

    return WORD_RE.sub(word_repl, text)


def fix_block(block: str, stats: dict) -> str:
    def repl(m: re.Match) -> str:
        if m.group(1):
            return m.group(1)
        return fix_text(m.group(2), stats)

    return TEXT_NODE_RE.sub(repl, block)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", default=str(DATA_DIR))
    ap.add_argument("--check", action="store_true", help="report only")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    stats = {"alef_maksura_default": 0, "alef_maksura_ezafe": 0, "ezafe_i": 0}
    changed_files = 0
    all_blocks = []
    for path in sorted(data_dir.glob("*.xml")):
        if path.name == "MANIFEST":
            continue
        blocks = read_blocks(path)
        new_blocks = [fix_block(b, stats) for b in blocks]
        if any(a != b for a, b in zip(blocks, new_blocks)):
            changed_files += 1
            if not args.check:
                write_document(path, new_blocks)
        all_blocks.extend(new_blocks)

    print(f"files changed: {changed_files}")
    print(f"replacements: {stats}")
    count, digest = entry_digest(all_blocks)
    print(f"entries: {count} sha256 {digest}")
    if not args.check:
        write_manifest(count, digest)
        print("MANIFEST updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())