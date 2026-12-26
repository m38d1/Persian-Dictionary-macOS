#!/usr/bin/env python3
"""Import the CS/AI technical dictionary table into data/cs.xml.

From hkhojasteh/EN-FA-CS-Dictionary — 2918+ English words with Persian
translations (suggested + alternatives) and subject fields.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    DATA_DIR, ENTRY_RE, HEADER, FOOTER,
    entry_digest, entry_id, write_manifest, write_document,
)


def clean(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def group_for(title: str) -> str:
    initial = title[0].casefold() if title else ""
    return initial if "a" <= initial <= "z" else "_other"


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50] or "x"


def make_entry(title: str, persian: str, field: str, eid: str) -> str:
    parts = [
        f'<d:entry id="{eid}" d:title="{html.escape(title)}">',
        f'<d:index d:value="{html.escape(title)}" d:title="{html.escape(title)}"/>',
        f"<h1>{html.escape(title)}</h1>",
        '<div class="fa" dir="rtl">',
    ]
    if field:
        parts.append(f'<p class="sense"><span class="field">{html.escape(field)}</span> {html.escape(persian)}</p>')
    else:
        parts.append(f'<p class="sense">{html.escape(persian)}</p>')
    parts.extend(["</div>", "</d:entry>"])
    return "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--table", required=True, help="README.md downloaded from hkhojasteh/EN-FA-CS-Dictionary")
    ap.add_argument("--data-dir", default=str(DATA_DIR))
    args = ap.parse_args()

    raw = open(args.table, encoding="utf-8").read()
    lines = raw.split("\n")
    used_ids: set[str] = set()
    files: dict[str, list[str]] = collections.defaultdict(list)

    # Collect existing ids
    data_dir = Path(args.data_dir)
    for fp in sorted(data_dir.glob("*.xml")):
        if fp.name == "MANIFEST":
            continue
        for b in ENTRY_RE.findall(fp.read_text(encoding="utf-8")):
            used_ids.add(entry_id(b) or "")

    entries_added = 0
    for line in lines:
        if "|" not in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        english = parts[0]
        if not english or english.startswith("واژه") or english == ":---":
            continue
        suggested = parts[2] if len(parts) > 2 else ""
        alt = parts[3] if len(parts) > 3 else ""
        field = parts[4] if len(parts) > 4 else ""
        persian = suggested
        if alt:
            persian = f"{suggested}، {alt}" if suggested else alt
        if not english or not persian.strip():
            continue

        eid = f"cs-{slug(english)}"
        n = 2
        while eid in used_ids:
            eid = f"cs-{slug(english)}-{n}"
            n += 1
        used_ids.add(eid)
        files[group_for(english)].append(make_entry(english, persian, field, eid))
        entries_added += 1

    for name, blocks in files.items():
        write_document(data_dir / f"{name}.xml", blocks)
    print(f"added {entries_added} CS entries")

    # Manifest
    all_blocks = []
    for fp in sorted(data_dir.glob("*.xml")):
        if fp.name == "MANIFEST":
            continue
        all_blocks.extend(ENTRY_RE.findall(fp.read_text(encoding="utf-8")))
    count, digest = entry_digest(all_blocks)
    write_manifest(count, digest)
    print(f"total entries: {count}")
    return 0


import collections
if __name__ == "__main__":
    raise SystemExit(main())
