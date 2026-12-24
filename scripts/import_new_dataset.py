#!/usr/bin/env python3
"""Import newer English→Persian entries from the shirin-manzari dataset.

Merges new senses into existing entries (appending <p class="sense"> blocks)
and creates new entries for headwords that are missing from data/. Existing
ids and titles are never changed, so sorting stays valid. Persian text is
normalized: Arabic letters (ك/ى/ھ/ة) become Persian, and the data's own
modern spelling (آ، ی) is kept.

Usage:
    python3 scripts/import_new_dataset.py --src ~/Downloads/new-glossaries/english-persian-dictionary-dataset-main/slices/by_letter
"""

from __future__ import annotations

import argparse
import collections
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    DATA_DIR,
    ENTRY_RE,
    HEADER,
    FOOTER,
    entry_digest,
    entry_id,
    entry_title,
    read_blocks,
    write_document,
    write_manifest,
)

ARABIC_TO_PERSIAN = {
    "\u0643": "\u06A9",  # ك → ک
    "\u0649": "\u06CC",  # ى → ی
    "\u0647": "\u06C1",  # ه → ه (same codepoint; kept for clarity)
    "\u06C1": "\u06C1",  # ھ → ه
    "\u0629": "\u0647",  # ة → ه
    "\u0626": "\u06CC",  # ئ → ی
    "\u0624": "\u0627",  # أ → ا
}
ARABIC_RE = re.compile("|".join(map(re.escape, ARABIC_TO_PERSIAN)))

POS_MAP = {
    "noun": "n",
    "verb": "v",
    "adjective": "adj",
    "adverb": "adv",
    "pronoun": "pron",
    "preposition": "prep",
    "conjunction": "conj",
    "interjection": "interj",
    "article": "art",
    "numeral": "num",
    "auxiliary": "aux",
}


def clean_persian(text: str) -> str:
    text = ARABIC_RE.sub(lambda m: ARABIC_TO_PERSIAN[m.group()], text)
    text = text.replace("\u200c", "\u200c")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def usable_gloss(gloss: str) -> bool:
    """Drop senses that are junk: no Persian, pure repetition, or absurd length."""
    if not re.search(r"[\u0600-\u06FF]", gloss):
        return False
    if len(gloss) > 200:
        return False
    # repeated word 3+ times in a row, e.g. "نرم افزار نرم افزار نرم افزار"
    words = gloss.split()
    if len(words) >= 4:
        run = 1
        for a, b in zip(words, words[1:]):
            run = run + 1 if a == b else 1
            if run >= 3:
                return False
    return True


def group_for(title: str) -> str:
    initial = title[0].casefold() if title else ""
    return initial if "a" <= initial <= "z" else "_other"


def make_sense(gloss: str, pos: str) -> str:
    pos_tag = ""
    if pos:
        tag = POS_MAP.get(pos.strip().lower(), pos.strip()[:12])
        pos_tag = f'<span class="pos" dir="ltr">{html.escape(tag)}</span> '
    return f'<p class="sense">{pos_tag}{html.escape(gloss)}</p>'


def slug(word: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", word.lower()).strip("-")[:50] or "x"


def make_entry(eid: str, title: str, senses: list[str]) -> str:
    lines = [
        f'<d:entry id="{eid}" d:title="{html.escape(title)}">',
        f'<d:index d:value="{html.escape(title)}" d:title="{html.escape(title)}"/>',
        f"<h1>{html.escape(title)}</h1>",
        '<div class="fa" dir="rtl">',
        *senses,
        "</div>",
        "</d:entry>",
    ]
    return "\n".join(lines)


def existing_senses(block: str) -> list[str]:
    return re.findall(r"<p class=\"sense\">.*?</p>", block, re.S)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", required=True, help="by_letter directory of the dataset")
    ap.add_argument("--data-dir", default=str(DATA_DIR))
    args = ap.parse_args()

    src = Path(args.src)
    data_dir = Path(args.data_dir)

    # Load the new dataset, grouped by headword (sense_order sorted).
    new_by_word: dict[str, list[tuple[int, str, str]]] = collections.defaultdict(list)
    for path in sorted(src.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            word = (row.get("english") or "").strip()
            gloss = clean_persian(row.get("persian") or "")
            if not word or not gloss or not usable_gloss(gloss):
                continue
            if re.search(r"[\u0600-\u06FF]", word):
                continue  # headword must be Latin
            new_by_word[word].append(
                (row.get("sense_order") or 1, gloss, (row.get("pos") or "").strip())
            )
    for word in new_by_word:
        new_by_word[word].sort()

    print(f"new dataset: {len(new_by_word)} headwords")

    # Index existing entries by title.
    existing: dict[str, list[str]] = collections.defaultdict(list)
    files: dict[str, list[str]] = {}
    for name in ["_other"] + [chr(c) for c in range(ord("a"), ord("z") + 1)]:
        path = data_dir / f"{name}.xml"
        if not path.exists():
            continue
        blocks = read_blocks(path)
        files[name] = blocks
        for block in blocks:
            existing[entry_title(block) or ""].append(block)

    added = merged = skipped = 0
    used_ids: set[str] = set()
    for blocks in files.values():
        for b in blocks:
            used_ids.add(entry_id(b) or "")
    for word, rows in sorted(new_by_word.items()):
        senses = [make_sense(g, p) for _, g, p in rows]
        if not senses:
            continue
        if word in existing and existing[word]:
            # Append only senses that are not already present (normalized).
            block = existing[word][0]
            present = {clean_persian(re.sub(r"<[^>]+>", "", s)) for s in existing_senses(block)}
            fresh = [s for s in senses if clean_persian(re.sub(r"<[^>]+>", "", s)) not in present]
            if not fresh:
                skipped += 1
                continue
            insert_at = block.rfind("</div>")
            block = block[:insert_at] + "\n".join(fresh) + "\n" + block[insert_at:]
            files[group_for(word)] = [
                block if b is existing[word][0] else b for b in files[group_for(word)]
            ]
            merged += 1
        else:
            base = f"new-{slug(word)}"
            eid, n = base, 2
            while eid in used_ids:
                eid = f"{base}-{n}"
                n += 1
            used_ids.add(eid)
            files.setdefault(group_for(word), []).append(
                make_entry(eid, word, senses)
            )
            added += 1

    print(f"merged senses into {merged} entries, created {added} new entries, skipped {skipped} duplicates")

    # Write back, keeping the (casefolded title, title, id) sort order.
    for name, blocks in files.items():
        blocks.sort(key=lambda b: ((entry_title(b) or "").casefold(), entry_title(b) or "", entry_id(b) or ""))
        write_document(data_dir / f"{name}.xml", blocks)

    all_blocks = [b for blocks in files.values() for b in blocks]
    # Include fa.xml in the manifest digest.
    fa = data_dir / "fa.xml"
    if fa.exists():
        all_blocks.extend(read_blocks(fa))
    count, digest = entry_digest(all_blocks)
    write_manifest(count, digest)
    print(f"entries total: {count} sha256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())