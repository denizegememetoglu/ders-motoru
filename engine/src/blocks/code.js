/* Code block: hand-typed Python graded by regex checks, executed for real
 * in Pyodide. If Pyodide cannot load (vendor missing, no wasm), the
 * build-time captured `expectedOutput` is shown instead so the exercise
 * still teaches something.
 */
import { elText, elHtml, esc } from '../dom.js';
import { XP } from '../config.js';
import { runCodeChecks } from '../grading.js';
import { qhead } from './helpers.js';

export function code(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const xp = block.xp || XP.code;
  const wrap = elText('div', 'blk');
  const box = elText('div', 'code');

  const head = elText('div', 'codehd');
  head.appendChild(qhead('🐍 Kodu ELLE yaz', xp));
  if (block.prompt) head.appendChild(elHtml('div', '', block.prompt));
  box.appendChild(head);

  const editor = elText('div', 'editor');
  const gutter = elText('div', 'gutter');
  const ta = elText('textarea', 'codearea');
  ta.spellcheck = false;
  ta.value = S.ans[key] != null ? S.ans[key] : (block.starter || '');
  editor.appendChild(gutter);
  editor.appendChild(ta);
  box.appendChild(editor);

  const saveSource = () => {
    S.ans[key] = ta.value;
    session.state.save();
  };
  const paintGutter = () => {
    const lines = ta.value.split('\n').length;
    gutter.innerHTML = Array.from({ length: Math.max(lines, 8) }, (_, i) => i + 1).join('<br>');
  };
  paintGutter();
  ta.oninput = () => { paintGutter(); saveSource(); };
  ta.onkeydown = (e) => {
    if (e.key === 'Tab') {
      e.preventDefault();
      const s = ta.selectionStart;
      const t = ta.selectionEnd;
      ta.value = ta.value.slice(0, s) + '    ' + ta.value.slice(t);
      ta.selectionStart = ta.selectionEnd = s + 4;
      paintGutter();
      saveSource();
    }
  };

  const foot = elText('div', 'codefoot');
  const btnCheck = elText('button', 'primary', '✓ Kontrol et');
  const btnRun = elText('button', '', '▶ Çalıştır');
  const btnSolution = elText('button', 'ghost small', 'Çözümü göster');
  const btnReset = elText('button', 'ghost small', 'Baştan');
  const status = elText('span', 'muted', session.pyodide.state === 'ready' ? 'Python hazır ▶' : '');
  const unsubscribe = session.pyodide.onState((state, text) => {
    if (!status.isConnected) { unsubscribe(); return; }
    status.textContent = state === 'ready' ? 'Python hazır ▶' : (state === 'loading' ? text : '');
  });
  if (session.pyodide.state === 'loading') status.textContent = 'Python arka planda hazırlanıyor...';
  foot.appendChild(btnCheck);
  foot.appendChild(btnRun);
  foot.appendChild(btnSolution);
  foot.appendChild(btnReset);
  foot.appendChild(elText('span', 'spacer'));
  foot.appendChild(status);
  box.appendChild(foot);

  const results = elText('div', 'checkbox-results');
  box.appendChild(results);
  const out = elText('pre', 'out');
  out.style.display = 'none';
  box.appendChild(out);

  const runChecks = () => {
    results.innerHTML = '';
    const checked = runCodeChecks(block.checks, ta.value);
    checked.forEach((c) => {
      results.appendChild(elText('div', 'checkline ' + (c.passed ? 'y' : 'n'),
        (c.passed ? '✅ ' : '❌ ') + (c.msg || c.pattern)));
    });
    /* No checks defined → pass on any real attempt. */
    const all = checked.length ? checked.every((c) => c.passed) : ta.value.trim().length > 10;
    if (all && !S.ok[key]) {
      S.ok[key] = 1;
      session.state.save();
      session.gamify.hit(true);
      session.gamify.addXP(xp, 'kod', box);
      results.appendChild(elText('div', 'checkline y big', '🎉 Hepsi tamam. Bir de çalıştır, çıktıyı gör.'));
    } else if (!all) {
      session.gamify.hit(false);
    }
    return all;
  };
  btnCheck.onclick = runChecks;

  btnSolution.onclick = () => {
    ta.value = block.solution || '';
    paintGutter();
    saveSource();
    results.innerHTML = '';
    results.appendChild(elText('div', 'checkline n big', 'Çözüm yapıştırıldı. Sil ve kendin yaz, öyle öğreniyorsun.'));
    if (!S.ok[key]) {
      S.ok[key] = 1;
      session.state.save();
      session.emitChange();
    }
  };

  btnReset.onclick = () => {
    ta.value = block.starter || '';
    paintGutter();
    saveSource();
    results.innerHTML = '';
    out.style.display = 'none';
  };

  btnRun.onclick = async () => {
    out.style.display = 'block';
    out.textContent = '';
    status.textContent = session.pyodide.state === 'ready'
      ? 'çalışıyor...' : 'Python yükleniyor (ilk sefer 20-40 sn)...';
    btnRun.disabled = true;
    try {
      await session.pyodide.run(ta.value, (chunk) => { out.textContent += chunk; });
      status.textContent = 'bitti';
    } catch (err) {
      out.textContent += '\n' + String(err.message || err);
      if (session.pyodide.state === 'failed') {
        status.textContent = 'Python yüklenemedi';
        if (block.expectedOutput) {
          out.textContent =
            '# (yerel Python açılamadı, bu kodun ÖNCEDEN alınmış gerçek çıktısı)\n\n' + block.expectedOutput;
        }
      } else {
        status.textContent = 'hata';
      }
    }
    btnRun.disabled = false;
    out.scrollTop = out.scrollHeight;
  };

  if (block.expectedOutput) {
    const details = document.createElement('details');
    details.innerHTML =
      `<summary class="outsum">Beklenen çıktı</summary><pre class="out flat">${esc(block.expectedOutput)}</pre>`;
    box.appendChild(details);
  }

  wrap.appendChild(box);
  return wrap;
}
