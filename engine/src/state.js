/* Per-course progress state.
 *
 * The blob shape is identical to the legacy engine's localStorage record,
 * which keeps the SQLite import path and old saves compatible:
 *   { xp, streak, best, cur, ans, ok, passed, forced, seen, started }
 */
import { store } from './store.js';

export function blankState() {
  return {
    xp: 0, streak: 0, best: 0, cur: null,
    ans: {}, ok: {}, passed: {}, forced: {}, seen: {},
    started: null,
  };
}

export class CourseState {
  constructor(courseId, blob) {
    this.courseId = courseId;
    this.s = Object.assign(blankState(), blob || {});
    if (!this.s.started) this.s.started = Date.now();
  }

  static async load(courseId) {
    /* The backend (once the outbox is flushed) is authoritative; local
     * storage covers static serving and offline sessions. */
    const remote = await store.fetchState(courseId);
    const blob = remote || store.localLoad(courseId);
    const state = new CourseState(courseId, blob);
    state.save();
    return state;
  }

  save() {
    store.localSave(this.courseId, this.s);
    store.snapshot(this.courseId, this.s);
  }

  reset() {
    store.localClear(this.courseId);
    this.s = blankState();
    this.s.started = Date.now();
    this.save();
  }
}
