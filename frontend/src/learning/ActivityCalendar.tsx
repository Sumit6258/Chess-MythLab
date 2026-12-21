// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The last 26 weeks, one square per day, darker for more activity. Each
// square names its date and what was done, so the colour is never the only cue.

import { type DayActivity, day } from "./stats";

const WEEKS = 26;
const LEVELS = [0, 1, 3, 6, 10];

function level(total: number): number {
  let found = 0;
  LEVELS.forEach((min, i) => {
    if (total >= min) found = i;
  });
  return found;
}

function describe(key: string, a: DayActivity | undefined): string {
  const date = new Date(`${key}T12:00:00`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  if (!a) return `${date}: nothing`;
  const parts = [
    a.puzzles ? `${a.puzzles} puzzle${a.puzzles === 1 ? "" : "s"}` : "",
    a.practice ? `${a.practice} practice game${a.practice === 1 ? "" : "s"}` : "",
    a.reviews ? `${a.reviews} review${a.reviews === 1 ? "" : "s"}` : "",
  ].filter(Boolean);
  return `${date}: ${parts.join(", ")}`;
}

export function ActivityCalendar({ days, now = Date.now() }: { days: Map<string, DayActivity>; now?: number }) {
  const today = new Date(now);
  // Start on the Monday 25 weeks before this week's Monday.
  const monday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - ((today.getDay() + 6) % 7), 12);
  const start = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() - (WEEKS - 1) * 7, 12);
  const weeks: { key: string; future: boolean }[][] = [];
  for (let w = 0; w < WEEKS; w += 1) {
    const column = [];
    for (let d = 0; d < 7; d += 1) {
      const date = new Date(start.getFullYear(), start.getMonth(), start.getDate() + w * 7 + d, 12);
      const key = day(date.getTime());
      column.push({ key, future: key > day(now) });
    }
    weeks.push(column);
  }
  const activeDays = weeks.flat().filter((c) => days.has(c.key)).length;

  return (
    <figure className="activity">
      <div
        className="activity__grid"
        role="img"
        aria-label={`Activity over the last ${WEEKS} weeks: ${activeDays} active day${activeDays === 1 ? "" : "s"}.`}
      >
        {weeks.map((column) => (
          <div className="activity__week" key={column[0]?.key}>
            {column.map((cell) => {
              const a = days.get(cell.key);
              const total = a ? a.puzzles + a.practice + a.reviews : 0;
              return (
                <span
                  key={cell.key}
                  className={`activity__day activity__day--${cell.future ? "future" : level(total)}`}
                  title={cell.future ? undefined : describe(cell.key, a)}
                />
              );
            })}
          </div>
        ))}
      </div>
      <figcaption className="small muted">
        <span className="activity__legend">
          Less
          {LEVELS.map((_, i) => (
            <span key={i} className={`activity__day activity__day--${i}`} aria-hidden="true" />
          ))}
          More
        </span>
        One square per day, Monday at the top.
      </figcaption>
    </figure>
  );
}
