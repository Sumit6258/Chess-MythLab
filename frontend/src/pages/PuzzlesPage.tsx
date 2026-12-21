// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Puzzles from the Lichess puzzle database (CC0), selected and checked in the
// local lab. Choosing a difficulty band downloads only that band's file. The
// chosen band, motif and solved puzzles are remembered in this browser.

import { useCallback, useEffect, useMemo, useState } from "react";

import {
  type Puzzle,
  type PuzzleBandInfo,
  type PuzzleIndex,
  PuzzleDataError,
  loadBand,
  loadIndex,
} from "../puzzles/data";
import { PuzzleTrainer } from "../puzzles/PuzzleTrainer";
import { puzzleRating, ratingChange } from "../learning/stats";
import { getProgress, markPuzzleSolved, recordPuzzleAttempt, useProgress } from "../learning/store";
import { loadProgress, pickNext, saveProgress } from "../puzzles/progress";
import { isStatic } from "../services/mode";

interface Props {
  /** From a link such as #/puzzles?band=b3&id=abcde */
  initialBand?: string | null;
  initialId?: string | null;
  delayMs?: number;
  random?: () => number;
}

export function PuzzlesPage({ initialBand = null, initialId = null, delayMs, random }: Props) {
  const [index, setIndex] = useState<PuzzleIndex | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState(loadProgress);
  const [bandId, setBandId] = useState<string | null>(initialBand ?? progress.band);
  const [motif, setMotif] = useState<string | null>(progress.motif);
  const [puzzles, setPuzzles] = useState<Puzzle[] | null>(null);
  const [current, setCurrent] = useState<Puzzle | null>(null);
  const [allSolved, setAllSolved] = useState(false);
  const [wantedId, setWantedId] = useState<string | null>(initialId);
  const learning = useProgress();
  const solvedIds = learning.puzzles.solved;
  const [lastChange, setLastChange] = useState<number | null>(null);
  const rating = useMemo(() => puzzleRating(learning.puzzles.attempts), [learning.puzzles.attempts]);

  useEffect(() => {
    const controller = new AbortController();
    loadIndex(controller.signal)
      .then(setIndex)
      .catch((err: unknown) => {
        if ((err as Error).name === "AbortError") return;
        setError(err instanceof PuzzleDataError ? err.message : "The puzzle index could not be loaded.");
        setIndex(null);
      });
    return () => controller.abort();
  }, []);

  const bands = useMemo(() => (index?.bands ?? []).filter((b) => b.count > 0), [index]);
  const band: PuzzleBandInfo | null = bands.find((b) => b.id === bandId) ?? bands[0] ?? null;

  // Download the chosen band only.
  useEffect(() => {
    if (!index || !band) return;
    const controller = new AbortController();
    setPuzzles(null);
    setCurrent(null);
    loadBand(index, band, controller.signal)
      .then(setPuzzles)
      .catch((err: unknown) => {
        if ((err as Error).name === "AbortError") return;
        setError(err instanceof PuzzleDataError ? err.message : "The puzzles could not be loaded.");
      });
    return () => controller.abort();
  }, [index, band]);

  const filtered = useMemo(() => (puzzles ?? []).filter((p) => !motif || p.motif === motif), [puzzles, motif]);

  const next = useCallback(
    (currentId: string | null) => {
      const choice = pickNext(filtered, solvedIds, currentId, random);
      setCurrent(choice.puzzle);
      setAllSolved(choice.allSolved);
    },
    [filtered, solvedIds, random],
  );

  // A new band or motif starts with a fresh puzzle (or the linked one).
  useEffect(() => {
    if (!puzzles) return;
    const linked = wantedId ? puzzles.find((p) => p.id === wantedId) : undefined;
    if (linked) {
      setCurrent(linked);
      setWantedId(null);
      return;
    }
    const choice = pickNext(filtered, solvedIds, null, random);
    setCurrent(choice.puzzle);
    setAllSolved(choice.allSolved);
    // Only a change of the puzzle list should pick a new puzzle, not a solve.
  }, [puzzles, filtered]);

  const remember = (changes: Partial<typeof progress>) => {
    const updated = { ...progress, ...changes };
    setProgress(updated);
    saveProgress(updated);
  };

  const chooseBand = (id: string) => {
    setBandId(id);
    setMotif(null);
    remember({ band: id, motif: null });
  };

  const chooseMotif = (id: string | null) => {
    setMotif(id);
    remember({ motif: id });
  };

  const solved = (id: string) => {
    markPuzzleSolved(id);
  };

  const attempted = (puzzle: Puzzle, ok: boolean) => {
    const before = getProgress().puzzles.attempts;
    const after = recordPuzzleAttempt({
      id: puzzle.id,
      rating: puzzle.rating,
      band: band?.id ?? "b1",
      motif: puzzle.motif,
      ok,
    });
    setLastChange(ratingChange(before, after.puzzles.attempts));
  };

  const solvedInBand = puzzles ? puzzles.filter((p) => solvedIds.includes(p.id)).length : 0;
  const motifLabel = (id: string) => index?.motifs.find((m) => m.id === id)?.label ?? id;

  return (
    <div className="practice-page">
      <header className="explorer__intro">
        <h1 className="page__title">Puzzles</h1>
        <p className="muted">
          Find the best move. Each puzzle comes from a real game and starts with the opponent&apos;s last move.
        </p>
      </header>

      {index === undefined ? <p className="muted">Loading the puzzles.</p> : null}

      {index === null ? (
        <div className="card">
          <h2 className="card__title">No puzzles yet</h2>
          {error ? (
            <p className="error-text" role="alert">
              {error}
            </p>
          ) : isStatic() ? (
            <p>No puzzles have been published on this site yet.</p>
          ) : (
            <p>
              No puzzle collection has been built in this lab yet. Run <code>mythlab puzzles download</code>, then{" "}
              <code>mythlab puzzles build</code>.
            </p>
          )}
        </div>
      ) : null}

      {index && band ? (
        <>
          <section className="puzzle__choices" aria-label="Choose puzzles">
            <div className="puzzle__bands" role="group" aria-label="Difficulty">
              {bands.map((b) => (
                <button
                  key={b.id}
                  type="button"
                  className={`puzzle__band${b.id === band.id ? " is-active" : ""}`}
                  aria-pressed={b.id === band.id}
                  onClick={() => chooseBand(b.id)}
                >
                  <span className="puzzle__band-label">{b.label}</span>
                  <span className="puzzle__band-range">
                    {b.max_rating >= 4000
                      ? `${b.min_rating} and above`
                      : b.min_rating === 0
                        ? `below ${b.max_rating + 1}`
                        : `${b.min_rating} to ${b.max_rating}`}
                  </span>
                </button>
              ))}
            </div>
            <div className="puzzle__filter">
              <label className="label" htmlFor="puzzle-motif">
                Motif
              </label>
              <select
                id="puzzle-motif"
                className="input select"
                value={motif ?? ""}
                onChange={(e) => chooseMotif(e.target.value || null)}
              >
                <option value="">All motifs ({band.count})</option>
                {Object.entries(band.motifs)
                  .filter(([, n]) => n > 0)
                  .map(([id, n]) => (
                    <option key={id} value={id}>
                      {motifLabel(id)} ({n})
                    </option>
                  ))}
              </select>
              <p className="small puzzle__rating">
                Puzzle rating <strong>{Math.round(rating.rating)}</strong>
                {lastChange !== null && Math.round(lastChange) !== 0
                  ? ` (${lastChange > 0 ? "+" : "−"}${Math.abs(Math.round(lastChange))})`
                  : ""}
                {rating.provisional ? ", provisional" : ""}. <a href="#/progress">Progress</a>
              </p>
              <p className="small muted puzzle__count">
                {puzzles ? `${solvedInBand} of ${puzzles.length} solved at this level` : "Loading this level."}
                {allSolved && current ? ". Every puzzle here is solved; they repeat now." : ""}
              </p>
            </div>
          </section>

          {error ? (
            <div className="notice notice--error" role="alert">
              <p>{error}</p>
            </div>
          ) : null}

          {current ? (
            <PuzzleTrainer
              key={current.id}
              puzzle={current}
              onSolved={solved}
              onAttempt={(ok) => attempted(current, ok)}
              onNext={() => next(current.id)}
              delayMs={delayMs}
              shareRoute={`#/puzzles?band=${band.id}&id=${current.id}`}
            />
          ) : puzzles && filtered.length === 0 ? (
            <p className="muted">No puzzles with this motif at this level.</p>
          ) : null}

          <p className="small muted puzzle__attribution">
            {index.attribution} Collection {index.collection}
            {index.source.retrieved_at ? `, source downloaded ${index.source.retrieved_at.slice(0, 10)}` : ""}.
          </p>
        </>
      ) : null}
    </div>
  );
}
