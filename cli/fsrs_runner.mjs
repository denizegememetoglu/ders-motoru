/* NDJSON bridge so `ders review` schedules with the EXACT same vendored
 * ts-fsrs bundle the browser runs — one scheduler, zero drift.
 *
 * stdin:  {"op":"preview","card":<card|null>,"now":iso}
 *         {"op":"schedule","card":<card|null>,"rating":1..4,"now":iso}
 * stdout: {"ready":true} once, then one JSON reply per job.
 */
import { createInterface } from 'node:readline';

const out = (obj) => process.stdout.write(JSON.stringify(obj) + '\n');

let mod;
try {
  mod = await import('../engine/vendor/fsrs/fsrs.js');
} catch (err) {
  out({ ready: false, error: String((err && err.message) || err) });
  process.exit(1);
}
const scheduler = mod.fsrs(mod.generatorParameters({ enable_fuzz: true }));
out({ ready: true });

/* Cards arrive JSON-serialised: date fields come back as strings. */
function revive(raw, now) {
  if (!raw) return mod.createEmptyCard(now);
  const card = { ...raw };
  if (typeof card.due === 'string') card.due = new Date(card.due);
  if (typeof card.last_review === 'string') card.last_review = new Date(card.last_review);
  return card;
}

const rl = createInterface({ input: process.stdin });
rl.on('line', (line) => {
  if (!line.trim()) return;
  let job;
  try {
    job = JSON.parse(line);
  } catch {
    out({ error: 'bozuk JSON satırı' });
    return;
  }
  try {
    const now = job.now ? new Date(job.now) : new Date();
    const card = revive(job.card, now);
    if (job.op === 'preview') {
      const due = {};
      for (const rating of [1, 2, 3, 4]) due[rating] = scheduler.next(card, now, rating).card.due;
      out({ due });
    } else if (job.op === 'schedule') {
      const result = scheduler.next(card, now, job.rating);
      out({ card: result.card, log: result.log });
    } else {
      out({ error: `bilinmeyen op: ${job.op}` });
    }
  } catch (err) {
    out({ error: String((err && err.message) || err) });
  }
});
