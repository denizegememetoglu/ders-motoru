/* Gate blocks: checkpoint (module exit exam) and boss (final free-text
 * exam with a shuffled question bank).
 *
 * Boss flow: questions come one at a time in a persisted random order,
 * answered in free English text and scored by keyword threshold. Model
 * answer and coaching only appear AFTER the student answers or skips —
 * never before they produced something themselves.
 */
import { elText, elHtml } from '../dom.js';
import { XP, CHECKPOINT_PASS_PCT } from '../config.js';
import { isRight, keywordScore, keywordNeed, keywordOk } from '../grading.js';
import { verdictAfter } from './helpers.js';
import { renderBlock } from './index.js';

/* ---------------- boss ---------------- */

export function boss(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const questions = block.questions || [];
  const passPct = block.passPct || CHECKPOINT_PASS_PCT;
  const title = block.title || 'Final sınavı';
  const wrap = elText('div', 'blk');
  const box = elText('div', 'boss');

  /* The question order is shuffled once and persisted so a reload never
   * hands out a different exam. */
  const ordKey = key + ':ord';
  if (!Array.isArray(S.ans[ordKey]) || S.ans[ordKey].length !== questions.length) {
    const order = questions.map((_, i) => i);
    for (let i = order.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [order[i], order[j]] = [order[j], order[i]];
    }
    S.ans[ordKey] = order;
    session.state.save();
  }
  const ord = S.ans[ordKey];
  const subOf = (qi) => `${key}:b${qi}`;
  const passed = (q, sub) => S.ans[sub] != null && keywordOk(q, S.ans[sub]);

  const tally = () => {
    let done = 0;
    let ok = 0;
    questions.forEach((q, i) => {
      if (S.ans[subOf(i)] != null) {
        done += 1;
        if (passed(q, subOf(i))) ok += 1;
      }
    });
    return { done, ok };
  };

  const head = elText('div', 'bosshead');
  const bar = elText('div', 'bossbar');
  const stage = elText('div', 'bossstage');
  const foot = elText('div', 'qfoot');
  box.appendChild(head);
  box.appendChild(bar);
  box.appendChild(stage);
  box.appendChild(foot);

  const paintHead = () => {
    const t = tally();
    const pct = t.done ? Math.round((100 * t.ok) / t.done) : 0;
    head.innerHTML = '';
    head.appendChild(elText('h4', '', `🎓 ${title}`));
    head.appendChild(elText('span', 'need',
      `${t.done}/${questions.length} cevaplandı · ${t.ok} geçti · şu an %${pct} (gerekli %${passPct})`));
    bar.innerHTML = '';
    ord.forEach((qi, pos) => {
      const state = S.ans[subOf(qi)] != null ? (passed(questions[qi], subOf(qi)) ? 'y' : 'n') : '';
      const dot = elText('span', 'bossdot ' + state, String(pos + 1));
      dot.title = `${pos + 1}. soru`;
      dot.onclick = () => showAt(pos);
      bar.appendChild(dot);
    });
  };

  let cur = 0;
  const firstUnanswered = () => {
    const i = ord.findIndex((qi) => S.ans[subOf(qi)] == null);
    return i < 0 ? 0 : i;
  };

  function showAt(pos) {
    cur = Math.max(0, Math.min(questions.length - 1, pos));
    const qi = ord[cur];
    const q = questions[qi];
    const sub = subOf(qi);
    stage.innerHTML = '';
    foot.innerHTML = '';

    const card = elText('div', 'bosscard');
    const qh = elText('div', 'qh spread');
    qh.appendChild(elText('span', '', `Soru ${cur + 1}/${questions.length} · zorluk ${'★'.repeat(q.difficulty || 1)}`));
    qh.appendChild(elText('span', 'muted', q.id || ''));
    card.appendChild(qh);
    card.appendChild(elText('div', 'bossask', q.q));

    /* The Turkish hint stays optional: try to understand it yourself first. */
    const hintBtn = elText('button', 'ghost small', 'Türkçe ipucu');
    const hintBox = elText('div', 'bosshint', q.trHint || '');
    hintBox.style.display = 'none';
    hintBtn.onclick = () => {
      hintBox.style.display = hintBox.style.display === 'none' ? 'block' : 'none';
    };
    card.appendChild(hintBtn);
    card.appendChild(hintBox);

    const answered = S.ans[sub] != null;
    const ta = elText('textarea', 'txt');
    ta.rows = 6;
    ta.placeholder = 'Cevabını İngilizce yaz. Konuşur gibi, tam cümlelerle.';
    if (answered) { ta.value = S.ans[sub]; ta.disabled = true; }
    card.appendChild(ta);

    const reveal = () => {
      const keywords = q.keywords || [];
      const { got, hits } = keywordScore(keywords, S.ans[sub]);
      const kwbox = elText('div', 'bosskw');
      keywords.forEach((k) => {
        kwbox.appendChild(elText('span', 'kw' + (hits.includes(k) ? ' hit' : ''), k));
      });
      card.appendChild(kwbox);
      const need = keywordNeed(keywords, q.minKeywords);
      verdictAfter(card, got >= need,
        `Anahtar noktalardan <b>${got}/${keywords.length}</b> tanesi geçti. Gereken: ${need}.`, ctx);
      const model = elText('div', 'bossmodel');
      model.appendChild(elText('div', 'ct', 'Model cevap'));
      model.appendChild(elHtml('div', '', q.model || ''));
      card.appendChild(model);
      if (q.coaching) {
        const coach = elText('div', 'bosscoach');
        coach.appendChild(elText('div', 'ct', 'Koçluk notu'));
        coach.appendChild(elHtml('div', '', q.coaching));
        card.appendChild(coach);
      }
    };

    if (answered) {
      reveal();
    } else {
      const send = elText('button', 'primary', 'Cevabı gönder');
      const skip = elText('button', 'ghost small', 'Pas geç, model cevabı göster');
      send.onclick = () => {
        const value = ta.value.trim();
        if (!value) return;
        S.ans[sub] = value;
        S.ok[sub] = 1;
        session.state.save();
        ta.disabled = true;
        const ok = passed(q, sub);
        reveal();
        session.gamify.hit(ok);
        if (ok) session.gamify.addXP(q.xp || XP.bossQuestion, 'boss sorusu', card);
        paintHead();
        navFoot();
      };
      skip.onclick = () => {
        S.ans[sub] = '';
        S.ok[sub] = 1;
        session.state.save();
        ta.disabled = true;
        reveal();
        session.gamify.hit(false);
        paintHead();
        navFoot();
      };
      foot.appendChild(send);
      foot.appendChild(skip);
    }
    stage.appendChild(card);
    navFoot();
    paintHead();
  }

  function navFoot() {
    [...foot.querySelectorAll('.bossnav')].forEach((x) => x.remove());
    const nav = elText('div', 'bossnav');
    if (cur > 0) {
      const prev = elText('button', 'ghost small', '← Önceki');
      prev.onclick = () => showAt(cur - 1);
      nav.appendChild(prev);
    }
    if (cur < questions.length - 1) {
      const next = elText('button', 'primary', 'Sonraki soru →');
      next.onclick = () => showAt(cur + 1);
      nav.appendChild(next);
    } else {
      const finish = elText('button', 'primary', 'Sonucu gör');
      finish.onclick = () => {
        const t = tally();
        const pct = Math.round((100 * t.ok) / Math.max(1, questions.length));
        const win = pct >= passPct;
        const res = elText('div', 'cpres ' + (win ? 'y' : 'n'));
        res.appendChild(elText('div', 'big', `%${pct}`));
        res.appendChild(elText('div', '', `${t.ok}/${questions.length} soru geçti`));
        res.appendChild(elText('div', 'muted pad-top', win
          ? 'Sınavı geçtin. Yarın aynı soruların çoğu tekrar gelecek.'
          : `%${passPct} gerekiyordu. Geçemediğin sorulara dön, model cevabı oku, "Hepsini sıfırla" ile tekrar dene.`));
        stage.appendChild(res);
        res.scrollIntoView({ behavior: 'smooth', block: 'center' });
      };
      nav.appendChild(finish);
    }
    const reset = elText('button', 'ghost small', 'Hepsini sıfırla');
    reset.onclick = () => {
      questions.forEach((_, i) => {
        delete S.ans[subOf(i)];
        delete S.ok[subOf(i)];
      });
      delete S.ans[ordKey];
      session.state.save();
      ctx.rerender();
    };
    nav.appendChild(reset);
    foot.appendChild(nav);
  }

  paintHead();
  if (questions.length) showAt(firstUnanswered());
  wrap.appendChild(box);
  return wrap;
}

/* ---------------- checkpoint ---------------- */

export function checkpoint(block, ctx) {
  const { session, key, mod } = ctx;
  const S = session.state.s;
  const questions = block.questions || [];
  const passPct = block.passPct || CHECKPOINT_PASS_PCT;
  const alreadyPassed = !!S.passed[mod.id];
  const wrap = elText('div', 'blk');
  const box = elText('div', 'cp' + (alreadyPassed ? ' passed' : ''));

  const head = elText('div', 'cph');
  head.appendChild(elText('h4', '', `${alreadyPassed ? '✅' : '🔒'} Kontrol noktası`));
  head.appendChild(elText('span', 'need', `Geçmek için %${passPct} · ${questions.length} soru`));
  box.appendChild(head);
  box.appendChild(elText('p', 'muted', alreadyPassed
    ? 'Bu modülü geçtin. İstersen tekrar bak.'
    : 'Bunu geçmeden sonraki modül açılmıyor. Yanlış yaparsan sorun değil, tekrar deneyebilirsin.'));

  questions.forEach((q, i) => {
    const sub = `${key}:cp${i}`;
    const holder = elText('div', 'cpq');
    holder.appendChild(renderBlock(q, { ...ctx, key: sub }));
    box.appendChild(holder);
  });

  const foot = elText('div', 'qfoot');
  const btn = elText('button', 'primary', alreadyPassed ? 'Tekrar hesapla' : 'Sonucu gör');
  const again = elText('button', 'ghost small', 'Soruları sıfırla');
  const resBox = elText('div');

  btn.onclick = () => {
    let right = 0;
    let answered = 0;
    questions.forEach((q, i) => {
      const sub = `${key}:cp${i}`;
      if (S.ok[sub]) answered += 1;
      if (isRight(q, S.ans[sub], S.ok[sub])) right += 1;
    });
    const pct = Math.round((100 * right) / Math.max(1, questions.length));
    const win = pct >= passPct;
    resBox.innerHTML = '';
    const res = elText('div', 'cpres ' + (win ? 'y' : 'n'));
    res.appendChild(elText('div', 'big', `%${pct}`));
    res.appendChild(elText('div', '', `${right}/${questions.length} doğru · ${answered}/${questions.length} cevaplandı`));
    resBox.appendChild(res);
    if (win) {
      if (!S.passed[mod.id]) {
        S.passed[mod.id] = 1;
        session.state.save();
        session.gamify.addXP(XP.checkpointPass, 'kontrol noktası', box);
        box.classList.add('passed');
        ctx.celebrate(session.nextOf(mod.id));
      }
      session.emitChange();
    } else {
      res.appendChild(elText('div', 'muted pad-top',
        'Yetmedi. Yanlışlarına bak, "Soruları sıfırla" ile tekrar dene.'));
    }
  };
  again.onclick = () => {
    questions.forEach((_, i) => {
      const sub = `${key}:cp${i}`;
      delete S.ans[sub];
      delete S.ok[sub];
    });
    session.state.save();
    ctx.rerender();
  };
  foot.appendChild(btn);
  foot.appendChild(again);
  box.appendChild(foot);
  box.appendChild(resBox);
  wrap.appendChild(box);
  return wrap;
}
