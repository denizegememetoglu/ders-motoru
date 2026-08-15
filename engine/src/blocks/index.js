/* Block dispatch: one entry point for the 20 block types.
 * `renderBlock(block, ctx) → HTMLElement`; ctx is documented in helpers.js.
 * A broken block renders as a warning callout instead of killing the page.
 */
import { elText } from '../dom.js';
import * as expo from './expo.js';
import * as paper from './paper.js';
import * as questions from './questions.js';
import * as recall from './recall.js';
import { code } from './code.js';
import { boss, checkpoint } from './gate.js';

const RENDERERS = {
  text: expo.text,
  h: expo.h,
  callout: expo.callout,
  formula: expo.formula,
  table: expo.table,
  steps: expo.steps,
  img: expo.img,
  paperPage: paper.paperPage,
  hotspotHunt: paper.hotspotHunt,
  quiz: questions.quiz,
  multi: questions.multi,
  fill: questions.fill,
  match: questions.match,
  order: questions.order,
  flashcard: recall.flashcard,
  sayIt: recall.sayIt,
  code,
  boss,
  checkpoint,
};

export function renderBlock(block, ctx) {
  const renderer = RENDERERS[block.type];
  if (!renderer) return warnBlock('bilinmeyen blok', block.type);
  try {
    return renderer(block, ctx);
  } catch (err) {
    console.error('block render failed:', block.type, err);
    return warnBlock('blok hatası', `${block.type}: ${err.message}`);
  }
}

function warnBlock(title, detail) {
  const wrap = elText('div', 'blk');
  const box = elText('div', 'callout warn');
  box.appendChild(elText('div', 'ct', title));
  box.appendChild(elText('div', '', detail));
  wrap.appendChild(box);
  return wrap;
}
