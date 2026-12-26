// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Learning progress for the course. Kept only in this browser (localStorage),
// with a versioned JSON export/import. Separate from any research data.

export const PROGRESS_FORMAT = 'chess-mythlab-course-progress';
export const PROGRESS_VERSION = 1;
const STORAGE_KEY = 'chess-mythlab.course.progress.v1';
/** Where a stored record this version cannot read is kept, unchanged. */
export const SET_ASIDE_KEY = 'chess-mythlab.course.progress.unreadable';

export interface LessonRecord {
  stars: 1 | 2 | 3;
  completedAt: string; // ISO date
}

export interface CourseProgress {
  format: typeof PROGRESS_FORMAT;
  version: typeof PROGRESS_VERSION;
  lessons: Record<string, LessonRecord>; // key: "unitId/lessonId"
  unlockAll: boolean;
  updatedAt: string;
}

export function emptyProgress(): CourseProgress {
  return { format: PROGRESS_FORMAT, version: PROGRESS_VERSION, lessons: {}, unlockAll: false, updatedAt: new Date().toISOString() };
}

/** Returns a clean progress object, or null if the data is not ours. */
export function parseProgress(raw: unknown): CourseProgress | null {
  if (!raw || typeof raw !== 'object') return null;
  const p = raw as Partial<CourseProgress>;
  if (p.format !== PROGRESS_FORMAT || p.version !== PROGRESS_VERSION) return null;
  const lessons: Record<string, LessonRecord> = {};
  if (p.lessons && typeof p.lessons === 'object') {
    for (const [key, rec] of Object.entries(p.lessons)) {
      const r = rec as Partial<LessonRecord>;
      if (typeof key === 'string' && key.length < 100 && (r.stars === 1 || r.stars === 2 || r.stars === 3)) {
        lessons[key] = { stars: r.stars, completedAt: typeof r.completedAt === 'string' ? r.completedAt.slice(0, 40) : '' };
      }
    }
  }
  return { format: PROGRESS_FORMAT, version: PROGRESS_VERSION, lessons, unlockAll: p.unlockAll === true, updatedAt: typeof p.updatedAt === 'string' ? p.updatedAt.slice(0, 40) : new Date().toISOString() };
}

export interface LoadedProgress {
  progress: CourseProgress;
  /** A stored record could not be read (damaged, or from a newer version). */
  unreadable: boolean;
  /** False when that record could not be copied aside, so saving would destroy it. */
  canSave: boolean;
}

/** Read the stored record. One that cannot be read is copied to SET_ASIDE_KEY, never just replaced. */
export function loadProgress(): LoadedProgress {
  let text: string | null;
  try {
    text = window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return { progress: emptyProgress(), unreadable: false, canSave: true };
  }
  if (!text) return { progress: emptyProgress(), unreadable: false, canSave: true };
  try {
    const progress = parseProgress(JSON.parse(text));
    if (progress) return { progress, unreadable: false, canSave: true };
  } catch {
    // Not JSON: treated like any other unreadable record below.
  }
  try {
    window.localStorage.setItem(SET_ASIDE_KEY, text);
    return { progress: emptyProgress(), unreadable: true, canSave: true };
  } catch {
    return { progress: emptyProgress(), unreadable: true, canSave: false };
  }
}

/** False when the browser refused (storage full or blocked): progress then lasts for this visit only. */
export function saveProgress(p: CourseProgress): boolean {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(p));
    return true;
  } catch {
    return false;
  }
}

export function removeSetAside(): void {
  try {
    window.localStorage.removeItem(SET_ASIDE_KEY);
  } catch {
    // Storage blocked: there is nothing to remove.
  }
}

/** Both records together: every finished lesson, with its best stars and latest date. */
export function mergeProgress(a: CourseProgress, b: CourseProgress): CourseProgress {
  const lessons = { ...a.lessons };
  for (const [key, rec] of Object.entries(b.lessons)) {
    const old = lessons[key];
    lessons[key] = old
      ? {
          stars: old.stars > rec.stars ? old.stars : rec.stars,
          completedAt: old.completedAt > rec.completedAt ? old.completedAt : rec.completedAt,
        }
      : rec;
  }
  return { ...a, lessons, unlockAll: a.unlockAll || b.unlockAll, updatedAt: new Date().toISOString() };
}

export function recordLesson(p: CourseProgress, key: string, stars: 1 | 2 | 3): CourseProgress {
  const old = p.lessons[key];
  const best = (old && old.stars > stars ? old.stars : stars) as 1 | 2 | 3;
  const now = new Date().toISOString();
  return { ...p, lessons: { ...p.lessons, [key]: { stars: best, completedAt: now } }, updatedAt: now };
}

export function downloadProgress(p: CourseProgress): void {
  const blob = new Blob([JSON.stringify(p, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `chess-mythlab-course-progress-${new Date().toISOString().slice(0, 10)}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function starsFor(mistakes: number): 1 | 2 | 3 {
  if (mistakes === 0) return 3;
  if (mistakes <= 2) return 2;
  return 1;
}
