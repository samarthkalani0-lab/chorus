// Storage wrapper tests with a fake window.localStorage. No browser, no deps.
import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { load, save, newId, STORAGE_KEY } from '../src/storage.js';
import { emptyState, addHabit, toggle } from '../src/habits.js';

function fakeStorage({ getThrows = false, setThrows = false } = {}) {
  const data = new Map();
  return {
    data,
    getItem(key) {
      if (getThrows) throw new Error('SecurityError');
      return data.has(key) ? data.get(key) : null;
    },
    setItem(key, value) {
      if (setThrows) throw new Error('QuotaExceededError');
      data.set(key, String(value));
    },
  };
}

const hadWindow = 'window' in globalThis;
const savedWindow = globalThis.window;
const savedCrypto = Object.getOwnPropertyDescriptor(globalThis, 'crypto');

beforeEach(() => {
  globalThis.window = { localStorage: fakeStorage() };
});

afterEach(() => {
  if (hadWindow) globalThis.window = savedWindow;
  else delete globalThis.window;
  if (savedCrypto) Object.defineProperty(globalThis, 'crypto', savedCrypto);
});

const sample = () => {
  let s = addHabit(emptyState(), 'Run', 'a', '2026-11-29').state;
  return { ...s, habits: [toggle(s.habits[0], '2026-11-29')] };
};

test('load: nothing saved gives an empty state and ok', () => {
  assert.deepEqual(load(), { state: emptyState(), ok: true });
});

test('save then load round-trips under the versioned key', () => {
  const s = sample();
  assert.equal(save(s), true);
  assert.equal(STORAGE_KEY, 'habit-tracker:v1');
  assert.equal(window.localStorage.data.get(STORAGE_KEY), JSON.stringify(s));
  assert.deepEqual(load(), { state: s, ok: true });
});

test('load: corrupt JSON falls back to empty state', () => {
  window.localStorage.data.set(STORAGE_KEY, '{not json');
  const r = load();
  assert.deepEqual(r.state, emptyState());
  assert.equal(r.ok, true);
});

test('load: storage that throws reports ok false', () => {
  globalThis.window = { localStorage: fakeStorage({ getThrows: true }) };
  assert.deepEqual(load(), { state: emptyState(), ok: false });
});

test('load: missing localStorage or window reports ok false, does not throw', () => {
  globalThis.window = {};
  assert.deepEqual(load(), { state: emptyState(), ok: false });
  delete globalThis.window;
  assert.deepEqual(load(), { state: emptyState(), ok: false });
});

test('save: quota or disabled storage returns false, does not throw', () => {
  globalThis.window = { localStorage: fakeStorage({ setThrows: true }) };
  assert.equal(save(sample()), false);
  globalThis.window = {};
  assert.equal(save(sample()), false);
});

test('save: unserialisable state returns false', () => {
  const cyclic = emptyState();
  cyclic.self = cyclic;
  assert.equal(save(cyclic), false);
});

test('newId uses crypto.randomUUID when available', () => {
  Object.defineProperty(globalThis, 'crypto', { value: { randomUUID: () => 'uuid-1' }, configurable: true, writable: true });
  assert.equal(newId(), 'uuid-1');
});

test('newId falls back when randomUUID is missing or throws', () => {
  Object.defineProperty(globalThis, 'crypto', { value: {}, configurable: true, writable: true });
  const a = newId();
  assert.match(a, /^[0-9a-z]+-[0-9a-z]+$/);

  Object.defineProperty(globalThis, 'crypto', {
    value: { randomUUID: () => { throw new Error('insecure context'); } },
    configurable: true,
    writable: true,
  });
  const ids = new Set(Array.from({ length: 200 }, () => newId()));
  assert.equal(ids.size, 200, 'fallback ids are unique');
});

test('newId with real crypto gives distinct non-empty strings', () => {
  const a = newId();
  const b = newId();
  assert.equal(typeof a, 'string');
  assert.ok(a.length > 0);
  assert.notEqual(a, b);
});

// Known risk, not a crash: data written by a newer version (or partly corrupt
// JSON) loads as an empty state with ok: true, so the app's next save()
// silently overwrites it. Marked todo so it shows in the report without
// failing the suite. Expected behaviour is a matter for lead to decide.
test('load: unreadable saved data is not reported as ok (would be overwritten)', { todo: 'data-loss risk: lead to decide' }, () => {
  const future = JSON.stringify({ version: 2, habits: [{ id: 'a', name: 'Run', done: {} }] });
  window.localStorage.data.set(STORAGE_KEY, future);
  const r = load();
  assert.equal(r.ok, false, 'caller should be told the saved data was not understood');
});
