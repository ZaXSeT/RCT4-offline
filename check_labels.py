"""Check saved 1080x1920 emulator PNGs for missing HUD digits (optional Pillow).

Use an unobscured, letterboxed default park view with a two- or three-digit K
balance. This checks white strokes only. It cannot verify the values shown.
"""
import argparse
from itertools import groupby
from pathlib import Path


def digit_counts(image):
    if image.size != (1080, 1920):
        raise ValueError("expected a 1080x1920 portrait screenshot")
    rgb = image.convert("RGB")
    # The letterbox, gold coin and silver bar stay visible even if text vanishes.
    anchors = {(540, 650): (0, 0, 0), (540, 1270): (0, 0, 0),
               (80, 670): (237, 203, 42), (870, 675): (191, 200, 215)}
    for position, target in anchors.items():
        if any(abs(a - b) > 15 for a, b in zip(rgb.getpixel(position), target)):
            raise ValueError("expected an unobscured letterboxed park HUD")

    def column(x):
        return sum(min(rgb.getpixel((x, y))) > 240 for y in range(668, 683))

    # Check each slot independently. K starts at x=136 or x=149 for three digits.
    coins = [sum(map(column, range(left, right))) for left, right in ((108, 119), (121, 133))]
    if sum(map(column, range(149, 162))) >= 20:
        coins.append(sum(map(column, range(135, 146))))
    # XP moves with the progress bar. Exclude the last two glyphs (X and P).
    # At 0 XP the digits start at x=397, right of the level star.
    runs = groupby(map(column, range(395, 526)), key=bool)
    glyphs = [sum(group) for visible, group in runs if visible]
    return coins, sum(glyphs[:-2])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("screens", nargs="+", type=Path, metavar="SCREEN.png")
    parser.add_argument("--coins-only", action="store_true", help="ignore XP when it is hidden")
    args = parser.parse_args(argv)
    try:
        from PIL import Image
    except ImportError:
        parser.error("install the optional dependency with python -m pip install Pillow")

    status = 0
    for path in args.screens:
        try:
            with Image.open(path, formats=["PNG"]) as image:
                coins, xp = digit_counts(image)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            print(f"{path}  ERROR  {exc}")
            status = 2
            continue
        # Allow antialiased strokes but reject isolated bright pixels.
        missing = min(coins) < 20 or (not args.coins_only and xp < 15)
        result = "POSSIBLE TEXT LOSS" if missing else "DIGITS VISIBLE"
        detail = f"coin pixels={coins}" + ("" if args.coins_only else f"  XP pixels={xp}")
        print(f"{path}  {result}  {detail}")
        status = max(status, int(missing))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
