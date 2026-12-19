// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The first page a visitor sees: what the lab is, how a test works, what can be
// tested today and what is still being built. Nothing is shown as available
// unless it works now.

import { EXAMPLE_QUESTIONS, type Status } from "../experiments/examples";
import { MiniBoard } from "../experiments/MiniBoard";

// A constructed open middlegame: White has the bishop pair on c3 and f3. The twin
// is the same position with knights on those squares, which is exactly what the
// bishop pair template builds from real games.
const WITH_BISHOPS = "r4rk1/pp3ppp/2n1b3/2p5/4P3/2B2B2/PP3PPP/3R1RK1 w - - 0 1";
const WITH_KNIGHTS = "r4rk1/pp3ppp/2n1b3/2p5/4P3/2N2N2/PP3PPP/3R1RK1 w - - 0 1";

const STATUS_TEXT: Record<Status, string> = {
  available: "Available",
  partial: "Partly available",
  planned: "In development",
};

function StatusTag({ status, text }: { status: Status; text?: string }) {
  return <span className={`status-tag status-tag--${status}`}>{text ?? STATUS_TEXT[status]}</span>;
}

const STEPS: { title: string; body: string; status: Status; note?: string }[] = [
  {
    title: "Choose a question",
    body: "Pick a chess principle, or type one in plain words. The lab matches it to a test it knows how to run and lists any words it did not understand.",
    status: "available",
  },
  {
    title: "Explore the data",
    body: "Positions come from datasets: samples of real games or imported positions, each with a record of where it came from and how it was sampled.",
    status: "available",
  },
  {
    title: "Run an experiment",
    body: "The lab builds matched pairs of positions, checks that every one is legal and fair, and locks the plan before anything is measured.",
    status: "partial",
    note: "Building and locking work now. Measuring the locked positions with Stockfish is in development.",
  },
  {
    title: "Examine the evidence",
    body: "Results will show the measured difference, how uncertain it is, and whether the evidence supports the belief, contradicts it or cannot settle it.",
    status: "planned",
  },
];

export const experimentLink = (question: string) => `#/experiments?question=${encodeURIComponent(question)}`;

export function HomePage() {
  return (
    <div className="home">
      <section className="hero" aria-labelledby="hero-title">
        <div className="hero__text">
          <h1 id="hero-title" className="hero__title">
            Turn chess beliefs into measurable evidence.
          </h1>
          <p className="hero__lede">
            Players repeat principles like “the bishop pair beats two knights” without ever seeing them tested. Chess
            MythLab takes a principle, finds real positions where it applies, changes only the thing the principle is
            about, and measures what difference it makes.
          </p>
          <div className="hero__actions">
            <a className="button button--primary button--large" href="#/experiments">
              Test a chess belief
            </a>
            <a className="button button--large" href="#/explorer">
              Analyse a position
            </a>
          </div>
        </div>
        <figure className="hero__pair">
          <div className="hero__boards">
            <MiniBoard id="hero-bishops" fen={WITH_BISHOPS} label="Bishop pair" caption="White has both bishops." />
            <MiniBoard
              id="hero-knights"
              fen={WITH_KNIGHTS}
              label="Two knights"
              caption="Knights on the same squares."
              highlight={["c3", "f3"]}
            />
          </div>
          <figcaption className="hero__caption">
            One position, one change. Repeat that across hundreds of real games and the principle has to stand up to
            the numbers.
          </figcaption>
        </figure>
      </section>

      <section className="home__section" aria-labelledby="how-title">
        <h2 id="how-title" className="section__title">
          How a test works
        </h2>
        <ol className="steps">
          {STEPS.map((step) => (
            <li key={step.title} className="steps__item">
              <div className="steps__head">
                <h3 className="steps__title">{step.title}</h3>
                <StatusTag status={step.status} />
              </div>
              <p>{step.body}</p>
              {step.note ? <p className="small muted">{step.note}</p> : null}
            </li>
          ))}
        </ol>
      </section>

      <section className="home__section" aria-labelledby="questions-title">
        <h2 id="questions-title" className="section__title">
          Questions to test
        </h2>
        <ul className="questions">
          {EXAMPLE_QUESTIONS.map((q) => (
            <li key={q.question} className="questions__row">
              <div>
                <p className="questions__question">{q.question}</p>
                <p className="small muted">{q.method}</p>
              </div>
              <div className="questions__action">
                {q.ask ? (
                  <a className="button" href={experimentLink(q.ask)}>
                    Build this test
                  </a>
                ) : (
                  <StatusTag status="planned" />
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="home__section" aria-labelledby="players-title">
        <h2 id="players-title" className="section__title">
          Analyse games and positions
        </h2>
        <div className="questions__row">
          <div>
            <p className="questions__question">Analysis board</p>
            <p className="small muted">
              Play through a game, paste a FEN for one position or a PGN for a whole game, and ask Stockfish for its
              view.
            </p>
          </div>
          <div className="questions__action">
            <a className="button" href="#/explorer">
              Open the board
            </a>
          </div>
        </div>
        <p className="small muted home__later">
          Puzzles, full game review and practice from custom positions are in development.
        </p>
      </section>
    </div>
  );
}
