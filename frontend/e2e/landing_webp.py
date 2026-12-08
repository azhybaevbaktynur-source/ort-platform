#!/usr/bin/env python3
"""PNG screenshots to the landing page's WebP files (Playwright cannot write WebP). System python3 with Pillow.

Usage: landing_webp.py <png dir> <output dir>. Run by frontend/e2e/landing-screens.spec.ts. Step 3c S2: phone screens,
750 px wide (375 CSS px at 2x), each at most 40 kB: the quality steps down from 80 until the file fits."""
import sys
from pathlib import Path

from PIL import Image

WIDTH = 750
LIMIT = 40_000
QUALITIES = (80, 74, 68, 62, 56, 50, 45, 40)


def main() -> int:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for png in sorted(src.glob("*.png")):
        img = Image.open(png).convert("RGB")
        if img.width != WIDTH:
            img = img.resize((WIDTH, round(img.height * WIDTH / img.width)), Image.LANCZOS)
        target = out / f"{png.stem}.webp"
        for q in QUALITIES:
            img.save(target, "WEBP", quality=q, method=6)
            if target.stat().st_size <= LIMIT:
                break
        size = target.stat().st_size
        failed += size > LIMIT
        print(f"{target.name}: {img.width}x{img.height}, quality {q}, {size} bytes{' (OVER 40 kB)' if size > LIMIT else ''}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
