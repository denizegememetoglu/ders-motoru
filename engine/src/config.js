/* Engine-wide constants. Content never hardcodes these; blocks may override
 * per-block XP with their own `xp` field. */

export const LEVELS = [
  [0, 'Başlangıç'], [200, 'Öğrenci'], [500, 'Uygulayıcı'], [900, 'Uzman'],
  [1400, 'Usta'], [2000, 'Şampiyon'], [2800, 'Efsane'],
];

/* Default XP per graded block type — previously scattered as inline
 * literals across the renderer. */
export const XP = {
  quiz: 10,
  multi: 15,
  fill: 15,
  match: 20,
  order: 20,
  sayIt: 25,
  hotspotHunt: 25,
  code: 40,
  bossQuestion: 30,
  checkpointPass: 100,
};

export const GRADED = new Set([
  'quiz', 'multi', 'fill', 'match', 'order', 'sayIt', 'code',
  'hotspotHunt', 'checkpoint', 'boss',
]);

export const CHECKPOINT_PASS_PCT = 70;
export const KEYWORD_PASS_RATIO = 0.6;
export const HUNT_TRIES = 3;
export const FORCE_UNLOCK_SECONDS = 5;

/* Engaged-time tracking: pause after this much inactivity. */
export const IDLE_MS = 90_000;
/* Flush accumulated engaged time to the store this often. */
export const TIME_FLUSH_MS = 30_000;

/* Ambient dashboard poll interval. */
export const DASHBOARD_POLL_MS = 20_000;

export const SAVE_PREFIX = 'ders-engine-v1';
