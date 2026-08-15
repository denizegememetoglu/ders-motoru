/* Course view: sidebar + one module's blocks + sticky footer bar.
 * Route: #/c/<slug> (current module) or #/c/<slug>/m/<id>.
 */
import { $, elText } from '../dom.js';
import { FORCE_UNLOCK_SECONDS } from '../config.js';
import { tex } from '../katex.js';
import { glossify } from '../glossary.js';
import { toast, confetti } from '../toast.js';
import { timer } from '../timer.js';
import { renderBlock } from '../blocks/index.js';
import { buildSidebar } from './sidebar.js';

export async function courseView(app, route) {
  const session = await app.session(route.slug);
  app.activeSession = session;
  const S = session.state.s;

  /* Pick the module: requested → unlocked check → stored current → first. */
  let mod = route.moduleId ? session.byId[route.moduleId] : null;
  if (mod && !session.unlocked(mod.id)) {
    toast('🔒 Önce önceki modülün kontrol noktasını geç', '');
    mod = null;
  }
  if (!mod) mod = session.byId[S.cur] || session.mods[0];
  if (!mod) throw new Error('bu kursta modül yok');
  S.cur = mod.id;
  session.state.save();

  session.pyodide.prewarm(mod);
  timer.setContext(session.courseId, mod.id, true);
  document.title = `${session.meta.title} — Ders`;

  const appEl = $('#app');
  appEl.innerHTML = '';
  const sidebar = buildSidebar(app, session, mod.id);
  appEl.appendChild(sidebar.el);

  const main = elText('div', '');
  main.id = 'main';
  const view = elText('div', 'wrap');
  view.id = 'view';
  main.appendChild(view);
  const footbar = buildFootbar(app, session, mod);
  main.appendChild(footbar.el);
  appEl.appendChild(main);

  const celebrate = (nextMod) => {
    const fx = $('#unlockfx');
    $('#ufxT').textContent = nextMod ? 'Yeni modül açıldı' : 'Bitirdin!';
    $('#ufxP').textContent = nextMod
      ? `${nextMod.num}. ${nextMod.title}`
      : 'Bütün modülleri geçtin. Desteyle ve tekrarlarla taze tut.';
    fx.style.display = 'grid';
    confetti();
    $('#ufxGo').onclick = () => {
      fx.style.display = 'none';
      if (nextMod) app.router.go(`#/c/${session.slug}/m/${nextMod.id}`);
    };
  };

  const renderModule = () => {
    view.innerHTML = '';
    const head = elText('div', 'mhead');
    head.appendChild(elText('div', 'mkicker', `Modül ${mod.num} / ${session.mods.length}`));
    head.appendChild(elText('h2', '', `${mod.icon || ''} ${mod.title}`.trim()));
    if (mod.subtitle) head.appendChild(elText('p', '', mod.subtitle));
    head.appendChild(elText('div', 'mtime',
      `⏱ tahmini ${mod.estMinutes || 20} dakika · ${session.gradedKeys(mod).length} puanlı görev`));
    view.appendChild(head);

    (mod.blocks || []).forEach((block, i) => {
      const ctx = {
        session,
        mod,
        key: `${mod.id}:${i}`,
        rerender: renderModule,
        celebrate,
      };
      view.appendChild(renderBlock(block, ctx));
    });

    view.appendChild(endOfModule(app, session, mod, renderModule));
    tex(view);
    glossify(view, session.glossary);
  };
  renderModule();
  main.scrollTop = 0;

  const unsubscribe = session.onChange(() => {
    sidebar.refresh();
    footbar.refresh();
  });

  return () => {
    unsubscribe();
    sidebar.dispose();
    footbar.dispose();
  };
}

/* Sticky footer: module progress + prev/next + reset. */
function buildFootbar(app, session, mod) {
  const S = session.state.s;
  const el = elText('div', '');
  el.id = 'footbar';

  const fp = elText('div', 'fp');
  const label = elText('div', 'fl');
  const bar = elText('div', 'bar');
  const fill = elText('i', '');
  bar.appendChild(fill);
  fp.appendChild(label);
  fp.appendChild(bar);
  el.appendChild(fp);

  const prev = elText('button', 'ghost small', '← Önceki');
  const next = elText('button', 'primary small', 'Sonraki →');
  const reset = elText('button', 'ghost small', 'Sıfırla');
  prev.onclick = () => {
    const p = session.prevOf(mod.id);
    if (p) app.router.go(`#/c/${session.slug}/m/${p.id}`);
  };
  next.onclick = () => {
    const n = session.nextOf(mod.id);
    if (!n) { toast('Son modüldesin', ''); return; }
    if (session.unlocked(n.id)) {
      app.router.go(`#/c/${session.slug}/m/${n.id}`);
    } else {
      toast('🔒 Önce kontrol noktasını geç', '');
      const cp = $('.cp');
      if (cp) cp.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  };
  let resetArmed = null;
  reset.onclick = () => {
    if (!resetArmed) {
      reset.textContent = 'Emin misin? Tekrar bas';
      resetArmed = setTimeout(() => { resetArmed = null; reset.textContent = 'Sıfırla'; }, 4000);
      return;
    }
    clearTimeout(resetArmed);
    session.state.reset();
    location.reload();
  };
  el.appendChild(prev);
  el.appendChild(next);
  el.appendChild(reset);

  const refresh = () => {
    const mastery = session.mastery(mod);
    label.textContent = `${mod.num}. ${mod.title} · %${Math.round(mastery * 100)}`;
    fill.style.width = `${Math.round(mastery * 100)}%`;
    bar.classList.toggle('ok', !!S.passed[mod.id]);
  };
  refresh();

  return { el, refresh, dispose: () => { if (resetArmed) clearTimeout(resetArmed); } };
}

/* End-of-module box: jump to the next module, or break its lock by
 * holding the button for FORCE_UNLOCK_SECONDS. */
function endOfModule(app, session, mod, rerender) {
  const S = session.state.s;
  const wrap = elText('div', 'blk endbox');
  const next = session.nextOf(mod.id);

  if (!next) {
    const box = elText('div', 'callout key');
    box.appendChild(elText('div', 'ct', '🏁 Son modül'));
    box.appendChild(elText('p', '', 'Buraya kadar geldiysen hazırsın. Desteyle ve tekrar planıyla taze tut.'));
    wrap.appendChild(box);
    return wrap;
  }

  const unlockedNext = session.unlocked(next.id);
  const box = elText('div', 'callout ' + (unlockedNext ? 'analogy' : 'warn'));
  box.appendChild(elText('div', 'ct', unlockedNext ? '➡️ Sıradaki' : '🔒 Kilitli'));
  const p = elText('p', '');
  p.appendChild(elText('b', '', `${next.num}. ${next.title}`));
  if (next.subtitle) p.appendChild(document.createTextNode(` — ${next.subtitle}`));
  box.appendChild(p);

  const row = elText('div', 'row');
  if (unlockedNext) {
    const goBtn = elText('button', 'primary', `${next.num}. modüle geç →`);
    goBtn.onclick = () => app.router.go(`#/c/${session.slug}/m/${next.id}`);
    row.appendChild(goBtn);
  } else {
    const breakBtn = elText('button', '', `🔓 Kilidi kır (${FORCE_UNLOCK_SECONDS} sn basılı tut)`);
    let interval = null;
    let held = 0;
    const start = () => {
      held = 0;
      breakBtn.textContent = `🔓 Basılı tut... ${FORCE_UNLOCK_SECONDS}`;
      interval = setInterval(() => {
        held += 1;
        if (held >= FORCE_UNLOCK_SECONDS) {
          clearInterval(interval);
          interval = null;
          S.forced[next.id] = 1;
          session.state.save();
          toast('🔓 Kilit kırıldı, ama checkpoint hâlâ orada', '');
          session.emitChange();
          rerender();
        } else {
          breakBtn.textContent = `🔓 Basılı tut... ${FORCE_UNLOCK_SECONDS - held}`;
        }
      }, 1000);
    };
    const stop = () => {
      if (interval) {
        clearInterval(interval);
        interval = null;
        breakBtn.textContent = `🔓 Kilidi kır (${FORCE_UNLOCK_SECONDS} sn basılı tut)`;
      }
    };
    breakBtn.onmousedown = start;
    breakBtn.onmouseup = stop;
    breakBtn.onmouseleave = stop;
    breakBtn.ontouchstart = (e) => { e.preventDefault(); start(); };
    breakBtn.ontouchend = stop;
    row.appendChild(breakBtn);

    const toCp = elText('button', 'ghost small', 'Kontrol noktasına git');
    toCp.onclick = () => {
      const cp = $('.cp');
      if (cp) cp.scrollIntoView({ behavior: 'smooth', block: 'center' });
    };
    row.appendChild(toCp);
  }
  box.appendChild(row);
  wrap.appendChild(box);
  return wrap;
}
