// Acronym quiz deck. Pure logic, no page or network code, so it can be tested on its own.
// A "deck" walks through every official acronym once, in a shuffled order, ten at a time.
// When the order runs out it is reshuffled and a new round starts. Nothing here is sent to the server.

export const SET_SIZE = 10;
const OPTIONS = 4;

export const keyOf = (row) => `${row.acronym}|${row.expansion}`;

export function shuffle(items, rand = Math.random) {
  const a = [...items];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

export function newState(rows, rand = Math.random) {
  return { round: 1, queue: shuffle(rows.map(keyOf), rand), seen: 0, current: null };
}

// Keep saved state usable after the list changes: drop keys that no longer exist. Anything new
// joins at the next reshuffle.
export function normalise(state, rows, rand = Math.random) {
  const all = new Set(rows.map(keyOf));
  if (!state || !Array.isArray(state.queue) || !Number.isInteger(state.round)) return newState(rows, rand);
  const queue = state.queue.filter((k) => all.has(k));
  const current = state.current && state.current.items.every((i) => all.has(i.key)) ? state.current : null;
  return { round: state.round, queue, seen: state.seen || 0, current };
}

// Take the next set of keys. If the round ends part-way through, finish the set from a fresh round
// without repeating a key inside the set.
export function takeKeys(state, rows, size = SET_SIZE, rand = Math.random) {
  const keys = [];
  const skipped = [];
  let guard = rows.length * 3 + size;
  while (keys.length < size && guard-- > 0) {
    if (!state.queue.length) {
      if (skipped.length) { state.queue = skipped.splice(0); continue; }
      state.round += 1;
      state.queue = shuffle(rows.map(keyOf), rand);
    }
    const k = state.queue.shift();
    if (keys.includes(k)) skipped.push(k); else keys.push(k);
  }
  state.queue = skipped.concat(state.queue);
  return keys;
}

const words = (s) => s.toLowerCase().replace(/[^a-z0-9 ]+/g, " ").split(/\s+/).filter(Boolean);

// Wrong answers that look like the right one: they share words or a first letter, and are a similar length.
function similarity(correct, other) {
  const cw = new Set(words(correct.expansion));
  const ow = words(other.expansion);
  let score = ow.filter((w) => cw.has(w)).length * 2;
  if (other.acronym[0] === correct.acronym[0]) score += 1;
  if (Math.abs(ow.length - cw.size) <= 1) score += 1;
  return score;
}

export function makeQuestion(row, rows, rand = Math.random) {
  const taken = new Set(rows.filter((r) => r.acronym === row.acronym).map((r) => r.expansion.toLowerCase()));
  const seen = new Set();
  const pool = rows.filter((r) => {
    const e = r.expansion.toLowerCase();
    if (taken.has(e) || seen.has(e)) return false;
    seen.add(e);
    return true;
  });
  const ranked = pool
    .map((r) => ({ r, s: similarity(row, r) + rand() }))
    .sort((a, b) => b.s - a.s)
    .slice(0, 12)
    .map((x) => x.r);
  const wrong = shuffle(ranked, rand).slice(0, OPTIONS - 1).map((r) => r.expansion);
  const options = shuffle([row.expansion, ...wrong], rand);
  return { key: keyOf(row), acronym: row.acronym, correct: row.expansion, options, picked: null };
}

export function startSet(state, rows, size = SET_SIZE, rand = Math.random) {
  const byKey = new Map(rows.map((r) => [keyOf(r), r]));
  const keys = takeKeys(state, rows, size, rand);
  state.current = { items: keys.map((k) => makeQuestion(byKey.get(k), rows, rand)), round: state.round };
  return state.current;
}

export function answer(state, index, picked) {
  const item = state.current.items[index];
  if (item.picked !== null) return item.picked === item.correct;
  item.picked = picked;
  state.seen += 1;
  return picked === item.correct;
}

export const isFinished = (set) => set.items.every((i) => i.picked !== null);
export const score = (set) => set.items.filter((i) => i.picked === i.correct).length;
