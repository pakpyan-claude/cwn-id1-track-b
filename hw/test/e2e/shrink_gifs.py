"""Re-encode test-case GIFs to fit the homework limits (3 MB per file, 90 MB for all GIFs).

    python test/e2e/shrink_gifs.py evidence/gif test/evidence/bughunt/gif
Keeps 10 fps and the frame timing; lowers the palette (and width only if needed). Updates `bytes` in results JSON files.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HW = Path(__file__).resolve().parents[2]
LIMIT = 2_500_000  # well under 3 MB so the total stays under 90 MB


def encode(src: Path, dst: Path, colors: int, width: int) -> None:
    vf = f"scale={width}:-1:flags=lanczos"
    pal = dst.with_suffix(".pal.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", f"{vf},palettegen=max_colors={colors}:stats_mode=diff",
                    str(pal)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-i", str(pal), "-lavfi",
                    f"{vf}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle", str(dst)], check=True)
    pal.unlink(missing_ok=True)


def shrink(gif: Path) -> int:
    before = gif.stat().st_size
    tmp = gif.with_name(gif.stem + ".tmp.gif")
    for colors, width in ((64, 960), (48, 960), (32, 960), (32, 800)):
        encode(gif, tmp, colors, width)
        if tmp.stat().st_size <= LIMIT:
            break
    if tmp.stat().st_size < before:
        tmp.replace(gif)
    else:
        tmp.unlink()
    return gif.stat().st_size


def main() -> None:
    sizes: dict[str, int] = {}
    for d in sys.argv[1:]:
        for gif in sorted((HW / d).glob("TC-*.gif")):
            sizes[str(gif.relative_to(HW)).replace("\\", "/")] = shrink(gif)
            print(f"{gif.name:16s} {sizes[str(gif.relative_to(HW)).replace(chr(92), '/')] / 1e6:5.2f} MB", flush=True)
    for res in (HW / "test/e2e/results.json", HW / "test/evidence/bughunt/results-bugmode1.json"):
        if not res.exists():
            continue
        data = json.loads(res.read_text(encoding="utf-8"))
        for rec in data.values():
            g = rec.get("gif", "").replace("\\", "/")
            key = next((k for k in sizes if g.endswith(k)), None)
            if key:
                rec["bytes"] = sizes[key]
        res.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"total {sum(sizes.values()) / 1e6:.1f} MB in {len(sizes)} files")


if __name__ == "__main__":
    main()
