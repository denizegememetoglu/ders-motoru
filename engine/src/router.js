/* Hash router with an explicit mount/dispose lifecycle.
 *
 * Every view returns a dispose function from mount(); the router calls it
 * before mounting the next view. Intervals, keydown handlers and pollers
 * therefore cannot leak between views (the legacy cards view famously
 * hijacked document.onkeydown forever).
 *
 * Routes:
 *   #/                    islands (course map)
 *   #/c/<slug>            course, current module
 *   #/c/<slug>/m/<id>     course, specific module
 *   #/c/<slug>/cards      course flashcard deck
 *   #/review              global FSRS review
 *   #/dashboard           ambient dashboard
 */

const ROUTES = [
  { re: /^#\/?$/, name: 'home', params: () => ({}) },
  { re: /^#\/c\/([\w-]+)\/m\/([\w-]+)$/, name: 'course', params: (m) => ({ slug: m[1], moduleId: m[2] }) },
  { re: /^#\/c\/([\w-]+)\/cards$/, name: 'cards', params: (m) => ({ slug: m[1] }) },
  { re: /^#\/c\/([\w-]+)$/, name: 'course', params: (m) => ({ slug: m[1], moduleId: null }) },
  { re: /^#\/review$/, name: 'review', params: () => ({}) },
  { re: /^#\/dashboard$/, name: 'dashboard', params: () => ({}) },
];

export function parseRoute(hash) {
  for (const r of ROUTES) {
    const m = r.re.exec(hash || '#/');
    if (m) return { name: r.name, ...r.params(m) };
  }
  return { name: 'home' };
}

export class Router {
  /* views: { home: mountFn, course: mountFn, ... }
   * Each mountFn(params) → dispose function (or nothing). */
  constructor(views) {
    this.views = views;
    this.dispose = null;
    this.current = null;
    this.onHash = () => this.apply();
  }

  start() {
    window.addEventListener('hashchange', this.onHash);
    this.apply();
  }

  async apply() {
    const route = parseRoute(location.hash);
    if (this.dispose) {
      try { this.dispose(); } catch (err) { console.error('dispose:', err); }
      this.dispose = null;
    }
    this.current = route;
    const mount = this.views[route.name] || this.views.home;
    try {
      this.dispose = (await mount(route)) || null;
    } catch (err) {
      console.error('mount:', err);
      const main = document.getElementById('main');
      if (main) {
        main.innerHTML = '';
        const box = document.createElement('div');
        box.className = 'route-error';
        box.textContent = `Görünüm açılamadı: ${err.message}`;
        main.appendChild(box);
      }
    }
  }

  go(hash) {
    if (location.hash === hash) this.apply();
    else location.hash = hash;
  }
}
