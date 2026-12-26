// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The first page a visitor sees: what the lab is, how a test works, what can be
// tested today and what is still being built. Nothing is shown as available
// unless it works now, and on the public static site nothing is offered that
// needs the local research lab.

import { EXAMPLE_QUESTIONS, type Status } from "../experiments/examples";
import { MiniBoard } from "../experiments/MiniBoard";
import { useSession } from "../services/session";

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

const IN_THE_LAB = "In the local lab";

export function HomePage() {
  const { isStatic } = useSession();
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
              {isStatic ? "Read published tests" : "Test a chess belief"}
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
        {isStatic ? (
          <p className="muted home__later">
            Tests are built and run in the local research lab. This site publishes the results and the analysis board.
          </p>
        ) : null}
        <ol className="steps">
          {STEPS.map((step) => (
            <li key={step.title} className="steps__item">
              <div className="steps__head">
                <h3 className="steps__title">{step.title}</h3>
                {isStatic && step.status !== "planned" ? (
                  <StatusTag status="partial" text={IN_THE_LAB} />
                ) : (
                  <StatusTag status={step.status} />
                )}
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
                {q.ask && isStatic ? (
                  <StatusTag status="partial" text={IN_THE_LAB} />
                ) : q.ask ? (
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
              {isStatic
                ? "Play through a game, or paste a FEN for one position or a PGN for a whole game, then review it with Stockfish running in the browser."
                : "Play through a game, paste a FEN for one position or a PGN for a whole game, and ask Stockfish for its view."}
            </p>
          </div>
          <div className="questions__action">
            <a className="button" href="#/explorer">
              Open the board
            </a>
          </div>
        </div>
        <div className="questions__row">
          <div>
            <p className="questions__question">Practice</p>
            <p className="small muted">
              Set up any position, from a textbook endgame to a middlegame from a real game, and play it out against
              Stockfish at six strengths. The engine runs in the browser.
            </p>
          </div>
          <div className="questions__action">
            <a className="button" href="#/practice">
              Set up a position
            </a>
          </div>
        </div>
        <div className="questions__row">
          <div>
            <p className="questions__question">Puzzles</p>
            <p className="small muted">
              Tactics from real games at six levels, balanced across forks, pins, skewers, sacrifices, discovered
              attacks, checkmates and more, from the Lichess puzzle database.
            </p>
          </div>
          <div className="questions__action">
            <a className="button" href="#/puzzles">
              Solve puzzles
            </a>
          </div>
        </div>
        <div className="questions__row">
          <div>
            <p className="questions__question">Learn</p>
            <p className="small muted">
              An interactive course of short lessons, from how the pieces move to master level theory, played out on the
              board with a reason for every answer.
            </p>
          </div>
          <div className="questions__action">
            <a className="button" href="#/learn">
              Open the course
            </a>
          </div>
        </div>
        <div className="questions__row">
          <div>
            <p className="questions__question">Progress</p>
            <p className="small muted">
              A puzzle rating, accuracy by motif, streaks, practice results and reviewed games, kept in this browser
              with export and import.
            </p>
          </div>
          <div className="questions__action">
            <a className="button" href="#/progress">
              See progress
            </a>
          </div>
        </div>
      </section>
    </div>
  );
}
