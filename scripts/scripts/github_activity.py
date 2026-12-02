
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


GITHUB_USERNAME = "merawi-hub"
TIMEZONE = "Africa/Addis_Ababa"
GRAPHQL_URL = "https://api.github.com/graphql"


QUERY = """
query ($username: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $username) {
    login
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            weekday
          }
        }
      }
    }
  }
}
"""


def fetch_github_activity():
    token = os.getenv("GH_ACTIVITY_TOKEN")

    if not token:
        raise RuntimeError(
            "GH_ACTIVITY_TOKEN environment variable is missing."
        )

    local_now = datetime.now(ZoneInfo(TIMEZONE))

    # Retrieve approximately one year of contribution history.
    start_date = (
        local_now - timedelta(days=364)
    ).replace(hour=0, minute=0, second=0, microsecond=0)

    variables = {
        "username": GITHUB_USERNAME,
        "from": start_date.isoformat(),
        "to": local_now.isoformat()
    }

    payload = {
        "query": QUERY,
        "variables": variables
    }

    request = urllib.request.Request(
        GRAPHQL_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Merawi-Streak-Dashboard"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))

    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"GitHub API returned HTTP {error.code}."
        ) from error

    except urllib.error.URLError as error:
        raise RuntimeError(
            f"Could not connect to GitHub API: {error.reason}"
        ) from error

    if result.get("errors"):
        messages = [
            error.get("message", "Unknown GraphQL error")
            for error in result["errors"]
        ]
        raise RuntimeError("; ".join(messages))

    user = result.get("data", {}).get("user")

    if not user:
        raise RuntimeError(
            f"GitHub user '{GITHUB_USERNAME}' was not found."
        )

    calendar = (
        user["contributionsCollection"]["contributionCalendar"]
    )

    daily_contributions = []

    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            daily_contributions.append({
                "date": day["date"],
                "count": day["contributionCount"],
                "weekday": day["weekday"]
            })

    return {
        "username": user["login"],
        "timezone": TIMEZONE,
        "period_start": start_date.date().isoformat(),
        "period_end": local_now.date().isoformat(),
        "total_contributions": calendar["totalContributions"],
        "daily_contributions": daily_contributions,
        "last_updated": local_now.isoformat()
    }


if __name__ == "__main__":
    try:
        activity = fetch_github_activity()

        print(json.dumps(activity, indent=2))

        print(
            "\nSuccessfully retrieved GitHub contribution data.",
            file=sys.stderr
        )

    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
