/* Flashcard deck for one course: every flashcard block, browsable with
 * keyboard (space = flip, arrows = move). The keydown listener is removed
 * on dispose — the legacy engine leaked it onto document.onkeydown.
 */
import { $, elText, elHtml, shuffleStable } from '../dom.js';
import { tex } from '../katex.js';
import { timer } from '../timer.js';

export async function cardsView(app, route) {
  const session = await app.session(route.slug);
  app.activeSession = session;
  timer.setContext(session.courseId, null, true);
  document.title = `${session.meta.title} — Kartlar`;

  const cards = [];
  session.mods.forEach((mod) => {
    (mod.blocks || []).forEach((block) => {
      if (block.type === 'flashcard') cards.push({ ...block, mod });
    });
  });

  const appEl = $('#app');
  appEl.innerHTML = '';
  const main = elText('div', '');
  main.id = 'main';
  const view = elText('div', 'wrap');
  main.appendChild(view);
  appEl.appendChild(main);

  const head = elText('div', 'mhead');
  head.appendChild(elText('div', 'mkicker', 'Tekrar destesi'));
  head.appendChild(elText('h2', '', '🃏 Kartlar'));
  head.appendChild(elText('p', '', `Bütün modüllerden ${cards.length} kart. Boşluk: çevir · ok tuşları: gezin.`));
  view.appendChild(head);

  const back = elText('a', '', `← ${session.meta.title}`);
  back.href = `#/c/${session.slug}`;
  view.appendChild(back);

  if (!cards.length) {
    const empty = elText('div', 'callout warn');
    empty.appendChild(elText('div', 'ct', 'boş'));
    empty.appendChild(elText('div', '', 'Henüz kart yok.'));
    view.appendChild(empty);
    return;
  }

  let i = 0;
  let front = true;
  let ordered = cards.slice();

  const card = elText('div', 'fc tall');
  const meta = elText('div', 'muted center deck-meta');
  const row = elText('div', 'row center deck-nav');

  const paint = () => {
    const k = ordered[i];
    card.innerHTML = '';
    const inner = document.createElement('div');
    inner.appendChild(elHtml('div', front ? 'ff' : 'fb', front ? k.front : k.back));
    inner.appendChild(elText('div', 'tapme', front ? 'tıkla, çevir' : 'tıkla, geri dön'));
    card.appendChild(inner);
    meta.textContent = `${i + 1} / ${ordered.length} · Modül ${k.mod.num}: ${k.mod.title}`;
    tex(card);
  };
  const flip = () => { front = !front; paint(); };
  const goPrev = () => { i = (i - 1 + ordered.length) % ordered.length; front = true; paint(); };
  const goNext = () => { i = (i + 1) % ordered.length; front = true; paint(); };

  card.onclick = flip;
  const prev = elText('button', '', '← Önceki');
  const next = elText('button', 'primary', 'Sonraki →');
  const shuffle = elText('button', 'ghost small', '🔀 Karıştır');
  prev.onclick = goPrev;
  next.onclick = goNext;
  let shuffleSeed = 0;
  shuffle.onclick = () => {
    shuffleSeed += 1;
    ordered = shuffleStable(cards, `deck:${shuffleSeed}`);
    i = 0;
    front = true;
    paint();
  };
  row.appendChild(prev);
  row.appendChild(next);
  row.appendChild(shuffle);

  view.appendChild(card);
  view.appendChild(meta);
  view.appendChild(row);
  paint();

  const onKey = (e) => {
    if (e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT') return;
    if (e.key === ' ') { e.preventDefault(); flip(); }
    else if (e.key === 'ArrowRight') goNext();
    else if (e.key === 'ArrowLeft') goPrev();
  };
  document.addEventListener('keydown', onKey);
  return () => document.removeEventListener('keydown', onKey);
}
