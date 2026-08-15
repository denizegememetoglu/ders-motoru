/* Thin wrapper over the vendored ts-fsrs bundle (engine/vendor/fsrs/fsrs.js,
 * built by scripts/fetch_vendor.sh with esbuild). The exact same bundle is
 * executed by `ders review` under node — one scheduler, zero drift.
 *
 * Card objects follow the ts-fsrs shape (due, stability, difficulty, ...);
 * the server only stores them verbatim.
 */

let mod = null;
let loadTried = false;

export async function fsrsAvailable() {
  if (!loadTried) {
    loadTried = true;
    try {
      mod = await import('../vendor/fsrs/fsrs.js');
    } catch {
      mod = null; /* vendor not fetched — review UI degrades gracefully */
    }
  }
  return mod !== null;
}

export const RATINGS = [
  { value: 1, key: 'again', label: 'Tekrar' },
  { value: 2, key: 'hard', label: 'Zor' },
  { value: 3, key: 'good', label: 'İyi' },
  { value: 4, key: 'easy', label: 'Kolay' },
];

export function emptyCard(now = new Date()) {
  return mod.createEmptyCard(now);
}

/* Rehydrate a card that went through JSON (dates become strings). */
export function reviveCard(raw) {
  const card = { ...raw };
  if (typeof card.due === 'string') card.due = new Date(card.due);
  if (typeof card.last_review === 'string') card.last_review = new Date(card.last_review);
  return card;
}

let scheduler = null;
function getScheduler() {
  if (!scheduler) {
    scheduler = mod.fsrs(mod.generatorParameters({ enable_fuzz: true }));
  }
  return scheduler;
}

/* rating: 1..4 → { card, log } with the updated schedule. */
export function schedule(card, rating, now = new Date()) {
  const result = getScheduler().next(reviveCard(card), now, rating);
  return { card: result.card, log: result.log };
}

export function isDue(card, now = new Date()) {
  return new Date(card.due) <= now;
}
