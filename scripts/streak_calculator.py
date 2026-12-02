
import json
import argparse
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Africa/Addis_Ababa")
MILESTONES = [7, 30, 60, 90, 180, 365]


def load_json(path):
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"JSON file not found: {file_path}")
    try:
        with open(file_path, "r", encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in {file_path}: {error}") from error


def save_json(path, data):
    target_path = Path(path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(f"{target_path.suffix}.tmp")

    with open(tmp_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)
        file.write("\n")

    tmp_path.replace(target_path)


def normalize_activity(activity):
    """Accept either a date-to-count dictionary or a list of daily records."""
    raw = activity.get("daily_contributions", {})
    result = {}

    if isinstance(raw, dict):
        for day, count in raw.items():
            result[str(day)] = int(count)

    elif isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue

            day = item.get("date")
            count = item.get(
                "contribution_count",
                item.get("contributionCount", item.get("count", 0))
            )

            if day:
                result[str(day)] = int(count)

    else:
        raise ValueError("Unsupported daily_contributions format.")

    # Validate dates and reject invalid records.
    validated = {}

    for day, count in result.items():
        parsed_day = date.fromisoformat(day)
        if count < 0:
            raise ValueError(f"Negative contribution count for {day}.")
        validated[parsed_day.isoformat()] = count

    return validated


def calculate_streaks(daily_contributions, today):
    """Calculate current and longest streak from the complete stored history."""
    active_dates = sorted(
        date.fromisoformat(day)
        for day, count in daily_contributions.items()
        if count > 0
    )

    if not active_dates:
        return 0, 0

    longest = 0
    running = 0
    previous = None

    for current in active_dates:
        if previous is not None and current == previous + timedelta(days=1):
            running += 1
        else:
            running = 1

        longest = max(longest, running)
        previous = current

    # Today's streak remains active during the current local day.
    anchor = today if daily_contributions.get(today.isoformat(), 0) > 0 else (
        today - timedelta(days=1)
    )

    current_streak = 0
    cursor = anchor

    while daily_contributions.get(cursor.isoformat(), 0) > 0:
        current_streak += 1
        cursor -= timedelta(days=1)

    return current_streak, longest


def find_historical_milestones(daily_contributions):
    """Find milestone achievements across all recorded contribution dates."""
    active_dates = sorted(
        date.fromisoformat(day)
        for day, count in daily_contributions.items()
        if count > 0
    )

    achievements = []
    streak_start = None
    previous = None
    streak_length = 0

    for current in active_dates:
        if previous is None or current != previous + timedelta(days=1):
            streak_start = current
            streak_length = 1
        else:
            streak_length += 1

        if streak_length in MILESTONES:
            achievements.append({
                "milestone_days": streak_length,
                "streak_start": streak_start.isoformat(),
                "earned_at": current.isoformat()
            })

        previous = current

    return achievements


def find_streak_periods(daily_contributions):
    """Return recorded consecutive contribution periods."""
    active_dates = sorted(
        date.fromisoformat(day)
        for day, count in daily_contributions.items()
        if count > 0
    )

    periods = []
    start = None
    previous = None
    length = 0

    for current in active_dates:
        if previous is None or current != previous + timedelta(days=1):
            if start is not None:
                periods.append({
                    "start_date": start.isoformat(),
                    "end_date": previous.isoformat(),
                    "days": length
                })

            start = current
            length = 1
        else:
            length += 1

        previous = current

    if start is not None:
        periods.append({
            "start_date": start.isoformat(),
            "end_date": previous.isoformat(),
            "days": length
        })

    return periods


def update_history(activity_file, history_file):
    activity = load_json(activity_file)
    history_path = Path(history_file)

    if not isinstance(activity, dict):
        raise ValueError("Activity file must contain a JSON object.")

    latest_activity = normalize_activity(activity)

    if history_path.exists():
        history = load_json(history_path)
    else:
        history = {}

    # Preserve all previously collected dates.
    previous_activity = history.get("daily_contributions", {})
    if not isinstance(previous_activity, dict):
        previous_activity = {}

    merged_activity = {}
    for day, count in previous_activity.items():
        parsed_day = date.fromisoformat(str(day))
        parsed_count = int(count)
        if parsed_count < 0:
            raise ValueError(f"Negative historical contribution count for {day}.")
        merged_activity[parsed_day.isoformat()] = parsed_count

    # New API data updates matching dates and adds new dates.
    merged_activity.update(latest_activity)

    today = datetime.now(TIMEZONE).date()

    current_streak, longest_streak = calculate_streaks(
        merged_activity, today
    )

    last_contribution = max(
        (
            day for day, count in merged_activity.items()
            if count > 0
        ),
        default=None
    )

    # Preserve old achievements and add newly discovered milestones.
    earned = history.get("earned_milestones", [])
    if not isinstance(earned, list):
        earned = []

    existing_keys = {
        (
            item.get("milestone_days"),
            item.get("streak_start")
        )
        for item in earned
        if isinstance(item, dict)
    }

    for achievement in find_historical_milestones(merged_activity):
        key = (
            achievement["milestone_days"],
            achievement["streak_start"]
        )

        if key not in existing_keys:
            earned.append(achievement)
            existing_keys.add(key)

    # Preserve existing streak records and update/add discovered periods.
    old_periods = history.get("streak_history", [])
    if not isinstance(old_periods, list):
        old_periods = []

    periods_by_start = {}
    for item in old_periods:
        if isinstance(item, dict) and item.get("start_date"):
            periods_by_start[item["start_date"]] = dict(item)

    for period in find_streak_periods(merged_activity):
        start_key = period["start_date"]
        existing = periods_by_start.get(start_key)
        if existing is None or (
            period["end_date"] >= str(existing.get("end_date", ""))
            and int(period["days"]) >= int(existing.get("days", 0))
        ):
            periods_by_start[start_key] = period

    merged_periods = sorted(
        periods_by_start.values(),
        key=lambda item: (item.get("start_date", ""), item.get("end_date", "")),
    )

    history.update({
        "username": activity.get(
            "username", history.get("username", "merawi-hub")
        ),
        "timezone": "Africa/Addis_Ababa",
        "current_streak": current_streak,
        "longest_streak": max(
            longest_streak,
            int(history.get("longest_streak", 0))
        ),
        "last_contribution_date": last_contribution,
        "daily_contributions": merged_activity,
        "earned_milestones": earned,
        "streak_history": merged_periods,
        "last_updated": datetime.now(TIMEZONE).isoformat()
    })

    save_json(history_file, history)

    print("Streak history updated successfully.")
    print(f"Current streak: {current_streak} days")
    print(f"Longest streak: {history['longest_streak']} days")
    print(f"Recorded contribution dates: {len(merged_activity)}")
    print(f"Earned milestone records: {len(earned)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate and preserve GitHub contribution streaks."
    )

    parser.add_argument(
        "activity_file",
        help="Path to the latest GitHub activity JSON file."
    )

    parser.add_argument(
        "history_file",
        help="Path to the persistent streak history JSON file."
    )

    args = parser.parse_args()

    update_history(args.activity_file, args.history_file)
