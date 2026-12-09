// Tutorial progress, kept only in this app's local storage on this computer.
// It is deliberately separate from project data: nothing here is sent to the backend or stored in the database,
// and resetting it changes nothing in any project.

export const PROGRESS_KEY = "cineforge.tutorial.v1";

export type TutorialProgress = {
  /** Lesson ids the user marked complete. */
  completed: string[];
  /** Where guided learning stopped (null before the first guided lesson). */
  lesson: string | null;
  step: number;
  updatedAt: string | null;
};

export const EMPTY_PROGRESS: TutorialProgress = { completed: [], lesson: null, step: 0, updatedAt: null };

export function loadProgress(): TutorialProgress {
  try {
    const text = window.localStorage.getItem(PROGRESS_KEY);
    if (!text) return { ...EMPTY_PROGRESS };
    const data = JSON.parse(text) as Partial<TutorialProgress>;
    return {
      completed: Array.isArray(data.completed) ? data.completed.filter((x): x is string => typeof x === "string") : [],
      lesson: typeof data.lesson === "string" ? data.lesson : null,
      step: typeof data.step === "number" && data.step >= 0 ? Math.floor(data.step) : 0,
      updatedAt: typeof data.updatedAt === "string" ? data.updatedAt : null,
    };
  } catch {
    return { ...EMPTY_PROGRESS };
  }
}

export function saveProgress(progress: TutorialProgress): TutorialProgress {
  const next = { ...progress, updatedAt: new Date().toISOString() };
  try {
    window.localStorage.setItem(PROGRESS_KEY, JSON.stringify(next));
  } catch {
    // Storage can be unavailable (private window, full disk); the tutorial still works for this session.
  }
  return next;
}

export function clearProgress(): TutorialProgress {
  try {
    window.localStorage.removeItem(PROGRESS_KEY);
  } catch {
    // ignore
  }
  return { ...EMPTY_PROGRESS };
}
