/* Exposition blocks: text, h, callout, formula, table, steps, img.
 * No state, no grading — just careful rendering. Fields rendered with
 * elHtml are the ones the content schema documents as HTML; everything
 * else goes through textContent (the legacy engine pushed table cells and
 * captions through innerHTML — that gap is closed here).
 */
import { elText, elHtml } from '../dom.js';
import { renderTex } from '../katex.js';
import { sizedImg } from './helpers.js';

export function text(block) {
  return elHtml('div', 'blk', block.html || '');
}

export function h(block) {
  return elText('h3', 'sub', block.text);
}

const CALLOUT_ICONS = { why: '❓', key: '🔑', warn: '⚠️', analogy: '🧠', say: '💬', story: '📖' };
const CALLOUT_TITLES = { why: 'Neden', key: 'Kilit bilgi', warn: 'Dikkat', analogy: 'Benzetme', say: 'Şunu söyle', story: 'Hikâye' };

export function callout(block) {
  const variant = block.variant || 'key';
  const wrap = elText('div', 'blk');
  const box = elText('div', 'callout ' + variant);
  const icon = CALLOUT_ICONS[variant] || '•';
  box.appendChild(elText('div', 'ct', `${icon} ${block.title || CALLOUT_TITLES[variant] || ''}`));
  box.appendChild(elHtml('div', 'body', block.html || ''));
  wrap.appendChild(box);
  return wrap;
}

export function formula(block) {
  const wrap = elText('div', 'blk');
  const box = elText('div', 'formula');
  const texNode = elText('div', 'tex');
  renderTex(block.tex || '', texNode, true);
  box.appendChild(texNode);
  if (block.explain) box.appendChild(elHtml('div', 'exp', block.explain));
  if (block.legend && block.legend.length) {
    const legend = elText('div', 'legend');
    block.legend.forEach((item) => {
      const row = document.createElement('div');
      const sym = elText('span', 'sym');
      renderTex(item.sym || '', sym, false);
      row.appendChild(sym);
      row.appendChild(elHtml('span', 'mean', item.meaning || ''));
      legend.appendChild(row);
    });
    box.appendChild(legend);
  }
  wrap.appendChild(box);
  return wrap;
}

export function table(block) {
  const wrap = elText('div', 'blk');
  const scroller = elText('div', 'tblwrap');
  const tbl = document.createElement('table');
  tbl.className = 'tbl';
  const thead = document.createElement('thead');
  const headRow = document.createElement('tr');
  (block.headers || []).forEach((cell) => headRow.appendChild(elText('th', '', cell)));
  thead.appendChild(headRow);
  tbl.appendChild(thead);
  const tbody = document.createElement('tbody');
  (block.rows || []).forEach((cells) => {
    const row = document.createElement('tr');
    cells.forEach((cell) => row.appendChild(elText('td', '', cell)));
    tbody.appendChild(row);
  });
  tbl.appendChild(tbody);
  scroller.appendChild(tbl);
  wrap.appendChild(scroller);
  if (block.caption) wrap.appendChild(elText('div', 'tblcap', block.caption));
  return wrap;
}

export function steps(block) {
  const wrap = elText('div', 'blk');
  const list = elText('div', 'steps');
  (block.items || []).forEach((item, i) => {
    const row = elText('div', 'step');
    row.appendChild(elText('div', 'stepn', String(i + 1)));
    const body = elText('div', 'stepb');
    if (item.title) body.appendChild(elText('div', 'st', item.title));
    body.appendChild(elHtml('div', '', item.html || ''));
    row.appendChild(body);
    list.appendChild(row);
  });
  wrap.appendChild(list);
  return wrap;
}

export function img(block, ctx) {
  const wrap = elText('div', 'blk');
  const figure = document.createElement('figure');
  const image = sizedImg(ctx, block.src, block.caption || '');
  image.onerror = () => {
    figure.innerHTML = '';
    const warn = elText('div', 'callout warn');
    warn.appendChild(elText('div', 'ct', '⚠️ Görsel yok'));
    warn.appendChild(elText('div', '', block.src));
    figure.appendChild(warn);
  };
  figure.appendChild(image);
  if (block.caption) figure.appendChild(elText('figcaption', '', block.caption));
  wrap.appendChild(figure);
  return wrap;
}
