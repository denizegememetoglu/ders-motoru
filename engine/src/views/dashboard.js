/* Ambient dashboard (#/dashboard): meant to sit full-screen on its own
 * workspace. Zero interaction, big typography, refreshes itself.
 *
 * Engaged time is NOT counted here — an always-open panel must never
 * inflate the study clock. Numbers are only shown when they exist: no
 * deadline → no countdown, no observed pace data → no pace column.
 *
 * Polling is fail-soft: a failed refresh keeps the last good data on
 * screen and marks the "son güncelleme" stamp stale.
 */
import { $, elText } from '../dom.js';
import { DASHBOARD_POLL_MS } from '../config.js';
import { levelOf } from '../gamify.js';
import { store } from '../store.js';
import { timer, localSecondsToday, localSecondsTotal } from '../timer.js';
import { startCountdown } from '../countdown.js';

function fmtDur(seconds) {
  const m = Math.floor(seconds / 60);
  if (m < 60) return `${m} dk`;
  return `${Math.floor(m / 60)} sa ${m % 60} dk`;
}

function fmtClock(date) {
  return date.toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
}

/* Mastery from a raw state blob (not session.state — the blob may come from
 * the backend or another tab, and must stay authoritative here). */
function masteryFromBlob(session, mod, blob) {
  const keys = session.gradedKeys(mod);
  const ok = blob.ok || {};
  if (!keys.length) return (blob.passed || {})[mod.id] ? 1 : 0;
  return keys.filter((k) => ok[k]).length / keys.length;
}

/* Focus course: nearest future deadline wins, else the first course. */
function pickFocus(courses) {
  const dated = courses
    .map((c) => ({ c, ms: c.deadline ? Date.parse(c.deadline) : NaN }))
    .filter((x) => Number.isFinite(x.ms) && x.ms > Date.now())
    .sort((a, b) => a.ms - b.ms);
  return dated.length ? dated[0].c : courses[0] || null;
}

async function freshBlob(slug) {
  return (await store.fetchState(slug)) || store.localLoad(slug) || {};
}

/* Engaged seconds per course: backend stats when available, else the
 * localStorage mirrors this browser keeps. */
async function timeNumbers(courses) {
  const stats = await store.fetchStats();
  const bySlug = new Map((stats?.courses || []).map((r) => [r.course, r]));
  let today = 0;
  let total = 0;
  for (const c of courses) {
    const row = bySlug.get(c.slug);
    today += row ? (row.todaySeconds || 0) : localSecondsToday(c.slug);
    total += row ? (row.totalSeconds || 0) : localSecondsTotal(c.slug);
  }
  return { today, total };
}

export async function dashboardView(app) {
  app.activeSession = null;
  timer.setContext(null, null, false);
  document.title = 'Panel — Ders';

  const courses = app.discovery.courses;
  const focus = pickFocus(courses);
  const session = focus ? await app.session(focus.slug) : null;

  const appEl = $('#app');
  appEl.innerHTML = '';
  const root = elText('div', '');
  root.id = 'dash';
  appEl.appendChild(root);

  /* -- top bar: what + when refreshed -- */
  const top = elText('div', 'dash-top');
  top.appendChild(elText('h1', '', session ? `📊 ${session.meta.title}` : '📊 Panel'));
  const stamp = elText('div', 'stamp', '—');
  top.appendChild(stamp);
  root.appendChild(top);

  if (!session) {
    root.appendChild(elText('p', 'muted', 'Henüz kurs yok.'));
    return;
  }

  /* -- hero countdown (only with a real deadline) -- */
  let stopCountdown = null;
  if (session.deadline) {
    const hero = elText('div', 'dash-hero');
    const cdv = elText('div', 'cdv', '—');
    hero.appendChild(cdv);
    hero.appendChild(elText('div', 'cdl',
      'Son tarihe kalan · ' +
      session.deadline.toLocaleString('tr-TR', { dateStyle: 'long', timeStyle: 'short' })));
    root.appendChild(hero);
    stopCountdown = startCountdown(session.deadline, cdv, cdv);
  }

  /* -- 4 stat cards -- */
  const cards = elText('div', 'dash-cards');
  const mkCard = (color, label) => {
    const card = elText('div', 'dcard');
    card.appendChild(elText('div', 'dl', label));
    const val = elText('div', `dv ${color}`, '—');
    card.appendChild(val);
    const sub = elText('div', 'ds', '');
    card.appendChild(sub);
    cards.appendChild(card);
    return { card, val, sub };
  };
  const cardLevel = mkCard('amber', 'Seviye');
  const barWrap = elText('div', 'bar');
  const barFill = elText('i', '');
  barWrap.appendChild(barFill);
  cardLevel.card.appendChild(barWrap);
  const cardStreak = mkCard('flame', 'Seri');
  const cardToday = mkCard('cyan', 'Bugün');
  const cardTotal = mkCard('green', 'Toplam');
  root.appendChild(cards);

  /* -- module progress bars -- */
  const modsBox = elText('div', 'dash-mods');
  root.appendChild(modsBox);

  /* -- live plan table -- */
  const planBox = elText('div', 'dash-plan');
  root.appendChild(planBox);

  /* -- other islands, one line each -- */
  const others = courses.filter((c) => c.slug !== focus.slug);
  const othersBox = others.length ? elText('div', 'dash-mods') : null;
  if (othersBox) root.appendChild(othersBox);

  const paintMods = (blob) => {
    modsBox.innerHTML = '';
    modsBox.appendChild(elText('h2', '', 'Modüller'));
    session.mods.forEach((mod) => {
      const pct = Math.round(masteryFromBlob(session, mod, blob) * 100);
      const passed = !!(blob.passed || {})[mod.id];
      const row = elText('div', 'dmod' + (passed ? ' done' : ''));
      row.appendChild(elText('div', 'dmt', `${passed ? '✅' : (mod.icon || '📘')} ${mod.num}. ${mod.title}`));
      const bar = elText('div', 'bar' + (passed ? ' ok' : ''));
      const fill = elText('i', '');
      fill.style.width = `${pct}%`;
      bar.appendChild(fill);
      row.appendChild(bar);
      row.appendChild(elText('div', 'dmp', `%${pct}`));
      modsBox.appendChild(row);
    });
  };

  const paintPlan = (blob, totalSeconds) => {
    planBox.innerHTML = '';
    planBox.appendChild(elText('h2', '', 'Canlı plan'));
    const passed = blob.passed || {};
    const remaining = session.mods.filter((m) => !passed[m.id]);
    if (!remaining.length) {
      planBox.appendChild(elText('p', '', '🏁 Bütün modüller geçildi.'));
      return;
    }

    /* Observed pace: minutes actually spent vs the estimates of the modules
     * already passed. Only shown once there is data to base it on. */
    const doneEst = session.mods
      .filter((m) => passed[m.id])
      .reduce((acc, m) => acc + (m.estMinutes || 20), 0);
    const spentMin = totalSeconds / 60;
    let pace = null;
    if (doneEst > 0 && spentMin > 5) {
      pace = Math.min(4, Math.max(0.25, spentMin / doneEst));
    }

    const table = document.createElement('table');
    const thead = document.createElement('thead');
    const hrow = document.createElement('tr');
    const heads = ['Modül', 'Tahmin', 'Biter'];
    if (pace != null) heads.push(`Gözlenen hız ×${pace.toFixed(1)}`);
    if (session.deadline) heads.push('Pay');
    heads.forEach((h) => hrow.appendChild(elText('th', '', h)));
    thead.appendChild(hrow);
    table.appendChild(thead);

    const tbody = document.createElement('tbody');
    let cumMin = 0;
    remaining.forEach((mod) => {
      const est = mod.estMinutes || 20;
      cumMin += est;
      const row = document.createElement('tr');
      row.appendChild(elText('td', '', `${mod.num}. ${mod.title}`));
      row.appendChild(elText('td', '', `${est} dk`));
      row.appendChild(elText('td', '', fmtClock(new Date(Date.now() + cumMin * 60_000))));
      if (pace != null) {
        row.appendChild(elText('td', '', fmtClock(new Date(Date.now() + cumMin * pace * 60_000))));
      }
      if (session.deadline) {
        const worst = pace != null ? Math.max(pace, 1) : 1;
        const slackMin = Math.round((session.deadline - Date.now()) / 60_000 - cumMin * worst);
        row.appendChild(elText('td', slackMin >= 0 ? 'slack-ok' : 'slack-bad',
          `${slackMin >= 0 ? '+' : '−'}${fmtDur(Math.abs(slackMin) * 60)}`));
      }
      tbody.appendChild(row);
    });
    table.appendChild(tbody);
    planBox.appendChild(table);
  };

  const paintOthers = (blobs) => {
    if (!othersBox) return;
    othersBox.innerHTML = '';
    othersBox.appendChild(elText('h2', '', 'Diğer adalar'));
    others.forEach((c) => {
      const blob = blobs.get(c.slug) || {};
      const row = elText('div', 'dmod');
      row.appendChild(elText('div', 'dmt', `${c.icon} ${c.title}`));
      row.appendChild(elText('div', 'dmp', `${blob.xp || 0} XP`));
      othersBox.appendChild(row);
    });
  };

  let disposed = false;
  const refresh = async () => {
    try {
      const blobs = new Map(await Promise.all(
        courses.map(async (c) => [c.slug, await freshBlob(c.slug)])));
      const time = await timeNumbers(courses);
      if (disposed) return;
      const blob = blobs.get(focus.slug) || {};

      const lv = levelOf(blob.xp || 0);
      cardLevel.val.textContent = `Sv ${lv.i}`;
      cardLevel.sub.textContent = `${lv.name} · ${blob.xp || 0} XP`;
      const pct = lv.next ? Math.round((100 * ((blob.xp || 0) - lv.base)) / (lv.next - lv.base)) : 100;
      barFill.style.width = `${Math.min(100, pct)}%`;

      cardStreak.val.textContent = `🔥 ${blob.streak || 0}`;
      cardStreak.sub.textContent = blob.best ? `rekor ${blob.best}` : '';
      cardToday.val.textContent = fmtDur(time.today);
      cardToday.sub.textContent = 'bütün adalar';
      cardTotal.val.textContent = fmtDur(time.total);
      cardTotal.sub.textContent = 'bütün adalar';

      paintMods(blob);
      paintPlan(blob, time.total);
      paintOthers(blobs);

      stamp.textContent = `⟳ ${fmtClock(new Date())}`;
      stamp.classList.remove('stale');
    } catch (err) {
      console.warn('dashboard refresh failed', err);
      stamp.classList.add('stale');
    }
  };
  await refresh();
  const interval = setInterval(refresh, DASHBOARD_POLL_MS);

  return () => {
    disposed = true;
    clearInterval(interval);
    if (stopCountdown) stopCountdown();
  };
}
