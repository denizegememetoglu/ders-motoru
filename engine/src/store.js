/* Persistence: localStorage first, the local backend when it is there.
 *
 * The engine always works against an in-memory state object and always
 * mirrors it to localStorage, so a plain static file server (P1, or the
 * network cable pulled mid-session) is a fully working configuration.
 *
 * When the `ders serve` backend is present, the engine additionally sends
 * events to it: full-state snapshots (the server stores them verbatim —
 * all XP/streak math happens here in the engine) plus append-only time
 * and XP events for stats. Anything that cannot be delivered waits in a
 * localStorage outbox and is retried, so studying offline against a dead
 * backend loses nothing.
 */
import { SAVE_PREFIX } from './config.js';

const OUTBOX_KEY = `${SAVE_PREFIX}:outbox`;
const OUTBOX_LIMIT = 4000;
const FLUSH_DEBOUNCE_MS = 1500;

class Store {
  constructor() {
    this.apiAvailable = false;
    this.outbox = this.#readOutbox();
    this.flushTimer = null;
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') this.flushNow(true);
    });
  }

  /* ---------- localStorage ---------- */

  localKey(courseId) {
    const safe = String(courseId).replace(/[^a-zA-Z0-9_-]+/g, '-') || 'course';
    return `${SAVE_PREFIX}:${safe}`;
  }

  localLoad(courseId) {
    try {
      const raw = localStorage.getItem(this.localKey(courseId));
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  localSave(courseId, blob) {
    try {
      localStorage.setItem(this.localKey(courseId), JSON.stringify(blob));
    } catch { /* storage full/blocked: in-memory state still works */ }
  }

  localClear(courseId) {
    try { localStorage.removeItem(this.localKey(courseId)); } catch { /* ignore */ }
  }

  /* ---------- backend probe ---------- */

  async probe() {
    try {
      const res = await fetch('api/courses', { cache: 'no-store' });
      if (!res.ok) throw new Error(String(res.status));
      const body = await res.json();
      this.apiAvailable = true;
      return Array.isArray(body.courses) ? body.courses : [];
    } catch {
      this.apiAvailable = false;
      return null;
    }
  }

  /* ---------- server state ---------- */

  async fetchState(courseId) {
    if (!this.apiAvailable) return null;
    try {
      await this.flushNow();
      const res = await fetch(`api/state/${encodeURIComponent(courseId)}`, { cache: 'no-store' });
      if (!res.ok) return null;
      const body = await res.json();
      return body.state || null;
    } catch {
      return null;
    }
  }

  async fetchStats(params = {}) {
    if (!this.apiAvailable) return null;
    const q = new URLSearchParams(params).toString();
    try {
      const res = await fetch(`api/stats${q ? '?' + q : ''}`, { cache: 'no-store' });
      return res.ok ? await res.json() : null;
    } catch {
      return null;
    }
  }

  /* ---------- events ---------- */

  queue(event) {
    this.outbox.push({ at: Date.now(), ...event });
    if (this.outbox.length > OUTBOX_LIMIT) {
      /* Drop oldest granular events; snapshots supersede older ones anyway. */
      this.outbox.splice(0, this.outbox.length - OUTBOX_LIMIT);
    }
    this.#writeOutbox();
    if (this.apiAvailable) this.#scheduleFlush();
  }

  snapshot(courseId, blob) {
    /* A newer snapshot for the same course supersedes queued older ones. */
    this.outbox = this.outbox.filter((e) => !(e.type === 'snapshot' && e.course === courseId));
    this.queue({ type: 'snapshot', course: courseId, state: blob });
  }

  #scheduleFlush() {
    if (this.flushTimer) return;
    this.flushTimer = setTimeout(() => {
      this.flushTimer = null;
      this.flushNow();
    }, FLUSH_DEBOUNCE_MS);
  }

  async flushNow(useBeacon = false) {
    if (!this.apiAvailable || !this.outbox.length) return;
    const batch = this.outbox;
    const body = JSON.stringify({ events: batch });
    if (useBeacon && navigator.sendBeacon) {
      /* Fired on tab hide; assume delivery, a later snapshot self-heals. */
      if (navigator.sendBeacon('api/event', new Blob([body], { type: 'application/json' }))) {
        this.outbox = [];
        this.#writeOutbox();
      }
      return;
    }
    try {
      const res = await fetch('api/event', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
      });
      if (res.ok) {
        /* Only drop what we sent; new events may have arrived meanwhile. */
        this.outbox = this.outbox.slice(batch.length);
        this.#writeOutbox();
      }
    } catch { /* backend gone: keep the outbox, retry on next queue */ }
  }

  /* ---------- FSRS ---------- */

  async fsrsDue() {
    if (!this.apiAvailable) return null;
    try {
      const res = await fetch('api/fsrs/due', { cache: 'no-store' });
      return res.ok ? await res.json() : null;
    } catch {
      return null;
    }
  }

  async fsrsReview(payload) {
    if (!this.apiAvailable) return false;
    try {
      const res = await fetch('api/fsrs/review', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      return res.ok;
    } catch {
      return false;
    }
  }

  /* ---------- outbox persistence ---------- */

  #readOutbox() {
    try {
      const raw = localStorage.getItem(OUTBOX_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  #writeOutbox() {
    try {
      localStorage.setItem(OUTBOX_KEY, JSON.stringify(this.outbox));
    } catch { /* ignore */ }
  }
}

export const store = new Store();
