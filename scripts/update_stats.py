"""Update the stats in README.md and draw the solve calendar (stats.svg).

Run this before you commit:
    python scripts/update_stats.py

How it works:
- A solution counts if it is a non-empty .py file in easy/, medium/ or hard/.
- Its "solved date" is the day the file was first committed to git.
  Files not committed yet count as solved today.
"""

import subprocess
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
SVG = ROOT / "stats.svg"
DIFFICULTIES = ["easy", "medium", "hard"]
START_MARK = "<!-- STATS:START -->"
END_MARK = "<!-- STATS:END -->"

# GitHub-style greens: no solves -> many solves
COLORS = ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]
CELL = 11  # size of one day square
GAP = 3  # space between squares
STEP = CELL + GAP
LEFT = 34  # room for Mon/Wed/Fri labels
TOP = 40  # room for title and month labels


def solved_date(path):
    """Return the date the file was first committed, or today if it isn't yet."""
    relative = path.relative_to(ROOT).as_posix()
    try:
        result = subprocess.run(
            ["git", "log", "--diff-filter=A", "--format=%as", "--", relative],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        dates = result.stdout.split()
    except (subprocess.CalledProcessError, FileNotFoundError):
        dates = []
    # git log lists newest first, so the last date is when it was first added
    return date.fromisoformat(dates[-1]) if dates else date.today()


def collect_solves():
    """Return a list of (date, difficulty) for every solved problem."""
    solves = []
    for difficulty in DIFFICULTIES:
        folder = ROOT / difficulty
        if not folder.is_dir():
            continue
        for file in sorted(folder.glob("*.py")):
            if file.read_text(encoding="utf-8").strip():  # skip empty files
                solves.append((solved_date(file), difficulty))
    return solves


def streaks(days):
    """Return (current streak, longest streak) in days."""
    if not days:
        return 0, 0

    longest = run = 1
    ordered = sorted(days)
    for previous, current in zip(ordered, ordered[1:]):
        run = run + 1 if current - previous == timedelta(days=1) else 1
        longest = max(longest, run)

    # The current streak is still alive if you solved something today or yesterday.
    day = date.today()
    if day not in days:
        day -= timedelta(days=1)
    current = 0
    while day in days:
        current += 1
        day -= timedelta(days=1)
    return current, longest


def color_for(count):
    return COLORS[min(count, len(COLORS) - 1)]


def build_svg(solves):
    today = date.today()
    # Start on a Sunday, about one year ago, so every column is one full week.
    start = today - timedelta(days=364)
    start -= timedelta(days=(start.weekday() + 1) % 7)
    weeks = (today - start).days // 7 + 1

    per_day = {}
    for day, difficulty in solves:
        per_day.setdefault(day, Counter())[difficulty] += 1

    width = LEFT + weeks * STEP + 10
    height = TOP + 7 * STEP + 40
    in_range = sum(1 for day, _ in solves if day >= start)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Helvetica, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" rx="8" fill="#ffffff"/>',
        f'<text x="{LEFT}" y="18" font-size="13" font-weight="600" fill="#24292f">'
        f"{in_range} problems solved in the last year</text>",
    ]

    # Day-of-week labels
    for row, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        y = TOP + row * STEP + CELL - 2
        parts.append(f'<text x="4" y="{y}" font-size="9" fill="#57606a">{label}</text>')

    # Squares, one column per week
    last_month = None
    for week in range(weeks):
        week_start = start + timedelta(weeks=week)
        if week_start.month != last_month:
            last_month = week_start.month
            if week < weeks - 2:  # avoid a cramped label at the far right
                x = LEFT + week * STEP
                parts.append(
                    f'<text x="{x}" y="{TOP - 6}" font-size="9" fill="#57606a">'
                    f'{week_start.strftime("%b")}</text>'
                )
        for row in range(7):
            day = week_start + timedelta(days=row)
            if day > today:
                break
            counts = per_day.get(day, Counter())
            total = sum(counts.values())
            if total:
                detail = ", ".join(f"{counts[d]} {d}" for d in DIFFICULTIES if counts[d])
                tooltip = f"{day}: {total} solved ({detail})"
            else:
                tooltip = f"{day}: nothing solved"
            x = LEFT + week * STEP
            y = TOP + row * STEP
            parts.append(
                f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" '
                f'fill="{color_for(total)}"><title>{tooltip}</title></rect>'
            )

    # Bottom row: difficulty totals on the left, Less/More legend on the right
    totals = Counter(difficulty for _, difficulty in solves)
    y = TOP + 7 * STEP + 22
    parts.append(
        f'<text x="{LEFT}" y="{y}" font-size="11" fill="#24292f">'
        f'<tspan fill="#1a7f37" font-weight="600">Easy {totals["easy"]}</tspan>   '
        f'<tspan fill="#9a6700" font-weight="600">Medium {totals["medium"]}</tspan>   '
        f'<tspan fill="#cf222e" font-weight="600">Hard {totals["hard"]}</tspan></text>'
    )
    legend_x = width - 10 - len(COLORS) * STEP - 60
    parts.append(f'<text x="{legend_x}" y="{y}" font-size="9" fill="#57606a">Less</text>')
    for i, color in enumerate(COLORS):
        x = legend_x + 26 + i * STEP
        parts.append(
            f'<rect x="{x}" y="{y - CELL + 2}" width="{CELL}" height="{CELL}" rx="2" fill="{color}"/>'
        )
    parts.append(
        f'<text x="{legend_x + 30 + len(COLORS) * STEP}" y="{y}" font-size="9" fill="#57606a">More</text>'
    )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def build_readme_block(solves):
    totals = Counter(difficulty for _, difficulty in solves)
    days = {day for day, _ in solves}
    current, longest = streaks(days)
    return "\n".join([
        START_MARK,
        "| Difficulty | Solved |",
        "|------------|:------:|",
        f"| 🟢 Easy    | {totals['easy']} |",
        f"| 🟡 Medium  | {totals['medium']} |",
        f"| 🔴 Hard    | {totals['hard']} |",
        f"| **Total**  | **{len(solves)}** |",
        "",
        f"🔥 **Current streak:** {plural(current, 'day')} · "
        f"**Longest streak:** {plural(longest, 'day')} · "
        f"**Active days:** {len(days)}",
        "",
        "![Solve calendar](stats.svg)",
        END_MARK,
    ])


def main():
    solves = collect_solves()
    SVG.write_text(build_svg(solves), encoding="utf-8")

    readme = README.read_text(encoding="utf-8")
    if START_MARK not in readme or END_MARK not in readme:
        raise SystemExit(f"README.md needs {START_MARK} and {END_MARK} markers.")
    before = readme.split(START_MARK)[0]
    after = readme.split(END_MARK)[1]
    README.write_text(before + build_readme_block(solves) + after, encoding="utf-8")

    print(f"Updated README.md and stats.svg ({len(solves)} solved).")


if __name__ == "__main__":
    main()
