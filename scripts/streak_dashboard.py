import json
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

INPUT_FILE = Path("data/streak-history.json")
OUTPUT_FILE = Path("assets/streak-dashboard.svg")

MILESTONES = [7, 30, 60, 90, 180, 365]

FONT_FAMILY = (
    "-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif"
)

BACKGROUND = "#0D1117"
PANEL_BG = "#161B22"
CELL_EMPTY_BG = "#0D1117"
BORDER = "#30363D"
BORDER_SUBTLE = "#21262D"
TEXT = "#E6EDF3"
MUTED = "#8B949E"
DIM = "#6E7681"
CYAN = "#00E5FF"
BLUE = "#388BFD"
PURPLE = "#A78BFA"
GREEN = "#39D353"
RED = "#F85149"
AMBER = "#F59E0B"
BAR_GREEN = "#26A641"

STREAK_TIERS = [
    (365, "Legend 365+", "#00E5FF", "#FEF08A", 8.0),
    (180, "Ruby 180+", "#F85149", "#FCA5A5", 7.0),
    (120, "Gold 120+", "#F59E0B", "#FEF08A", 6.0),
    (90, "Amethyst 90+", "#A78BFA", "#E9D5FF", 5.0),
    (60, "Sapphire 60+", "#00E5FF", "#BAE6FD", 4.0),
    (30, "Blaze 30+", "#FF2E93", "#FFB3D9", 3.5),
    (0, "Spark", "#FF7A00", "#FFD000", 2.0),
]


def get_streak_tier(days: int) -> tuple[str, str, str, float]:
    """Return (tier_label, outer_color, inner_color, glow_std) scaling every 30 days."""
    for threshold, label, outer_c, inner_c, glow in STREAK_TIERS:
        if days >= threshold:
            return label, outer_c, inner_c, glow
    return "Spark", "#FF7A00", "#FFD000", 2.0

LEVELS = [
    CELL_EMPTY_BG,
    "#0E4429",
    "#006D32",
    "#26A641",
    "#39D353",
]

MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


@dataclass(frozen=True)
class DashboardMetrics:
    username: str
    timezone: str
    start_date: date
    end_date: date
    current_streak: int
    longest_streak: int
    total_365: int
    active_days: int
    best_day: tuple[date, int]
    contributions: dict[date, int]
    weeks: list[date]
    monthly_totals: list[tuple[int, int, int]]
    weekly_totals: list[tuple[date, int]]
    earned_milestones: dict[int, str]


def contribution_level(count: int) -> int:
    """Map a daily contribution count to GitHub's 0-4 intensity scale."""
    if count <= 0:
        return 0
    if count <= 2:
        return 1
    if count <= 5:
        return 2
    if count <= 10:
        return 3
    return 4


def parse_contributions(raw_daily: object) -> dict[date, int]:
    """Parse and validate daily contribution mapping from streak-history.json."""
    if not isinstance(raw_daily, dict) or not raw_daily:
        raise ValueError("No daily contribution data found.")

    parsed: dict[date, int] = {}
    for raw_day, raw_count in raw_daily.items():
        day = date.fromisoformat(str(raw_day))
        count = max(0, int(raw_count))
        parsed[day] = count
    return parsed


def compute_monthly_totals(
    contributions: dict[date, int], end_date: date, num_months: int = 12
) -> list[tuple[int, int, int]]:
    """Return (year, month, total) for the last `num_months` calendar months."""
    months: list[tuple[int, int]] = []
    year, month = end_date.year, end_date.month
    for _ in range(num_months):
        months.append((year, month))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    months.reverse()

    totals: dict[tuple[int, int], int] = {m: 0 for m in months}
    for day, count in contributions.items():
        key = (day.year, day.month)
        if key in totals:
            totals[key] += count

    return [(yr, mo, totals[(yr, mo)]) for yr, mo in months]


def build_metrics(data: dict) -> DashboardMetrics:
    """Aggregate all dashboard metrics from loaded streak-history data."""
    contributions = parse_contributions(data.get("daily_contributions"))

    end_date = max(contributions)
    start_date = end_date - timedelta(days=364)

    window_counts = {
        start_date + timedelta(days=offset): contributions.get(
            start_date + timedelta(days=offset), 0
        )
        for offset in range(365)
    }

    total_365 = sum(window_counts.values())
    active_days = sum(1 for count in window_counts.values() if count > 0)
    best_day = max(window_counts.items(), key=lambda item: (item[1], item[0]))

    # Align heatmap columns to Sunday (weekday(): Mon=0 .. Sun=6).
    calendar_start = start_date - timedelta(
        days=(start_date.weekday() + 1) % 7
    )
    weeks: list[date] = []
    cursor = calendar_start
    while cursor <= end_date:
        weeks.append(cursor)
        cursor += timedelta(days=7)

    weekly_totals: list[tuple[date, int]] = []
    for week_start in weeks:
        week_sum = 0
        for dow in range(7):
            day = week_start + timedelta(days=dow)
            if start_date <= day <= end_date:
                week_sum += window_counts.get(day, 0)
        weekly_totals.append((week_start, week_sum))

    earned_map: dict[int, str] = {}
    for item in data.get("earned_milestones", []):
        if isinstance(item, dict) and "milestone_days" in item:
            days = int(item["milestone_days"])
            earned_at = str(item.get("earned_at", ""))
            if days not in earned_map:
                earned_map[days] = earned_at

    return DashboardMetrics(
        username=str(data.get("username", "merawi-hub")),
        timezone=str(data.get("timezone", "UTC")),
        start_date=start_date,
        end_date=end_date,
        current_streak=max(0, int(data.get("current_streak", 0))),
        longest_streak=max(0, int(data.get("longest_streak", 0))),
        total_365=total_365,
        active_days=active_days,
        best_day=best_day,
        contributions=window_counts,
        weeks=weeks,
        monthly_totals=compute_monthly_totals(contributions, end_date, 12),
        weekly_totals=weekly_totals,
        earned_milestones=earned_map,
    )


def format_short_date(d: date) -> str:
    return f"{MONTH_NAMES[d.month - 1]} {d.day}, {d.year}"


def svg_text(
    x: float,
    y: float,
    content: str,
    *,
    fill: str = TEXT,
    size: int = 12,
    weight: str = "400",
    anchor: str = "start",
) -> str:
    return (
        f'<text x="{x:g}" y="{y:g}" fill="{fill}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}" '
        f'font-family="{FONT_FAMILY}">{escape(content)}</text>'
    )


def render_header(metrics: DashboardMetrics) -> list[str]:
    date_range = (
        f"{format_short_date(metrics.start_date)} – "
        f"{format_short_date(metrics.end_date)}"
    )
    subtitle = (
        f"@{metrics.username} · {date_range} · "
        f"{metrics.active_days} active days · {metrics.timezone}"
    )

    tier_name, tier_color, tier_inner, tier_glow = get_streak_tier(metrics.current_streak)
    tier_idx = min(6, metrics.current_streak // 30)
    parts = [
        '<defs>'
        f'<filter id="streakGlow" x="-30%" y="-30%" width="160%" height="160%">'
        f'<feGaussianBlur stdDeviation="{tier_glow + tier_idx * 0.8:g}" result="blur"/>'
        '<feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>'
        '</filter>'
        '</defs>',
        svg_text(32, 50, "GitHub Activity Dashboard", size=22, weight="700"),
        svg_text(32, 72, subtitle, fill=MUTED, size=12),
    ]

    if metrics.current_streak >= 30 and metrics.current_streak % 30 == 0:
        cycle_msg = f"{metrics.current_streak}-DAY CYCLE COMPLETE · {tier_name.upper()} UNLOCKED"
        parts.extend([
            f'<rect x="32" y="80" width="356" height="22" rx="11" '
            f'fill="{tier_color}" fill-opacity="0.16" stroke="{tier_color}" '
            f'stroke-width="1.3" filter="url(#streakGlow)">'
            f'<animate attributeName="stroke-opacity" values="0.6;1;0.6" '
            f'dur="1.8s" repeatCount="indefinite"/>'
            f'</rect>',
            svg_text(
                210,
                95,
                cycle_msg,
                fill=tier_color,
                size=10,
                weight="700",
                anchor="middle",
            ),
        ])

    kpis = [
        ("TOTAL (365D)", f"{metrics.total_365:,}", GREEN, False),
        (f"STREAK · {tier_name.upper()}", f"{metrics.current_streak} days", tier_color, True),
        ("LONGEST STREAK", f"{metrics.longest_streak} days", PURPLE, False),
    ]
    for idx, (label, value, color, is_glow) in enumerate(kpis):
        kx = 500 + idx * 160
        ky = 30
        if is_glow:
            # Grow badge size, border, and font every 30-day cycle
            pad_x = min(6, tier_idx * 2)
            pad_y = min(5, tier_idx * 2)
            sw = 1.6 + tier_idx * 0.35
            val_size = 20 + min(6, tier_idx * 2)
            parts.append(
                f'<rect x="{kx - pad_x}" y="{ky - pad_y}" '
                f'width="{148 + pad_x * 2}" height="{62 + pad_y * 2}" rx="10" '
                f'fill="{PANEL_BG}" stroke="{color}" stroke-width="{sw:g}" '
                f'filter="url(#streakGlow)">'
                f'<animate attributeName="stroke-opacity" values="0.55;1;0.55" '
                f'dur="2.0s" repeatCount="indefinite"/>'
                f'</rect>'
            )
            parts.extend([
                svg_text(kx + 12, ky + 19, label, fill=color, size=10, weight="700"),
                svg_text(kx + 12, ky + 48, value, fill=color, size=val_size, weight="800"),
                # TikTok-style Animated Evolving Flame Badge on right side of card
                f'<g transform="translate({kx + 124}, {ky + 32}) scale({0.78 + min(0.28, tier_idx * 0.08):.2f})">',
                f'  <g>',
                f'    <animateTransform attributeName="transform" type="scale" values="1;1.09;0.97;1" dur="1.8s" repeatCount="indefinite"/>',
                f'    <path d="M0,-18 C6,-11 13,-4 12,6 C11,14 6,18 0,18 C-7,18 -13,13 -12,5 C-11,-3 -5,-8 -2,-12 C-1,-14 0,-16 0,-18 Z" '
                f'fill="{color}" filter="url(#streakGlow)"/>',
                f'    <path d="M0,-7 C4,-2 7,2 6,8 C5,13 3,15 0,15 C-4,15 -7,12 -6,7 C-5,2 -2,-2 0,-7 Z" '
                f'fill="{tier_inner}"/>',
                f'  </g>',
                f'</g>',
            ])
        else:
            parts.extend([
                f'<rect x="{kx}" y="{ky}" width="148" height="62" rx="8" '
                f'fill="{PANEL_BG}" stroke="{BORDER}"/>',
                svg_text(kx + 14, ky + 22, label, fill=MUTED, size=10, weight="600"),
                svg_text(kx + 14, ky + 48, value, fill=color, size=20, weight="700"),
            ])

    parts.append(
        f'<line x1="32" y1="108" x2="968" y2="108" stroke="{BORDER}" '
        f'stroke-width="1"/>'
    )
    return parts


def render_heatmap(metrics: DashboardMetrics) -> list[str]:
    parts = [
        f'<rect x="32" y="124" width="936" height="204" rx="12" '
        f'fill="{PANEL_BG}" stroke="{BORDER}"/>',
        svg_text(52, 150, "Contribution Heatmap", size=14, weight="600"),
        svg_text(
            948,
            150,
            f"{metrics.total_365:,} contributions in the last 365 days",
            fill=MUTED,
            size=12,
            anchor="end",
        ),
    ]

    num_weeks = len(metrics.weeks)
    cell_size = 12
    cell_gap = 4
    step = cell_size + cell_gap
    # Center the 53-week grid cleanly inside the panel.
    grid_x = 86 if num_weeks <= 53 else 82
    grid_y = 186

    for dow, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        ly = grid_y + dow * step + 10
        parts.append(svg_text(52, ly, label, fill=MUTED, size=10))

    last_label_x = -100
    for col, week_start in enumerate(metrics.weeks):
        col_x = grid_x + col * step

        # Place month label at the first week containing the 1st..7th of a month.
        month_marker = None
        for dow in range(7):
            day = week_start + timedelta(days=dow)
            if metrics.start_date <= day <= metrics.end_date and day.day <= 7:
                if col == 0 or day.day == 1 or (
                    col > 0
                    and (week_start - timedelta(days=1)).month != day.month
                ):
                    month_marker = MONTH_NAMES[day.month - 1]
                    break

        if month_marker and (col_x - last_label_x) >= 34:
            parts.append(svg_text(col_x, 175, month_marker, fill=MUTED, size=11))
            last_label_x = col_x

        for dow in range(7):
            day = week_start + timedelta(days=dow)
            if not (metrics.start_date <= day <= metrics.end_date):
                continue

            count = metrics.contributions.get(day, 0)
            level = contribution_level(count)
            cx = col_x
            cy = grid_y + dow * step
            stroke_attr = (
                f' stroke="{BORDER_SUBTLE}" stroke-width="1"'
                if level == 0
                else ""
            )
            parts.append(
                f'<rect x="{cx}" y="{cy}" width="{cell_size}" '
                f'height="{cell_size}" rx="2.5" fill="{LEVELS[level]}"'
                f'{stroke_attr}>'
                f'<title>{day.isoformat()}: {count} contribution(s)</title>'
                f'</rect>'
            )

    best_day, best_count = metrics.best_day
    best_note = (
        f"Peak day: {format_short_date(best_day)} ({best_count} contributions)"
        if best_count > 0
        else "No contributions recorded in this 365-day window"
    )
    parts.append(svg_text(grid_x, 314, best_note, fill=MUTED, size=11))

    # Less-to-More legend on bottom right.
    legend_x = 804
    legend_y = 304
    parts.append(svg_text(legend_x - 8, 314, "Less", fill=MUTED, size=10, anchor="end"))
    for idx, color in enumerate(LEVELS):
        lx = legend_x + idx * 16
        stroke_attr = (
            f' stroke="{BORDER_SUBTLE}" stroke-width="1"' if idx == 0 else ""
        )
        parts.append(
            f'<rect x="{lx}" y="{legend_y}" width="11" height="11" '
            f'rx="2" fill="{color}"{stroke_attr}/>'
        )
    parts.append(svg_text(legend_x + 84, 314, "More", fill=MUTED, size=10))

    return parts


def render_monthly_chart(metrics: DashboardMetrics) -> list[str]:
    px, py, pw, ph = 32, 124, 458, 240
    parts = [
        f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="12" '
        f'fill="{PANEL_BG}" stroke="{BORDER}"/>',
        svg_text(px + 20, py + 26, "Monthly Contributions", size=14, weight="600"),
        f'<circle cx="{px + 275}" cy="{py + 22}" r="4" fill="{GREEN}"/>',
        svg_text(px + 283, py + 26, "Peak", fill=MUTED, size=10),
        f'<circle cx="{px + 322}" cy="{py + 22}" r="4" fill="{BLUE}"/>',
        svg_text(px + 330, py + 26, "Moderate", fill=MUTED, size=10),
        f'<circle cx="{px + 390}" cy="{py + 22}" r="4" fill="{RED}"/>',
        svg_text(px + 398, py + 26, "Trough", fill=MUTED, size=10),
    ]

    plot_x = px + 44
    plot_y = py + 54
    plot_w = pw - 64
    plot_h = 142
    base_y = plot_y + plot_h

    max_val = max((total for _, _, total in metrics.monthly_totals), default=0)
    scale_max = max(max_val, 4)

    for step_idx in range(3):
        frac = step_idx / 2
        gy = base_y - frac * plot_h
        tick_val = round(scale_max * frac)
        parts.append(
            f'<line x1="{plot_x}" y1="{gy:g}" x2="{plot_x + plot_w}" '
            f'y2="{gy:g}" stroke="{BORDER_SUBTLE}" stroke-width="1"/>'
        )
        parts.append(
            svg_text(
                plot_x - 8,
                gy + 4,
                str(tick_val),
                fill=DIM,
                size=10,
                anchor="end",
            )
        )

    slot_w = plot_w / len(metrics.monthly_totals)
    bar_w = 20

    for idx, (_yr, mo, total) in enumerate(metrics.monthly_totals):
        cx = plot_x + idx * slot_w + slot_w / 2
        bx = cx - bar_w / 2
        if total > 0:
            bar_h = max(4.0, (total / scale_max) * plot_h)
            by = base_y - bar_h
            ratio = total / max_val if max_val > 0 else 0.0
            if ratio >= 0.65:
                bar_color = GREEN
            elif ratio >= 0.20:
                bar_color = BLUE
            else:
                bar_color = RED
            delay = idx * 0.04
            parts.append(
                f'<rect x="{bx:g}" y="{by:g}" width="{bar_w}" '
                f'height="{bar_h:g}" rx="3" fill="{bar_color}">'
                f'<animate attributeName="height" from="0" to="{bar_h:g}" '
                f'begin="{delay:.2f}s" dur="0.55s" fill="freeze"/>'
                f'<animate attributeName="y" from="{base_y:g}" to="{by:g}" '
                f'begin="{delay:.2f}s" dur="0.55s" fill="freeze"/>'
                f'<title>{MONTH_NAMES[mo - 1]}: {total} contributions</title>'
                f'</rect>'
            )
            parts.append(
                svg_text(
                    cx,
                    by - 5,
                    str(total),
                    fill=TEXT if total == max_val else MUTED,
                    size=10,
                    weight="600" if total == max_val else "400",
                    anchor="middle",
                )
            )
        else:
            parts.append(
                f'<rect x="{bx:g}" y="{base_y - 2}" width="{bar_w}" '
                f'height="2" rx="1" fill="{BORDER_SUBTLE}"/>'
            )

        parts.append(
            svg_text(
                cx,
                base_y + 18,
                MONTH_NAMES[mo - 1],
                fill=MUTED,
                size=10,
                anchor="middle",
            )
        )

    return parts


def build_smooth_path(
    points: list[tuple[float, float, date, int]], min_y: float, max_y: float
) -> str:
    """Create a smooth clamped cubic Bezier SVG path through (x, y) points."""
    if len(points) < 2:
        return ""
    cmds = [f"M {points[0][0]:.1f},{points[0][1]:.1f}"]
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else points[i + 1]
        c1x = p1[0] + (p2[0] - p0[0]) / 6.0
        c1y = max(min_y, min(max_y, p1[1] + (p2[1] - p0[1]) / 6.0))
        c2x = p2[0] - (p3[0] - p1[0]) / 6.0
        c2y = max(min_y, min(max_y, p2[1] - (p3[1] - p1[1]) / 6.0))
        cmds.append(
            f"C {c1x:.1f},{c1y:.1f} {c2x:.1f},{c2y:.1f} "
            f"{p2[0]:.1f},{p2[1]:.1f}"
        )
    return " ".join(cmds)


def render_trend_chart(metrics: DashboardMetrics) -> list[str]:
    px, py, pw, ph = 510, 124, 458, 240
    parts = [
        '<defs>'
        '<linearGradient id="trendStroke" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{GREEN}"/>'
        f'<stop offset="50%" stop-color="{BLUE}"/>'
        f'<stop offset="100%" stop-color="{RED}"/>'
        '</linearGradient>'
        '<linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{GREEN}" stop-opacity="0.32"/>'
        f'<stop offset="55%" stop-color="{BLUE}" stop-opacity="0.16"/>'
        f'<stop offset="100%" stop-color="{RED}" stop-opacity="0.02"/>'
        '</linearGradient>'
        '</defs>',
        f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="12" '
        f'fill="{PANEL_BG}" stroke="{BORDER}"/>',
        svg_text(px + 20, py + 26, "Activity Trend", size=14, weight="600"),
        svg_text(
            px + pw - 20,
            py + 26,
            f"Weekly momentum ({len(metrics.weekly_totals)}w)",
            fill=MUTED,
            size=11,
            anchor="end",
        ),
    ]

    plot_x = px + 44
    plot_y = py + 54
    plot_w = pw - 64
    plot_h = 142
    base_y = plot_y + plot_h

    weekly = metrics.weekly_totals
    max_val = max((total for _, total in weekly), default=0)
    scale_max = max(max_val, 4)

    for step_idx in range(3):
        frac = step_idx / 2
        gy = base_y - frac * plot_h
        tick_val = round(scale_max * frac)
        parts.append(
            f'<line x1="{plot_x}" y1="{gy:g}" x2="{plot_x + plot_w}" '
            f'y2="{gy:g}" stroke="{BORDER_SUBTLE}" stroke-width="1"/>'
        )
        parts.append(
            svg_text(
                plot_x - 8,
                gy + 4,
                str(tick_val),
                fill=DIM,
                size=10,
                anchor="end",
            )
        )

    n = len(weekly)
    points: list[tuple[float, float, date, int]] = []
    for idx, (week_start, total) in enumerate(weekly):
        x = plot_x + (idx / max(1, n - 1)) * plot_w
        y = base_y - (total / scale_max) * plot_h
        points.append((x, y, week_start, total))

    if points:
        smooth_d = build_smooth_path(points, plot_y, base_y)
        area_path = (
            f"{smooth_d} "
            f"L {points[-1][0]:.1f},{base_y:.1f} "
            f"L {points[0][0]:.1f},{base_y:.1f} Z"
        )
        parts.append(f'<path d="{area_path}" fill="url(#trendFill)"/>')
        parts.append(
            f'<path d="{smooth_d}" fill="none" stroke="url(#trendStroke)" '
            f'stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round" '
            f'pathLength="1000" stroke-dasharray="1000" stroke-dashoffset="0">'
            f'<animate attributeName="stroke-dashoffset" from="1000" to="0" '
            f'dur="1.0s" fill="freeze"/>'
            f'</path>'
        )

        if max_val > 0:
            peak_x, peak_y, peak_week, peak_val = max(
                points, key=lambda p: p[3]
            )
            parts.append(
                f'<circle cx="{peak_x:.1f}" cy="{peak_y:.1f}" r="4.5" '
                f'fill="{GREEN}" stroke="{BACKGROUND}" stroke-width="1.5">'
                f'<animate attributeName="r" values="4.5;7;4.5" '
                f'dur="2.4s" repeatCount="indefinite"/>'
                f'</circle>'
            )
            label_anchor = "end" if peak_x > plot_x + plot_w * 0.75 else "start"
            label_dx = -8 if label_anchor == "end" else 8
            parts.append(
                svg_text(
                    peak_x + label_dx,
                    max(plot_y + 10, peak_y - 6),
                    f"Peak: {peak_val}/wk ({MONTH_NAMES[peak_week.month - 1]} {peak_week.day})",
                    fill=GREEN,
                    size=10,
                    weight="600",
                    anchor=label_anchor,
                )
            )

    # X-axis start, middle, end labels.
    start_lbl = f"{MONTH_NAMES[metrics.start_date.month - 1]} {metrics.start_date.year}"
    mid_date = metrics.start_date + timedelta(days=182)
    mid_lbl = f"{MONTH_NAMES[mid_date.month - 1]} {mid_date.year}"
    end_lbl = f"{MONTH_NAMES[metrics.end_date.month - 1]} {metrics.end_date.year}"

    parts.extend([
        svg_text(plot_x, base_y + 18, start_lbl, fill=MUTED, size=10, anchor="start"),
        svg_text(plot_x + plot_w / 2, base_y + 18, mid_lbl, fill=MUTED, size=10, anchor="middle"),
        svg_text(plot_x + plot_w, base_y + 18, end_lbl, fill=MUTED, size=10, anchor="end"),
    ])

    return parts


def render_milestones(metrics: DashboardMetrics) -> list[str]:
    px, py, pw, ph = 32, 380, 936, 96
    earned_count = sum(1 for m in MILESTONES if m in metrics.earned_milestones)
    next_target = next(
        (m for m in MILESTONES if m not in metrics.earned_milestones),
        None,
    )

    if next_target is not None:
        progress_note = (
            f"{earned_count} / {len(MILESTONES)} achieved · "
            f"Next: {next_target}d ({min(metrics.longest_streak, next_target)}/{next_target})"
        )
    else:
        progress_note = f"All {len(MILESTONES)} milestones achieved"

    parts = [
        f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="12" '
        f'fill="{PANEL_BG}" stroke="{BORDER}"/>',
        svg_text(px + 20, py + 26, "Streak Milestones", size=14, weight="600"),
        svg_text(
            px + pw - 20,
            py + 26,
            progress_note,
            fill=MUTED,
            size=12,
            anchor="end",
        ),
    ]

    pill_w = 139
    pill_gap = 12
    start_x = px + 20
    pill_y = py + 40

    for idx, days in enumerate(MILESTONES):
        bx = start_x + idx * (pill_w + pill_gap)
        earned_at = metrics.earned_milestones.get(days)
        is_earned = earned_at is not None

        stroke_color = CYAN if is_earned else BORDER_SUBTLE
        title_color = TEXT if is_earned else MUTED

        if is_earned and earned_at:
            try:
                status_text = f"Earned {format_short_date(date.fromisoformat(earned_at))}"
            except ValueError:
                status_text = f"Earned {earned_at}"
            status_color = GREEN
        elif days == next_target:
            status_text = f"{min(metrics.longest_streak, days)} / {days} days"
            status_color = BLUE
        else:
            status_text = "Locked"
            status_color = DIM

        parts.extend([
            f'<rect x="{bx}" y="{pill_y}" width="{pill_w}" height="42" '
            f'rx="8" fill="{BACKGROUND}" stroke="{stroke_color}"/>',
            svg_text(
                bx + 12,
                pill_y + 18,
                f"{days}-Day Streak",
                fill=title_color,
                size=11,
                weight="600",
            ),
            svg_text(
                bx + 12,
                pill_y + 33,
                status_text,
                fill=status_color,
                size=10,
            ),
        ])

    return parts


def build_svg(metrics: DashboardMetrics) -> str:
    svg_lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'width="100%" viewBox="0 0 1000 500" role="img" '
        'aria-label="GitHub Activity Dashboard">',
        f'<title>GitHub Activity Dashboard - @{escape(metrics.username)}</title>',
        f'<rect width="1000" height="500" rx="16" fill="{BACKGROUND}"/>',
    ]
    svg_lines.extend(render_header(metrics))
    svg_lines.extend(render_monthly_chart(metrics))
    svg_lines.extend(render_trend_chart(metrics))
    svg_lines.extend(render_milestones(metrics))
    svg_lines.append("</svg>")
    return "\n".join(svg_lines) + "\n"


def generate_dashboard(
    input_file: Path = INPUT_FILE, output_file: Path = OUTPUT_FILE
) -> DashboardMetrics:
    if not input_file.exists():
        raise FileNotFoundError(f"Missing input: {input_file}")

    try:
        data = json.loads(input_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in {input_file}: {error}") from error

    metrics = build_metrics(data)
    svg_content = build_svg(metrics)

    output_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_file = output_file.with_suffix(".svg.tmp")
    tmp_file.write_text(svg_content, encoding="utf-8")
    tmp_file.replace(output_file)

    print(f"Dashboard generated: {output_file}")
    print(f"Current streak: {metrics.current_streak}")
    print(f"Longest streak: {metrics.longest_streak}")
    print(f"Total contributions (365d): {metrics.total_365}")
    return metrics


if __name__ == "__main__":
    try:
        generate_dashboard()
    except Exception as error:
        print(f"Dashboard generation failed: {error}", file=sys.stderr)
        sys.exit(1)
