const GITHUB_USERNAME = "merawi-hub";
const TIMEZONE = "Africa/Addis_Ababa";
const GRAPHQL_URL = "https://api.github.com/graphql";
const MILESTONES = [7, 30, 60, 90, 180, 365];

const QUERY = `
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
          }
        }
      }
    }
  }
}
`;

function addisDateString(dateObj) {
  return new Date(dateObj.getTime() + 3 * 3600 * 1000).toISOString().slice(0, 10);
}

function calculateStreaks(daily, todayIso) {
  const activeDates = Object.entries(daily)
    .filter(([, c]) => c > 0)
    .map(([d]) => d)
    .sort();

  if (activeDates.length === 0) return { current: 0, longest: 0 };

  let longest = 0;
  let running = 0;
  let prevMs = null;
  for (const d of activeDates) {
    const ms = Date.parse(`${d}T00:00:00Z`);
    if (prevMs !== null && ms - prevMs === 86400000) running += 1;
    else running = 1;
    if (running > longest) longest = running;
    prevMs = ms;
  }

  const todayMs = Date.parse(`${todayIso}T00:00:00Z`);
  let anchorMs = (daily[todayIso] || 0) > 0 ? todayMs : todayMs - 86400000;
  let current = 0;
  while ((daily[new Date(anchorMs).toISOString().slice(0, 10)] || 0) > 0) {
    current += 1;
    anchorMs -= 86400000;
  }
  return { current, longest };
}

function findPeriodsAndMilestones(daily) {
  const activeDates = Object.entries(daily)
    .filter(([, c]) => c > 0)
    .map(([d]) => d)
    .sort();

  const periods = [];
  const earned = [];
  let start = null;
  let prev = null;
  let prevMs = null;
  let length = 0;

  for (const d of activeDates) {
    const ms = Date.parse(`${d}T00:00:00Z`);
    if (prevMs === null || ms - prevMs !== 86400000) {
      if (start) periods.push({ start_date: start, end_date: prev, days: length });
      start = d;
      length = 1;
    } else {
      length += 1;
    }
    if (MILESTONES.includes(length)) {
      earned.push({ milestone_days: length, streak_start: start, earned_at: d });
    }
    prev = d;
    prevMs = ms;
  }
  if (start) periods.push({ start_date: start, end_date: prev, days: length });
  return { periods, earned };
}

export default {
  async fetch(request, env) {
    const cors = {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, OPTIONS",
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    };

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors });
    }

    if (!env.GH_ACTIVITY_TOKEN) {
      return new Response(
        JSON.stringify({ error: "GH_ACTIVITY_TOKEN secret is not configured." }),
        { status: 500, headers: cors }
      );
    }

    const now = new Date();
    const todayIso = addisDateString(now);
    const fromDate = new Date(now.getTime() - 364 * 86400000);
    const fromIso = `${addisDateString(fromDate)}T00:00:00+03:00`;
    const toIso = `${todayIso}T23:59:59+03:00`;

    const ghRes = await fetch(GRAPHQL_URL, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_ACTIVITY_TOKEN}`,
        "Content-Type": "application/json",
        "User-Agent": "Merawi-Realtime-Worker",
      },
      body: JSON.stringify({
        query: QUERY,
        variables: { username: GITHUB_USERNAME, from: fromIso, to: toIso },
      }),
    });

    const ghJson = await ghRes.json();
    const user = ghJson?.data?.user;
    if (!user) {
      return new Response(
        JSON.stringify({ error: "GitHub GraphQL query failed", details: ghJson.errors || null }),
        { status: 502, headers: cors }
      );
    }

    const daily = {};
    for (const week of user.contributionsCollection.contributionCalendar.weeks) {
      for (const day of week.contributionDays) {
        daily[day.date] = day.contributionCount;
      }
    }

    const { current, longest } = calculateStreaks(daily, todayIso);
    const { periods, earned } = findPeriodsAndMilestones(daily);
    const activeDates = Object.entries(daily).filter(([, c]) => c > 0).map(([d]) => d).sort();

    return new Response(
      JSON.stringify({
        username: user.login,
        timezone: TIMEZONE,
        current_streak: current,
        longest_streak: longest,
        last_contribution_date: activeDates[activeDates.length - 1] || null,
        daily_contributions: daily,
        earned_milestones: earned,
        streak_history: periods,
        last_updated: now.toISOString(),
        realtime: true,
      }),
      { status: 200, headers: cors }
    );
  },
};
