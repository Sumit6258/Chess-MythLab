// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Learning progress, kept in this browser only.
//
// One versioned record under the localStorage key "chess-mythlab-progress":
// puzzle attempts and solved puzzles, practice games, game reviews. Derived
// figures (the puzzle rating, accuracy, streaks) are computed from it, never
// stored, so an import can merge two records exactly. Nothing is sent
// anywhere; the record moves between devices only through Export and Import.
// It is separate from the local research lab's datasets and experiments.

import { useEffect, useState } from "react";

export const PROGRESS_FORMAT = "chess-mythlab-progress";
export const PROGRESS_VERSION = 1;
export const STORAGE_KEY = "chess-mythlab-progress";
const LEGACY_PUZZLES_KEY = "chess-mythlab-puzzles";
const EVENT = "chess-mythlab-progress";

export const LIMITS = { attempts: 10_000, solved: 10_000, practice: 2_000, reviews: 300, reviewPlies: 600 } as const;
export const MAX_IMPORT_BYTES = 4 * 1024 * 1024;

export type Colour = "white" | "black";

export interface PuzzleAttempt {
  id: string;
  /** When the attempt was decided, in ms since 1970. */
  at: number;
  /** The puzzle's Lichess rating. */
  rating: number;
  band: string;
  motif: string;
  /** Solved first time without a wrong move, a hint or the shown solution. */
  ok: boolean;
}

export interface PracticeRecord {
  at: number;
  level: number;
  colour: Colour;
  result: "win" | "draw" | "loss";
  /** How it ended: checkmate, resigned, draw claimed, stalemate, and so on. */
  reason: string;
  plies: number;
}

export interface SideCounts {
  inaccuracies: number;
  mistakes: number;
  blunders: number;
  acpl: number | null;
}

export interface ReviewRecord {
  at: number;
  /** Identifies the game (its start position and moves), so a re-review replaces the entry. */
  key: string;
  title: string | null;
  plies: number;
  startFen: string;
  /** The moves, to reopen the game; left out for very long games. */
  moves: string | null;
  white: SideCounts;
  black: SideCounts;
}

export interface Progress {
  format: typeof PROGRESS_FORMAT;
  version: typeof PROGRESS_VERSION;
  created: number;
  updated: number;
  puzzles: { attempts: PuzzleAttempt[]; solved: string[] };
  practice: PracticeRecord[];
  reviews: ReviewRecord[];
}

export function emptyProgress(now = Date.now()): Progress {
  return {
    format: PROGRESS_FORMAT,
    version: PROGRESS_VERSION,
    created: now,
    updated: now,
    puzzles: { attempts: [], solved: [] },
    practice: [],
    reviews: [],
  };
}

// ---------------------------------------------------------------- validation

const ID = /^[A-Za-z0-9]{5,8}$/;
const BAND = /^b[1-9]$/;
const WORD = /^[a-z]{1,20}$/;
const KEY = /^[0-9a-f]{8,16}$/;
const UCI = /^[a-h][1-8][a-h][1-8][qrbn]?$/;
const MIN_TIME = Date.UTC(2020, 0, 1);

type Rec = Record<string, unknown>;
const isRec = (v: unknown): v is Rec => typeof v === "object" && v !== null && !Array.isArray(v);
const time = (v: unknown, now: number) =>
  typeof v === "number" && Number.isFinite(v) && v >= MIN_TIME && v <= now + 86_400_000;
const int = (v: unknown, lo: number, hi: number) => typeof v === "number" && Number.isInteger(v) && v >= lo && v <= hi;

function attempt(v: unknown, now: number): PuzzleAttempt | null {
  if (!isRec(v)) return null;
  if (typeof v.id !== "string" || !ID.test(v.id) || !time(v.at, now) || !int(v.rating, 100, 4000)) return null;
  if (typeof v.band !== "string" || !BAND.test(v.band) || typeof v.motif !== "string" || !WORD.test(v.motif))
    return null;
  if (typeof v.ok !== "boolean") return null;
  return { id: v.id, at: v.at as number, rating: v.rating as number, band: v.band, motif: v.motif, ok: v.ok };
}

function practice(v: unknown, now: number): PracticeRecord | null {
  if (!isRec(v) || !time(v.at, now) || !int(v.level, 1, 6) || !int(v.plies, 0, 2400)) return null;
  if (v.colour !== "white" && v.colour !== "black") return null;
  if (v.result !== "win" && v.result !== "draw" && v.result !== "loss") return null;
  if (typeof v.reason !== "string" || !/^[a-z_ ]{1,40}$/.test(v.reason)) return null;
  return {
    at: v.at as number,
    level: v.level as number,
    colour: v.colour,
    result: v.result,
    reason: v.reason,
    plies: v.plies as number,
  };
}

function counts(v: unknown): SideCounts | null {
  if (!isRec(v)) return null;
  if (!int(v.inaccuracies, 0, 1200) || !int(v.mistakes, 0, 1200) || !int(v.blunders, 0, 1200)) return null;
  const acpl = v.acpl === null || (typeof v.acpl === "number" && v.acpl >= 0 && v.acpl <= 10_000) ? v.acpl : undefined;
  if (acpl === undefined) return null;
  return {
    inaccuracies: v.inaccuracies as number,
    mistakes: v.mistakes as number,
    blunders: v.blunders as number,
    acpl,
  };
}

function review(v: unknown, now: number): ReviewRecord | null {
  if (!isRec(v) || !time(v.at, now) || typeof v.key !== "string" || !KEY.test(v.key) || !int(v.plies, 0, 2400)) {
    return null;
  }
  if (typeof v.startFen !== "string" || v.startFen.length > 120 || v.startFen.split(" ").length !== 6) return null;
  if (v.title !== null && (typeof v.title !== "string" || v.title.length > 130)) return null;
  let moves: string | null = null;
  if (typeof v.moves === "string") {
    const list = v.moves.split(" ").filter(Boolean);
    if (list.length > LIMITS.reviewPlies || !list.every((m) => UCI.test(m))) return null;
    moves = list.join(" ");
  } else if (v.moves !== null) {
    return null;
  }
  const white = counts(v.white);
  const black = counts(v.black);
  if (!white || !black) return null;
  return {
    at: v.at as number,
    key: v.key,
    title: v.title as string | null,
    plies: v.plies as number,
    startFen: v.startFen,
    moves,
    white,
    black,
  };
}

export interface ReadResult {
  progress: Progress;
  /** Entries that failed validation and were left out. */
  skipped: number;
}

/** Check a record entry by entry. Throws ProgressError when the file as a whole is unusable. */
export function parseProgress(value: unknown, now = Date.now()): ReadResult {
  if (!isRec(value) || value.format !== PROGRESS_FORMAT) {
    throw new ProgressError("This is not a Chess MythLab progress file.");
  }
  if (typeof value.version !== "number" || !Number.isInteger(value.version)) {
    throw new ProgressError("The progress file has no version number.");
  }
  if (value.version > PROGRESS_VERSION) {
    throw new ProgressError(
      `This progress file was made by a newer version of Chess MythLab (format ${value.version}); this site reads format ${PROGRESS_VERSION}.`,
    );
  }
  if (value.version < 1) throw new ProgressError("The progress file has an unknown version.");
  let skipped = 0;
  const keep = <T>(list: unknown, check: (v: unknown, now: number) => T | null, cap: number): T[] => {
    if (!Array.isArray(list)) return [];
    const out: T[] = [];
    for (const item of list) {
      const ok = check(item, now);
      if (ok) out.push(ok);
      else skipped += 1;
    }
    return out.slice(-cap);
  };
  const puzzles = isRec(value.puzzles) ? value.puzzles : {};
  const solvedRaw = Array.isArray(puzzles.solved) ? puzzles.solved : [];
  const solved = solvedRaw.filter((id): id is string => typeof id === "string" && ID.test(id));
  skipped += solvedRaw.length - solved.length;
  const progress: Progress = {
    format: PROGRESS_FORMAT,
    version: PROGRESS_VERSION,
    created: time(value.created, now) ? (value.created as number) : now,
    updated: time(value.updated, now) ? (value.updated as number) : now,
    puzzles: {
      attempts: keep(puzzles.attempts, attempt, LIMITS.attempts).sort((a, b) => a.at - b.at),
      solved: [...new Set(solved)].slice(-LIMITS.solved),
    },
    practice: keep(value.practice, practice, LIMITS.practice).sort((a, b) => a.at - b.at),
    reviews: keep(value.reviews, review, LIMITS.reviews).sort((a, b) => a.at - b.at),
  };
  return { progress, skipped };
}

export class ProgressError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ProgressError";
  }
}

// ---------------------------------------------------------------- storage

let saveFailed = false;

function readLegacySolved(): string[] {
  try {
    const raw = window.localStorage.getItem(LEGACY_PUZZLES_KEY);
    const value = raw ? (JSON.parse(raw) as Rec) : null;
    const solved = value && Array.isArray(value.solved) ? value.solved : [];
    return solved.filter((id): id is string => typeof id === "string" && ID.test(id));
  } catch {
    return [];
  }
}

export const SET_ASIDE_KEY = "chess-mythlab-progress-unreadable";
let setAside = false;
/** The unreadable record could not be copied, so saving would destroy it. */
let protectStored = false;

function load(): Progress {
  let raw: string | null = null;
  try {
    raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw) return parseProgress(JSON.parse(raw)).progress;
  } catch {
    // An unreadable record (damaged, or from a newer version) is never overwritten:
    // it is copied aside first, and the Progress page says so.
    try {
      if (raw !== null) window.localStorage.setItem(SET_ASIDE_KEY, raw);
      setAside = true;
      protectStored = false;
    } catch {
      setAside = true;
      protectStored = true;
    }
    return emptyProgress();
  }
  // First visit with Milestone 7: carry over the solved puzzles the Puzzles page kept.
  const fresh = emptyProgress();
  fresh.puzzles.solved = readLegacySolved();
  return fresh;
}

/** True when an unreadable stored record was copied to SET_ASIDE_KEY instead of being used. */
export function recordWasSetAside(): boolean {
  return setAside;
}

/**
 * The current record, read from storage each time (it is small), so it is
 * never stale after another tab, a cleared site or an import changes it.
 * When storage is blocked, the last record of this page is kept in memory.
 */
let memory: Progress | null = null;

export function getProgress(): Progress {
  try {
    window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return memory ?? (memory = emptyProgress());
  }
  if (saveFailed && memory) return memory;
  return load();
}

/** True when the last save to browser storage failed (storage full or blocked). */
export function lastSaveFailed(): boolean {
  return saveFailed;
}

function commit(next: Progress): Progress {
  next.updated = Date.now();
  memory = next;
  try {
    if (protectStored) throw new Error("an unreadable record is still in place");
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    saveFailed = false;
  } catch {
    saveFailed = true;
  }
  window.dispatchEvent(new CustomEvent(EVENT));
  return next;
}

/** Forget the in-memory fallback (used only while storage is blocked or full). */
export function reloadProgress(): void {
  memory = null;
  saveFailed = false;
  setAside = false;
  protectStored = false;
}

export function useProgress(): Progress {
  const [value, setValue] = useState<Progress>(getProgress);
  useEffect(() => {
    const sync = () => setValue(getProgress());
    const fromOtherTab = (event: StorageEvent) => {
      if (event.key === STORAGE_KEY || event.key === null) {
        reloadProgress();
        sync();
      }
    };
    window.addEventListener(EVENT, sync);
    window.addEventListener("storage", fromOtherTab);
    return () => {
      window.removeEventListener(EVENT, sync);
      window.removeEventListener("storage", fromOtherTab);
    };
  }, []);
  return value;
}

// ---------------------------------------------------------------- recording

export function recordPuzzleAttempt(entry: Omit<PuzzleAttempt, "at">, at = Date.now()): Progress {
  const current = getProgress();
  const attempts = [...current.puzzles.attempts, { ...entry, at }].slice(-LIMITS.attempts);
  return commit({ ...current, puzzles: { ...current.puzzles, attempts } });
}

export function markPuzzleSolved(id: string): Progress {
  const current = getProgress();
  if (current.puzzles.solved.includes(id)) return current;
  const solved = [...current.puzzles.solved, id].slice(-LIMITS.solved);
  return commit({ ...current, puzzles: { ...current.puzzles, solved } });
}

export function recordPractice(entry: Omit<PracticeRecord, "at">, at = Date.now()): Progress {
  const current = getProgress();
  return commit({ ...current, practice: [...current.practice, { ...entry, at }].slice(-LIMITS.practice) });
}

/** A short, stable key for a game: FNV-1a over its start position and moves. */
export function gameKey(startFen: string, moves: string[]): string {
  let hash = 0x811c9dc5;
  const text = `${startFen}|${moves.join(" ")}`;
  for (let i = 0; i < text.length; i += 1) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193) >>> 0;
  }
  return `${hash.toString(16).padStart(8, "0")}${moves.length.toString(16).padStart(4, "0")}`;
}

export function recordReview(
  entry: { title: string | null; startFen: string; moves: string[]; white: SideCounts; black: SideCounts },
  at = Date.now(),
): Progress {
  const current = getProgress();
  const key = gameKey(entry.startFen, entry.moves);
  const record: ReviewRecord = {
    at,
    key,
    title: entry.title ? entry.title.slice(0, 130) : null,
    plies: entry.moves.length,
    startFen: entry.startFen,
    moves: entry.moves.length <= LIMITS.reviewPlies ? entry.moves.join(" ") : null,
    white: entry.white,
    black: entry.black,
  };
  const reviews = [...current.reviews.filter((r) => r.key !== key), record].slice(-LIMITS.reviews);
  return commit({ ...current, reviews });
}

// ---------------------------------------------------------------- export, import, reset

export function exportProgress(): string {
  return `${JSON.stringify(getProgress(), null, 1)}\n`;
}

export interface ImportPreview extends ReadResult {
  attempts: number;
  solved: number;
  practice: number;
  reviews: number;
  from: number | null;
  to: number | null;
}

/** Read an export without changing anything; throws ProgressError with a reason when it cannot be used. */
export function readImport(text: string, now = Date.now()): ImportPreview {
  if (text.length > MAX_IMPORT_BYTES) throw new ProgressError("The file is larger than any progress export (4 MB).");
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    throw new ProgressError("The file is not valid JSON; it may be damaged or not a progress export.");
  }
  const result = parseProgress(value, now);
  const times = [
    ...result.progress.puzzles.attempts.map((a) => a.at),
    ...result.progress.practice.map((p) => p.at),
    ...result.progress.reviews.map((r) => r.at),
  ];
  return {
    ...result,
    attempts: result.progress.puzzles.attempts.length,
    solved: result.progress.puzzles.solved.length,
    practice: result.progress.practice.length,
    reviews: result.progress.reviews.length,
    from: times.length ? Math.min(...times) : null,
    to: times.length ? Math.max(...times) : null,
  };
}

/** Both records together: entries are unioned, duplicates (same thing at the same moment) kept once. */
export function mergeProgress(a: Progress, b: Progress): Progress {
  const uniq = <T>(list: T[], key: (t: T) => string, cap: number) => {
    const seen = new Map<string, T>();
    for (const item of list) seen.set(key(item), item);
    return [...seen.values()].sort((x, y) => (x as { at: number }).at - (y as { at: number }).at).slice(-cap);
  };
  const reviews = new Map<string, ReviewRecord>();
  for (const r of [...a.reviews, ...b.reviews].sort((x, y) => x.at - y.at)) reviews.set(r.key, r);
  return {
    format: PROGRESS_FORMAT,
    version: PROGRESS_VERSION,
    created: Math.min(a.created, b.created),
    updated: Date.now(),
    puzzles: {
      attempts: uniq([...a.puzzles.attempts, ...b.puzzles.attempts], (x) => `${x.id}@${x.at}`, LIMITS.attempts),
      solved: [...new Set([...a.puzzles.solved, ...b.puzzles.solved])].slice(-LIMITS.solved),
    },
    practice: uniq(
      [...a.practice, ...b.practice],
      (x) => `${x.at}:${x.level}:${x.colour}:${x.result}`,
      LIMITS.practice,
    ),
    reviews: [...reviews.values()].sort((x, y) => x.at - y.at).slice(-LIMITS.reviews),
  };
}

export function applyImport(imported: Progress, mode: "merge" | "replace"): Progress {
  return commit(mode === "merge" ? mergeProgress(getProgress(), imported) : { ...imported });
}

/** Delete the record, any unreadable copy, and the solved list the Puzzles page kept before Milestone 7. */
export function resetProgress(): Progress {
  setAside = false;
  protectStored = false;
  try {
    window.localStorage.removeItem(SET_ASIDE_KEY);
    const raw = window.localStorage.getItem(LEGACY_PUZZLES_KEY);
    if (raw) {
      const { band, motif } = JSON.parse(raw) as Rec;
      window.localStorage.setItem(LEGACY_PUZZLES_KEY, JSON.stringify({ band, motif, solved: [] }));
    }
  } catch {
    // Storage blocked or an unreadable old list: the new empty record below is what counts.
  }
  return commit(emptyProgress());
}
