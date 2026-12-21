// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Figures derived from the progress record. Nothing here is stored: the
// puzzle rating is replayed from the attempts each time, so merged records
// give the same rating on every device.

import { INITIAL, type Rating, update } from "./glicko";
import type { Progress, PuzzleAttempt } from "./store";

/** Puzzle ratings in the packs are settled (rating deviation at most 90); this stands in for each. */
export const PUZZLE_RD = 80;
export const MIN_RD = 45;
/**
 * Where a new puzzle rating starts. With the paper's default deviation of 350,
 * one miss on a first 1100 puzzle costs about 460 points; with 200 it costs
 * about 180, and in simulation the rating still comes within 100 points of a
 * 900 or 2100 player's strength in about 25 puzzles (against 14).
 */
export const START: Rating = { ...INITIAL, rd: 200 };
export const PROVISIONAL_RD = 110;

export interface RatingPoint {
  at: number;
  rating: number;
}

export interface PuzzleRating extends Rating {
  provisional: boolean;
  rated: number;
  history: RatingPoint[];
}

/** Only the first attempt at a puzzle is rated; later attempts are practice. */
export function ratedAttempts(attempts: PuzzleAttempt[]): PuzzleAttempt[] {
  const seen = new Set<string>();
  const out: PuzzleAttempt[] = [];
  for (const a of [...attempts].sort((x, y) => x.at - y.at)) {
    if (seen.has(a.id)) continue;
    seen.add(a.id);
    out.push(a);
  }
  return out;
}

export function puzzleRating(attempts: PuzzleAttempt[]): PuzzleRating {
  let current: Rating = START;
  const history: RatingPoint[] = [];
  const rated = ratedAttempts(attempts);
  for (const a of rated) {
    current = update(current, [{ rating: a.rating, rd: PUZZLE_RD, score: a.ok ? 1 : 0 }]);
    current = { ...current, rd: Math.max(MIN_RD, Math.min(START.rd, current.rd)) };
    history.push({ at: a.at, rating: current.rating });
  }
  return { ...current, provisional: current.rd > PROVISIONAL_RD, rated: rated.length, history };
}

/** The rating change a new attempt would make, given the attempts so far. */
export function ratingChange(before: PuzzleAttempt[], after: PuzzleAttempt[]): number | null {
  const a = puzzleRating(before);
  const b = puzzleRating(after);
  return b.rated > a.rated ? b.rating - a.rating : null;
}

export interface Accuracy {
  key: string;
  attempts: number;
  solved: number;
  rate: number;
}

function accuracy(attempts: PuzzleAttempt[], key: (a: PuzzleAttempt) => string): Accuracy[] {
  const groups = new Map<string, { attempts: number; solved: number }>();
  for (const a of ratedAttempts(attempts)) {
    const k = key(a);
    const g = groups.get(k) ?? { attempts: 0, solved: 0 };
    g.attempts += 1;
    g.solved += a.ok ? 1 : 0;
    groups.set(k, g);
  }
  return [...groups.entries()].map(([k, g]) => ({ key: k, ...g, rate: g.solved / g.attempts }));
}

export const byMotif = (attempts: PuzzleAttempt[]) => accuracy(attempts, (a) => a.motif);
export const byBand = (attempts: PuzzleAttempt[]) => accuracy(attempts, (a) => a.band);

/** The motifs with the lowest first-try success, among those tried at least ``min`` times. */
export function weakest(attempts: PuzzleAttempt[], min = 5, count = 3): Accuracy[] {
  return byMotif(attempts)
    .filter((a) => a.attempts >= min)
    .sort((x, y) => x.rate - y.rate || y.attempts - x.attempts)
    .slice(0, count);
}

/** The local calendar date of a moment, as YYYY-MM-DD. */
export function day(at: number): string {
  const d = new Date(at);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export interface DayActivity {
  puzzles: number;
  practice: number;
  reviews: number;
}

export function activity(progress: Progress): Map<string, DayActivity> {
  const days = new Map<string, DayActivity>();
  const add = (at: number, field: keyof DayActivity) => {
    const key = day(at);
    const d = days.get(key) ?? { puzzles: 0, practice: 0, reviews: 0 };
    d[field] += 1;
    days.set(key, d);
  };
  progress.puzzles.attempts.forEach((a) => add(a.at, "puzzles"));
  progress.practice.forEach((p) => add(p.at, "practice"));
  progress.reviews.forEach((r) => add(r.at, "reviews"));
  return days;
}

function previousDay(key: string): string {
  const [y, m, d] = key.split("-").map(Number) as [number, number, number];
  return day(new Date(y, m - 1, d - 1, 12).getTime());
}

/**
 * Streaks of consecutive active days. The current streak counts back from
 * today, or from yesterday when nothing has been done yet today, so it does
 * not reset at midnight.
 */
export function streaks(days: Map<string, unknown>, now = Date.now()): { current: number; best: number } {
  const active = new Set(days.keys());
  let current = 0;
  let cursor = day(now);
  if (!active.has(cursor)) cursor = previousDay(cursor);
  while (active.has(cursor)) {
    current += 1;
    cursor = previousDay(cursor);
  }
  let best = 0;
  for (const key of active) {
    if (active.has(previousDay(key))) continue; // not the start of a run
    let length = 0;
    let probe = key;
    while (active.has(probe)) {
      length += 1;
      const [y, m, d] = probe.split("-").map(Number) as [number, number, number];
      probe = day(new Date(y, m - 1, d + 1, 12).getTime());
    }
    best = Math.max(best, length);
  }
  return { current, best: Math.max(best, current) };
}

export interface LevelResults {
  level: number;
  win: number;
  draw: number;
  loss: number;
}

export function practiceByLevel(progress: Progress): LevelResults[] {
  const rows = new Map<number, LevelResults>();
  for (const p of progress.practice) {
    const row = rows.get(p.level) ?? { level: p.level, win: 0, draw: 0, loss: 0 };
    row[p.result] += 1;
    rows.set(p.level, row);
  }
  return [...rows.values()].sort((a, b) => a.level - b.level);
}
