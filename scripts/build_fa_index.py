#!/usr/bin/env python3
"""Build Persian→English reverse-index entries (data/fa.xml).

For every English entry whose first sense is a short Persian gloss, create a
Persian-titled entry so users can search a Persian word and see the English
headwords that mean it. The file is a complete <d:dictionary> document like
the other splits; it is merged into the assembly automatically.

Entry shape (same classes/CSS as the rest of the dictionary):

<d:entry id="fa-<slug>" d:title="<persian>">
<d:index d:value="<persian>" d:title="<persian>"/>
<h1><persian></h1>
<div class="fa" dir="rtl">
<p class="sense"><span class="en" dir="ltr">word</span> معنی فارسی</p>
...
</div>
</d:entry>
"""

from __future__ import annotations

import argparse
import collections
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    DATA_DIR,
    HEADER,
    FOOTER,
    entry_digest,
    write_manifest,
)

ENTRY_RE = re.compile(r'<d:entry id="([^"]*)" d:title="([^"]*)">(.*?)</d:entry>', re.S)
SENSE_RE = re.compile(r'<p class="sense">(.*?)</p>', re.S)
TAG_RE = re.compile(r"<[^>]+>")
FA_RE = re.compile(r"[\u0600-\u06FF]")
FIELD_RE = re.compile(r'<span class="field">([^<]*)</span>')

MAX_GLOSS_WORDS = 4
MAX_HEADWORDS_PER_GLOSS = 6

# A usable gloss is pure Persian prose: starts with a Persian letter and has
# no digits or Latin letters glued in (legacy data has lots of "1/12یک جریب").
GOOD_GLOSS_RE = re.compile(r"^[\u0600-\u06FF\u200c‌»'\"]")
BAD_GLOSS_RE = re.compile(r"[0-9A-Za-z]")


def clean(sense: str) -> tuple[str, str]:
    """Return (gloss text, field label) from the first sense block."""
    field = ""
    m = FIELD_RE.search(sense)
    if m:
        field = m.group(1).strip()
    text = html.unescape(TAG_RE.sub("", sense))
    text = re.sub(r"\s+", " ", text).strip()
    text = text.strip("،,.؛;: ")
    return text, field


def gloss_key(gloss: str) -> str:
    """Normalization used to group identical Persian glosses."""
    g = gloss
    g = g.replace("\u200c", " ").replace("\u0649", "\u06CC")
    g = re.sub(r"[\(\)\[\]\{\}]", " ", g)
    return re.sub(r"\s+", " ", g).strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", default=str(DATA_DIR))
    ap.add_argument("--out", default=str(DATA_DIR / "fa.xml"))
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    glosses: dict[str, list[tuple[str, str, str]]] = collections.defaultdict(list)

    for path in sorted(data_dir.glob("*.xml")):
        if path.name in ("MANIFEST", "fa.xml"):
            continue
        text = path.read_text(encoding="utf-8")
        for eid, title, body in ENTRY_RE.findall(text):
            m = SENSE_RE.search(body)
            if not m:
                continue
            gloss, field = clean(m.group(1))
            if not gloss or not FA_RE.search(gloss):
                continue
            if not GOOD_GLOSS_RE.match(gloss) or BAD_GLOSS_RE.search(gloss):
                continue
            if len(gloss.split()) > MAX_GLOSS_WORDS:
                continue
            key = gloss_key(gloss)
            if not key:
                continue
            entry = glosses[key]
            if len(entry) < MAX_HEADWORDS_PER_GLOSS:
                entry.append((title, gloss, field))

    blocks = []
    seen_ids: set[str] = set()
    for key in sorted(glosses):
        rows = glosses[key]
        title = rows[0][1]
        slug = re.sub(r"[^\u0600-\u06FFA-Za-z0-9]+", "-", key).strip("-")[:60] or "x"
        eid = f"fa-{slug}"
        n = 2
        while eid in seen_ids:
            eid = f"fa-{slug}-{n}"
            n += 1
        seen_ids.add(eid)
        # The main index value itself can also carry a leading ZWNJ from
        # legacy data; the bundle builder rejects those keys, so drop them.
        title = title.lstrip("\u200c")
        # Legacy data never uses alef-with-madda (آ); every word-initial ا is
        # written bare. Dictionary search does not fold آ↔ا, so add an extra
        # (invisible) index key with madda variants: searching «آب» then finds
        # the «اب» entry. Index entries never change displayed text.
        madda_title = re.sub(r'(^|[\s،,؛;:»\'"\(\[])\u0627', "\\1\u0622", title)
        # ZWNJ at the start of a key aborts normalize_key_text; strip it.
        madda_title = madda_title.lstrip("\u200c")
        extra_indexes = ""
        if madda_title != title:
            extra_indexes = f'<d:index d:value="{html.escape(madda_title)}"/>'
        lines = [
            f'<d:entry id="{eid}" d:title="{html.escape(title)}">',
            f'<d:index d:value="{html.escape(title)}" d:title="{html.escape(title)}"/>',
            extra_indexes,
            f"<h1>{html.escape(title)}</h1>",
            '<div class="fa" dir="rtl">',
        ]
        lines = [ln for ln in lines if ln]
        for hw, gloss, field in rows:
            field_span = f'<span class="field">{html.escape(field)}</span> ' if field else ""
            lines.append(
                f'<p class="sense">{field_span}'
                f'<span class="en" dir="ltr">{html.escape(hw)}</span> {html.escape(gloss)}</p>'
            )
        lines.append("</div>")
        lines.append("</d:entry>")
        blocks.append("\n".join(lines))

    out = Path(args.out)
    with out.open("w", encoding="utf-8") as fh:
        fh.write(HEADER)
        for b in blocks:
            fh.write(b + "\n")
        fh.write(FOOTER)
    print(f"wrote {out} with {len(blocks)} Persian reverse entries")

    # manifest covers everything in data/
    all_blocks = []
    for path in sorted(data_dir.glob("*.xml")):
        if path.name == "MANIFEST":
            continue
        t = path.read_text(encoding="utf-8")
        all_blocks.extend(ENTRY_RE.findall(t) and [m.group(0) for m in ENTRY_RE.finditer(t)])
    count, digest = entry_digest(all_blocks)
    write_manifest(count, digest)
    print(f"entries total: {count} sha256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())