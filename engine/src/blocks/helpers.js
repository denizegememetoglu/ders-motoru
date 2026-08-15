/* Shared bits between block renderers.
 *
 * Renderer contract: every renderer is `fn(block, ctx) → HTMLElement` with
 *   ctx = {
 *     session,    CourseSession (state, gamify, glossary, imgSizes, base, pyodide)
 *     mod,        module the block belongs to
 *     key,        storage key for this block ("<modId>:<index>", checkpoints
 *                 append ":cpN", boss questions ":bN")
 *     rerender,   () => re-render the module view (reset buttons)
 *     celebrate,  (nextMod|null) => unlock modal (checkpoint pass)
 *   }
 */
import { elText, elHtml } from '../dom.js';
import { tex } from '../katex.js';
import { glossify } from '../glossary.js';

export function qhead(label, xp) {
  const head = document.createElement('div');
  head.className = 'qh';
  head.appendChild(elText('span', '', label));
  head.appendChild(elText('span', '', `+${xp} XP`));
  return head;
}

/* Verdict + optional explanation under a question card. */
export function verdictAfter(card, ok, explain, ctx) {
  const foot = document.createElement('div');
  foot.className = 'qfoot';
  foot.appendChild(elText('span', 'verdict ' + (ok ? 'y' : 'n'), ok ? '✅ Doğru' : '❌ Yanlış'));
  card.appendChild(foot);
  if (explain) {
    /* `explain` is a documented HTML field of the content schema. */
    const box = elHtml('div', 'explain', explain);
    card.appendChild(box);
    tex(box);
    glossify(box, ctx.session.glossary);
  }
}

/* Images are lazy; without reserved space the page jumps when they arrive
 * and you lose the line you were reading. The manifest carries real sizes. */
export function sizedImg(ctx, src, alt) {
  const img = document.createElement('img');
  const wh = ctx.session.imgSizes[src];
  if (wh) { img.width = wh[0]; img.height = wh[1]; }
  img.src = ctx.session.base + src;
  img.alt = alt || '';
  img.loading = 'lazy';
  return img;
}

export function pageSrc(paper, page) {
  return `img/papers/${paper}/p${String(page).padStart(2, '0')}.png`;
}

export function pageImg(ctx, paper, page, alt) {
  return sizedImg(ctx, pageSrc(paper, page), alt);
}
