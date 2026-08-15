/* Course sidebar: brand, deadline countdown, XP/level, streak, module nav.
 * Built by the course view (islands and dashboard are full-bleed and have
 * no sidebar). Returns { el, refresh, dispose }.
 */
import { elText } from '../dom.js';
import { levelOf } from '../gamify.js';
import { toast } from '../toast.js';
import { startCountdown } from '../countdown.js';

export function buildSidebar(app, session, activeModId) {
  const S = session.state.s;
  const el = elText('aside', '');
  el.id = 'sidebar';

  const brand = elText('div', 'brand');
  const title = elText('h1', '', `${session.meta.icon} ${session.meta.title}`);
  brand.appendChild(title);
  if (session.meta.subtitle) brand.appendChild(elText('p', '', session.meta.subtitle));
  el.appendChild(brand);

  let stopCountdown = null;
  if (session.deadline) {
    const cd = elText('div', 'countdown');
    cd.appendChild(elText('div', 'lbl', 'Son tarihe kalan'));
    const val = elText('div', 'val', '—');
    cd.appendChild(val);
    el.appendChild(cd);
    stopCountdown = startCountdown(session.deadline, val, cd);
  }

  const xpbox = elText('div', 'xpbox');
  const xprow = elText('div', 'xprow');
  const lvlName = elText('span', '');
  const xpVal = elText('b', '');
  xprow.appendChild(lvlName);
  xprow.appendChild(xpVal);
  const bar = elText('div', 'bar');
  const barFill = elText('i', '');
  bar.appendChild(barFill);
  xpbox.appendChild(xprow);
  xpbox.appendChild(bar);
  el.appendChild(xpbox);

  const streak = elText('div', 'streak');
  el.appendChild(streak);

  const nav = elText('nav', '');
  nav.id = 'nav';
  el.appendChild(nav);

  const foot = elText('div', 'sidefoot');
  const overall = elText('div', '');
  foot.appendChild(overall);
  const links = elText('div', 'row');
  links.style.marginTop = 'var(--s2)';
  [
    ['🗺 Adalar', '#/'],
    ['🃏 Kartlar', `#/c/${session.slug}/cards`],
    ['🔁 Tekrar', '#/review'],
    ['📊 Panel', '#/dashboard'],
  ].forEach(([label, hash]) => {
    const a = elText('a', '', label);
    a.href = hash;
    links.appendChild(a);
  });
  foot.appendChild(links);
  el.appendChild(foot);

  const refresh = () => {
    const lv = levelOf(S.xp);
    lvlName.textContent = `Seviye ${lv.i} · ${lv.name}`;
    xpVal.textContent = `${S.xp} XP`;
    const pct = lv.next ? Math.round((100 * (S.xp - lv.base)) / (lv.next - lv.base)) : 100;
    barFill.style.width = `${Math.min(100, pct)}%`;

    streak.classList.toggle('hot', S.streak >= 5);
    streak.innerHTML = '';
    streak.appendChild(document.createTextNode('Seri: '));
    streak.appendChild(elText('b', '', `${S.streak}${S.streak >= 5 ? ' 🔥' : ''}`));
    streak.appendChild(document.createTextNode(' doğru üst üste '));
    if (S.best) streak.appendChild(elText('span', 'muted', `(rekor ${S.best})`));

    nav.innerHTML = '';
    session.mods.forEach((mod) => {
      const un = session.unlocked(mod.id);
      const passed = !!S.passed[mod.id];
      const mastery = session.mastery(mod);
      const item = elText('button',
        'navitem' + (mod.id === activeModId ? ' active' : '') + (un ? '' : ' locked') + (passed ? ' done' : ''));
      item.appendChild(elText('div', 'navicon', un ? (passed ? '✅' : (mod.icon || '📘')) : '🔒'));
      const meta = elText('div', 'navmeta');
      meta.appendChild(elText('div', 'nt', `${mod.num}. ${mod.title}`));
      const ns = elText('div', 'ns');
      ns.appendChild(elText('span', '', `${mod.estMinutes || 20} dk`));
      ns.appendChild(elText('span', '', `%${Math.round(mastery * 100)}`));
      meta.appendChild(ns);
      const mini = elText('div', 'minibar');
      const fill = elText('i', '');
      fill.style.width = `${Math.round(mastery * 100)}%`;
      mini.appendChild(fill);
      meta.appendChild(mini);
      item.appendChild(meta);
      item.onclick = () => {
        if (un) app.router.go(`#/c/${session.slug}/m/${mod.id}`);
        else toast('🔒 Önce önceki modülün kontrol noktasını geç', '');
      };
      nav.appendChild(item);
    });

    const prog = session.overallProgress();
    overall.textContent = `Genel ilerleme: %${prog.pct} · ${prog.passed}/${prog.total} modül geçildi`;
  };
  refresh();

  return {
    el,
    refresh,
    dispose: () => { if (stopCountdown) stopCountdown(); },
  };
}
