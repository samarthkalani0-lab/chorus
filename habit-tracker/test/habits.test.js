// Pin a timezone with DST so date maths is tested where it usually breaks.
process.env.TZ = 'America/New_York';

import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  dateKey,
  addDays,
  lastNDays,
  dayLabel,
  toggle,
  currentStreak,
  bestStreak,
  addHabit,
  renameHabit,
  deleteHabit,
  parseState,
  emptyState,
  cleanName,
  MAX_NAME_LENGTH,
  keyToDate,
  isValidKey,
  isDone,
  updateHabit,
  STATE_VERSION,
} from '../src/habits.js';

const habitWith = (...keys) => ({
  id: 'h1',
  name: 'Run',
  createdAt: '2026-01-01',
  done: Object.fromEntries(keys.map((k) => [k, true])),
});

test('dateKey uses local date parts, not UTC', () => {
  assert.equal(dateKey(new Date(2026, 0, 5)), '2026-01-05');
  // 23:30 local in New York is already the next day in UTC.
  assert.equal(dateKey(new Date(2026, 10, 23, 23, 30)), '2026-11-23');
  assert.equal(dateKey(new Date(2026, 2, 8, 3, 30)), '2026-03-08');
});

test('addDays crosses month and year ends', () => {
  assert.equal(addDays('2026-01-31', 1), '2026-02-01');
  assert.equal(addDays('2026-03-01', -1), '2026-02-28');
  assert.equal(addDays('2024-03-01', -1), '2024-02-29');
  assert.equal(addDays('2026-12-31', 1), '2027-01-01');
  assert.equal(addDays('2027-01-01', -1), '2026-12-31');
  assert.equal(addDays('2026-11-29', 0), '2026-11-29');
});

test('addDays is safe across DST changes', () => {
  assert.equal(addDays('2026-03-07', 1), '2026-03-08');
  assert.equal(addDays('2026-03-08', 1), '2026-03-09');
  assert.equal(addDays('2026-03-09', -1), '2026-03-08');
  assert.equal(addDays('2026-10-31', 1), '2026-11-01');
  assert.equal(addDays('2026-11-01', 1), '2026-11-02');
});

test('lastNDays runs oldest to newest and ends today', () => {
  assert.deepEqual(lastNDays('2027-01-02', 7), [
    '2026-12-27', '2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02',
  ]);
  const dst = lastNDays('2026-03-10', 4);
  assert.deepEqual(dst, ['2026-03-07', '2026-03-08', '2026-03-09', '2026-03-10']);
});

test('dayLabel gives weekday, day and month', () => {
  assert.equal(dayLabel('2026-11-23'), 'Mon 23 Nov');
  assert.equal(dayLabel('2027-01-01'), 'Fri 1 Jan');
});

test('toggle turns a day on and off without mutating', () => {
  const h = habitWith();
  const on = toggle(h, '2026-11-29');
  assert.equal(on.done['2026-11-29'], true);
  assert.deepEqual(h.done, {}, 'original untouched');
  const off = toggle(on, '2026-11-29');
  assert.equal('2026-11-29' in off.done, false);
  assert.equal(on.done['2026-11-29'], true, 'previous copy untouched');
});

test('currentStreak: ticked today', () => {
  assert.equal(currentStreak(habitWith('2026-11-27', '2026-11-28', '2026-11-29'), '2026-11-29'), 3);
});

test('currentStreak: today unticked but yesterday ticked', () => {
  assert.equal(currentStreak(habitWith('2026-11-27', '2026-11-28'), '2026-11-29'), 2);
});

test('currentStreak: a gap breaks the streak', () => {
  assert.equal(currentStreak(habitWith('2026-11-25', '2026-11-26', '2026-11-29'), '2026-11-29'), 1);
  assert.equal(currentStreak(habitWith('2026-11-25', '2026-11-26', '2026-11-27'), '2026-11-29'), 0);
});

test('currentStreak: empty habit', () => {
  assert.equal(currentStreak(habitWith(), '2026-11-29'), 0);
});

test('currentStreak across a year end', () => {
  assert.equal(currentStreak(habitWith('2026-12-30', '2026-12-31', '2027-01-01'), '2027-01-01'), 3);
});

test('bestStreak finds the longest run, even in the past', () => {
  const h = habitWith(
    '2026-02-27', '2026-02-28', '2026-03-01', '2026-03-02', // 4 across a month end
    '2026-03-10',
    '2026-11-28', '2026-11-29',
  );
  assert.equal(bestStreak(h), 4);
  assert.equal(currentStreak(h, '2026-11-29'), 2);
  assert.equal(bestStreak(habitWith()), 0);
  assert.equal(bestStreak(habitWith('2026-03-07', '2026-03-08', '2026-03-09')), 3, 'across DST');
});

test('addHabit trims names and rejects empty ones', () => {
  const { state, error } = addHabit(emptyState(), '  Read   a book  ', 'a', '2026-11-29');
  assert.equal(error, null);
  assert.deepEqual(state.habits, [{ id: 'a', name: 'Read a book', createdAt: '2026-11-29', done: {} }]);

  const start = emptyState();
  for (const bad of ['', '   ', '\n\t', null, undefined, 42]) {
    const r = addHabit(start, bad, 'b', '2026-11-29');
    assert.ok(r.error, `rejects ${JSON.stringify(bad)}`);
    assert.equal(r.state, start);
  }
});

test('names are capped', () => {
  const long = 'x'.repeat(200);
  assert.equal(cleanName(long).length, MAX_NAME_LENGTH);
  const { state } = addHabit(emptyState(), long, 'a', '2026-11-29');
  assert.equal(state.habits[0].name.length, MAX_NAME_LENGTH);
});

test('renameHabit trims, rejects whitespace and unknown ids', () => {
  const s0 = addHabit(emptyState(), 'Run', 'a', '2026-11-29').state;
  const s1 = renameHabit(s0, 'a', '  Jog  ');
  assert.equal(s1.error, null);
  assert.equal(s1.state.habits[0].name, 'Jog');
  assert.equal(s0.habits[0].name, 'Run', 'original untouched');

  const blank = renameHabit(s0, 'a', '    ');
  assert.ok(blank.error);
  assert.equal(blank.state, s0);

  const missing = renameHabit(s0, 'nope', 'Swim');
  assert.ok(missing.error);
  assert.equal(missing.state, s0);
});

test('deleteHabit removes only the matching habit', () => {
  let s = emptyState();
  s = addHabit(s, 'Run', 'a', '2026-11-29').state;
  s = addHabit(s, 'Read', 'b', '2026-11-29').state;
  const after = deleteHabit(s, 'a');
  assert.deepEqual(after.habits.map((h) => h.id), ['b']);
  assert.equal(s.habits.length, 2, 'original untouched');
  assert.deepEqual(deleteHabit(s, 'zzz').habits.length, 2);
});

test('parseState falls back to empty state on corrupt input', () => {
  for (const bad of ['', 'not json', '{', 'null', '42', '[]', '{"version":2,"habits":[]}', '{"version":1}', '{"version":1,"habits":{}}', undefined, null]) {
    assert.deepEqual(parseState(bad), emptyState(), `input ${String(bad)}`);
  }
});

test('parseState keeps good habits and drops bad parts', () => {
  const json = JSON.stringify({
    version: 1,
    habits: [
      { id: 'a', name: ' Run ', createdAt: '2026-11-01', done: { '2026-11-28': true, '2026-13-01': true, junk: true, '2026-11-27': 'yes' } },
      { id: 'a', name: 'Duplicate', done: {} },
      { id: '', name: 'No id', done: {} },
      { id: 'c', name: '   ', done: {} },
      'garbage',
      { id: 'd', name: 'Read', done: [] },
    ],
  });
  assert.deepEqual(parseState(json), {
    version: 1,
    habits: [
      { id: 'a', name: 'Run', createdAt: '2026-11-01', done: { '2026-11-28': true } },
      { id: 'd', name: 'Read', createdAt: '', done: {} },
    ],
  });
});

test('parseState round-trips a saved state', () => {
  let s = addHabit(emptyState(), 'Run', 'a', '2026-11-29').state;
  s = { ...s, habits: [toggle(s.habits[0], '2026-11-29')] };
  assert.deepEqual(parseState(JSON.stringify(s)), s);
});

// ---- Extra coverage (tester) ----

test('keyToDate and isValidKey accept real dates only', () => {
  const d = keyToDate('2024-02-29');
  assert.equal(d.getFullYear(), 2024);
  assert.equal(d.getMonth(), 1);
  assert.equal(d.getDate(), 29);
  assert.equal(d.getHours(), 0, 'local midnight');
  for (const bad of ['2026-02-29', '2026-13-01', '2026-00-10', '2026-04-31', '2026-1-05', ' 2026-01-05', '2026-01-05T00:00', '', null, undefined, 20260105, {}]) {
    assert.equal(keyToDate(bad), null, `rejects ${String(bad)}`);
    assert.equal(isValidKey(bad), false);
  }
  assert.equal(isValidKey('2026-11-29'), true);
});

test('dateKey and keyToDate round-trip every day of a DST year', () => {
  let key = '2026-01-01';
  for (let i = 0; i < 365; i++) {
    assert.equal(dateKey(keyToDate(key)), key);
    key = addDays(key, 1);
  }
  assert.equal(key, '2027-01-01');
});

test('addDays: large jumps and bad keys', () => {
  assert.equal(addDays('2026-11-29', 365), '2027-11-29');
  assert.equal(addDays('2026-11-29', -365), '2025-11-29');
  assert.throws(() => addDays('nope', 1), TypeError);
  assert.throws(() => addDays('2026/11/29', 1), TypeError);
});

test('lastNDays edge sizes', () => {
  assert.deepEqual(lastNDays('2026-11-29', 1), ['2026-11-29']);
  assert.deepEqual(lastNDays('2026-11-29', 0), []);
});

test('dayLabel returns invalid keys unchanged', () => {
  assert.equal(dayLabel('garbage'), 'garbage');
  assert.equal(dayLabel('2026-02-30'), '2026-02-30');
  assert.equal(dayLabel('2026-03-08'), 'Sun 8 Mar');
});

test('isDone only counts strict true', () => {
  const h = { done: { a: true, b: 'yes', c: 1 } };
  assert.equal(isDone(h, 'a'), true);
  assert.equal(isDone(h, 'b'), false);
  assert.equal(isDone(h, 'c'), false);
  assert.equal(isDone(h, 'missing'), false);
  assert.equal(isDone(h, 'toString'), false, 'inherited props do not count');
});

test('toggle keeps other fields and other days', () => {
  const h = habitWith('2026-11-27');
  const t = toggle(h, '2026-11-29');
  assert.deepEqual(t, { ...h, done: { '2026-11-27': true, '2026-11-29': true } });
  assert.notEqual(t, h);
});

test('currentStreak ignores future ticks and non-true values', () => {
  assert.equal(currentStreak(habitWith('2026-11-30', '2026-12-01'), '2026-11-29'), 0);
  const h = { ...habitWith('2026-11-29'), done: { '2026-11-29': true, '2026-11-28': 'yes' } };
  assert.equal(currentStreak(h, '2026-11-29'), 1);
  // Two days unticked in a row means no streak, even with older ticks.
  assert.equal(currentStreak(habitWith('2026-11-26', '2026-11-27'), '2026-11-29'), 0);
});

test('bestStreak ignores bad keys, non-true values and insertion order', () => {
  const h = {
    ...habitWith(),
    done: { '2026-11-03': true, junk: true, '2026-11-01': true, '2026-11-02': true, '2026-11-04': false, '2026-11-05': true },
  };
  assert.equal(bestStreak(h), 3);
  assert.equal(bestStreak(habitWith('2026-12-31', '2027-01-01')), 2, 'across a year end');
  assert.equal(bestStreak(habitWith('2024-02-28', '2024-02-29', '2024-03-01')), 3, 'leap day');
});

test('cleanName collapses inner whitespace and counts characters, not UTF-16 units', () => {
  assert.equal(cleanName('a\t\n  b'), 'a b');
  const emoji = cleanName('\u{1F44D}'.repeat(80));
  assert.equal(Array.from(emoji).length, MAX_NAME_LENGTH, 'no split surrogate pairs');
  // A cut that lands on a space does not leave a trailing space.
  assert.equal(cleanName('a'.repeat(MAX_NAME_LENGTH - 1) + ' bcd'), 'a'.repeat(MAX_NAME_LENGTH - 1));
  assert.equal(cleanName({}), null);
});

test('addHabit appends and does not mutate the input state', () => {
  const s0 = addHabit(emptyState(), 'Run', 'a', '2026-11-29').state;
  const s1 = addHabit(s0, 'Read', 'b', '2026-11-29').state;
  assert.deepEqual(s1.habits.map((h) => h.id), ['a', 'b']);
  assert.equal(s0.habits.length, 1);
  assert.equal(s1.version, STATE_VERSION);
});

test('updateHabit changes only the matching habit', () => {
  let s = addHabit(emptyState(), 'Run', 'a', '2026-11-29').state;
  s = addHabit(s, 'Read', 'b', '2026-11-29').state;
  const next = updateHabit(s, 'b', (h) => toggle(h, '2026-11-29'));
  assert.equal(next.habits[0], s.habits[0], 'other habit is the same object');
  assert.equal(isDone(next.habits[1], '2026-11-29'), true);
  assert.equal(isDone(s.habits[1], '2026-11-29'), false, 'original untouched');
  assert.deepEqual(updateHabit(s, 'zzz', () => { throw new Error('should not run'); }), s);
});

test('parseState: odd field types', () => {
  const json = JSON.stringify({
    version: 1,
    habits: [
      { id: 'a', name: 'Run', createdAt: 123, done: null },
      { id: 'b', name: 'Read', done: 'nope' },
      { id: 7, name: 'Numeric id', done: {} },
      { id: 'c', name: 42, done: {} },
      null,
    ],
    extra: 'ignored',
  });
  assert.deepEqual(parseState(json), {
    version: 1,
    habits: [
      { id: 'a', name: 'Run', createdAt: '', done: {} },
      { id: 'b', name: 'Read', createdAt: '', done: {} },
    ],
  });
});

test('parseState does not let a "__proto__" day key touch the prototype', () => {
  const s = parseState('{"version":1,"habits":[{"id":"a","name":"R","done":{"__proto__":true,"2026-11-29":true}}]}');
  const done = s.habits[0].done;
  assert.deepEqual(Object.keys(done), ['2026-11-29']);
  assert.equal(Object.getPrototypeOf(done), Object.prototype);
  assert.equal({}.polluted, undefined);
});

test('parseState caps over-long saved names', () => {
  const s = parseState(JSON.stringify({ version: 1, habits: [{ id: 'a', name: 'x'.repeat(500), done: {} }] }));
  assert.equal(s.habits[0].name.length, MAX_NAME_LENGTH);
});
