
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape


INPUT_FILE = Path("data/streak-history.json")
OUTPUT_FILE = Path("assets/streak-dashboard.svg")

BACKGROUND = "#0D1117"
CARD_BACKGROUND = "#161B22"
BORDER = "#30363D"
TEXT = "#E6EDF3"
MUTED = "#8B949E"
CYAN = "#00E5FF"

LEVELS = [
    "#161B22",
    "#0E4429",
    "#006D32",
    "#26A641",
    "#39D353",
]


def contribution_level(count):
    if count == 0:
        return 0
    if count <= 2:
        return 1
    if count <= 5:
        return 2
    if count <= 10:
        return 3
    return 4


def generate_dashboard():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Missing input: {INPUT_FILE}")

    data = json.loads(INPUT_FILE.read_text(encoding="utf-8"))

    current_streak = data.get("current_streak", 0)
    longest_streak = data.get("longest_streak", 0)
    daily = data.get("daily_contributions", {})
    milestones = data.get("earned_milestones", [])

    if not daily:
        raise ValueError("No daily contribution data found.")

    dates = sorted(date.fromisoformat(d) for d in daily)
    end_date = dates[-1]
    start_date = end_date - timedelta(days=364)

    contributions = {
        date.fromisoformat(day): count
        for day, count in daily.items()
    }

    total = sum(
        count for day, count in contributions.items()
        if start_date <= day <= end_date
    )

    # Align the heatmap to Sunday.
    calendar_start = start_date - timedelta(
        days=(start_date.weekday() + 1) % 7
    )

    weeks = []
    current = calendar_start

    while current <= end_date:
        weeks.append(current)
        current += timedelta(days=7)

    cell_size = 11
    cell_gap = 4
    step = cell_size + cell_gap

    heatmap_x = 45
    heatmap_y = 245

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'width="100%" viewBox="0 0 1000 390">',
        f'<rect width="1000" height="390" rx="16" fill="{BACKGROUND}"/>',
        f'<text x="40" y="42" fill="{TEXT}" font-size="23" '
        'font-family="Arial" font-weight="bold">'
        'GitHub Activity Dashboard</text>',
        f'<text x="40" y="67" fill="{MUTED}" font-size="12" '
        'font-family="Arial">Last 365 days · '
        f'{escape(data.get("timezone", "UTC"))}</text>',
    ]

    cards = [
        ("CURRENT STREAK", f"{current_streak} days", CYAN),
        ("LONGEST STREAK", f"{longest_streak} days", "#A78BFA"),
        ("TOTAL CONTRIBUTIONS", f"{total:,}", "#39D353"),
    ]

    card_width = 290
    card_y = 90

    for index, (label, value, color) in enumerate(cards):
        x = 40 + index * 307

        svg.extend([
            f'<rect x="{x}" y="{card_y}" width="{card_width}" '
            f'height="105" rx="12" fill="{CARD_BACKGROUND}" '
            f'stroke="{BORDER}"/>',
            f'<text x="{x + 20}" y="{card_y + 32}" '
            f'fill="{MUTED}" font-size="12" font-family="Arial">'
            f'{escape(label)}</text>',
            f'<text x="{x + 20}" y="{card_y + 75}" '
            f'fill="{color}" font-size="29" font-weight="bold" '
            f'font-family="Arial">{escape(value)}</text>',
        ])

    svg.append(
        f'<text x="40" y="225" fill="{TEXT}" font-size="14" '
        'font-family="Arial" font-weight="bold">'
        'Contribution Activity</text>'
    )

    for week_index, week_start in enumerate(weeks):
        for day_index in range(7):
            current_day = week_start + timedelta(days=day_index)

            if current_day < start_date or current_day > end_date:
                continue

            count = contributions.get(current_day, 0)
            level = contribution_level(count)

            x = heatmap_x + week_index * step
            y = heatmap_y + day_index * step

            svg.append(
                f'<rect x="{x}" y="{y}" width="{cell_size}" '
                f'height="{cell_size}" rx="2" fill="{LEVELS[level]}">'
                f'<title>{current_day.isoformat()}: '
                f'{count} contributions</title></rect>'
            )

    # Contribution intensity legend.
    legend_x = 795
    legend_y = 365

    svg.append(
        f'<text x="{legend_x - 45}" y="{legend_y + 10}" '
        f'fill="{MUTED}" font-size="10" font-family="Arial">Less</text>'
    )

    for index, color in enumerate(LEVELS):
        svg.append(
            f'<rect x="{legend_x + index * 19}" y="{legend_y}" '
            f'width="12" height="12" rx="2" fill="{color}"/>'
        )

    svg.append(
        f'<text x="{legend_x + 110}" y="{legend_y + 10}" '
        f'fill="{MUTED}" font-size="10" font-family="Arial">More</text>'
    )

    milestone_text = (
        f"{len(milestones)} milestone(s) earned"
        if milestones else "No milestones earned yet"
    )

    svg.extend([
        f'<text x="40" y="365" fill="{MUTED}" font-size="11" '
        f'font-family="Arial">{escape(milestone_text)}</text>',
        '</svg>',
    ])

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text("\n".join(svg), encoding="utf-8")

    print(f"Dashboard generated: {OUTPUT_FILE}")
    print(f"Current streak: {current_streak}")
    print(f"Longest streak: {longest_streak}")
    print(f"Total contributions: {total}")


if __name__ == "__main__":
    try:
        generate_dashboard()
    except Exception as error:
        print(f"Dashboard generation failed: {error}", file=sys.stderr)
        sys.exit(1)
