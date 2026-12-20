// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Practice opponents: the browser engine at six strengths. Each level combines
// Stockfish's Skill Level (which makes it choose weaker moves at random) with a
// short search, so lower levels are both weaker and quicker. The labels say
// nothing about ratings: no calibration against human players has been done.

export interface PracticeLevel {
  id: number;
  label: string;
  description: string;
  skill: number;
  depth: number;
  movetimeMs: number;
}

export const LEVELS: readonly PracticeLevel[] = [
  {
    id: 1,
    label: "Level 1",
    description: "Gentlest: replies quickly and often misses tactics",
    skill: 0,
    depth: 1,
    movetimeMs: 100,
  },
  { id: 2, label: "Level 2", description: "Casual", skill: 3, depth: 3, movetimeMs: 150 },
  { id: 3, label: "Level 3", description: "Steady club play", skill: 6, depth: 5, movetimeMs: 250 },
  { id: 4, label: "Level 4", description: "Strong", skill: 10, depth: 8, movetimeMs: 400 },
  { id: 5, label: "Level 5", description: "Very strong", skill: 15, depth: 12, movetimeMs: 800 },
  { id: 6, label: "Level 6", description: "Full strength in the browser", skill: 20, depth: 16, movetimeMs: 1500 },
];

export const DEFAULT_LEVEL = 3;

/** A hint: the engine at full strength, briefly. */
export const HINT = { skill: 20, depth: 14, movetimeMs: 1000 } as const;

export function levelById(id: number): PracticeLevel {
  return LEVELS.find((l) => l.id === id) ?? (LEVELS[DEFAULT_LEVEL - 1] as PracticeLevel);
}
