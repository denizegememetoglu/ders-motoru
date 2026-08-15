/* Glossary: marks the first occurrence of each term inside rendered
 * content and shows a hover tooltip. Terms never nest inside code,
 * buttons, KaTeX output or elements opting out via data-nogloss. */
import { $, elText, elHtml } from './dom.js';

const WORD_CHARS = '\\wçğıöşüÇĞİÖŞÜ';

export function glossify(root, glossary) {
  if (!glossary || !glossary.length) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
      let p = node.parentElement;
      while (p && p !== root) {
        const tag = p.tagName;
        if (tag === 'CODE' || tag === 'TEXTAREA' || tag === 'BUTTON' || tag === 'PRE') {
          return NodeFilter.FILTER_REJECT;
        }
        if (p.dataset && p.dataset.nogloss !== undefined) return NodeFilter.FILTER_REJECT;
        if (p.classList && (p.classList.contains('katex') || p.classList.contains('term'))) {
          return NodeFilter.FILTER_REJECT;
        }
        p = p.parentElement;
      }
      return NodeFilter.FILTER_ACCEPT;
    },
  });

  const nodes = [];
  let n;
  while ((n = walker.nextNode())) nodes.push(n);

  const used = new Set();
  for (let node of nodes) {
    for (let guard = 0; guard < 6; guard++) {
      const text = node.nodeValue;
      if (!text || !text.trim()) break;
      let best = null;
      for (const entry of glossary) {
        if (used.has(entry.term)) continue;
        for (const word of entry.words) {
          const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
          const re = new RegExp(`(^|[^${WORD_CHARS}])(${escaped})(?![${WORD_CHARS}])`, 'i');
          const m = re.exec(text);
          if (m && (!best || m.index + m[1].length < best.at)) {
            best = { at: m.index + m[1].length, len: m[2].length, entry };
          }
        }
      }
      if (!best) break;
      used.add(best.entry.term);
      const after = node.splitText(best.at);
      const rest = after.splitText(best.len);
      const span = elText('span', 'term', after.nodeValue);
      span.dataset.term = best.entry.term;
      after.parentNode.replaceChild(span, after);
      node = rest;
    }
  }
}

let tipInitialised = false;

export function initGlossaryTip(getGlossary) {
  if (tipInitialised) return;
  tipInitialised = true;
  document.addEventListener('mouseover', (e) => {
    const target = e.target.closest ? e.target.closest('.term') : null;
    if (!target) return;
    const entry = (getGlossary() || []).find((g) => g.term === target.dataset.term);
    if (!entry) return;
    const tip = $('#tip');
    tip.innerHTML = '';
    tip.appendChild(elText('div', 'tt', entry.term));
    tip.appendChild(elText('div', 'ts', entry.short || ''));
    /* `long` is a documented HTML field of the glossary schema. */
    if (entry.long) tip.appendChild(elHtml('div', 'tl', entry.long));
    tip.style.display = 'block';
    const r = target.getBoundingClientRect();
    const width = Math.min(340, window.innerWidth - 24);
    tip.style.width = `${width}px`;
    tip.style.left = `${Math.max(12, Math.min(r.left, window.innerWidth - width - 12))}px`;
    const h = tip.offsetHeight;
    tip.style.top = `${r.top > h + 16 ? r.top - h - 9 : r.bottom + 9}px`;
  });
  document.addEventListener('mouseout', (e) => {
    if (e.target.closest && e.target.closest('.term')) $('#tip').style.display = 'none';
  });
}
