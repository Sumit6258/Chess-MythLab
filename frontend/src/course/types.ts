// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Lesson data types for the Chess MythLab interactive course.

export type Square = string; // "e4"
export type Arrow = [Square, Square];

/** Read a short explanation, optionally with a diagram. */
export interface ReadStep {
  kind: 'read';
  text: string;
  fen?: string;
  arrows?: Arrow[];
  marks?: Square[];
  flip?: boolean;
}

/** Move one piece around an empty board and capture every target. */
export interface CollectStep {
  kind: 'collect';
  text: string;
  piece: 'R' | 'B' | 'Q' | 'N' | 'K' | 'P';
  from: Square;
  targets: Square[];
  /** Fewest moves that collect every target (checked offline). */
  par: number;
}

/**
 * Find the right move (or moves). `line` holds the whole sequence in SAN:
 * the learner plays the 1st, 3rd, 5th... move and the page plays the replies.
 */
export interface MoveStep {
  kind: 'move';
  text: string;
  fen: string;
  /** Opponent moves played automatically before the learner's turn. */
  pre?: string[];
  line: string[];
  /** Other complete lines that are also correct (same length as `line`). */
  altLines?: string[][];
  /** Other moves accepted on the learner's last move. */
  alts?: string[];
  /** On the learner's last move: accept any checkmate, any check, or any legal move. */
  goal?: 'mate' | 'check' | 'any';
  /** One prompt per learner move, shown above the board. */
  prompts?: string[];
  hint?: string;
  why: string;
  /** Feedback for specific wrong moves, keyed by SAN without + or #. */
  wrong?: Record<string, string>;
}

/** Tap the right squares on the board. */
export interface TapStep {
  kind: 'tap';
  text: string;
  fen: string;
  pre?: string[];
  answer: Square[];
  arrows?: Arrow[];
  hint?: string;
  why: string;
  /** How the answer was checked offline (documentation for the verifier). */
  check?:
    | { type: 'hanging' | 'isolated' | 'doubled' | 'passed'; color: 'w' | 'b' }
    | { type: 'attacks'; from: Square }
    | { type: 'square' };
}

export interface ChoiceOption {
  label: string;
  correct?: boolean;
  why: string;
}

/** Answer a question about a position. */
export interface ChoiceStep {
  kind: 'choice';
  text: string;
  fen?: string;
  arrows?: Arrow[];
  marks?: Square[];
  flip?: boolean;
  options: ChoiceOption[];
}

/** Checkmate a lone king that runs away, within a move limit. */
export interface PlayStep {
  kind: 'play';
  text: string;
  fen: string;
  maxMoves: number;
  hint?: string;
  why: string;
}

/** Watch a line move by move, with a note after each move. */
export interface DemoStep {
  kind: 'demo';
  text: string;
  fen: string;
  moves: string[];
  notes: string[];
}

export type Step = ReadStep | CollectStep | MoveStep | TapStep | ChoiceStep | PlayStep | DemoStep;

export interface Lesson {
  id: string;
  title: string;
  steps: Step[];
}

export interface Unit {
  id: string;
  title: string;
  summary: string;
  lessons: Lesson[];
}
