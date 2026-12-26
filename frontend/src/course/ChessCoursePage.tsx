// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Learn: an interactive course built from the book "Chess Step by Step". A
// lesson map and a lesson player on one page, laid out like the other
// trainers. No network calls; progress stays in this browser.

import { useEffect, useRef, useState, type ChangeEvent } from "react";

import { MiniBoard } from "../experiments/MiniBoard";
import { COURSE } from "./lessons";
import {
  type CourseProgress,
  downloadProgress,
  emptyProgress,
  loadProgress,
  mergeProgress,
  parseProgress,
  recordLesson,
  removeSetAside,
  saveProgress,
  starsFor,
} from "./progress";
import { StepView, type StepParts } from "./steps";
import type { Lesson, Unit } from "./types";
import "./course.css";

/** Kept for callers that pass props; the page needs none. */
export type ChessCoursePageProps = Record<string, never>;

interface FlatLesson {
  unit: Unit;
  unitNumber: number;
  lesson: Lesson;
  key: string;
  index: number;
}

const FLAT: FlatLesson[] = COURSE.flatMap((unit, u) =>
  unit.lessons.map((lesson) => ({ unit, unitNumber: u + 1, lesson, key: `${unit.id}/${lesson.id}` })),
).map((x, index) => ({ ...x, index }));

const STATUS = {
  done: "status-tag status-tag--available",
  open: "status-tag status-tag--partial",
  locked: "status-tag status-tag--planned",
} as const;

// The hero boards: the first move of the knight fork lesson, before and after.
const FORK_BEFORE = "r3k3/pp3ppp/8/3N4/8/8/PPP2PPP/4K3 w - - 0 1";
const FORK_AFTER = "r3k3/ppN2ppp/8/8/8/8/PPP2PPP/4K3 b - - 1 1";

function starsText(n: number): string {
  return `${n} of 3 stars`;
}

export default function ChessCoursePage() {
  const [loaded] = useState(loadProgress);
  const [progress, setProgress] = useState<CourseProgress>(loaded.progress);
  const stored = useRef(loaded.progress);
  const canSave = useRef(loaded.canSave);
  const [unreadable, setUnreadable] = useState(loaded.unreadable);
  const [saveFailed, setSaveFailed] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [note, setNote] = useState<string | null>(null);

  // Save changes only: opening the page must never write over what is stored.
  useEffect(() => {
    if (progress === stored.current) return;
    if (canSave.current && saveProgress(progress)) {
      stored.current = progress;
      setSaveFailed(false);
    } else {
      setSaveFailed(true);
    }
  }, [progress]);

  const reset = () => {
    removeSetAside();
    canSave.current = true;
    setUnreadable(false);
    setProgress(emptyProgress());
  };

  const item = open === null ? undefined : FLAT[open];
  if (item) {
    return (
      <LessonPlayer
        key={item.key}
        item={item}
        onExit={() => setOpen(null)}
        onFinish={(stars) => setProgress((p) => recordLesson(p, item.key, stars))}
        onNext={item.index + 1 < FLAT.length ? () => setOpen(item.index + 1) : undefined}
      />
    );
  }

  const unlocked = (i: number) => {
    const previous = FLAT[i - 1];
    const own = FLAT[i];
    return progress.unlockAll || i === 0 || (!!previous && !!progress.lessons[previous.key]) || (!!own && !!progress.lessons[own.key]);
  };
  const doneCount = FLAT.filter((f) => progress.lessons[f.key]).length;
  const starCount = FLAT.reduce((sum, f) => sum + (progress.lessons[f.key]?.stars ?? 0), 0);
  const nextLesson = FLAT.find((f) => !progress.lessons[f.key]);

  return (
    <div className="home course">
      {unreadable ? (
        <div className="notice notice--error" role="alert">
          <p>
            The course progress stored in this browser could not be read (it may be damaged, or from a newer version).
            It has been kept, and the course starts from the first lesson for now.
          </p>
        </div>
      ) : null}
      {saveFailed ? (
        <div className="notice notice--error" role="alert">
          <p>New course progress cannot be saved in this browser. Export it below to keep a copy.</p>
        </div>
      ) : null}
      <section className="hero" aria-labelledby="course-title">
        <div className="hero__text">
          <h1 id="course-title" className="hero__title">
            Learn chess one move at a time.
          </h1>
          <p className="hero__lede">
            {FLAT.length} short lessons in {COURSE.length} units, from how the pieces move to tactics, endgames,
            strategy and master level theory and classic games. You make every move on the board yourself, and each answer comes with a one-line reason.
          </p>
          <div className="hero__actions">
            {nextLesson ? (
              <button type="button" className="button button--primary button--large" onClick={() => setOpen(nextLesson.index)}>
                {doneCount === 0 ? "Start the first lesson" : `Continue: ${nextLesson.lesson.title}`}
              </button>
            ) : null}
            <a className="button button--large" href="#/puzzles">
              Solve puzzles
            </a>
          </div>
          <p className="small muted course__tally">
            {doneCount} of {FLAT.length} lessons done, {starCount} of {FLAT.length * 3} stars.
          </p>
        </div>
        <figure className="hero__pair">
          <div className="hero__boards">
            <MiniBoard id="course-before" fen={FORK_BEFORE} label="Your move" caption="White to play and win the rook." />
            <MiniBoard id="course-after" fen={FORK_AFTER} label="Knight fork" caption="Nc7+ attacks king and rook." highlight={["c7"]} />
          </div>
          <figcaption className="hero__caption">
            Find the move on the board. Right or wrong, you learn why, and the next lesson opens when you finish.
          </figcaption>
        </figure>
      </section>

      <section className="home__section" aria-labelledby="units-title">
        <h2 id="units-title" className="section__title">
          The units, from first moves to master level
        </h2>
        <ol className="steps course__units">
          {COURSE.map((unit) => {
            const lessons = FLAT.filter((f) => f.unit.id === unit.id);
            const done = lessons.filter((f) => progress.lessons[f.key]).length;
            const first = lessons[0];
            const reachable = !!first && unlocked(first.index);
            const status = done === lessons.length ? "done" : reachable ? "open" : "locked";
            const text = status === "done" ? "Completed" : status === "open" ? `${done} of ${lessons.length} done` : "Locked";
            return (
              <li key={unit.id} className="steps__item">
                <div className="steps__head">
                  <h3 className="steps__title">{unit.title}</h3>
                  <span className={STATUS[status]}>{text}</span>
                </div>
                <p>{unit.summary}</p>
              </li>
            );
          })}
        </ol>
      </section>

      {COURSE.map((unit, u) => (
        <section key={unit.id} className="home__section" aria-labelledby={`course-unit-${unit.id}`}>
          <p className="small muted course__eyebrow">Unit {u + 1}</p>
          <h2 id={`course-unit-${unit.id}`} className="section__title">
            {unit.title}
          </h2>
          <ul className="questions">
            {FLAT.filter((f) => f.unit.id === unit.id).map((f) => {
              const rec = progress.lessons[f.key];
              const can = unlocked(f.index);
              const isNext = nextLesson?.key === f.key;
              return (
                <li key={f.key} className="questions__row">
                  <div>
                    <p className="questions__question">{f.lesson.title}</p>
                    <p className="small muted">
                      {rec ? (
                        <span className={STATUS.done}>Completed, {starsText(rec.stars)}</span>
                      ) : can ? (
                        `${f.lesson.steps.length} steps`
                      ) : (
                        <span className={STATUS.locked}>Locked until you finish the lesson before it</span>
                      )}
                    </p>
                  </div>
                  <div className="questions__action">
                    {can ? (
                      <button type="button" className={isNext ? "button button--primary" : "button"} onClick={() => setOpen(f.index)}>
                        {rec ? "Play again" : isNext && doneCount > 0 ? "Continue" : "Start"}
                      </button>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ))}

      <ProgressTools progress={progress} setProgress={setProgress} onReset={reset} setNote={setNote} note={note} />
    </div>
  );
}

function ProgressTools({
  progress,
  setProgress,
  onReset,
  setNote,
  note,
}: {
  progress: CourseProgress;
  setProgress: (p: CourseProgress) => void;
  onReset: () => void;
  setNote: (s: string | null) => void;
  note: string | null;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [incoming, setIncoming] = useState<CourseProgress | null>(null);
  const lessonCount = (p: CourseProgress) => {
    const n = Object.keys(p.lessons).length;
    return `${n} completed ${n === 1 ? "lesson" : "lessons"}`;
  };
  const onFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setIncoming(null);
    setNote(null);
    if (file.size > 200_000) {
      setNote("That file is too large to be a course progress file.");
      return;
    }
    try {
      const p = parseProgress(JSON.parse(await file.text()));
      if (!p) {
        setNote("That file is not a Chess MythLab course progress file.");
        return;
      }
      setIncoming(p);
    } catch {
      setNote("Could not read that file.");
    }
  };
  return (
    <section className="home__section" aria-labelledby="course-progress-title">
      <h2 id="course-progress-title" className="section__title">
        Your course progress
      </h2>
      <div className="questions__row">
        <div>
          <p className="questions__question">Saved in this browser</p>
          <p className="small muted">Export a copy to keep it safe or to move it to another browser, and import it there.</p>
        </div>
        <div className="questions__action toolbar">
          <button type="button" className="button" onClick={() => downloadProgress(progress)}>
            Export
          </button>
          <button type="button" className="button" onClick={() => fileRef.current?.click()}>
            Import
          </button>
          <input ref={fileRef} type="file" accept="application/json,.json" hidden onChange={onFile} />
        </div>
      </div>
      {incoming ? (
        <div className="questions__row" role="group" aria-label="Import course progress">
          <div>
            <p className="questions__question">The file has {lessonCount(incoming)}</p>
            <p className="small muted">
              Merge keeps everything in this browser and adds the file, with the best stars for each lesson. Replace
              removes what is here first.
            </p>
          </div>
          <div className="questions__action toolbar">
            <button
              type="button"
              className="button button--primary"
              onClick={() => {
                const merged = mergeProgress(progress, incoming);
                setProgress(merged);
                setIncoming(null);
                setNote(`Merged. This browser now has ${lessonCount(merged)}.`);
              }}
            >
              Merge
            </button>
            <button
              type="button"
              className="button"
              onClick={() => {
                if (!window.confirm("Replace all course progress in this browser with the file?")) return;
                setProgress(incoming);
                setIncoming(null);
                setNote(`Replaced. This browser now has ${lessonCount(incoming)}.`);
              }}
            >
              Replace
            </button>
            <button type="button" className="button button--quiet" onClick={() => setIncoming(null)}>
              Cancel
            </button>
          </div>
        </div>
      ) : null}
      <div className="questions__row">
        <div>
          <p className="questions__question">Open every lesson</p>
          <p className="small muted">Lessons normally open one at a time. Turn this on to jump to any lesson.</p>
        </div>
        <div className="questions__action">
          <label className="check course__check">
            <input
              type="checkbox"
              checked={progress.unlockAll}
              onChange={(e) => setProgress({ ...progress, unlockAll: e.target.checked, updatedAt: new Date().toISOString() })}
            />
            Unlock all lessons
          </label>
        </div>
      </div>
      <div className="questions__row">
        <div>
          <p className="questions__question">Start over</p>
          <p className="small muted">Deletes the course progress kept in this browser.</p>
        </div>
        <div className="questions__action">
          <button
            type="button"
            className="button button--quiet"
            onClick={() => {
              if (window.confirm("Delete all course progress in this browser?")) {
                onReset();
                setNote("Progress reset.");
              }
            }}
          >
            Reset
          </button>
        </div>
      </div>
      {note ? (
        <p className="small muted course__note" role="status">
          {note}
        </p>
      ) : null}
    </section>
  );
}

function LessonPlayer({
  item,
  onExit,
  onFinish,
  onNext,
}: {
  item: FlatLesson;
  onExit: () => void;
  onFinish: (stars: 1 | 2 | 3) => void;
  onNext?: () => void;
}) {
  const { lesson, unit, unitNumber } = item;
  const [index, setIndex] = useState(0);
  const [complete, setComplete] = useState(false);
  const [mistakes, setMistakes] = useState(0);
  const [finished, setFinished] = useState(false);
  const total = lesson.steps.length;
  const stars = starsFor(mistakes);
  const step = lesson.steps[index];

  const next = () => {
    if (index + 1 < total) {
      setIndex(index + 1);
      setComplete(false);
    } else {
      setFinished(true);
      onFinish(stars);
    }
  };

  const header = (
    <header className="explorer__intro course__header">
      <div className="toolbar">
        <button type="button" className="button button--quiet button--small" onClick={onExit}>
          {"\u2190"} All lessons
        </button>
      </div>
      <p className="small muted course__eyebrow">
        Unit {unitNumber}: {unit.title}
      </p>
      <h1 className="page__title">{lesson.title}</h1>
    </header>
  );

  const stepBar = (
    <div className="course__stepbar">
      <div className="course__stepline">
        <span className="small muted">{finished ? "Lesson complete" : `Step ${index + 1} of ${total}`}</span>
        {mistakes > 0 && !finished ? (
          <span className="small muted">
            {mistakes} {mistakes === 1 ? "mistake" : "mistakes"}
          </span>
        ) : null}
      </div>
      <div className="progress" aria-hidden="true">
        <div className="progress__bar" style={{ width: `${((finished ? total : index) / total) * 100}%` }} />
      </div>
    </div>
  );

  if (finished || !step) {
    return (
      <div className="practice-page course">
        {header}
        <div className="course__solo course__panel">
          {stepBar}
          <p className="questions__question course__finish">{starsText(stars)}</p>
          <p className="course__text">
            {mistakes === 0
              ? "No mistakes. Perfect."
              : `${mistakes} ${mistakes === 1 ? "mistake" : "mistakes"}. Play it again any time for three stars.`}
          </p>
          <div className="toolbar">
            {onNext ? (
              <button type="button" className="button button--primary" onClick={onNext}>
                Next lesson
              </button>
            ) : null}
            <button type="button" className="button" onClick={onExit}>
              All lessons
            </button>
          </div>
        </div>
      </div>
    );
  }

  const continueBar = (
    <div className="toolbar course__continue">
      <button type="button" className="button button--primary" onClick={next} disabled={!complete}>
        {index + 1 < total ? "Continue" : "Finish lesson"}
      </button>
    </div>
  );

  const frame = ({ board, under, panel }: StepParts) => {
    const content = (
      <>
        {stepBar}
        {panel}
        {continueBar}
      </>
    );
    return board ? (
      <div className="practice">
        <section className="practice__board" aria-label="Board">
          {board}
          {under}
        </section>
        <div className="practice__panel course__panel">{content}</div>
      </div>
    ) : (
      <div className="course__solo course__panel">{content}</div>
    );
  };

  return (
    <div className="practice-page course">
      {header}
      <StepView
        key={index}
        step={step}
        frame={frame}
        onMistake={() => setMistakes((m) => m + 1)}
        onComplete={() => setComplete(true)}
      />
    </div>
  );
}
