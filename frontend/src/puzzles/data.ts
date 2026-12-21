// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Puzzle packs: an index (bands, motifs, counts, provenance) and one file per
// difficulty band. The public site reads the static files written by
// `mythlab puzzles publish` from /research/puzzles/; the local lab's API serves
// the same documents from the newest collection on the data drive. Only the
// chosen band is downloaded. Files are checked before use and anything
// unexpected is refused rather than trusted.

import { apiUrl } from "../services/api";
import { isStatic } from "../services/mode";

export const PACK_FORMAT = "chess-mythlab-puzzles";
export const PACK_VERSION = 1;

export interface PuzzleBandInfo {
  id: string;
  label: string;
  min_rating: number;
  max_rating: number;
  count: number;
  file: string;
  motifs: Record<string, number>;
}

export interface PuzzleIndex {
  collection: string;
  generated_at: string;
  attribution: string;
  source: {
    name: string;
    url: string | null;
    licence: string;
    file: string;
    sha256: string;
    retrieved_at: string | null;
  };
  total: number;
  bands: PuzzleBandInfo[];
  motifs: { id: string; label: string }[];
}

export interface Puzzle {
  id: string;
  fen: string;
  moves: string[];
  rating: number;
  themes: string[];
  motif: string;
  popularity: number;
  plays: number;
  game_url: string;
}

export class PuzzleDataError extends Error {}

const BAND_FILE = /^b[1-9]\.json$/;
const UCI = /^[a-h][1-8][a-h][1-8][qrbn]?$/;
const ID = /^[A-Za-z0-9]{5,8}$/;
const GAME = /^https:\/\/lichess\.org\/(game\/)?[A-Za-z0-9]{8,12}(\/(white|black))?(#\d{1,4})?$/;

function url(file: string): string {
  if (isStatic()) {
    const base = import.meta.env.BASE_URL || "/";
    return `${base.endsWith("/") ? base : `${base}/`}research/puzzles/${file}`;
  }
  return apiUrl(`/api/puzzles/${file}`);
}

/** A pack file, or null when nothing is published (404, or a host answering with its HTML page). */
async function fetchPack(file: string, signal?: AbortSignal): Promise<unknown> {
  const res = await fetch(url(file), { signal, headers: { Accept: "application/json" }, credentials: "same-origin" });
  if (res.status === 404) return null;
  if (!res.ok) throw new PuzzleDataError(`The puzzle file ${file} could not be loaded (status ${res.status}).`);
  const text = await res.text();
  if (/^\s*</.test(text)) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new PuzzleDataError(`The puzzle file ${file} is not valid JSON.`);
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function checkPack(value: unknown, what: string): Record<string, unknown> {
  if (!isRecord(value) || value.format !== PACK_FORMAT || value.format_version !== PACK_VERSION) {
    throw new PuzzleDataError(`The ${what} is not a puzzle pack this site can read.`);
  }
  return value;
}

export function parseIndex(value: unknown): PuzzleIndex | null {
  if (value === null) return null;
  const doc = checkPack(value, "puzzle index");
  const bands = Array.isArray(doc.bands) ? doc.bands.filter(isRecord) : [];
  const parsed: PuzzleBandInfo[] = bands
    .filter((b) => typeof b.id === "string" && typeof b.file === "string" && BAND_FILE.test(b.file))
    .map((b) => ({
      id: String(b.id),
      label: String(b.label ?? b.id),
      min_rating: Number(b.min_rating ?? 0),
      max_rating: Number(b.max_rating ?? 0),
      count: Number(b.count ?? 0),
      file: String(b.file),
      motifs: isRecord(b.motifs) ? Object.fromEntries(Object.entries(b.motifs).map(([k, v]) => [k, Number(v)])) : {},
    }));
  const source = isRecord(doc.source) ? doc.source : {};
  return {
    collection: String(doc.collection ?? ""),
    generated_at: String(doc.generated_at ?? ""),
    attribution: String(doc.attribution ?? ""),
    source: {
      name: String(source.name ?? ""),
      url: typeof source.url === "string" ? source.url : null,
      licence: String(source.licence ?? ""),
      file: String(source.file ?? ""),
      sha256: String(source.sha256 ?? ""),
      retrieved_at: typeof source.retrieved_at === "string" ? source.retrieved_at : null,
    },
    total: Number(doc.total ?? 0),
    bands: parsed,
    motifs: Array.isArray(doc.motifs)
      ? doc.motifs.filter(isRecord).map((m) => ({ id: String(m.id), label: String(m.label ?? m.id) }))
      : [],
  };
}

/** The puzzles of a band file; puzzles that fail a basic shape check are left out. */
export function parseBand(value: unknown): Puzzle[] {
  const doc = checkPack(value, "puzzle band");
  const items = Array.isArray(doc.puzzles) ? doc.puzzles.filter(isRecord) : [];
  const out: Puzzle[] = [];
  for (const p of items) {
    const moves = typeof p.moves === "string" ? p.moves.split(" ") : [];
    if (
      typeof p.id !== "string" ||
      !ID.test(p.id) ||
      typeof p.fen !== "string" ||
      p.fen.length > 120 ||
      moves.length < 2 ||
      moves.length % 2 !== 0 ||
      moves.length > 20 ||
      !moves.every((m) => UCI.test(m))
    ) {
      continue;
    }
    out.push({
      id: p.id,
      fen: p.fen,
      moves,
      rating: Number(p.rating ?? 0),
      themes: Array.isArray(p.themes) ? p.themes.filter((t): t is string => typeof t === "string").slice(0, 20) : [],
      motif: String(p.motif ?? ""),
      popularity: Number(p.popularity ?? 0),
      plays: Number(p.plays ?? 0),
      game_url: typeof p.game_url === "string" && GAME.test(p.game_url) ? p.game_url : "",
    });
  }
  return out;
}

export async function loadIndex(signal?: AbortSignal): Promise<PuzzleIndex | null> {
  return parseIndex(await fetchPack("index.json", signal));
}

const bandCache = new Map<string, Puzzle[]>();

/** One band's puzzles, downloaded once per page load. */
export async function loadBand(index: PuzzleIndex, band: PuzzleBandInfo, signal?: AbortSignal): Promise<Puzzle[]> {
  const key = `${index.collection}/${band.file}`;
  const cached = bandCache.get(key);
  if (cached) return cached;
  if (!BAND_FILE.test(band.file)) throw new PuzzleDataError("The puzzle index names an unexpected file.");
  const value = await fetchPack(band.file, signal);
  if (value === null) throw new PuzzleDataError(`The puzzles for ${band.label} are missing from this site.`);
  const puzzles = parseBand(value);
  bandCache.set(key, puzzles);
  return puzzles;
}

export function clearBandCache(): void {
  bandCache.clear();
}

/** Short names for Lichess theme tags, written for this site; unknown tags are spelled out. */
const THEME_LABELS: Record<string, string> = {
  fork: "Fork",
  pin: "Pin",
  skewer: "Skewer",
  discoveredAttack: "Discovered attack",
  doubleCheck: "Double check",
  sacrifice: "Sacrifice",
  mate: "Checkmate",
  mateIn1: "Mate in 1",
  mateIn2: "Mate in 2",
  mateIn3: "Mate in 3",
  mateIn4: "Mate in 4",
  mateIn5: "Mate in 5",
  deflection: "Deflection",
  attraction: "Decoy",
  hangingPiece: "Hanging piece",
  promotion: "Promotion",
  advancedPawn: "Advanced pawn",
  backRankMate: "Back-rank mate",
  smotheredMate: "Smothered mate",
  oneMove: "One move",
  short: "Short",
  long: "Long",
  veryLong: "Very long",
  opening: "Opening",
  middlegame: "Middlegame",
  master: "From a master's game",
  masterVsMaster: "Master against master",
  superGM: "From a top grandmaster's game",
  endgame: "Endgame",
  crushing: "Decisive advantage",
  advantage: "Clear advantage",
  equality: "Holding the balance",
  defensiveMove: "Defensive move",
  quietMove: "Quiet move",
  zugzwang: "Zugzwang",
  interference: "Interference",
  intermezzo: "In-between move",
  xRayAttack: "X-ray",
  trappedPiece: "Trapped piece",
  capturingDefender: "Removing the defender",
  exposedKing: "Exposed king",
  kingsideAttack: "Kingside attack",
  queensideAttack: "Queenside attack",
};

export function themeLabel(theme: string): string {
  const known = THEME_LABELS[theme];
  if (known) return known;
  const words = theme.replace(/([a-z])([A-Z0-9])/g, "$1 $2").toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
