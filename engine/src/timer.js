/* Engaged-time tracking.
 *
 * Counts a second only if there was user input within the last IDLE_MS.
 * An open tab overnight therefore counts nothing — an "hours studied"
 * number that lies is worse than none.
 *
 * Time is flushed as append-only events to the backend and mirrored into
 * small localStorage day counters so the dashboard has real numbers even
 * under a static file server.
 */
import { IDLE_MS, TIME_FLUSH_MS, SAVE_PREFIX } from './config.js';
import { store } from './store.js';

const ACTIVITY_EVENTS = ['pointerdown', 'keydown', 'wheel', 'touchstart', 'scroll'];

function dayKey(courseId, date = new Date()) {
  const d = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  return `${SAVE_PREFIX}:time:${courseId}:${d}`;
}
function totalKey(courseId) {
  return `${SAVE_PREFIX}:time-total:${courseId}`;
}

function bumpLocal(key, seconds) {
  try {
    localStorage.setItem(key, String((parseInt(localStorage.getItem(key), 10) || 0) + seconds));
  } catch { /* ignore */ }
}

export function localSecondsToday(courseId) {
  try { return parseInt(localStorage.getItem(dayKey(courseId)), 10) || 0; } catch { return 0; }
}
export function localSecondsTotal(courseId) {
  try { return parseInt(localStorage.getItem(totalKey(courseId)), 10) || 0; } catch { return 0; }
}

export class EngagedTimer {
  constructor() {
    this.courseId = null;
    this.moduleId = null;
    this.counting = true;       /* false on ambient views (dashboard) */
    this.lastActivity = Date.now();
    this.pending = 0;           /* unflushed engaged seconds */
    this.spanStarted = null;

    this.onActivity = () => { this.lastActivity = Date.now(); };
    ACTIVITY_EVENTS.forEach((e) => document.addEventListener(e, this.onActivity, { passive: true }));
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') this.flush();
    });

    this.tickInterval = setInterval(() => this.tick(), 1000);
    this.flushInterval = setInterval(() => this.flush(), TIME_FLUSH_MS);
  }

  setContext(courseId, moduleId, counting = true) {
    if (courseId !== this.courseId || counting !== this.counting) this.flush();
    this.courseId = courseId;
    this.moduleId = moduleId;
    this.counting = counting;
  }

  tick() {
    if (!this.counting || !this.courseId) return;
    if (document.visibilityState === 'hidden') return;
    if (Date.now() - this.lastActivity > IDLE_MS) { this.spanStarted = null; return; }
    if (this.spanStarted == null) this.spanStarted = Date.now();
    this.pending += 1;
  }

  flush() {
    if (!this.pending || !this.courseId) return;
    const seconds = this.pending;
    this.pending = 0;
    bumpLocal(dayKey(this.courseId), seconds);
    bumpLocal(totalKey(this.courseId), seconds);
    store.queue({
      type: 'time',
      course: this.courseId,
      module: this.moduleId || null,
      seconds,
      startedAt: this.spanStarted || Date.now() - seconds * 1000,
    });
    this.spanStarted = null;
  }
}

export const timer = new EngagedTimer();
