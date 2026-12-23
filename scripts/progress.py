"""Generate a GitHub-compatible progress graphic from docs/status.json."""
import argparse
from datetime import date
from html import escape
import json
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
STATES = {"done": ("#3fb950", 2), "partial": ("#d29922", 1), "todo": ("#6e7681", 0)}
WHITE, MUTED = "#f0f6fc", "#9baec4"
WIDTH = 920


def render(data):
    updated = date.fromisoformat(data["updated"])
    out = []

    def text(x, y, value, size=14, weight=400, fill=WHITE, right=False):
        anchor = "end" if right else "start"
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                   f'text-anchor="{anchor}" fill="{fill}">{escape(value)}</text>')

    def box(x, y, w, h, color, radius, stroke="none"):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
                   f'fill="{color}" stroke="{stroke}"/>')

    text(24, 39, "Progress", 27, 700)
    text(896, 39, f"Updated {updated}   /   Green = done, amber = partial (half), grey = pending",
         13, fill=MUTED, right=True)
    y = 64
    summary = []
    for group in data["groups"]:
        rows = group["items"]
        score = sum(STATES[state][1] for state, _, _ in rows)
        pct = (score * 50 + len(rows) // 2) // len(rows)
        name = group["name"]
        summary.append(f"{name} {pct}%")
        height = 91 + 27 * len(rows)
        box(24, y, 872, height, "#161b22", 9, "#30363d")
        text(44, y+33, name, 20, 600)
        text(876, y+33, f"{pct}%", 20, 700, right=True)
        box(44, y+46, 832, 10, "#262d35", 5)
        if score:
            box(44, y+46, round(416 * score / len(rows), 2), 10, "#3fb950", 5)
        for i, (state, label, note) in enumerate(rows):
            cy = y + 81 + i * 27
            color = STATES[state][0]
            out.append(f'<circle cx="52" cy="{cy}" r="6" fill="{color}"/>')
            text(68, cy+5, label, 14, 500)
            result = {"done": "Done", "partial": "Partial", "todo": "Pending"}[state]
            text(876, cy+5, f"{result} - {note}", 14, fill=MUTED, right=True)
        y += height + 16

    print(" | ".join(summary))
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{y+6}" '
        f'viewBox="0 0 {WIDTH} {y+6}" role="img" aria-labelledby="title desc">',
        '<title id="title">RCT4 Offline progress</title>',
        '<desc id="desc">' + escape(", ".join(summary)) + '</desc>',
        '<rect width="100%" height="100%" fill="#0d1117" rx="12"/>',
        '<g font-family="Segoe UI,Arial,sans-serif">',
        *out, '</g>', '</svg>', ''
    ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    graphic = render(json.loads((DOCS / "status.json").read_text(encoding="utf-8")))
    target = DOCS / "progress.svg"
    if args.check:
        if target.read_text(encoding="utf-8") != graphic:
            raise SystemExit("Stale chart. Run python scripts/progress.py")
    else:
        target.write_text(graphic, encoding="utf-8", newline="\n")
