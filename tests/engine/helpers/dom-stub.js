/* Minimal browser globals so the pure-logic engine modules load under
 * `node --test`. Only what module top-levels actually touch is stubbed;
 * anything else failing loudly is a feature (it means a "pure" module
 * grew a DOM dependency). */

if (!globalThis.window) {
  const noop = () => {};
  globalThis.window = globalThis;
  globalThis.document = {
    addEventListener: noop,
    removeEventListener: noop,
    querySelector: () => null,
    querySelectorAll: () => [],
    visibilityState: 'visible',
  };
  globalThis.location = { hash: '' };

  const bag = new Map();
  globalThis.localStorage = {
    getItem: (k) => (bag.has(k) ? bag.get(k) : null),
    setItem: (k, v) => bag.set(k, String(v)),
    removeItem: (k) => bag.delete(k),
    clear: () => bag.clear(),
  };
}
