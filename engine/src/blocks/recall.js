/* Recall blocks: flashcard (flip card) and sayIt (write the sentence from
 * memory, scored by keyword hits — shared scorer with boss questions). */
import { elText, elHtml } from '../dom.js';
import { tex } from '../katex.js';
import { XP } from '../config.js';
import { keywordScore, keywordNeed } from '../grading.js';
import { qhead, verdictAfter } from './helpers.js';

export function flashcard(block, ctx) {
  const { session, key } = ctx;
  const wrap = elText('div', 'blk');
  const card = elText('div', 'fc');
  let front = true;
  const paint = () => {
    card.innerHTML = '';
    const inner = document.createElement('div');
    /* front/back are documented HTML fields (may contain TeX) */
    inner.appendChild(elHtml('div', front ? 'ff' : 'fb', front ? block.front : block.back));
    inner.appendChild(elText('div', 'tapme', front ? 'tıkla, çevir' : 'tıkla, geri dön'));
    card.appendChild(inner);
    tex(card);
  };
  card.onclick = () => {
    front = !front;
    paint();
    if (!front) {
      session.state.s.seen['fc:' + key] = 1;
      session.state.save();
    }
  };
  paint();
  wrap.appendChild(card);
  return wrap;
}

export function sayIt(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const xp = block.xp || XP.sayIt;
  const wrap = elText('div', 'blk');
  const card = elText('div', 'sayit');
  card.appendChild(qhead('💬 Ezberden yaz (İngilizce)', xp));
  card.appendChild(elText('div', 'tr', block.tr));

  const done = S.ans[key] != null;
  const ta = elText('textarea', 'txt');
  ta.rows = 3;
  ta.placeholder = 'İngilizce cümleyi ezberden yaz...';
  if (done) { ta.value = S.ans[key]; ta.disabled = true; }
  card.appendChild(ta);

  const keywords = block.keywords || [];
  const kwbox = elText('div', 'bosskw');
  const paintKeywords = (text) => {
    kwbox.innerHTML = '';
    const { got, hits } = keywordScore(keywords, text);
    keywords.forEach((k) => {
      kwbox.appendChild(elText('span', 'kw' + (hits.includes(k) ? ' hit' : ''), k));
    });
    return got;
  };
  const need = keywordNeed(keywords, block.minKeywords);
  const reveal = () => {
    /* `en` (the model sentence) is a documented HTML field */
    card.appendChild(elHtml('div', 'target', block.en));
    card.appendChild(kwbox);
  };

  if (!done) {
    const foot = elText('div', 'qfoot');
    const btn = elText('button', 'primary', 'Kontrol et');
    const skip = elText('button', 'ghost small', 'Cümleyi göster');
    btn.onclick = () => {
      const value = ta.value.trim();
      if (!value) return;
      S.ans[key] = value;
      S.ok[key] = 1;
      session.state.save();
      ta.disabled = true;
      const got = paintKeywords(value);
      const ok = got >= need;
      foot.remove();
      reveal();
      verdictAfter(card, ok,
        `Anahtar kelimelerden <b>${got}/${keywords.length}</b> tanesi geçti. Geçmek için ${need} yeterli.`, ctx);
      session.gamify.hit(ok);
      if (ok) session.gamify.addXP(xp, 'cümle', card);
    };
    skip.onclick = () => {
      S.ans[key] = '';
      S.ok[key] = 1;
      session.state.save();
      ta.disabled = true;
      paintKeywords('');
      foot.remove();
      reveal();
      session.gamify.hit(false);
    };
    foot.appendChild(btn);
    foot.appendChild(skip);
    card.appendChild(foot);
  } else {
    const got = paintKeywords(S.ans[key]);
    reveal();
    verdictAfter(card, got >= need,
      `Anahtar kelimelerden <b>${got}/${keywords.length}</b> tanesi geçmişti.`, ctx);
  }
  wrap.appendChild(card);
  return wrap;
}
