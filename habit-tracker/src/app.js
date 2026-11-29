// UI: renders everything from `state` after each change. User text goes in via
// textContent / value only, never innerHTML.
import {
  MAX_NAME_LENGTH,
  dateKey,
  lastNDays,
  dayLabel,
  isDone,
  toggle,
  currentStreak,
  bestStreak,
  addHabit,
  renameHabit,
  deleteHabit,
  updateHabit,
} from './habits.js';
import { load, save, newId } from './storage.js';

const DAYS_SHOWN = 7;

const els = {
  list: document.getElementById('habit-list'),
  empty: document.getElementById('empty-state'),
  form: document.getElementById('add-form'),
  input: document.getElementById('new-habit'),
  addError: document.getElementById('add-error'),
  warning: document.getElementById('storage-warning'),
  todayLabel: document.getElementById('today-label'),
};

const loaded = load();
let state = loaded.state;
let storageOk = loaded.ok;
let editingId = null;
let today = dateKey(new Date());

function commit(next) {
  state = next;
  storageOk = save(state) && storageOk;
  render();
}

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === 'class') node.className = value;
    else if (key === 'text') node.textContent = value;
    else if (key === 'dataset') Object.assign(node.dataset, value);
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value);
  }
  node.append(...children);
  return node;
}

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

function dayButton(habit, key) {
  const done = isDone(habit, key);
  const isToday = key === today;
  const [weekday, dayNum] = dayLabel(key).split(' ');
  const btn = el('button', {
    type: 'button',
    class: `day${done ? ' is-done' : ''}${isToday ? ' is-today' : ''}`,
    'aria-pressed': String(done),
    'aria-label': `${habit.name}, ${dayLabel(key)}`,
    dataset: { focus: `day:${habit.id}:${key}` },
    onclick: () => commit(updateHabit(state, habit.id, (h) => toggle(h, key))),
  }, [
    el('span', { class: 'day-name', 'aria-hidden': 'true', text: weekday }),
    el('span', { class: 'day-num', 'aria-hidden': 'true', text: dayNum }),
  ]);
  if (isToday) btn.setAttribute('aria-current', 'date');
  return btn;
}

function nameView(habit) {
  return el('div', { class: 'habit-head' }, [
    el('h2', { class: 'habit-name', text: habit.name }),
    el('div', { class: 'habit-actions' }, [
      el('button', {
        type: 'button',
        class: 'btn btn-quiet',
        text: 'Rename',
        'aria-label': `Rename ${habit.name}`,
        dataset: { focus: `rename:${habit.id}` },
        onclick: () => { editingId = habit.id; render(); },
      }),
      el('button', {
        type: 'button',
        class: 'btn btn-quiet btn-danger',
        text: 'Delete',
        'aria-label': `Delete ${habit.name}`,
        onclick: () => {
          if (window.confirm(`Delete "${habit.name}" and its history?`)) {
            if (editingId === habit.id) editingId = null;
            commit(deleteHabit(state, habit.id));
            els.input.focus();
          }
        },
      }),
    ]),
  ]);
}

function nameEditor(habit) {
  const error = el('p', { class: 'form-error', id: `rename-error-${habit.id}`, 'aria-live': 'polite' });
  const input = el('input', {
    type: 'text',
    class: 'rename-input',
    maxlength: String(MAX_NAME_LENGTH),
    'aria-label': `New name for ${habit.name}`,
    'aria-describedby': error.id,
    dataset: { focus: `edit:${habit.id}` },
  });
  input.value = habit.name;

  const finish = (focusKey) => {
    editingId = null;
    render(focusKey);
  };
  const saveName = () => {
    const result = renameHabit(state, habit.id, input.value);
    if (result.error) {
      error.textContent = result.error;
      input.focus();
      return;
    }
    editingId = null;
    commit(result.state);
    restoreFocus(`rename:${habit.id}`);
  };

  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') { event.preventDefault(); saveName(); }
    else if (event.key === 'Escape') { event.preventDefault(); finish(`rename:${habit.id}`); }
  });

  return el('div', { class: 'habit-head is-editing' }, [
    input,
    el('div', { class: 'habit-actions' }, [
      el('button', { type: 'button', class: 'btn btn-primary', text: 'Save', onclick: saveName }),
      el('button', { type: 'button', class: 'btn btn-quiet', text: 'Cancel', onclick: () => finish(`rename:${habit.id}`) }),
    ]),
    error,
  ]);
}

function habitRow(habit) {
  const current = currentStreak(habit, today);
  const best = bestStreak(habit);
  return el('li', { class: 'habit' }, [
    editingId === habit.id ? nameEditor(habit) : nameView(habit),
    el('div', { class: 'days', role: 'group', 'aria-label': `${habit.name}, last ${DAYS_SHOWN} days` },
      lastNDays(today, DAYS_SHOWN).map((key) => dayButton(habit, key))),
    el('p', { class: 'streaks' }, [
      el('span', { text: `Current streak: ${plural(current, 'day')}` }),
      el('span', { text: `Best: ${plural(best, 'day')}` }),
    ]),
  ]);
}

function restoreFocus(key) {
  if (!key) return;
  const target = els.list.querySelector(`[data-focus="${CSS.escape(key)}"]`);
  if (target) target.focus();
}

function render(focusKey) {
  const active = document.activeElement;
  const keepFocus = focusKey || (active && els.list.contains(active) ? active.dataset.focus : null);

  today = dateKey(new Date());
  els.todayLabel.textContent = dayLabel(today);
  els.warning.hidden = storageOk;
  els.empty.hidden = state.habits.length > 0;
  els.list.replaceChildren(...state.habits.map(habitRow));

  if (editingId) {
    const input = els.list.querySelector(`[data-focus="${CSS.escape(`edit:${editingId}`)}"]`);
    if (input) { input.focus(); input.select(); }
  } else {
    restoreFocus(keepFocus);
  }
}

els.form.addEventListener('submit', (event) => {
  event.preventDefault();
  const result = addHabit(state, els.input.value, newId(), today);
  if (result.error) {
    els.addError.textContent = result.error;
    els.input.setAttribute('aria-invalid', 'true');
    els.input.focus();
    return;
  }
  els.addError.textContent = '';
  els.input.removeAttribute('aria-invalid');
  els.input.value = '';
  commit(result.state);
  els.input.focus();
});

els.input.addEventListener('input', () => {
  if (els.addError.textContent) {
    els.addError.textContent = '';
    els.input.removeAttribute('aria-invalid');
  }
});

// The day may have rolled over while the tab was in the background.
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible' && dateKey(new Date()) !== today && !editingId) render();
});

render();
