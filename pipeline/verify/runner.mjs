/* Build-time code runner: loads the SAME vendored Pyodide the student's
 * browser uses, so a captured expectedOutput is byte-identical to what the
 * engine will print. NDJSON over stdio, one JSON job per line:
 *   in : {"id": "...", "code": "...", "packages": [], "files": [{"path","mountAs"}]}
 *   out: {"id": "...", "ok": true, "output": "..."} | {"id", "ok": false, "error"}
 * Usage: node runner.mjs /abs/path/to/engine/vendor/pyodide
 */
import { createInterface } from 'node:readline';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const vendorDir = process.argv[2];
const { loadPyodide } = await import(pathToFileURL(`${vendorDir}/pyodide.mjs`).href);
const py = await loadPyodide({ indexURL: `${vendorDir}/` });
process.stdout.write(JSON.stringify({ ready: true }) + '\n');

const loadedPackages = new Set();
const rl = createInterface({ input: process.stdin });
for await (const line of rl) {
  if (!line.trim()) continue;
  const job = JSON.parse(line);
  const chunks = [];
  py.setStdout({ batched: (s) => chunks.push(s) });
  py.setStderr({ batched: (s) => chunks.push(s) });
  try {
    const missing = (job.packages || []).filter((p) => !loadedPackages.has(p));
    if (missing.length) {
      await py.loadPackage(missing);
      missing.forEach((p) => loadedPackages.add(p));
    }
    for (const file of job.files || []) {
      py.FS.writeFile(file.mountAs, readFileSync(file.path));
    }
    await py.runPythonAsync(job.code);
    process.stdout.write(JSON.stringify({ id: job.id, ok: true, output: chunks.join('\n') }) + '\n');
  } catch (err) {
    process.stdout.write(JSON.stringify({
      id: job.id, ok: false, output: chunks.join('\n'), error: String(err),
    }) + '\n');
  }
}
