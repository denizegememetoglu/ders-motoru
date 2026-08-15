/* DOM helpers with an explicit escaping split.
 *
 * `elText` is the default: content becomes textContent and cannot inject
 * markup. `elHtml` is reserved for the block fields the content schema
 * documents as HTML (they are produced by our own pipeline and sanitised
 * at build time). Every call site choosing `elHtml` is choosing it on
 * purpose.
 */
export const $ = (sel, root) => (root || document).querySelector(sel);
export const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

export function esc(value) {
  return String(value == null ? '' : value)
    .replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

export function elText(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = String(text);
  return node;
}

export function elHtml(tag, cls, html) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (html != null) node.innerHTML = String(html);
  return node;
}

/* Turkish-aware normalisation shared by every free-text grader. */
export function norm(value) {
  return String(value || '')
    .toLocaleLowerCase('tr')
    .replace(/[\s.,;:!?"'`()]+/g, ' ')
    .trim();
}

function seeded(n) {
  const x = (n * 9301 + 49297) % 233280;
  return x / 233280;
}

/* Deterministic shuffle: the same key always yields the same order, so a
 * reload never rearranges a question the student is halfway through. */
export function shuffleStable(items, seedText) {
  let h = 0;
  for (let i = 0; i < seedText.length; i++) h = (h * 31 + seedText.charCodeAt(i)) | 0;
  return items
    .map((value, i) => [value, seeded(Math.abs(h) + i * 7919)])
    .sort((a, b) => a[1] - b[1])
    .map((pair) => pair[0]);
}
