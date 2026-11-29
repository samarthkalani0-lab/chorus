// Pure habit logic. No DOM, no storage, no clock: callers pass "today" and ids in.

export const STATE_VERSION = 1;
export const MAX_NAME_LENGTH = 60;

const KEY_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function emptyState() {
  return { version: STATE_VERSION, habits: [] };
}

const pad = (n) => String(n).padStart(2, '0');

/** Local calendar date as YYYY-MM-DD. Never uses toISOString (that is UTC). */
export function dateKey(date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** Parse a YYYY-MM-DD key into a local Date at midnight, or null if invalid. */
export function keyToDate(key) {
  const m = typeof key === 'string' ? KEY_RE.exec(key) : null;
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const date = new Date(y, mo - 1, d);
  if (date.getFullYear() !== y || date.getMonth() !== mo - 1 || date.getDate() !== d) return null;
  return date;
}

export function isValidKey(key) {
  return keyToDate(key) !== null;
}

/** Shift a key by n calendar days. Uses the Date constructor, so DST and month ends are safe. */
export function addDays(key, n) {
  const m = KEY_RE.exec(key);
  if (!m) throw new TypeError(`Bad date key: ${key}`);
  return dateKey(new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]) + n));
}

/** The last n day keys, oldest first, ending with todayKey. */
export function lastNDays(todayKey, n) {
  const out = [];
  for (let i = n - 1; i >= 0; i--) out.push(addDays(todayKey, -i));
  return out;
}

/** Short label such as "Mon 23 Nov". */
export function dayLabel(key) {
  const date = keyToDate(key);
  if (!date) return key;
  return `${WEEKDAYS[date.getDay()]} ${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

export function isDone(habit, key) {
  return habit.done[key] === true;
}

/** Returns a new habit with the given day flipped. The input is not modified. */
export function toggle(habit, key) {
  const done = { ...habit.done };
  if (done[key] === true) delete done[key];
  else done[key] = true;
  return { ...habit, done };
}

/** Consecutive ticked days ending today, or ending yesterday if today is not ticked yet. */
export function currentStreak(habit, todayKey) {
  let key = isDone(habit, todayKey) ? todayKey : addDays(todayKey, -1);
  let count = 0;
  while (isDone(habit, key)) {
    count++;
    key = addDays(key, -1);
  }
  return count;
}

/** Longest run of consecutive ticked days ever. */
export function bestStreak(habit) {
  const keys = Object.keys(habit.done).filter((k) => habit.done[k] === true && isValidKey(k)).sort();
  let best = 0;
  let run = 0;
  let prev = null;
  for (const key of keys) {
    run = prev !== null && addDays(prev, 1) === key ? run + 1 : 1;
    if (run > best) best = run;
    prev = key;
  }
  return best;
}

const segmenter = typeof Intl !== 'undefined' && typeof Intl.Segmenter === 'function'
  ? new Intl.Segmenter(undefined, { granularity: 'grapheme' })
  : null;

/** Split into user-perceived characters (graphemes), or code points without Intl.Segmenter. */
export function graphemes(text) {
  return segmenter ? Array.from(segmenter.segment(text), (s) => s.segment) : Array.from(text);
}

const squash = (name) => (typeof name === 'string' ? name.replace(/\s+/g, ' ').trim() : '');

/** Trim and cap a name by grapheme. Returns null when nothing is left. */
export function cleanName(name) {
  const trimmed = squash(name);
  if (!trimmed) return null;
  return graphemes(trimmed).slice(0, MAX_NAME_LENGTH).join('').trim();
}

/** Validate a typed name. Returns { name } or { error }. exceptId is the habit being renamed. */
function checkName(state, name, exceptId) {
  const trimmed = squash(name);
  if (!trimmed) return { error: 'Please enter a habit name.' };
  if (graphemes(trimmed).length > MAX_NAME_LENGTH) {
    return { error: `Please keep the name to ${MAX_NAME_LENGTH} characters or fewer.` };
  }
  const lower = trimmed.toLowerCase();
  if (state.habits.some((h) => h.id !== exceptId && h.name.toLowerCase() === lower)) {
    return { error: 'You already have a habit with that name.' };
  }
  return { name: trimmed };
}

/** Returns { state, error }. On error the original state is returned unchanged. */
export function addHabit(state, name, id, createdAt) {
  const checked = checkName(state, name, null);
  if (checked.error) return { state, error: checked.error };
  const habit = { id, name: checked.name, createdAt, done: {} };
  return { state: { ...state, habits: [...state.habits, habit] }, error: null };
}

/** Returns { state, error }. On error the original state is returned unchanged. */
export function renameHabit(state, id, name) {
  if (!squash(name)) return { state, error: 'Please enter a habit name.' };
  if (!state.habits.some((h) => h.id === id)) return { state, error: 'Habit not found.' };
  const checked = checkName(state, name, id);
  if (checked.error) return { state, error: checked.error };
  const habits = state.habits.map((h) => (h.id === id ? { ...h, name: checked.name } : h));
  return { state: { ...state, habits }, error: null };
}

export function deleteHabit(state, id) {
  return { ...state, habits: state.habits.filter((h) => h.id !== id) };
}

/** Replace one habit by id with the result of fn(habit). */
export function updateHabit(state, id, fn) {
  return { ...state, habits: state.habits.map((h) => (h.id === id ? fn(h) : h)) };
}

const MAX_ID_LENGTH = 64;

/** Returns { habit, lossy } or null. lossy is true when saved fields had to be dropped. */
function cleanHabit(raw) {
  if (!raw || typeof raw !== 'object') return null;
  if (typeof raw.id !== 'string' || !raw.id || raw.id.length > MAX_ID_LENGTH) return null;
  const name = cleanName(raw.name);
  if (!name) return null;
  let lossy = false;
  const done = {};
  if (raw.done && typeof raw.done === 'object' && !Array.isArray(raw.done)) {
    for (const [k, v] of Object.entries(raw.done)) {
      if (v === true && isValidKey(k)) done[k] = true;
      else lossy = true;
    }
  } else if (raw.done !== undefined) {
    lossy = true;
  }
  // Missing or bad createdAt is stored as '' (the shape older saves already use).
  const createdAt = isValidKey(raw.createdAt) ? raw.createdAt : '';
  if (!createdAt && raw.createdAt !== undefined && raw.createdAt !== '') lossy = true;
  return { habit: { id: raw.id, name, createdAt, done }, lossy };
}

/**
 * Parse saved JSON. Returns { state, recovered }. recovered is true when the input was not a
 * clean v1 state: unreadable, another version, or with habits or day keys dropped.
 */
export function parseStateReport(json) {
  let data;
  try {
    data = JSON.parse(json);
  } catch {
    return { state: emptyState(), recovered: true };
  }
  if (!data || typeof data !== 'object' || data.version !== STATE_VERSION || !Array.isArray(data.habits)) {
    return { state: emptyState(), recovered: true };
  }
  let recovered = false;
  const seen = new Set();
  const habits = [];
  for (const raw of data.habits) {
    const cleaned = cleanHabit(raw);
    if (cleaned && !seen.has(cleaned.habit.id)) {
      seen.add(cleaned.habit.id);
      habits.push(cleaned.habit);
      if (cleaned.lossy) recovered = true;
    } else {
      recovered = true;
    }
  }
  return { state: { version: STATE_VERSION, habits }, recovered };
}

/** Parse saved JSON. Anything unreadable falls back to an empty state; bad habits are dropped. */
export function parseState(json) {
  return parseStateReport(json).state;
}
