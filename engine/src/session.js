/* CourseSession: everything the views and blocks need for one course.
 *
 * Owns the loaded content, the progress state, the gamification and the
 * Pyodide runtime for that course. Views subscribe to `onChange` instead
 * of being poked directly by grading code.
 */
import { GRADED } from './config.js';
import { CourseState } from './state.js';
import { Gamify } from './gamify.js';
import { PyodideRuntime } from './pyodide.js';
import { loadCourseContent } from './content.js';

export class CourseSession {
  constructor(course, content, state) {
    this.slug = course.slug;
    this.base = course.base;
    this.meta = content.meta;
    this.mods = content.mods;
    this.byId = Object.fromEntries(content.mods.map((m) => [m.id, m]));
    this.glossary = content.glossary;
    this.imgSizes = content.imgSizes;
    this.state = state;
    this.gamify = new Gamify(this);
    this.pyodide = new PyodideRuntime(this.base, content.pyodide);
    this.listeners = new Set();

    const deadlineMs = this.meta.deadline ? Date.parse(this.meta.deadline) : NaN;
    this.deadline = Number.isFinite(deadlineMs) ? new Date(deadlineMs) : null;
  }

  get courseId() { return this.slug; }

  static async open(course) {
    const content = await loadCourseContent(course);
    const state = await CourseState.load(content.meta.id);
    const session = new CourseSession(course, content, state);
    if (!state.s.cur || !session.byId[state.s.cur]) {
      state.s.cur = session.mods[0] ? session.mods[0].id : null;
      state.save();
    }
    return session;
  }

  onChange(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  emitChange() {
    for (const fn of this.listeners) fn();
  }

  /* ---------- progression ---------- */

  gradedKeys(mod) {
    const keys = [];
    (mod.blocks || []).forEach((block, i) => {
      const key = `${mod.id}:${i}`;
      if (block.type === 'checkpoint') {
        (block.questions || []).forEach((_, j) => keys.push(`${key}:cp${j}`));
      } else if (block.type === 'boss') {
        (block.questions || []).forEach((_, j) => keys.push(`${key}:b${j}`));
      } else if (GRADED.has(block.type)) {
        keys.push(key);
      }
    });
    return keys;
  }

  mastery(mod) {
    const keys = this.gradedKeys(mod);
    if (!keys.length) return this.state.s.passed[mod.id] ? 1 : 0;
    return keys.filter((k) => this.state.s.ok[k]).length / keys.length;
  }

  unlocked(modId) {
    const index = this.mods.findIndex((m) => m.id === modId);
    if (index <= 0) return true;
    if (this.state.s.forced[modId]) return true;
    return !!this.state.s.passed[this.mods[index - 1].id];
  }

  nextOf(modId) {
    const index = this.mods.findIndex((m) => m.id === modId);
    return index >= 0 && index + 1 < this.mods.length ? this.mods[index + 1] : null;
  }

  prevOf(modId) {
    const index = this.mods.findIndex((m) => m.id === modId);
    return index > 0 ? this.mods[index - 1] : null;
  }

  overallProgress() {
    if (!this.mods.length) return { pct: 0, passed: 0, total: 0 };
    const sum = this.mods.reduce((acc, m) => acc + this.mastery(m), 0);
    return {
      pct: Math.round((sum / this.mods.length) * 100),
      passed: this.mods.filter((m) => this.state.s.passed[m.id]).length,
      total: this.mods.length,
    };
  }
}
