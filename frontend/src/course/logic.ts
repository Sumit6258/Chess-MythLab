// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Small helpers that do not need chess.js: FEN placement parsing, the
// single-piece "collect the stars" mover, and square maths.

export const FILES = 'abcdefgh';

/** Map of square -> piece letter in FEN style ("K", "p", ...). */
export type Placement = Record<string, string>;

export function parsePlacement(fen: string): Placement {
  const out: Placement = {};
  const rows = fen.split(' ')[0]!.split('/');
  rows.forEach((row, i) => {
    const rank = 8 - i;
    let file = 0;
    for (const ch of row) {
      if (/\d/.test(ch)) file += Number(ch);
      else {
        out[FILES[file]! + rank] = ch;
        file += 1;
      }
    }
  });
  return out;
}

export function sideToMove(fen: string): 'w' | 'b' {
  return fen.split(' ')[1] === 'b' ? 'b' : 'w';
}

function sq(f: number, r: number): string {
  return FILES[f]! + (r + 1);
}
function fr(square: string): [number, number] {
  return [FILES.indexOf(square[0]!), Number(square[1]) - 1];
}

/** Moves for the lone piece in a collect step. Targets block sliding pieces. */
export function collectTargets(piece: string, from: string, targets: Set<string>): string[] {
  const [f, r] = fr(from);
  const ok = (ff: number, rr: number) => ff >= 0 && ff < 8 && rr >= 0 && rr < 8;
  const out: string[] = [];
  if ('RBQ'.includes(piece)) {
    const dirs: [number, number][] = [];
    if (piece !== 'B') dirs.push([1, 0], [-1, 0], [0, 1], [0, -1]);
    if (piece !== 'R') dirs.push([1, 1], [1, -1], [-1, 1], [-1, -1]);
    for (const [df, dr] of dirs) {
      let ff = f + df;
      let rr = r + dr;
      while (ok(ff, rr)) {
        const s = sq(ff, rr);
        out.push(s);
        if (targets.has(s)) break;
        ff += df;
        rr += dr;
      }
    }
  } else if (piece === 'N' || piece === 'K') {
    const offs: [number, number][] =
      piece === 'N'
        ? [[1, 2], [2, 1], [-1, 2], [-2, 1], [1, -2], [2, -1], [-1, -2], [-2, -1]]
        : [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]];
    for (const [df, dr] of offs) if (ok(f + df, r + dr)) out.push(sq(f + df, r + dr));
  } else if (piece === 'P') {
    const one = sq(f, r + 1);
    if (r + 1 < 7 && !targets.has(one)) {
      out.push(one);
      const two = sq(f, r + 2);
      if (r === 1 && !targets.has(two)) out.push(two);
    }
    for (const df of [-1, 1]) {
      if (ok(f + df, r + 1) && targets.has(sq(f + df, r + 1))) out.push(sq(f + df, r + 1));
    }
  }
  return out;
}

/** Strip check and mate marks so "Qxf7#" and "Qxf7" compare equal. */
export function bare(san: string): string {
  return san.replace(/[+#!?]/g, '');
}

export function centreDistance(square: string): number {
  const [f, r] = fr(square);
  return Math.max(Math.abs(f - 3.5), Math.abs(r - 3.5));
}
