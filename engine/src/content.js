/* Course discovery and content loading.
 *
 * Two serving modes, one code path afterwards:
 *  - api mode: `ders serve` exposes GET api/courses and maps each course's
 *    content directory under c/<slug>/ — every course is an island in the
 *    same app.
 *  - static mode: any dumb file server exposes a single course under
 *    content/ (this is also the offline fallback). The app then has
 *    exactly one island.
 */
import { store } from './store.js';

async function fetchJson(url) {
  const res = await fetch(url, { cache: 'no-store' });
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res.json();
}

export function courseMetadata(manifest, fallbackId) {
  const nested = manifest && typeof manifest.course === 'object' ? manifest.course : {};
  const pick = (field, fallback) => nested[field] ?? manifest?.[field] ?? fallback;
  return {
    id: String(pick('id', pick('slug', fallbackId || 'course')) || 'course'),
    title: String(pick('title', 'Ders') || 'Ders'),
    subtitle: String(pick('subtitle', '') || ''),
    icon: String(pick('icon', '📘') || '📘'),
    deadline: pick('deadline', null) || null,
  };
}

/* Returns { mode, courses: [{ slug, base, title, subtitle, icon, deadline }] }. */
export async function discoverCourses() {
  const apiList = await store.probe();
  if (apiList) {
    return {
      mode: 'api',
      courses: apiList.map((c) => ({
        slug: String(c.slug),
        base: `c/${encodeURIComponent(c.slug)}/`,
        title: c.title || c.slug,
        subtitle: c.subtitle || '',
        icon: c.icon || '📘',
        deadline: c.deadline || null,
      })),
    };
  }
  /* Static fallback: exactly one course served under content/. */
  const manifest = await fetchJson('content/manifest.json');
  const meta = courseMetadata(manifest);
  return {
    mode: 'static',
    courses: [{ slug: meta.id, base: 'content/', ...meta, manifest }],
  };
}

/* Loads everything the renderer needs for one course. */
export async function loadCourseContent(course) {
  const manifest = course.manifest || await fetchJson(course.base + 'manifest.json');
  const meta = courseMetadata(manifest, course.slug);
  const files = manifest.modules || [];
  const loaded = await Promise.all(files.map(async (name) => {
    try {
      return await fetchJson(course.base + name);
    } catch (err) {
      console.error('module failed to load:', name, err);
      return null;
    }
  }));
  const mods = loaded.filter(Boolean).sort((a, b) => a.num - b.num);

  let glossary = [];
  try {
    const raw = await fetchJson(course.base + 'glossary.json');
    glossary = (raw.terms || raw || [])
      .map((t) => ({
        term: t.term,
        short: t.short || t.tr || '',
        long: t.long || '',
        words: [t.term].concat(t.aliases || []).sort((a, b) => b.length - a.length),
      }))
      .sort((a, b) => b.term.length - a.term.length);
  } catch { /* glossary is optional */ }

  return {
    meta,
    mods,
    glossary,
    imgSizes: manifest.imgSizes || {},
    pyodide: {
      packages: manifest.pyodide?.packages || [],
      files: manifest.pyodide?.files || [],
    },
  };
}
