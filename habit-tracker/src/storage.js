// localStorage wrapper. Every call is guarded: private mode, quota errors and
// disabled storage must never break the app. Failures are reported, not thrown.
import { emptyState, parseState } from './habits.js';

export const STORAGE_KEY = 'habit-tracker:v1';

/** Returns { state, ok }. ok is false when storage could not be read. */
export function load() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw === null) return { state: emptyState(), ok: true };
    return { state: parseState(raw), ok: true };
  } catch {
    return { state: emptyState(), ok: false };
  }
}

/** Returns true when the state was saved. */
export function save(state) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    return true;
  } catch {
    return false;
  }
}

export function newId() {
  try {
    if (globalThis.crypto && typeof globalThis.crypto.randomUUID === 'function') {
      return globalThis.crypto.randomUUID();
    }
  } catch {
    // randomUUID needs a secure context; fall through.
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
