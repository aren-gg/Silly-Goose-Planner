// The goose asks one question at a time. The answers are saved, and /plan reads them.

const MAX_RESULTS = 6;
const ORDER = ["level", "coop", "spec", "taken"];
const LEVELS = ["1A", "1B", "2A", "2B", "3A", "3B", "4A", "4B"];

let courses = [];
let sequences = {};  // "1" -> its terms, like ["1A", "1B", "WT1", ...]
let required = [];   // rows that count as the same class, like ["CS135", "CS145"]
let usual = {};      // "1A" -> the required classes most people take then
let specs = {};      // "ai" -> "Artificial Intelligence"
let answers = loadAnswers() || fresh();
let asides = [];     // course questions and problems, shown after the answers
let shown = [];      // search results on screen
let picked = 0;      // which result is highlighted
let waiting = false;

function fresh() {
  return { level: "", year: null, taken: [], spec: "", coop: false, sequence: "", wants: [], terms: [], took: {}, done: {} };
}

// The next school term, like "Winter 2027".
function nextTerm() {
  const now = new Date();
  const season = Math.floor(now.getMonth() / 4) + 1;
  return `${["Winter", "Spring", "Fall"][season % 3]} ${now.getFullYear() + (season === 3)}`;
}

// 1A always starts in the fall.
function firstTerm() {
  const [season, year] = nextTerm().split(" ");
  return answers.level === "1A" ? `Fall ${year}` : `${season} ${year}`;
}

// The year their co-op sequence ends, or undefined if it doesn't line up with the term they're starting.
function endYear() {
  const labels = answers.coop && sequences[answers.sequence]?.terms;
  if (!labels) return undefined;
  const [season, year] = firstTerm().split(" ");
  const now = Number(year) * 3 + ["Winter", "Spring", "Fall"].indexOf(season);
  for (let start = Number(year) - 5; start <= year; start++) {
    const at = now - (start * 3 + 2);
    if (at >= 0 && labels.slice(at).find((label) => /^\d/.test(label)) === answers.level) return start + 5;
  }
}

const thisYear = () => Number(firstTerm().split(" ")[1]);
const isYear = (year) => Number.isInteger(year) && year >= thisYear() && year <= thisYear() + 5;

// About when they'll finish: three terms a year with co-op, and two without.
const guessYear = () => thisYear() + Math.ceil((7 - LEVELS.indexOf(answers.level)) / (answers.coop ? 1.5 : 2));
const isGrade = (grade) => Number.isInteger(grade) && grade >= 0 && grade <= 100;

// The required classes for the terms they've done, without the ones they already added.
function missingUsual() {
  const have = new Set(answers.taken.map((t) => t.course));
  const same = (course) => required.find((row) => row.includes(course)) ?? [course];
  return LEVELS.slice(0, Math.max(0, LEVELS.indexOf(answers.level))).flatMap((level) => usual[level] ?? []).filter((course) => !same(course).some((c) => have.has(c)));
}

function addUsual() {
  answers.taken.push(...missingUsual().map((course) => ({ course, grade: null })));
  answers.wants = answers.wants.filter((course) => !answers.taken.some((t) => t.course === course));
  saveAnswers(answers);
  draw();
  $("text").focus();
}
const list = (codes) => codes.map(pretty).join(", ");

/* ---------- the questions ---------- */

const STEPS = {
  level: {
    ask: "Which School Term Is Next for You?",
    box: "Or describe yourself in a sentence",
    answer: () => `${answers.level} Is Next`,
    quick: () => [...LEVELS.map((level) => [level, () => set("level", level)]), ["Show Me an Example", example, "link"]],
  },
  coop: {
    ask: "Which Co-\u2060op Sequence Are You In?",
    more: () => el("p", { className: "legend" }, el("i"), "School", el("i", { className: "work" }), "Co-op", el("i", { className: "off" }), "Term Off"),
    box: "Sequence 1, 2, 3 or 4",
    answer: () => (!answers.coop ? "No Co-op" : answers.sequence ? `Co-op, Sequence ${answers.sequence}` : "Co-op, Any Sequence"),
    quick: () => [...Object.entries(sequences).map(([id, { terms }]) => [[
      el("b", { textContent: `Sequence ${id}` }),
      el("span", { className: "strip", ariaHidden: "true" }, ...terms.map((t) => el("i", { className: t === "Off" ? "off" : t.startsWith("WT") ? "work" : "" })))], () => setCoop(true, id), "sequence"]),
      ["Not Sure Yet", () => setCoop(true, "")], ["Not in Co-\u2060op", () => setCoop(false, "")]],
  },
  spec: {
    ask: "Do You Want a Specialization?",
    box: "Or say what you like",
    answer: () => specs[answers.spec] ?? "No Specialization",
    quick: () => [...Object.entries(specs).map(([id, name]) => [name, () => set("spec", id)]), ["No Thanks", () => set("spec", "")]],
  },
  taken: {
    ask: "Which Classes Have You Finished?",
    box: "Try CS 135",
    answer: () => (answers.taken.length ? answers.taken.map((t) => `${pretty(t.course)}${isGrade(t.grade) ? ` (${t.grade})` : ""}`).join(", ") : "No Classes Yet"),
    quick: () => (answers.taken.length ? [[`That's All ${answers.taken.length === 1 ? "1 Class" : `${answers.taken.length} Classes`}`, () => finish("taken"), "button go"]] : [["None Yet", () => finish("taken")]]).concat(missingUsual().length ? [["Add the Usual CS Classes", addUsual]] : []),
  },
};

const current = () => ORDER.find((step) => !answers.done[step]);

const REMARKS = {
  level: () => (answers.level === "1A" ? "Aw, a baby." : answers.level.startsWith("4") ? "You're still here?" : "Okay, walk with me."),
  coop: () => (answers.coop ? "Ooh, money." : "More naps. Smart."),
  spec: () => (answers.spec ? "Fancy." : "Keep them guessing."),
  taken: () => "Let me cook.",
};

function finish(step) {
  answers.done[step] = true;
  goose.say(REMARKS[step](), 3000);
  asides = asides.filter((a) => a.keep);
  saveAnswers(answers);
  if (current()) draw(); else makePlan();
}

function set(step, value) {
  if (step === "level" && value !== answers.level) answers.took = {};  // every past term is a different one now
  answers[step] = value;
  finish(step);
}

function setCoop(coop, sequence) {
  if (coop !== answers.coop || sequence !== answers.sequence) answers.took = {};
  answers.sequence = sequence;
  set("coop", coop);
}

// Everything is answered, so plan every term until they graduate.
async function makePlan() {
  waiting = true;
  draw();
  try {
    // guess the grades they'll get from the ones they have
    const grades = answers.taken.map((t) => t.grade).filter(isGrade);
    answers.expGrade = grades.length ? Math.max(60, Math.round(grades.reduce((a, b) => a + b) / grades.length)) : 70;
    // a co-op sequence already says when it ends, and the planner can change the year later
    const end = endYear();
    answers.changed = end && answers.done.year && answers.year !== end ? `I planned for ${end}, because that's when Sequence ${answers.sequence} ends if ${answers.level} is next.` : "";
    answers.year = end ?? (answers.done.year ? answers.year : guessYear());
    answers.past = null;
    const picks = answers.wants.filter((course) => !answers.auto?.includes(course));
    const plan = await post("/api/start", { ...settings(answers), wants: picks, year: answers.year, coop: answers.coop, first: firstTerm(), after: {} });
    Object.assign(answers, { terms: plan.terms, load: plan.load, wants: plan.requirements, past: plan.past, after: {} });
    answers.auto = plan.requirements.filter((course) => !picks.includes(course));
    saveAnswers(answers);
    location.href = "/plan";
  } catch (error) { waiting = false; trouble(error.message); }
}

function example() {
  Object.assign(answers, fresh(), {
    level: "2B", spec: "ai", coop: true, sequence: "1",
    taken: Object.entries({ CS135: 85, MATH135: 72, MATH137: 75, ENGL109: 80, ECON101: 78, CS136: 82, CS136L: 90, MATH136: 74, MATH138: 70, PSYCH101: 84, CS245: 76, CS246: 81, STAT230: 73, COMMST225: 85, EARTH121: 79, PHIL145: 77 }).map(([course, grade]) => ({ course, grade })),
    done: { level: true, taken: true, spec: true, coop: true },
  });
  makePlan();
}

/* ---------- drawing the chat ---------- */

function draw() {
  const now = current();
  const log = [];

  for (const step of ORDER) {
    if (!answers.done[step]) continue;
    const change = el("button", { type: "button", className: "mine", textContent: STEPS[step].answer(), title: "Change this answer" });
    change.setAttribute("aria-label", `${STEPS[step].answer()}. Change this answer`);
    change.onclick = () => { answers.done[step] = false; saveAnswers(answers); draw(); $("text").focus(); };
    log.push(change);
  }
  for (const aside of asides) log.push(...aside.nodes);

  if (waiting) {
    log.push(el("p", { className: "dots", ariaLabel: "The goose is thinking" }, el("i"), el("i"), el("i")));
  } else if (now) {
    const step = STEPS[now];
    log.push(el("div", { className: "asking" },
      el("h2", { textContent: step.ask }), step.more?.()));
  } else {
    log.push(el("div", { className: "asking" }, el("h2", { textContent: "Your Plan Is Ready" })));
  }

  $("log").replaceChildren(...log);
  drawQuick(now);
  drawTray(now);
  $("text").placeholder = now ? STEPS[now].box : "Ask me about a course";
  const started = Object.values(answers.done).some(Boolean);
  $("restart").hidden = !started;
  document.body.classList.toggle("started", started);
  campus.walkTo(ORDER.filter((step) => answers.done[step]).length);
  $("log").scrollTop = $("log").scrollHeight;  // last, once everything has its final size
}

function chip(words, action, className = "button") {
  const button = el("button", { type: "button", className }, ...[words].flat());
  button.onclick = action;
  return button;
}

function drawQuick(now) {
  const box = $("quick");
  if (waiting) return box.replaceChildren();
  if (!now) return box.replaceChildren(chip("See My Plan", () => { location.href = "/plan"; }, "button go"));
  box.replaceChildren(...(STEPS[now].quick?.() ?? []).map(([words, action, style]) => chip(words, action, style)));
}

// The classes picked so far, sitting above the text box.
function drawTray(now) {
  const items = now === "taken" ? answers.taken.map((t) => t.course) : [];
  $("tray").replaceChildren(...items.map((course, i) => {
    const kids = [el("b", { textContent: pretty(course) })];
    if (now === "taken") {
      const taken = answers.taken[i];
      const grade = el("input", { type: "text", inputMode: "numeric", maxLength: 3, value: taken.grade ?? "", placeholder: "grade", ariaLabel: `Grade for ${pretty(course)}` });
      grade.oninput = () => { taken.grade = grade.value.trim() === "" ? null : Number(grade.value); saveAnswers(answers); };
      grade.onkeydown = (event) => { if (event.key === "Enter") { event.preventDefault(); $("text").focus(); } };
      kids.push(grade);
    }
    const remove = el("button", { type: "button", textContent: "×", ariaLabel: `Remove ${pretty(course)}` });
    remove.onclick = () => { answers.taken.splice(i, 1); saveAnswers(answers); draw(); $("text").focus(); };
    return el("li", {}, ...kids, remove);
  }));
}

function trouble(words) {
  asides = asides.filter((a) => a.keep);
  asides.push({ nodes: [el("p", { className: "oops", textContent: words })] });
  draw();
}

/* ---------- searching for a class ---------- */

const clean = (text) => text.replace(/\s+/g, "").toUpperCase();
const CODE = /^[A-Z]{2,8}\d{3}[A-Z]?$/;

function search() {
  const now = current();
  const text = $("text").value.trim();
  shown = [];
  picked = 0;
  if (text && now === "taken") {
    const code = clean(text);
    const have = new Set(answers.taken.map((t) => t.course));
    const free = courses.filter((c) => !have.has(c.code));
    const byCode = free.filter((c) => c.code.startsWith(code));
    const byName = text.length > 2 ? free.filter((c) => !byCode.includes(c) && c.name.toLowerCase().includes(text.toLowerCase())) : [];
    shown = [...byCode, ...byName].slice(0, MAX_RESULTS);
    if (!shown.length && CODE.test(code) && !have.has(code)) shown = [{ code, name: "I don't know this one, but it still counts" }];
  }

  $("results").hidden = !shown.length;
  $("results").replaceChildren(...shown.map((course, i) => {
    const row = el("li", { id: `result-${i}`, role: "option", ariaSelected: String(i === picked) },
      el("b", { textContent: pretty(course.code) }), el("span", { textContent: course.name }));
    row.onpointerdown = (event) => { event.preventDefault(); add([{ course: course.code, grade: null }]); };
    return row;
  }));
  $("text").setAttribute("aria-expanded", String(shown.length > 0));
  markPicked();
}

function markPicked() {
  [...$("results").children].forEach((row, i) => { row.ariaSelected = String(i === picked); });
  if (shown.length) $("text").setAttribute("aria-activedescendant", `result-${picked}`);
  else $("text").removeAttribute("aria-activedescendant");
}

function add(found) {
  for (const { course, grade } of found) {
    const old = answers.taken.find((t) => t.course === course);
    if (old) old.grade = grade ?? old.grade; else answers.taken.push({ course, grade });
    answers.wants = answers.wants.filter((c) => c !== course);
  }
  $("text").value = "";
  saveAnswers(answers);
  search();
  draw();
  const grade = [...$("tray").querySelectorAll("input")].findLast((input) => !input.value);
  (grade || $("text")).focus();
}

// Read a plain list like "cs135 85, math 135 72". Returns null if it's a sentence.
function readList(text) {
  const found = [];
  const rest = text.replace(/\b([a-z]{2,8})\s*(\d{3}[a-z]?)\b(?:\s*[:=(-]?\s*(\d{1,3})\b(?!\d)%?\)?)?/gi, (_, subject, number, grade) => {
    found.push({ course: clean(subject + number), grade: grade ? Number(grade) : null });
    return "";
  });
  return found.length && !/[a-z0-9]/i.test(rest.replace(/\band\b/gi, "")) ? found : null;
}

/* ---------- understanding what was typed ---------- */

async function think(work) {
  waiting = true;
  draw();
  try { await work(); waiting = false; draw(); } catch (error) { waiting = false; trouble(error.message); }
}

function send() {
  if (waiting) return;
  const now = current();
  const text = $("text").value.trim();

  if (!text) {
    // an empty Enter only points at the yellow button, so nobody finishes by accident
    const go = $("quick").querySelector(".go");
    if (go) go.focus();
    return;
  }
  if (text.includes("?") || !now) return askAbout(text);

  if (now === "taken") {
    const found = readList(text);
    if (found && (found.length > 1 || found[0].grade !== null || courses.some((c) => c.code === found[0].course))) return add(found);
    if (shown.length) return add([{ course: shown[picked].code, grade: null }]);
    if (text.split(/\s+/).length < 3) return trouble(`I can't find "${text}". Try a code like CS 136.`);
    return readSentence(text);
  }

  const words = text.toLowerCase();

  // short answers don't need the AI
  const short = {
    level: () => LEVELS.find((level) => level.toLowerCase() === words),
    spec: () => (/^(no|none|nope)\b/.test(words) ? "" : Object.keys(specs).find((id) => id === words || specs[id].toLowerCase().includes(words))),
    coop: () => (/\b[1-4]\b/.test(words) || /^(yes|yep|yeah|y)$|not sure|don'?t know/.test(words) ? true : /^(no|nope|n)$/.test(words) ? false : undefined),
  }[now]();
  if (short === undefined) return readSentence(text);
  $("text").value = "";
  if (now === "coop") return setCoop(short, short ? words.match(/\b[1-4]\b/)?.[0] ?? "" : "");
  set(now, short);
}

// Let the AI pull the answers out of a whole sentence.
function readSentence(text) {
  $("text").value = "";
  search();
  return think(async () => {
    const info = await post("/api/read", { question: text });
    const taken = info.taken.filter((t) => t.course);
    const learned = [];
    const level = text.match(/\b(?:into|start(?:ing)?|entering|next(?: term)?(?: is|'s)?)\s+(?:my\s+)?([1-4][ab])\b/i)?.[1].toUpperCase();
    if ((level && level !== answers.level) || info.sequence) answers.took = {};
    if (level) { answers.level = level; learned.push("level"); }
    if (isYear(info.year)) { answers.year = info.year; learned.push("year"); }
    if (taken.length) {
      for (const t of taken) {
        const old = answers.taken.find((a) => a.course === t.course);
        if (old) old.grade = t.grade ?? old.grade; else answers.taken.push(t);
      }
      learned.push("taken");
    }
    // the AI mixes up "no co-op" and "no specialization"
    if (info.spec || (info.spec === "" && /\bspec/i.test(text))) { answers.spec = info.spec; learned.push("spec"); }
    // "I'm in co-op" still leaves the question of which sequence
    if (info.coop === false || info.sequence) { answers.coop = info.coop; answers.sequence = info.sequence; learned.push("coop"); }
    if (info.coop && !info.sequence && !answers.done.coop) answers.coop = true;
    if (!learned.length && !info.coop) throw new Error("I couldn't work that one out. Could you say it another way?");
    for (const step of learned) answers.done[step] = true;
    asides = asides.filter((a) => a.keep);
    saveAnswers(answers);
    if (!current()) await makePlan();
  });
}

function askAbout(text) {
  $("text").value = "";
  search();
  asides = asides.filter((a) => a.keep);
  asides.push({ keep: true, nodes: [el("p", { className: "mine", textContent: text })] });
  return think(async () => {
    const { answer } = await post("/api/ask", { question: text });
    asides.push({ keep: true, nodes: [el("div", { className: "told" }, ...rich(answer))] });
  });
}

/* ---------- wiring ---------- */

$("composer").onsubmit = (event) => { event.preventDefault(); send(); };
$("text").oninput = search;
$("text").onblur = () => { $("results").hidden = true; $("text").setAttribute("aria-expanded", "false"); };
$("text").onfocus = search;
$("text").onkeydown = (event) => {
  if (!shown.length) return;
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    picked = (picked + (event.key === "ArrowDown" ? 1 : -1) + shown.length) % shown.length;
    markPicked();
  } else if (event.key === "Escape") {
    shown = [];
    $("results").hidden = true;
    markPicked();
  }
};
$("restart").onclick = () => {
  answers = fresh();
  asides = [];
  saveAnswers(answers);
  draw();
  $("text").focus();
};

fetch("/api/courses").then((r) => r.json()).then((found) => { courses = found.courses; specs = found.specs; sequences = found.sequences; required = found.required; usual = found.usual; draw(); }).catch(() => trouble("The planner isn't answering right now. Refresh the page in a minute."));
draw();
if (matchMedia("(hover: hover)").matches) $("text").focus();
