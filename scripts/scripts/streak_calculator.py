
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


TIMEZONE = ZoneInfo("Africa/Addis_Ababa")

MILESTONES = [7, 30, 60, 90, 180, 365]


def calculate_streaks(daily_contributions, today):
    active_dates = {
        date.fromisoformat(day)
        for day, count in daily_contributions.items()
        if count > 0
    }

    if not active_dates:
        return 0, 0

    # Calculate the longest streak in the full history.
    longest_streak = 0
    running_streak = 0
    previous_date = None

    for contribution_date in sorted(active_dates):
        if (
            previous_date is not None
            and contribution_date == previous_date + timedelta(days=1)
        ):
            running_streak += 1
        else:
            running_streak = 1

        longest_streak = max(longest_streak, running_streak)
        previous_date = contribution_date

    # Today's streak remains active until the local day ends.
    anchor_date = today

    if today not in active_dates:
        anchor_date = today - timedelta(days=1)

    current_streak = 0
    current_date = anchor_date

    while current_date in active_dates:
        current_streak += 1
        current_date -= timedelta(days=1)

    return current_streak, longest_streak


def find_milestones(daily_contributions):
    active_dates = sorted(
        date.fromisoformat(day)
        for day, count in daily_contributions.items()
        if count > 0
    )

    earned = {}

    streak = 0
    previous_date = None

    for contribution_date in active_dates:
        if (
            previous_date is not None
            and contribution_date == previous_date + timedelta(days=1)
        ):
            streak += 1
        else:
            streak = 1

        if streak in MILESTONES:
            earned[streak] = contribution_date.isoformat()

        previous_date = contribution_date

    return [
        {
            "days": milestone,
            "earned_at": earned[milestone]
        }
        for milestone in MILESTONES
        if milestone in earned
    ]


def update_history(activity_file, history_file):
    with open(activity_file, "r", encoding="utf-8") as file:
        activity = json.load(file)

    daily_contributions = {
        item["date"]: item["count"]
        for item in activity["daily_contributions"]
    }

    today = date.today()

    current_streak, longest_streak = calculate_streaks(
        daily_contributions,
        today
    )

    last_contribution = max(
        (
            day for day, count in daily_contributions.items()
            if count > 0
        ),
        default=None
    )

    if Path(history_file).exists():
        with open(history_file, "r", encoding="utf-8") as file:
            history = json.load(file)
    else:
        history = {}

    previous_longest = history.get("longest_streak", 0)

    history.update({
        "username": activity["username"],
        "timezone": activity["timezone"],
        "current_streak": current_streak,
        "longest_streak": max(previous_longest, longest_streak),
        "last_contribution_date": last_contribution,
        "daily_contributions": daily_contributions,
        "last_updated": activity["last_updated"]
    })

    # Preserve previously earned milestones.
    existing = {
        item["days"]: item
        for item in history.get("earned_milestones", [])
    }

    for milestone in find_milestones(daily_contributions):
        existing.setdefault(milestone["days"], milestone)

    history["earned_milestones"] = sorted(
        existing.values(),
        key=lambda item: item["days"]
    )

    with open(history_file, "w", encoding="utf-8") as file:
        json.dump(history, file, indent=2)

    print("Streak history updated successfully.")
    print(f"Current streak: {current_streak} days")
    print(f"Longest streak: {history['longest_streak']} days")
    print(f"Last contribution: {last_contribution}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(
            "Usage: python streak_calculator.py "
            "activity.json data/streak-history.json"
        )
        sys.exit(1)

    update_history(sys.argv[1], sys.argv[2])
