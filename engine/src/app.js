/* Boot: discover courses, build the app context, start the router.
 *
 * `app` is the one object every view receives:
 *   discovery      { mode, courses } from discoverCourses()
 *   sessions       Map<slug, Promise<CourseSession>> — opened once, cached
 *   router         hash Router
 *   activeSession  the session the visible view belongs to (glossary tip)
 */
import { $, elText } from './dom.js';
import { discoverCourses } from './content.js';
import { CourseSession } from './session.js';
import { initGlossaryTip } from './glossary.js';
import { Router } from './router.js';
import { homeView } from './views/home.js';
import { courseView } from './views/course.js';
import { cardsView } from './views/cards.js';
import { reviewView } from './views/review.js';
import { dashboardView } from './views/dashboard.js';

async function boot() {
  const app = {
    discovery: await discoverCourses(),
    sessions: new Map(),
    router: null,
    activeSession: null,
    /* The Promise itself is cached, so concurrent callers (review view
     * opening every course at once) never double-load a course. */
    session(slug) {
      if (!this.sessions.has(slug)) {
        const course = this.discovery.courses.find((c) => c.slug === slug);
        if (!course) return Promise.reject(new Error(`kurs bulunamadı: ${slug}`));
        this.sessions.set(slug, CourseSession.open(course));
      }
      return this.sessions.get(slug);
    },
  };

  initGlossaryTip(() => app.activeSession?.glossary || []);

  app.router = new Router({
    home: () => homeView(app),
    course: (route) => courseView(app, route),
    cards: (route) => cardsView(app, route),
    review: () => reviewView(app),
    dashboard: () => dashboardView(app),
  });
  app.router.start();
}

boot().catch((err) => {
  console.error('boot:', err);
  const appEl = $('#app');
  appEl.innerHTML = '';
  const box = elText('div', 'boot-error');
  box.appendChild(elText('h1', '', 'Kurs yüklenemedi'));
  box.appendChild(elText('p', '', 'Ne api/courses ne de content/manifest.json ulaşılabilir durumda.'));
  box.appendChild(elText('p', '', 'Terminalden `ders serve` ile başlat, ya da bir kursun content/ dizinini statik sun.'));
  box.appendChild(elText('pre', '', String(err && err.message || err)));
  appEl.appendChild(box);
});
