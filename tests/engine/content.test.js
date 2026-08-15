import './helpers/dom-stub.js';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { courseMetadata } from '../../engine/src/content.js';

test('nested course object wins', () => {
  const meta = courseMetadata({
    course: { id: 'fixture', title: 'Test Adası', subtitle: 'alt', icon: '🧪', deadline: '2027-01-01T12:00:00' },
  });
  assert.equal(meta.id, 'fixture');
  assert.equal(meta.title, 'Test Adası');
  assert.equal(meta.icon, '🧪');
  assert.equal(meta.deadline, '2027-01-01T12:00:00');
});

test('flat legacy fields still resolve', () => {
  const meta = courseMetadata({ id: 'old', title: 'Eski', subtitle: 's' });
  assert.equal(meta.id, 'old');
  assert.equal(meta.title, 'Eski');
});

test('defaults and fallback id', () => {
  const meta = courseMetadata({}, 'slug-x');
  assert.equal(meta.id, 'slug-x');
  assert.equal(meta.title, 'Ders');
  assert.equal(meta.icon, '📘');
  assert.equal(meta.deadline, null);
});
