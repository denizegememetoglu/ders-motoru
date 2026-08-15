/* Pyodide runtime, driven entirely by the course manifest:
 *   pyodide: { packages: ["numpy", ...], files: [{ url, mountAs }] }
 *
 * Files are the course's real data mounted into the virtual FS, so
 * exercises operate on real data, not toy data. State transitions are
 * observable so any number of code blocks can show live status without
 * polling (the previous engine polled with setInterval per block).
 */

export class PyodideRuntime {
  constructor(base, config) {
    this.base = base;
    this.config = config || { packages: [], files: [] };
    this.state = 'none';   /* none | loading | ready | failed */
    this.instance = null;
    this.promise = null;
    this.listeners = new Set();
    this.statusText = '';
  }

  onState(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  #set(state, statusText = '') {
    this.state = state;
    this.statusText = statusText;
    for (const fn of this.listeners) fn(state, statusText);
  }

  /* Called when a module containing code blocks opens: start loading in
   * the background so "Çalıştır" is instant by the time it is clicked. */
  prewarm(mod) {
    if (this.state !== 'none') return;
    const hasCode = (mod.blocks || []).some((b) =>
      b.type === 'code' ||
      (b.type === 'checkpoint' && (b.questions || []).some((q) => q.type === 'code')));
    if (hasCode) this.get().catch(() => { /* surfaced on demand */ });
  }

  async get() {
    if (this.instance) return this.instance;
    if (!this.promise) this.promise = this.#load();
    return this.promise;
  }

  async #load() {
    this.#set('loading', 'Python çekirdeği açılıyor...');
    try {
      if (!window.loadPyodide) {
        await new Promise((resolve, reject) => {
          const script = document.createElement('script');
          script.src = 'vendor/pyodide/pyodide.js';
          script.onload = resolve;
          script.onerror = () => reject(new Error('vendor/pyodide/pyodide.js yok'));
          document.head.appendChild(script);
        });
      }
      const py = await window.loadPyodide({ indexURL: 'vendor/pyodide/' });

      const packages = this.config.packages || [];
      if (packages.length) {
        this.#set('loading', `${packages.join(', ')} yükleniyor...`);
        await py.loadPackage(packages);
      }

      for (const file of this.config.files || []) {
        try {
          const res = await fetch(this.base + file.url);
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          const buf = new Uint8Array(await res.arrayBuffer());
          py.FS.writeFile(file.mountAs || file.url.split('/').pop(), buf);
        } catch (err) {
          console.warn('pyodide dosyası bağlanamadı:', file.url, err);
        }
      }

      if (packages.length) {
        /* Import ahead of time: keeps warnings out of the student's first
         * output and makes the first run instant. */
        this.#set('loading', 'kütüphaneler hazırlanıyor...');
        await py.runPythonAsync(
          "import warnings; warnings.filterwarnings('ignore')\n" +
          packages.map((p) => `import ${p.replace(/-/g, '_')}`).join('\n'),
        ).catch(() => { /* an unimportable package name is not fatal */ });
      }

      this.instance = py;
      this.#set('ready', 'Python hazır ▶');
      return py;
    } catch (err) {
      this.promise = null;
      this.#set('failed', 'Python yüklenemedi');
      throw err;
    }
  }

  async run(source, onOutput) {
    const py = await this.get();
    py.setStdout({ batched: (s) => onOutput(s + '\n') });
    py.setStderr({ batched: (s) => onOutput(s + '\n') });
    return py.runPythonAsync(source);
  }
}
