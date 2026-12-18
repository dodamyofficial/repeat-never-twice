#!/usr/bin/env python3
"""Build the deployable static bundle: web/ + a source zip.

Outputs
-------
build/site/                            the folder to upload / serve
build/repeat-never-twice-site.zip      zip of build/site (Cloudflare "upload static files" unpacks it)

The source zip is linked from the dashboard header ("Source ⬇") so a judge can read the code
even before the GitHub repository link is filled in.
"""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
SITE = BUILD / "site"
EXCLUDE_DIRS = {".git", "__pycache__", ".pytest_cache", "build", "evidence", "state", "node_modules", "video"}
EXCLUDE_FILES = {".DS_Store"}


def _source_zip(dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(ROOT.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(ROOT)
            if any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            if p.name in EXCLUDE_FILES or p.suffix == ".pyc":
                continue
            if rel.as_posix() == "web/source/repeat-never-twice-source.zip":
                continue
            z.write(p, ("repeat-never-twice/" + rel.as_posix()))


def main() -> None:
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(ROOT / "web", SITE)
    _source_zip(SITE / "source" / "repeat-never-twice-source.zip")

    out = BUILD / "repeat-never-twice-site.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(SITE.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(SITE).as_posix())
    files = [i.filename for i in zipfile.ZipFile(out).infolist()]
    print(f"{out} ({out.stat().st_size:,} bytes, {len(files)} files)")
    for f in files:
        print("  ", f)


if __name__ == "__main__":
    main()
