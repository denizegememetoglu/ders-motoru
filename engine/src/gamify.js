/* XP, levels, streaks and the celebration wiring around them.
 *
 * All arithmetic lives here (the backend stores what this reports and
 * never recomputes it). UI refresh happens through the session's change
 * event, not through direct DOM pokes from grading code.
 */
import { LEVELS } from './config.js';
import { store } from './store.js';
import { toast, xpFloat, levelUpBanner } from './toast.js';

export function levelOf(xp) {
  let index = 0;
  for (let i = 0; i < LEVELS.length; i++) if (xp >= LEVELS[i][0]) index = i;
  const next = LEVELS[index + 1];
  return { i: index + 1, name: LEVELS[index][1], base: LEVELS[index][0], next: next ? next[0] : null };
}

export class Gamify {
  /* `session` provides: state (CourseState), courseId, emitChange(). */
  constructor(session) {
    this.session = session;
  }

  addXP(amount, reason, nearNode) {
    const s = this.session.state.s;
    const before = levelOf(s.xp).i;
    s.xp += amount;
    const after = levelOf(s.xp);
    this.session.state.save();
    store.queue({ type: 'xp', course: this.session.courseId, amount, reason: reason || '' });
    toast(`+${amount} XP${reason ? ' · ' + reason : ''}`, 'xp');
    xpFloat(amount, nearNode);
    if (after.i > before) levelUpBanner(after.i, after.name);
    this.session.emitChange();
  }

  /* Record a graded attempt: streak on success, reset on failure. */
  hit(ok) {
    const s = this.session.state.s;
    if (ok) {
      s.streak += 1;
      if (s.streak > s.best) s.best = s.streak;
      if (s.streak > 0 && s.streak % 5 === 0) toast(`🔥 ${s.streak} doğru üst üste!`, 'good');
    } else {
      s.streak = 0;
    }
    this.session.state.save();
    this.session.emitChange();
  }
}
