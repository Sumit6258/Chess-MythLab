// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// What the Puzzles page remembers in this browser: the chosen band and motif,
// and which puzzles were solved (so the next puzzle is a new one). Nothing
// leaves the browser. Fuller learning progress is a later milestone.

export const PROGRESS_KEY = "chess-mythlab-puzzles";
const MAX_SOLVED = 5000;
const ID = /^[A-Za-z0-9]{5,8}$/;

export interface PuzzleProgress {
  band: string | null;
  motif: string | null;
  solved: string[];
}

export const EMPTY_PROGRESS: PuzzleProgress = { band: null, motif: null, solved: [] };

export function loadProgress(): PuzzleProgress {
  try {
    const raw = window.localStorage.getItem(PROGRESS_KEY);
    if (!raw) return EMPTY_PROGRESS;
    const value = JSON.parse(raw) as Record<string, unknown>;
    return {
      band: typeof value.band === "string" && /^b[1-9]$/.test(value.band) ? value.band : null,
      motif: typeof value.motif === "string" && /^[a-z]{1,20}$/.test(value.motif) ? value.motif : null,
      solved: Array.isArray(value.solved)
        ? value.solved.filter((id): id is string => typeof id === "string" && ID.test(id)).slice(-MAX_SOLVED)
        : [],
    };
  } catch {
    return EMPTY_PROGRESS;
  }
}

export function saveProgress(progress: PuzzleProgress): void {
  try {
    window.localStorage.setItem(
      PROGRESS_KEY,
      JSON.stringify({ ...progress, solved: progress.solved.slice(-MAX_SOLVED) }),
    );
  } catch {
    // Storage blocked: the page works, it just forgets between visits.
  }
}

export function withSolved(progress: PuzzleProgress, id: string): PuzzleProgress {
  if (progress.solved.includes(id)) return progress;
  return { ...progress, solved: [...progress.solved, id].slice(-MAX_SOLVED) };
}

/**
 * The next puzzle to show: one not solved yet, picked at random, or any when all are solved.
 * ``random`` is injectable so tests are deterministic.
 */
export function pickNext<T extends { id: string }>(
  puzzles: T[],
  solved: readonly string[],
  currentId: string | null,
  random: () => number = Math.random,
): { puzzle: T | null; allSolved: boolean } {
  if (puzzles.length === 0) return { puzzle: null, allSolved: false };
  const done = new Set(solved);
  const unsolved = puzzles.filter((p) => !done.has(p.id));
  const allSolved = unsolved.length === 0;
  const candidates = allSolved ? puzzles : unsolved;
  const others = candidates.filter((p) => p.id !== currentId);
  const pool = others.length ? others : candidates;
  return { puzzle: pool[Math.floor(random() * pool.length)] ?? null, allSolved };
}
