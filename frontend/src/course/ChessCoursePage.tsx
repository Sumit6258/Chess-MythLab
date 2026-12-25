// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useEffect, useMemo, useRef, useState, type ChangeEvent, type ReactNode } from 'react';
import { COURSE } from './lessons';
import { StepView } from './steps';
import {
  downloadProgress,
  emptyProgress,
  loadProgress,
  parseProgress,
  recordLesson,
  saveProgress,
  starsFor,
  type CourseProgress,
} from './progress';
import type { Lesson, Unit } from './types';
import './course.css';

// Chess MythLab interactive course: one page with a lesson map and a lesson
// player. No accounts, no network calls; progress stays in this browser.

export interface ChessCoursePageProps {
  /** Draw pieces with your own set. Receives a FEN letter ("K", "p", ...) and must draw inside a 100x100 box. */
  renderPiece?: (piece: string) => ReactNode;
}

interface FlatLesson {
  unit: Unit;
  lesson: Lesson;
  key: string;
  index: number;
}

const FLAT: FlatLesson[] = COURSE.flatMap((unit) => unit.lessons.map((lesson) => ({ unit, lesson, key: `${unit.id}/${lesson.id}` }))).map(
  (x, index) => ({ ...x, index }),
);

function Stars({ n, of = 3 }: { n: number; of?: number }) {
  return (
    <span className="cc-stars" aria-label={`${n} of ${of} stars`}>
      {Array.from({ length: of }, (_, i) => (
        <span key={i} className={i < n ? 'cc-star-on' : 'cc-star-off'}>
          {'\u2605'}
        </span>
      ))}
    </span>
  );
}

export default function ChessCoursePage({ renderPiece }: ChessCoursePageProps) {
  const [progress, setProgress] = useState<CourseProgress>(() => loadProgress());
  const [open, setOpen] = useState<number | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => saveProgress(progress), [progress]);

  const unlocked = (i: number) => progress.unlockAll || i === 0 || !!progress.lessons[FLAT[i - 1]!.key] || !!progress.lessons[FLAT[i]!.key];
  const doneCount = FLAT.filter((f) => progress.lessons[f.key]).length;
  const starCount = FLAT.reduce((sum, f) => sum + (progress.lessons[f.key]?.stars ?? 0), 0);
  const nextIndex = FLAT.findIndex((f) => !progress.lessons[f.key]);

  if (open !== null) {
    const item = FLAT[open]!;
    return (
      <div className="cc-root">
        <LessonPlayer
          key={item.key + open}
          item={item}
          renderPiece={renderPiece}
          onExit={() => setOpen(null)}
          onFinish={(stars) => setProgress((p) => recordLesson(p, item.key, stars))}
          onNext={open + 1 < FLAT.length ? () => setOpen(open + 1) : undefined}
        />
      </div>
    );
  }

  return (
    <div className="cc-root">
      <header className="cc-header">
        <div>
          <h1 className="cc-title">Chess course</h1>
          <p className="cc-sub">Learn by playing the moves yourself. Short lessons, from the rules to endgames.</p>
        </div>
        <div className="cc-stats">
          <div>
            <strong>{doneCount}</strong> / {FLAT.length} lessons
          </div>
          <div>
            <strong>{starCount}</strong> / {FLAT.length * 3} stars
          </div>
        </div>
      </header>
      <div className="cc-progressbar" aria-hidden="true">
        <div style={{ width: `${(doneCount / FLAT.length) * 100}%` }} />
      </div>
      {nextIndex >= 0 && (
        <button type="button" className="cc-btn cc-btn-primary cc-continue-course" onClick={() => setOpen(nextIndex)}>
          {doneCount === 0 ? 'Start the first lesson' : `Continue: ${FLAT[nextIndex]!.lesson.title}`}
        </button>
      )}

      <div className="cc-units">
        {COURSE.map((unit, u) => (
          <section key={unit.id} className="cc-unit">
            <h2 className="cc-unit-title">
              <span className="cc-unit-no">{u + 1}</span> {unit.title}
            </h2>
            <p className="cc-unit-summary">{unit.summary}</p>
            <div className="cc-lessons">
              {unit.lessons.map((lesson) => {
                const f = FLAT.find((x) => x.key === `${unit.id}/${lesson.id}`)!;
                const rec = progress.lessons[f.key];
                const can = unlocked(f.index);
                return (
                  <button
                    key={lesson.id}
                    type="button"
                    className={'cc-lesson' + (rec ? ' cc-lesson-done' : '') + (can ? '' : ' cc-lesson-locked')}
                    disabled={!can}
                    onClick={() => setOpen(f.index)}
                    title={can ? '' : 'Finish the lesson before this one to unlock it'}
                  >
                    <span className="cc-lesson-title">{lesson.title}</span>
                    <span className="cc-lesson-meta">{rec ? <Stars n={rec.stars} /> : can ? `${lesson.steps.length} steps` : 'Locked'}</span>
                  </button>
                );
              })}
            </div>
          </section>
        ))}
      </div>

      <ProgressTools progress={progress} setProgress={setProgress} setNote={setNote} />
      {note && <p className="cc-note">{note}</p>}
    </div>
  );
}

function ProgressTools({
  progress,
  setProgress,
  setNote,
}: {
  progress: CourseProgress;
  setProgress: (p: CourseProgress) => void;
  setNote: (s: string | null) => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const onFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > 200_000) {
      setNote('That file is too large to be a course progress file.');
      return;
    }
    try {
      const p = parseProgress(JSON.parse(await file.text()));
      if (!p) {
        setNote('That file is not a Chess MythLab course progress file.');
        return;
      }
      if (!window.confirm('Replace your current course progress with the imported file?')) return;
      setProgress(p);
      setNote(`Imported progress: ${Object.keys(p.lessons).length} lessons completed.`);
    } catch {
      setNote('Could not read that file.');
    }
  };
  return (
    <footer className="cc-tools">
      <span className="cc-tools-label">Your progress is saved in this browser only.</span>
      <button type="button" className="cc-btn cc-btn-quiet" onClick={() => downloadProgress(progress)}>
        Export
      </button>
      <button type="button" className="cc-btn cc-btn-quiet" onClick={() => fileRef.current?.click()}>
        Import
      </button>
      <input ref={fileRef} type="file" accept="application/json,.json" hidden onChange={onFile} />
      <label className="cc-check">
        <input type="checkbox" checked={progress.unlockAll} onChange={(e) => setProgress({ ...progress, unlockAll: e.target.checked, updatedAt: new Date().toISOString() })} />
        Unlock all lessons
      </label>
      <button
        type="button"
        className="cc-btn cc-btn-quiet"
        onClick={() => {
          if (window.confirm('Delete all course progress in this browser?')) {
            setProgress(emptyProgress());
            setNote('Progress reset.');
          }
        }}
      >
        Reset
      </button>
    </footer>
  );
}

function LessonPlayer({
  item,
  renderPiece,
  onExit,
  onFinish,
  onNext,
}: {
  item: FlatLesson;
  renderPiece?: (piece: string) => ReactNode;
  onExit: () => void;
  onFinish: (stars: 1 | 2 | 3) => void;
  onNext?: () => void;
}) {
  const { lesson, unit } = item;
  const [index, setIndex] = useState(0);
  const [complete, setComplete] = useState(false);
  const [mistakes, setMistakes] = useState(0);
  const [finished, setFinished] = useState(false);
  const total = lesson.steps.length;
  const stars = useMemo(() => starsFor(mistakes), [mistakes]);

  const next = () => {
    if (index + 1 < total) {
      setIndex(index + 1);
      setComplete(false);
    } else {
      setFinished(true);
      onFinish(stars);
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Enter' && complete && !finished && (e.target as HTMLElement)?.tagName !== 'BUTTON') next();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  return (
    <div className="cc-player">
      <div className="cc-player-top">
        <button type="button" className="cc-btn cc-btn-quiet" onClick={onExit}>
          {'\u2190'} All lessons
        </button>
        <div className="cc-player-title">
          <span className="cc-player-unit">{unit.title}</span>
          <span className="cc-player-lesson">{lesson.title}</span>
        </div>
      </div>
      <div className="cc-dots" aria-label={`Step ${Math.min(index + 1, total)} of ${total}`}>
        {lesson.steps.map((_, i) => (
          <span key={i} className={'cc-dot' + (i < index || finished ? ' cc-dot-done' : i === index ? ' cc-dot-now' : '')} />
        ))}
      </div>

      {finished ? (
        <div className="cc-finish">
          <h2>Lesson complete</h2>
          <Stars n={stars} />
          <p>{mistakes === 0 ? 'No mistakes. Perfect.' : `${mistakes} ${mistakes === 1 ? 'mistake' : 'mistakes'}. Play it again any time for three stars.`}</p>
          <div className="cc-row cc-row-center">
            <button type="button" className="cc-btn cc-btn-quiet" onClick={onExit}>
              All lessons
            </button>
            {onNext && (
              <button type="button" className="cc-btn cc-btn-primary" onClick={onNext}>
                Next lesson
              </button>
            )}
          </div>
        </div>
      ) : (
        <>
          <StepView
            key={index}
            step={lesson.steps[index]!}
            renderPiece={renderPiece}
            onMistake={() => setMistakes((m) => m + 1)}
            onComplete={() => setComplete(true)}
          />
          <div className="cc-row cc-row-end">
            <button type="button" className="cc-btn cc-btn-primary" onClick={next} disabled={!complete}>
              {index + 1 < total ? 'Continue' : 'Finish lesson'}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
