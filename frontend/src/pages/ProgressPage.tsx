// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Learning progress: the puzzle rating and how it moved, accuracy by motif and
// level, activity and streaks, practice results and reviewed games. Everything
// is computed from the record kept in this browser (learning/store.ts).

import { useMemo } from "react";

import { ActivityCalendar } from "../learning/ActivityCalendar";
import { ProgressBackup } from "../learning/ProgressBackup";
import { RatingChart } from "../learning/RatingChart";
import {
  activity,
  byBand,
  byMotif,
  practiceByLevel,
  puzzleRating,
  ratedAttempts,
  streaks,
  weakest,
} from "../learning/stats";
import { type SideCounts, lastSaveFailed, recordWasSetAside, useProgress } from "../learning/store";
import { explorerRoute } from "../links/gameLinks";
import { levelById } from "../practice/levels";

const MOTIF_LABELS: Record<string, string> = {
  fork: "Forks",
  pin: "Pins",
  skewer: "Skewers",
  discovered: "Discovered attacks",
  sacrifice: "Sacrifices",
  mate: "Checkmates",
  deflection: "Deflections",
  attraction: "Decoys",
  hanging: "Hanging pieces",
  promotion: "Promotions",
};
const BAND_LABELS: Record<string, string> = {
  b1: "Starter",
  b2: "Developing",
  b3: "Club",
  b4: "Strong club",
  b5: "Expert",
  b6: "Master",
};

const percent = (rate: number) => `${Math.round(rate * 100)}%`;
const when = (at: number) =>
  new Date(at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

function sideText(c: SideCounts): string {
  const parts = [
    `${c.inaccuracies} inaccurac${c.inaccuracies === 1 ? "y" : "ies"}`,
    `${c.mistakes} mistake${c.mistakes === 1 ? "" : "s"}`,
    `${c.blunders} blunder${c.blunders === 1 ? "" : "s"}`,
  ];
  return parts.join(", ");
}

function AccuracyTable({
  rows,
  labels,
  caption,
}: {
  rows: ReturnType<typeof byMotif>;
  labels: Record<string, string>;
  caption: string;
}) {
  const order = Object.keys(labels);
  const sorted = [...rows].sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key));
  return (
    <table className="table small accuracy">
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr>
          <th scope="col">{caption}</th>
          <th scope="col">Rated</th>
          <th scope="col">First try</th>
        </tr>
      </thead>
      <tbody>
        {sorted.map((row) => (
          <tr key={row.key}>
            <th scope="row">{labels[row.key] ?? row.key}</th>
            <td>{row.attempts}</td>
            <td>
              <span className="accuracy__bar" aria-hidden="true">
                <span style={{ width: percent(row.rate) }} />
              </span>
              {percent(row.rate)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function ProgressPage() {
  const progress = useProgress();
  const rating = useMemo(() => puzzleRating(progress.puzzles.attempts), [progress.puzzles.attempts]);
  const rated = useMemo(() => ratedAttempts(progress.puzzles.attempts), [progress.puzzles.attempts]);
  const days = useMemo(() => activity(progress), [progress]);
  const streak = streaks(days);
  const motifs = byMotif(progress.puzzles.attempts);
  const bands = byBand(progress.puzzles.attempts);
  const weak = weakest(progress.puzzles.attempts);
  const practice = practiceByLevel(progress);
  const totals = practice.reduce((t, r) => ({ win: t.win + r.win, draw: t.draw + r.draw, loss: t.loss + r.loss }), {
    win: 0,
    draw: 0,
    loss: 0,
  });
  const reviews = [...progress.reviews].reverse();
  const firstTry = rated.length ? rated.filter((a) => a.ok).length / rated.length : null;
  const empty = !progress.puzzles.attempts.length && !progress.practice.length && !progress.reviews.length;

  return (
    <div className="progress-page">
      <header className="explorer__intro">
        <h1 className="page__title">Progress</h1>
        <p className="muted">
          Kept in this browser only. It does not sync between devices or browsers: export it to keep a copy or to move
          it, and import it on the other device.
        </p>
      </header>

      {recordWasSetAside() ? (
        <div className="notice notice--error" role="alert">
          <p>
            The progress stored in this browser could not be read (it may be damaged, or from a newer version). It was
            kept aside, unchanged, under the storage key chess-mythlab-progress-unreadable, and a new record was
            started.
          </p>
        </div>
      ) : null}
      {lastSaveFailed() ? (
        <div className="notice notice--error" role="alert">
          <p>The browser refused to save progress (storage is full or blocked). Export now to keep what is shown.</p>
        </div>
      ) : null}

      <section className="progress__summary" aria-label="Summary">
        <div>
          <p className="progress__figure">{Math.round(rating.rating)}</p>
          <p className="small muted">
            Puzzle rating{rating.provisional ? ", provisional" : ""} (±{Math.round(rating.rd * 2)})
          </p>
        </div>
        <div>
          <p className="progress__figure">{progress.puzzles.solved.length.toLocaleString("en")}</p>
          <p className="small muted">Puzzles solved{firstTry === null ? "" : `, ${percent(firstTry)} first try`}</p>
        </div>
        <div>
          <p className="progress__figure">
            {streak.current} day{streak.current === 1 ? "" : "s"}
          </p>
          <p className="small muted">Current streak, best {streak.best}</p>
        </div>
        <div>
          <p className="progress__figure">
            {totals.win}–{totals.draw}–{totals.loss}
          </p>
          <p className="small muted">Practice wins, draws and losses</p>
        </div>
      </section>

      {empty ? (
        <div className="card">
          <p>
            Nothing recorded yet. Solve <a href="#/puzzles">puzzles</a>, play a <a href="#/practice">practice</a> game
            or review a game on the <a href="#/explorer">analysis board</a>, and it appears here.
          </p>
        </div>
      ) : null}

      <div className="progress__grid">
        <section className="card">
          <h2 className="card__title">Puzzle rating</h2>
          {rated.length ? (
            <RatingChart history={rating.history} />
          ) : (
            <p className="muted small">The rating starts at 1500 and moves after the first rated puzzle.</p>
          )}
          <p className="small muted">
            Glicko-2 against each puzzle&apos;s Lichess rating. Only the first try at a puzzle counts, and it counts as
            solved only without a wrong move, a hint or the shown solution. Provisional until the rating settles.
          </p>
        </section>

        <section className="card">
          <h2 className="card__title">By motif</h2>
          {motifs.length ? (
            <>
              <AccuracyTable rows={motifs} labels={MOTIF_LABELS} caption="Motif" />
              {weak.length ? (
                <p className="small">
                  Weakest so far: {weak.map((w) => `${MOTIF_LABELS[w.key] ?? w.key} (${percent(w.rate)})`).join(", ")}.{" "}
                  <a href="#/puzzles">Practise them</a> by choosing the motif on the Puzzles page.
                </p>
              ) : (
                <p className="small muted">Weak spots show once a motif has five rated puzzles.</p>
              )}
            </>
          ) : (
            <p className="muted small">No rated puzzles yet.</p>
          )}
        </section>

        <section className="card">
          <h2 className="card__title">By level</h2>
          {bands.length ? (
            <AccuracyTable rows={bands} labels={BAND_LABELS} caption="Level" />
          ) : (
            <p className="muted small">No rated puzzles yet.</p>
          )}
        </section>

        <section className="card">
          <h2 className="card__title">Activity</h2>
          <ActivityCalendar days={days} />
          <p className="small muted">
            A day counts when a puzzle is attempted, a practice game finishes or a game review completes.
          </p>
        </section>

        <section className="card">
          <h2 className="card__title">Practice results</h2>
          {practice.length ? (
            <table className="table small">
              <thead>
                <tr>
                  <th scope="col">Engine level</th>
                  <th scope="col">Won</th>
                  <th scope="col">Drawn</th>
                  <th scope="col">Lost</th>
                </tr>
              </thead>
              <tbody>
                {practice.map((row) => (
                  <tr key={row.level}>
                    <th scope="row">{levelById(row.level).label}</th>
                    <td>{row.win}</td>
                    <td>{row.draw}</td>
                    <td>{row.loss}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="muted small">
              No finished practice games yet. <a href="#/practice">Set up a position</a> and play it out.
            </p>
          )}
        </section>

        <section className="card">
          <h2 className="card__title">Reviewed games</h2>
          {reviews.length ? (
            <ul className="review-history">
              {reviews.slice(0, 30).map((r) => (
                <li key={r.key}>
                  <p className="review-history__title">
                    {r.title ?? "Untitled game"}{" "}
                    <span className="muted small">
                      {when(r.at)}, {Math.ceil(r.plies / 2)} moves
                    </span>
                  </p>
                  <p className="small">White: {sideText(r.white)}</p>
                  <p className="small">Black: {sideText(r.black)}</p>
                  {r.moves !== null ? (
                    <a className="small" href={explorerRoute(r.startFen, r.moves ? r.moves.split(" ") : [])}>
                      Open on the analysis board
                    </a>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted small">
              No reviews yet. Load a game on the <a href="#/explorer">analysis board</a> and run a review.
            </p>
          )}
        </section>
      </div>

      <section className="card">
        <h2 className="card__title">Back up and restore</h2>
        <p className="small muted">
          The export is a JSON file with the puzzle attempts, solved puzzles, practice results and review history (game
          titles and moves included). It stays on this device unless it is moved somewhere.
        </p>
        <ProgressBackup />
      </section>
    </div>
  );
}
