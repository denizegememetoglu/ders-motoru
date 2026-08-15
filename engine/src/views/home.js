/* Islands home: every course is an island on the map. Clicking one enters
 * that course's modules. Stats come from the cheap state blob + manifest
 * (module list) — full course content is only loaded when entering.
 */
import { $, elText } from '../dom.js';
import { levelOf } from '../gamify.js';
import { store } from '../store.js';
import { timer } from '../timer.js';

async function islandStats(course) {
  const state = (await store.fetchState(course.slug)) || store.localLoad(course.slug) || {};
  let total = 0;
  try {
    if (course.manifest) {
      total = (course.manifest.modules || []).length;
    } else {
      const res = await fetch(course.base + 'manifest.json', { cache: 'no-store' });
      if (res.ok) total = ((await res.json()).modules || []).length;
    }
  } catch { /* manifest unreachable: show what we have */ }
  const passed = Object.values(state.passed || {}).filter(Boolean).length;
  return {
    xp: state.xp || 0,
    streak: state.streak || 0,
    passed,
    total,
    pct: total ? Math.round((100 * passed) / total) : 0,
  };
}

export async function homeView(app) {
  timer.setContext(null, null, false);
  app.activeSession = null;
  document.title = 'Ders';

  const appEl = $('#app');
  appEl.innerHTML = '';
  const root = elText('div', '');
  root.id = 'islands';

  const head = elText('div', 'islands-head');
  head.appendChild(elText('h1', '', '🏝 Ders adaları'));
  head.appendChild(elText('p', '', 'Her konu ayrı bir ada. Birine gir, modülleri geç, XP topla.'));
  root.appendChild(head);

  const grid = elText('div', 'islands-grid');
  root.appendChild(grid);

  const courses = app.discovery.courses;
  if (!courses.length) {
    const empty = elText('div', 'islands-head');
    empty.appendChild(elText('p', '', 'Henüz kurs yok. Terminalden `ders new <slug>` ile başla.'));
    root.appendChild(empty);
  }

  const stats = await Promise.all(courses.map(islandStats));
  courses.forEach((course, i) => {
    const st = stats[i];
    const card = elText('button', 'island' + (st.total && st.passed >= st.total ? ' done' : ''));
    card.appendChild(elText('div', 'ic', course.icon));
    card.appendChild(elText('div', 'ipct', st.total ? `${st.passed}/${st.total} modül` : ''));
    card.appendChild(elText('div', 'it', course.title));
    card.appendChild(elText('div', 'is', course.subtitle || ''));
    const row = elText('div', 'istats');
    const lv = levelOf(st.xp);
    row.appendChild(elText('span', 'xp', `${st.xp} XP · Sv ${lv.i}`));
    if (st.streak) row.appendChild(elText('span', 'fl', `🔥 ${st.streak}`));
    card.appendChild(row);
    const bar = elText('div', 'bar' + (st.pct >= 100 ? ' ok' : ''));
    const fill = elText('i', '');
    fill.style.width = `${st.pct}%`;
    bar.appendChild(fill);
    card.appendChild(bar);
    card.onclick = () => app.router.go(`#/c/${course.slug}`);
    grid.appendChild(card);
  });

  const foot = elText('div', 'islands-foot row center');
  [['🔁 Tekrar destesi', '#/review'], ['📊 Panel', '#/dashboard']].forEach(([label, hash]) => {
    const a = elText('a', '', label);
    a.href = hash;
    foot.appendChild(a);
  });
  root.appendChild(foot);

  appEl.appendChild(root);
}
