/* Global FSRS review: due flashcards from every course in one queue.
 *
 * Scheduling always runs in the browser (vendored ts-fsrs); states are
 * mirrored write-through to localStorage and, when the backend is up,
 * POSTed to api/fsrs/review. GET api/fsrs/due returns
 *   { due: [{id, course, card}], knownIds: [...] }
 * — cards the server knows but are not due stay out of the queue, content
 * cards the server has never seen count as new (due now).
 */
import { $, elText, elHtml } from '../dom.js';
import { SAVE_PREFIX } from '../config.js';
import { tex } from '../katex.js';
import { store } from '../store.js';
import { timer } from '../timer.js';
import { fsrsAvailable, emptyCard, reviveCard, schedule, isDue, RATINGS } from '../fsrs.js';

const FSRS_KEY = `${SAVE_PREFIX}:fsrs`;

function localStates() {
  try {
    const raw = localStorage.getItem(FSRS_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function saveLocalState(id, card) {
  const all = localStates();
  all[id] = card;
  try { localStorage.setItem(FSRS_KEY, JSON.stringify(all)); } catch { /* ignore */ }
}

/* All flashcards across all courses, with stable ids. */
async function collectCards(app) {
  const out = [];
  for (const course of app.discovery.courses) {
    try {
      const session = await app.session(course.slug);
      session.mods.forEach((mod) => {
        (mod.blocks || []).forEach((block, i) => {
          if (block.type === 'flashcard') {
            out.push({
              id: `${course.slug}:${mod.id}:${i}`,
              course: course.slug,
              courseTitle: session.meta.title,
              mod,
              front: block.front,
              back: block.back,
            });
          }
        });
      });
    } catch (err) {
      console.warn('review: kurs yüklenemedi', course.slug, err);
    }
  }
  return out;
}

async function buildQueue(app, now) {
  const pool = await collectCards(app);
  const local = localStates();
  const remote = await store.fsrsDue(); /* null when no backend */
  const remoteDue = new Map((remote?.due || []).map((d) => [d.id, d.card]));
  const remoteKnown = new Set(remote?.knownIds || []);

  const queue = [];
  for (const card of pool) {
    let state = remoteDue.get(card.id) || local[card.id] || null;
    if (remote && !remoteDue.has(card.id) && remoteKnown.has(card.id) && !local[card.id]) {
      continue; /* server knows it and it is not due */
    }
    if (!state) state = emptyCard(now);
    else state = reviveCard(state);
    if (isDue(state, now)) queue.push({ ...card, state });
  }
  queue.sort((a, b) => new Date(a.state.due) - new Date(b.state.due));
  return queue;
}

export async function reviewView(app) {
  app.activeSession = null;
  timer.setContext(null, null, false);
  document.title = 'Tekrar — Ders';

  const appEl = $('#app');
  appEl.innerHTML = '';
  const main = elText('div', '');
  main.id = 'main';
  const view = elText('div', 'wrap');
  main.appendChild(view);
  appEl.appendChild(main);

  const head = elText('div', 'mhead');
  head.appendChild(elText('div', 'mkicker', 'Aralıklı tekrar'));
  head.appendChild(elText('h2', '', '🔁 Tekrar'));
  view.appendChild(head);
  const back = elText('a', '', '← Adalar');
  back.href = '#/';
  view.appendChild(back);

  if (!(await fsrsAvailable())) {
    const warn = elText('div', 'callout warn');
    warn.appendChild(elText('div', 'ct', 'FSRS paketi yok'));
    warn.appendChild(elText('p', '', 'vendor/fsrs bulunamadı — scripts/fetch_vendor.sh çalıştır. O olmadan da kurs içindeki Kartlar görünümü çalışır.'));
    view.appendChild(warn);
    return;
  }

  const now = new Date();
  const queue = await buildQueue(app, now);
  head.appendChild(elText('p', '', `${queue.length} kart vadesi gelmiş.`));

  const stage = elText('div', '');
  view.appendChild(stage);
  let done = 0;

  const showEmpty = () => {
    stage.innerHTML = '';
    const empty = elText('div', 'review-empty');
    empty.appendChild(elText('div', 'big', '🎉'));
    empty.appendChild(elText('div', '', done
      ? `Bugünlük bitti — ${done} kart tekrar edildi.`
      : 'Vadesi gelen kart yok. Yarın tekrar bak.'));
    stage.appendChild(empty);
  };

  const fmtDue = (date) => {
    const days = Math.round((date - now) / 86_400_000);
    if (days <= 0) return 'bugün';
    if (days === 1) return 'yarın';
    return `${days} gün`;
  };

  const showCard = () => {
    if (!queue.length) { showEmpty(); return; }
    const item = queue[0];
    timer.setContext(item.course, item.mod.id, true);
    stage.innerHTML = '';

    const meta = elText('div', 'muted deck-meta',
      `${item.courseTitle} · Modül ${item.mod.num} · kalan ${queue.length}`);
    stage.appendChild(meta);

    const card = elText('div', 'fc tall');
    let front = true;
    const grades = elText('div', 'review-grade');
    grades.style.display = 'none';

    const paint = () => {
      card.innerHTML = '';
      const inner = document.createElement('div');
      inner.appendChild(elHtml('div', front ? 'ff' : 'fb', front ? item.front : item.back));
      inner.appendChild(elText('div', 'tapme', front ? 'tıkla, cevabı gör' : ''));
      card.appendChild(inner);
      tex(card);
    };
    card.onclick = () => {
      if (!front) return;
      front = false;
      paint();
      grades.style.display = 'flex';
    };
    paint();
    stage.appendChild(card);

    RATINGS.forEach((r) => {
      const preview = schedule(item.state, r.value, new Date());
      const btn = elText('button', `g-${r.key}`, r.label);
      btn.appendChild(elText('span', 'due', fmtDue(new Date(preview.card.due))));
      btn.onclick = () => {
        const result = schedule(item.state, r.value, new Date());
        saveLocalState(item.id, result.card);
        store.fsrsReview({ id: item.id, course: item.course, rating: r.value, card: result.card, log: result.log });
        queue.shift();
        /* "Again" comes back later in the same session. */
        if (r.value === 1) queue.push({ ...item, state: result.card });
        else done += 1;
        showCard();
      };
      grades.appendChild(btn);
    });
    stage.appendChild(grades);
  };
  showCard();
}
