// Run by tests/test_acronym_deck.py on a small list of made-up acronyms. Prints one JSON line of results.
import fs from "node:fs";
import * as D from "../../static/acronym-deck.js";

const raw = JSON.parse(fs.readFileSync(new URL("./acronym_fixture.json", import.meta.url), "utf8")).acronyms;
const rows = raw.map((a) => ({ acronym: a.acronym, expansion: a.expansion.split(/\s+/).join(" ") }));
const state = D.newState(rows);
const round1 = new Set();
const sets = [];
let problems = 0;
while (state.round === 1) {
  const startRound = state.round;
  const cur = D.startSet(state, rows);
  const keys = cur.items.map((i) => i.key);
  if (new Set(keys).size !== D.SET_SIZE) problems++;
  for (const it of cur.items) {
    const same = rows.filter((r) => r.acronym === it.acronym).map((r) => r.expansion.toLowerCase());
    const lower = it.options.map((o) => o.toLowerCase());
    if (new Set(lower).size !== 4) problems++;
    if (it.options.filter((o) => o === it.correct).length !== 1) problems++;
    if (it.options.some((o) => o !== it.correct && same.includes(o.toLowerCase()))) problems++;
  }
  sets.push(keys.slice().sort().join("#"));
  if (startRound === 1) keys.forEach((k) => round1.add(k));
}
const answered = D.startSet(state, rows);
D.answer(state, 0, answered.items[0].correct);
D.answer(state, 1, "not an option");
const saved = JSON.parse(JSON.stringify(state));
const resumed = D.normalise(saved, rows);
console.log(JSON.stringify({
  total: rows.length,
  covered: round1.size,
  distinctSets: new Set(sets).size,
  sets: sets.length,
  problems,
  score: D.score(answered),
  finished: D.isFinished(answered),
  resumedCurrentKept: resumed.current !== null && resumed.current.items[0].picked !== null,
  resumedQueue: resumed.queue.length === state.queue.length,
}));
