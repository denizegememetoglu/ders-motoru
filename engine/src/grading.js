/* The single source of truth for every grading decision.
 *
 * All functions are pure: they take the block definition and the stored
 * answer and return a boolean/score. The renderer and the checkpoint
 * tally both call these, so the two can never drift apart (the previous
 * engine duplicated this logic inline and in `isRight`).
 */
import { norm } from './dom.js';
import { KEYWORD_PASS_RATIO } from './config.js';

export function quizOk(block, answer) {
  return answer === block.answer;
}

export function multiOk(block, answer) {
  if (!Array.isArray(answer)) return false;
  const want = block.answers || [];
  return answer.length === want.length && answer.every((x) => want.includes(x));
}

export function fillOk(block, answer) {
  if (answer == null) return false;
  const value = norm(answer);
  return (block.accept || [])
    .map(norm)
    .some((accepted) => value === accepted || (accepted.length > 3 && value.includes(accepted)));
}

export function matchOk(block, answer) {
  return Array.isArray(answer) && answer.length === (block.pairs || []).length;
}

export function orderOk(block, answer) {
  return Array.isArray(answer) && answer.length > 0 && answer.every((v, i) => v === i);
}

/* Keyword scoring shared by sayIt, boss questions and their checkpoints. */
export function keywordScore(keywords, answer) {
  const text = norm(answer || '');
  const hits = (keywords || []).filter((k) => text.includes(norm(k)));
  return { got: hits.length, total: (keywords || []).length, hits };
}

export function keywordNeed(keywords, minKeywords) {
  /* Truthy check on purpose: minKeywords of 0 would make every answer
   * pass, so it falls back to the ratio like the legacy engine did. */
  if (minKeywords) return minKeywords;
  return Math.max(1, Math.ceil((keywords || []).length * KEYWORD_PASS_RATIO));
}

export function keywordOk(block, answer) {
  if (answer == null) return false;
  const { got } = keywordScore(block.keywords, answer);
  return got >= keywordNeed(block.keywords, block.minKeywords);
}

/* Grade any question given its stored answer and the ok-map entry (code
 * blocks are graded by their own check runner, recorded in okMap). */
export function isRight(question, answer, okEntry) {
  if (question.minKeywords != null && question.keywords) return keywordOk(question, answer);
  switch (question.type) {
    case 'quiz': return quizOk(question, answer);
    case 'multi': return multiOk(question, answer);
    case 'fill': return fillOk(question, answer);
    case 'match': return matchOk(question, answer);
    case 'order': return orderOk(question, answer);
    case 'sayIt': return keywordOk(question, answer);
    case 'code': return !!okEntry;
    default: return !!okEntry;
  }
}

/* Regex checks for code blocks. A broken pattern counts as a failed check
 * rather than a thrown error mid-render. */
export function runCodeChecks(checks, source) {
  return (checks || []).map((check) => {
    let passed = false;
    try {
      passed = new RegExp(check.pattern, 'm').test(source);
    } catch {
      passed = false;
    }
    return { ...check, passed };
  });
}
