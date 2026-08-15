/* KaTeX helpers. The library is vendored and loaded as classic scripts in
 * index.html; these wrappers keep the rest of the engine ignorant of the
 * globals and safe when the vendor files are missing. */

export function tex(node) {
  if (!window.renderMathInElement) return;
  try {
    window.renderMathInElement(node, {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '\\[', right: '\\]', display: true },
        { left: '\\(', right: '\\)', display: false },
      ],
      throwOnError: false,
      ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'],
    });
  } catch { /* never let math break a lesson */ }
}

export function renderTex(source, node, displayMode = true) {
  if (window.katex) {
    try {
      window.katex.render(source, node, { displayMode, throwOnError: false });
      return;
    } catch { /* fall through */ }
  }
  node.textContent = source;
}
