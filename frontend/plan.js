// The finished plan: a notebook with one tab for each year, and the goose's chat beside it.
// Each term is a landscape with a shelf, and each class is a library book.
// A dashed book is an open spot, and a purple one is for the specialization. Tapping it asks the goose to fill it.
// Books can be dragged to another shelf or onto a year. Tapping a book does the same without dragging.
// The chat can change the plan too, and the notebook follows along.

const answers = loadAnswers();
const ready = answers && answers.load && ["taken", "spec", "coop"].every((step) => answers.done?.[step]);
const YEAR = ["Winter", "Spring", "Fall"];
const calm = matchMedia("(prefers-reduced-motion: reduce)");

let result = null;    // what the server sent last
let original = null;  // the plan to go back to after "What if I drop it?"
let page = "";        // a year like "2028", or "all", "electives" or "notes"
let picked = null;    // the class being moved
let busy = false;
let part = "";        // the kind of spot the chat is filling, like "arts"
let goal = "";        // the term being filled, or "" for any
const past = [];      // earlier answers, for Undo

// The short name on a dashed book, and the longer one for the goose's page.
const SPOTS = {
  comm1: ["Comm", "Communication"], comm2: ["Comm", "Communication"],
  cs1: ["CS", "CS 440 to 498"], cs2: ["CS", "CS 440 to 489"], cs3: ["CS", "CS 340 and up"],
  arts: ["Arts", "Arts and business"], science: ["Science", "Science, health and environment"],
  either: ["Arts/Sci", "Arts or science"], free: ["Any", "Anything"], deep: ["Arts/Sci", "Arts or science, 200 and up", "200+"],
  arts2: ["Arts", "Arts and business, 200 and up", "200+"], science2: ["Science", "Science, 200 and up", "200+"],
};
const inSpec = (slot) => slot.includes(":");
function spotNames(slot) {
  const group = result.special?.groups.find((g) => g.id === slot);
  const [short, name, level = ""] = group ? [group.short, group.name] : SPOTS[slot];
  return [short, title(name), level];
}

const asked = () => ({ ...settings(answers), after: answers.after ?? {} });
const seasonOf = (name) => name.split(" ")[0];
const yearOf = (name) => name.split(" ")[1];
// every term with school or work in it, from 1A to graduation
const allTerms = () => [...result.past.filter((t) => t.kind !== "off"), ...result.terms];
const isPast = (name) => result.past.some((t) => t.name === name);
const isDone = (course) => result.past.some((t) => t.courses.includes(course));
const nameOf = (course) => result.details[course]?.name ?? result.names[course] ?? "";
// Term name -> "" if the class can go there, or why not. Any class can go in a past school term, which marks it finished.
const pastSpots = () => Object.fromEntries(result.past.map((t) => [t.name, t.kind === "study" ? "" : "You were at work"]));
const spotsOf = (course) => ({ ...(isDone(course) ? Object.fromEntries(result.terms.map((t) => [t.name, "You already finished it"])) : result.spots[course]), ...pastSpots() });
const findTerm = (course) => allTerms().find((t) => t.courses.includes(course));
const button = (words, action, style = "button") => el("button", { type: "button", className: style, textContent: words, onclick: action });

/* ---------- the chat ---------- */

const HELLO = "The solid books are classes you have to take, and the dashed ones are yours to choose. Tap a dashed book to see what fits, or tell me what you'd like to change.";
const history = [];  // the last messages, so the AI knows what "that one" means

// Remember messages for the AI, and the classes the goose showed.
function note(...lines) {
  const found = Array.isArray(lines.at(-1)) ? lines.pop() : [];
  if (found.length) lines.push(`${lines.pop()} Ideas: ${found.map((c) => c.code).join(" ")}`);
  history.push(...lines);
  history.splice(0, history.length - 6);
}

// Add a message. A passing one is replaced by the next passing one, so the chat stays short.
function say(node, passing = false) {
  const log = $("log"), last = log.lastElementChild;
  if (passing && last?.classList.contains("passing")) last.remove();
  // buttons on older messages would change the wrong thing
  log.querySelectorAll(".acts").forEach((n) => n.remove());
  node.classList.toggle("passing", passing);
  log.append(node);
  log.scrollTop = log.scrollHeight;
  return node;
}

function talk(words, ...actions) { return say(told(words, actions)); }
function mumble(words, ...actions) { return say(told(words, actions), true); }
function told(words, actions = []) {
  return el("div", { className: "told" }, ...rich(spaced(words)),
    actions.length ? el("div", { className: "acts" }, ...actions.map(([name, action]) => button(name, action, "link"))) : null);
}

// What the message box is about: any class, or the dashed book they tapped.
function aim(slot = "", name = "") {
  part = slot; goal = name;
  $("spot").replaceChildren(...(slot ? [button(`${spotNames(slot)[1]}, ${name} x`, () => aim(), "pill")] : []));
  $("text").placeholder = slot ? "What are you into?" : "Ask for a change";
}

// A dashed book was tapped: show a few classes for it, and let them say what they like.
async function fill(slot, name) {
  aim(slot, name);
  $("text").focus({ preventScroll: true });
  const node = mumble(`These all fit in ${name}. Pick one, or tell me what you're into and I'll look for something closer.`);
  try {
    const { found } = await post("/api/find", { ...asked(), query: "", part, term: goal });
    if (part !== slot || goal !== name) return;
    const fits = found.filter((c) => !c.why).slice(0, 4);
    node.append(ideas(fits));
    node.lastElementChild.append(el("li", {}, button("See All of These", () => { kind = kinds().find((k) => k.ids.includes(slot))?.name ?? ""; typed = ""; page === "electives" ? draw() : turn("electives"); }, "link")));
    note(`Goose: Pick one for ${name}.`, fits);
    $("log").scrollTop = $("log").scrollHeight;
  } catch (error) { node.append(el("p", { textContent: error.message })); }
}

// Classes to pick from. Each one only says more if it goes in another term, or brings another class.
function ideas(found) {
  const name = goal;
  return el("ul", { className: "ideas" }, ...found.map((c) => {
    const more = [c.term === name ? "" : c.term, c.also.length ? `with ${list(c.also.map(pretty))}` : ""].filter(Boolean).join(", ");
    return el("li", {}, el("button", { type: "button", className: "idea", onclick: () => add(c.code, name) },
      el("b", { textContent: pretty(c.code) }), el("span", { textContent: c.name }), el("span", { className: "why", textContent: [more, facts(c.code)].filter(Boolean).join(". ") })));
  }));
}

// Send what they typed. The box clears right away, and messages wait their turn if the goose is busy.
let turnToTalk = Promise.resolve();
function ask(question = $("text").value.trim()) {
  if (!question) return turnToTalk;
  $("text").value = "";
  say(el("p", { className: "mine", textContent: question }));
  turnToTalk = turnToTalk.then(() => answer(question)).catch((error) => { busy = false; talk(error.message); });
  return turnToTalk;
}

// The AI answers, shows classes, or changes the plan right away.
async function answer(question) {
  if (result.dropped) show(original);
  if (/^undo\b/i.test(question)) return past.length ? undo() : talk("There's nothing to undo yet.");
  busy = true;
  const dots = say(el("p", { className: "dots", ariaLabel: "The goose is thinking" }, el("i"), el("i"), el("i")));
  try {
    const reply = await post("/api/help", { ...asked(), question, history, part, term: goal });
    note(`Student: ${question}`, `Goose: ${reply.answer}`, reply.picks);
    dots.remove();
    if (reply.plan) await keep(reply.plan, reply.show);
    else {
      const node = talk(reply.answer);
      if (reply.picks.length) node.append(ideas(reply.picks));
      $("log").scrollTop = $("log").scrollHeight;
    }
  } catch (error) { talk(error.message); } finally { dots.remove(); busy = false; }
}

/* ---------- electives ---------- */

let all = [];          // every elective a CS student can take, from the server
let typed = "";        // what they searched for
let kind = "";         // the name of the kind they're looking at, or "" for all of them
let easy = false;      // only classes that need nothing first
let limit = 40;
let spotInList = 0;   // how far down the groups they were, for Back
const SEASON = { F: "Fall", W: "Winter", S: "Spring" };
const isAdvanced = (code) => Boolean(all.find((c) => c.code === code)?.advanced);
const runs = (course) => Object.keys(SEASON).filter((s) => course.terms.includes(s)).map((s) => SEASON[s]);

// One line about a class, like "No prerequisites. Runs in Fall and Winter".
function facts(code) {
  const course = all.find((c) => c.code === code);
  return course ? `${course.free ? "No prerequisites. " : ""}Runs ${course.terms.length === 3 ? "every term" : `in ${list(runs(course))}`}` : "";
}

// The kinds of electives that still have a dashed book in the plan, the specialization first.
function kinds() {
  const slots = result.terms.flatMap((t) => t.slots);
  return [...(result.special?.groups ?? []).map((g) => [title(g.name), [g.id]]),
    ["Communication", ["comm1", "comm2"]], ["Upper-Year CS", ["cs1", "cs2", "cs3"]],
    ["Arts and Business", ["arts", "arts2"], "Arts"], ["Science, Health and Environment", ["science", "science2"], "Science"],
    ["More Arts or Science", ["either", "deep"], "Arts or Science"], ["Anything You Like", ["free"], "Anything"]]
    .map(([name, ids, short = name]) => ({ name, short, ids: ids.filter((id) => slots.includes(id)), left: slots.filter((slot) => ids.includes(slot)).length }))
    .filter((k) => k.left);
}

const fills = (course, { ids }) => ids.some((id) => course.parts.includes(id));

function electives() {
  if (!kinds().some((k) => k.name === kind)) kind = "";
  const box = el("input", { id: "find", type: "text", value: typed, placeholder: "Search electives by code or name", autocomplete: "off", ariaLabel: "Search electives" });
  box.oninput = () => { typed = box.value; limit = 40; rows(); };
  const pill = (words, on, action) => { const node = button(words, () => { action(); limit = 40; draw(); }, `pill${on ? " on" : ""}`); node.setAttribute("aria-pressed", on); return node; };
  setTimeout(rows, 0);
  return [box, el("div", { className: "pills" }, pill("Still to Pick", !kind, () => { kind = ""; }), ...kinds().map((k) => pill(k.short, kind === k.name, () => { kind = k.name; })), pill("No Prerequisites", easy, () => { easy = !easy; })),
    el("div", { id: "rows" })];
}

// Take turns between subjects, easy ones first, so three classes aren't all from one subject.
function mix(found) {
  const seen = {};
  const turnOf = new Map(found.map((c) => { const subject = c.code.match(/^[A-Z]+/)[0]; seen[subject] = (seen[subject] ?? 0) + 1; return [c, seen[subject] + (c.free ? 0 : 100)]; }));
  return [...found].sort((a, b) => turnOf.get(a) - turnOf.get(b));
}

function rows() {
  if (!$("rows")) return;
  const words = typed.toLowerCase().trim(), code = words.replace(/\s+/g, "").toUpperCase();
  const have = new Set([...result.terms.flatMap((t) => t.courses), ...answers.taken.map((t) => t.course)]);
  // advanced classes only show up if they ask for one
  const harder = /advanced|enriched/.test(words);
  const open = all.filter((c) => !have.has(c.code) && (!easy || c.free) && (!c.advanced || harder || c.code === code)
    && (!words || c.code.startsWith(code) || c.name.toLowerCase().includes(words)));
  const row = (c) => el("li", {}, el("button", { type: "button", className: "row", onclick: () => openCard(c.code) },
    el("b", { textContent: pretty(c.code) }), el("span", { textContent: c.name }), el("i", { textContent: runs(c).join(", ") })));
  const head = (k) => el("div", { className: "kind" }, el("h2", { textContent: k.name }), el("span", { className: "level", textContent: `${k.left} Left` }));
  const more = (label, action) => el("div", { className: "more" }, button(label, action, "link"));
  const none = (text) => el("p", { className: "more", textContent: text });

  const left = kinds(), one = left.find((k) => k.name === kind);
  let out;
  if (one || !left.length) {
    const found = open.filter((c) => fills(c, one ?? { ids: ["free", ...(result.special?.groups ?? []).map((g) => g.id)] }));
    const back = button("Back", () => { kind = ""; limit = 40; draw(); rows(); $("rows").scrollTop = spotInList; }, "button back");
    back.setAttribute("aria-label", "Back to every group");
    if (one) { const top = head(one); top.classList.add("stuck"); top.prepend(back); out = [top]; }
    out = [...(out ?? [none("Every elective is picked. You can still look around.")]), el("ul", {}, ...found.slice(0, limit).map(row)),
      found.length > limit ? more("Show More", () => { limit += 60; rows(); }) : "", found.length ? "" : none("Nothing here matches that. Try a shorter word or another kind.")];
  } else {
    out = left.flatMap((k) => {
      const found = open.filter((c) => fills(c, k));
      return found.length ? [el("section", {}, head(k), el("ul", {}, ...mix(found).slice(0, 3).map(row)), found.length > 3 ? more(`See All ${found.length}`, () => { spotInList = $("rows").scrollTop; kind = k.name; limit = 40; draw(); }) : "")] : [];
    });
    if (!out.length) out = [none("Nothing you still need matches that. Try a shorter word.")];
  }
  $("rows").replaceChildren(...out);
}

/* ---------- drawing the book ---------- */

function show(next) { result = next; picked = null; draw(); }

const EXTRA = ["all", "electives", "notes"];

// Every year from the first term to graduation, so a tab never comes and goes.
function years() {
  const all = [...result.past, ...answers.terms, ...result.terms].map((t) => Number(yearOf(t.name)));
  const first = Math.min(...all), last = Math.max(answers.year, ...all);
  return Array.from({ length: last - first + 1 }, (_, i) => String(first + i));
}

function draw() {
  if (!pageOrder().includes(page)) page = yearOf(result.terms[0].name);  // start at the year they're in
  $("book").hidden = $("talk").hidden = false;
  // the fullest term sets the book size, so every book matches
  const most = Math.max(4, ...allTerms().map((t) => t.courses.length + t.slots.length));
  $("book").style.setProperty("--most", most);

  $("title").textContent = result.dropped ? `Without ${pretty(result.dropped)}` : "My Plan";
  $("page").replaceChildren(...(page === "notes" ? notes() : page === "all" ? overview() : page === "electives" ? electives() : YEAR.map((season) => scene(`${season} ${page}`))));
  drawTabs();
  if (result.dropped) {
    const lost = result.moves.filter((m) => !m.to);
    mumble(result.moves.length > 3 ? `${result.moves.length} classes change. The pink ones moved.${lost.length ? ` ${list(lost.map((m) => pretty(m.course)))} no longer ${lost.length === 1 ? "fits" : "fit"}.` : ""}` : result.moves.map((m) => (m.to ? `${pretty(m.course)} moves to ${m.to}.` : `${pretty(m.course)} no longer fits.`)).join(" "), ["Put It Back", () => swap(() => { show(original); mumble("Okay, it's back where it was."); })]);
  }
}

function scene(name) {
  const season = seasonOf(name), term = allTerms().find((t) => t.name === name);
  if (!term) return emptyScene(name);
  const box = el("section", { className: `scene ${season}`, innerHTML: land(season) });
  box.dataset.term = name;
  box.style.setProperty("--sky", SKY[season]);
  box.setAttribute("aria-label", name);
  box.append(el("div", { className: "sign" }, button(season, () => openTerm(term), "season"), term.label && !term.coop ? el("span", { className: "level", textContent: term.label }) : null));

  const spot = el("div", { className: "spot" });
  if (term.coop) {
    spot.innerHTML = DESK;
    spot.classList.add("job");
    spot.append(el("div", {}, el("b", { textContent: "Co-op" }), term.label ? el("span", { textContent: `Work Term ${term.label.slice(2)}` }) : null));
  }
  else {
    const shelf = el("div", { className: "shelf" }, ...term.courses.map(book), ...term.slots.map((slot) => openBook(slot, name)));
    spot.append(shelf);
  }
  box.append(spot);
  mark(box, name);
  return box;
}

// A term with no school or work in it: time off, or after graduation.
function emptyScene(name) {
  const season = seasonOf(name), end = result.terms.at(-1).name;
  const box = el("section", { className: "scene", innerHTML: land(season) });
  box.style.setProperty("--sky", SKY[season]);
  box.setAttribute("aria-label", name);
  box.append(el("div", { className: "sign" }, el("span", { className: "season", textContent: season })));
  const card = (drawing, words, more) => { const spot = el("div", { className: "spot job", innerHTML: drawing }); spot.append(el("div", {}, el("b", { textContent: words }), more)); box.append(spot); };
  if (when(name) === when(end) + 1) card(CAP, "You've Graduated", el("span", { textContent: `Last classes in ${end}` }));
  else if (isPast(name)) card(BAG, "Term Off", result.dropped ? null : button("I Was in School", () => changePast(name, "study"), "link"));
  else if (when(name) < when(end) && answers.terms.some((t) => t.name === name)) card(BAG, "Term Off", result.dropped ? null : button("Add Classes", () => switchTerm(name, "study"), "link"));
  return box;
}

// A dashed book: a spot that still needs a class.
function openBook(slot, name) {
  const node = el("button", { type: "button", className: `tome open${inSpec(slot) ? " spec" : ""}`, disabled: Boolean(result.dropped),
    onclick: (event) => { if (picked) return; event.stopPropagation(); fill(slot, name); } }, spotNames(slot)[0], spotNames(slot)[2] ? el("small", { textContent: spotNames(slot)[2] }) : null);
  // the longest word has to fit on the cover
  node.style.setProperty("--fit", Math.min(.235, 1.28 / Math.max(...spotNames(slot)[0].split(" ").map((word) => word.length))));
  node.setAttribute("aria-label", `Pick a class for ${name}: ${spotNames(slot)[1]}`);
  return node;
}

function book(course) {
  const [, subject, number] = course.match(/^([A-Z]+)(.*)$/);
  const moved = result.moves?.some((m) => m.course === course);
  const node = el("button", { type: "button", className: `tome ${subject.toLowerCase()}${subject.length > 5 ? " long" : subject.length > 3 ? " wide" : ""}${number.length > 3 ? " four" : ""}${moved ? " moved" : ""}${picked === course ? " picked" : ""}${isDone(course) ? " done" : ""}`, title: nameOf(course) },
    el("small", { textContent: subject }), number, isAdvanced(course) ? el("small", { className: "adv", textContent: "(Adv)" }) : null);
  node.dataset.course = course;
  node.setAttribute("aria-label", `${pretty(course)}, ${nameOf(course)}${isDone(course) ? ", finished" : ""}`);
  node.setAttribute("aria-pressed", picked === course);
  node.onclick = (event) => { event.stopPropagation(); if (!node.dragged) (result.dropped ? openCard(course) : pick(course)); };
  node.onpointerdown = (event) => lift(event, node, course);
  return node;
}

// While a class is being moved, show if a term can take it.
function mark(box, name) {
  if (!picked || findTerm(picked)?.name === name) return;
  const why = spotsOf(picked)[name];
  if (why === undefined) return;
  box.classList.add(why ? "cant" : "can");
  if (box.closest("nav")) return;
  if (why) box.append(el("p", { className: "note", textContent: spaced(why) }));
  else { box.append(button("Put It Here", (event) => { event.stopPropagation(); move(picked, name); }, "note")); box.onclick = () => move(picked, name); }
}

// Every term on one page, a row for each year, for a screenshot.
function overview() {
  const cell = (name) => {
    const term = allTerms().find((t) => t.name === name);
    const season = seasonOf(name), end = result.terms.at(-1).name;
    const small = (drawing, words) => { const node = el("div", { className: "small", innerHTML: drawing }); node.append(words); return node; };
    const box = el("div", { className: "sem", innerHTML: land(season) });
    box.append(...(!term ? (when(name) === when(end) + 1 ? [small(CAP, "Graduated")] : when(name) < when(end) && (isPast(name) || answers.terms.some((t) => t.name === name)) ? [small(BAG, "Term Off")] : []) : term.coop ? [small(DESK, "Co-op")] : [
      term.label ? el("span", { className: "level", textContent: term.label }) : "",
      ...term.courses.map((c) => el("span", { className: `tag ${c.match(/^[A-Z]+/)[0].toLowerCase()}${isDone(c) ? " done" : ""}`, textContent: pretty(c) })),
      ...Object.entries(Object.groupBy(term.slots, (slot) => [spotNames(slot)[0], spotNames(slot)[2]].join(" ").trim())).map(([words, all]) => el("span", { className: `tag open${inSpec(all[0]) ? " spec" : ""}`, textContent: all.length > 1 ? `${all.length} x ${words}` : words }))]));
    box.setAttribute("aria-label", name);
    box.style.setProperty("--sky", SKY[season]);
    return box;
  };
  return [el("div", { className: "grid" }, el("span"), ...YEAR.map((season) => el("h3", { textContent: season })),
    ...years().flatMap((year) => [el("h3", { textContent: year }), ...YEAR.map((season) => cell(`${season} ${year}`))]))];
}

function notes() {
  const { degree, special } = result;
  const open = (id) => degree.parts.filter((p) => id.includes(p.id)).every((p) => !p.open);
  const breadth = degree.parts.filter((p) => ["arts", "science", "either"].includes(p.id)).reduce((sum, p) => sum + p.open, 0);
  const rule = (ok, name, words, ...more) => el("li", { className: ok ? "ok" : "" }, el("b", { textContent: name }), words, ...more);
  const units = (n) => Number(n.toFixed(2));
  const need = result.required.map(pretty);
  const mine = special?.groups.filter((g) => g.open) ?? [];
  const rules = el("ul", { className: "list checks" },
    rule(!need.length, "Required Classes", need.length ? `Still need ${list(need)}. ` : "They're all in the plan.", need.length && !result.dropped ? button("Add Them", addRequired, "link") : ""),
    special ? rule(!mine.length, title(special.name), `${mine.length ? `Still to pick: ${mine.map((g) => `${g.open} for ${title(g.name)}`).join(", ")}.` : "You've picked them all."} ${special.note} `, el("a", { href: special.link, target: "_blank", rel: "noopener", textContent: "Official Rules" })) : "",
    rule(open(["cs1", "cs2", "cs3"]), "Upper-Year CS", open(["cs1", "cs2", "cs3"]) ? "You've picked all 6." : `${degree.parts.filter((p) => p.id.startsWith("cs")).reduce((sum, p) => sum + p.open, 0)} of 6 left to pick.`),
    rule(open(["comm1", "comm2"]), "Communication", open(["comm1", "comm2"]) ? "You've picked both." : "You need 2. Finish the first one, with 60% or more, before 2A."),
    rule(!breadth, "Breadth", breadth ? `${breadth} of 8 left to pick: 2 arts or business, 2 science, health or environment, and 4 of either.` : "You've picked all 8 arts and science classes."),
    rule(degree.deep >= 1, "Depth", degree.deep >= 1 ? "2 of those 8 are 200-level or higher." : `2 of those 8 must be 200-level or higher. You have ${Math.floor(degree.deep / 0.5)}.`),
    rule(degree.units >= 20, "20 Units", `You have ${units(degree.units)} with this plan. A normal class is 0.5.`));
  const out = el("ul", { className: "list" }, ...result.missing.map((m) => el("li", {}, el("b", { textContent: pretty(m.course) }), `${spaced(m.why)} `, button("Remove", () => remove(m.course), "link"))));
  return [el("div", { className: "half" }, el("h2", { textContent: degree.done ? "You're Set to Graduate" : "What's Left" }), rules),
    el("div", { className: "half" }, ...(result.missing.length ? [el("h2", { textContent: "These Didn't Fit" }), out] : []), ...result.problems.map((p) => el("p", { textContent: p })),
      el("h2", { textContent: "Already Finished" }), el("p", { textContent: answers.taken.length ? answers.taken.map((t) => `${pretty(t.course)}${t.grade === null ? "" : ` (${t.grade})`}`).join(", ") : "Nothing yet." }),
      el("h2", { textContent: "Worth Checking" }), el("div", { className: "rows why" },
        el("p", { textContent: "Waterloo wants a 60% average overall, and 60% in your major." }),
        el("p", { textContent: "For the co-op degree you need 5 work terms and 5 PD courses. PD courses aren't in this plan." }),
        el("p", { textContent: "I went by the last two years to guess when each class runs. Some will move." })))];
}

function drawTabs() {
  $("tabs").replaceChildren(...[...years(), ...EXTRA].map((id) => {
    const node = button({ all: "All", electives: "Electives", notes: "Graduate" }[id] ?? id, () => turn(id), "");
    if (id === page) node.setAttribute("aria-current", "page");
    // phones only have room for the end of the year
    if (!EXTRA.includes(id)) { node.replaceChildren(el("span", { className: "century", textContent: id.slice(0, 2) }), id.slice(2)); node.setAttribute("aria-label", id); }
    if (!EXTRA.includes(id)) node.dataset.year = id;
    if (picked && firstFit(picked, id)) node.classList.add("can");
    return node;
  }));
}

// The first term in a year that can take a class. One that isn't over yet comes first.
const firstFit = (course, year) => YEAR.map((season) => `${season} ${year}`).filter((name) => spotsOf(course)[name] === "").sort((a, b) => isPast(a) - isPast(b))[0];

/* ---------- turning pages ---------- */

const pageOrder = () => [...years(), ...EXTRA];

function turn(to) {
  if (to === page) return;
  const forward = pageOrder().indexOf(to) > pageOrder().indexOf(page);
  const copy = () => { const node = $("page").cloneNode(true); for (const n of [node, ...node.querySelectorAll("[id]")]) n.removeAttribute("id"); return node; };
  const old = copy();
  document.querySelectorAll(".turning").forEach((n) => n.remove());
  page = to;
  draw();
  $("page").scrollTop = 0;
  if (calm.matches) return;
  // like flicking through cards: the top sheet slides off to the left, and comes back from there
  const top = forward ? old : copy();
  if (!forward) { old.classList.add("turning", "under"); $("book").append(old); }
  top.classList.add("turning", forward ? "away" : "home");
  top.inert = old.inert = true;
  $("book").append(top);
  const clear = () => { top.remove(); old.remove(); };
  top.onanimationend = (event) => { if (event.target === top) clear(); };
  setTimeout(clear, 900);
}

// A finger can swipe the notebook too.
let from = null;
$("page").addEventListener("touchstart", (event) => { from = event.target.closest(".tome") ? null : event.touches[0]; }, { passive: true });
$("page").addEventListener("touchend", (event) => {
  if (!from || !result) return;
  const dx = event.changedTouches[0].clientX - from.clientX, dy = event.changedTouches[0].clientY - from.clientY;
  const to = Math.abs(dx) > 60 && Math.abs(dx) > 2 * Math.abs(dy) && pageOrder()[pageOrder().indexOf(page) + (dx < 0 ? 1 : -1)];
  if (to) turn(to);
}, { passive: true });

/* ---------- moving a class ---------- */

function pick(course) {
  picked = picked === course ? null : course;
  draw();
  document.querySelector(`.tome[data-course="${course}"]`)?.focus({ preventScroll: true });
  if (!picked) return $("log").querySelector(".passing:last-child")?.remove();
  const open = Object.entries(spotsOf(course)).some(([name, why]) => !why && !isPast(name));
  const name = nameOf(course) ? `, ${nameOf(course)}` : "";
  if (isDone(course)) return mumble(`${pretty(course)}${name}. You've finished this one. If you took it in another term, show me which.`, ["Read About It", () => openCard(course)], ["I Haven't Taken This", () => { picked = null; remove(course); }], ["Never Mind", () => pick(course)]);
  mumble(`${pretty(course)}${name}. ${open ? "Where should it go?" : "It's stuck there for now, because no other term follows the rules."}`, ["Read About It", () => openCard(course)], ["Never Mind", () => pick(course)]);
}

function lift(event, node, course) {
  if (event.button || busy || result.dropped) return;
  const start = [event.clientX, event.clientY];
  let over = null;
  node.dragged = false;

  // "" if the book can go there, or why not
  const reason = (box) => (box.dataset.year ? (firstFit(course, box.dataset.year) ? "" : "Nothing in that year can take it") : spotsOf(course)[box.dataset.term]);
  const drag = (e) => {
    const [dx, dy] = [e.clientX - start[0], e.clientY - start[1]];
    if (!node.dragged) {
      if (Math.hypot(dx, dy) < 7) return;
      node.dragged = true;
      node.setPointerCapture(event.pointerId);
      node.classList.remove("picked");
      node.classList.add("held");
      // let the book leave its scene without being cut off
      const home = node.closest(".scene");
      home.style.overflow = "visible"; home.style.zIndex = 20; $("page").style.overflow = "visible";
      picked = course;
      document.querySelectorAll(".scene[data-term]").forEach((box) => { box.classList.remove("can", "cant"); box.querySelector(".note")?.remove(); mark(box, box.dataset.term); });
      drawTabs();
      goose.say("Careful with that!");
    }
    node.style.translate = `${dx}px ${dy}px`;
    node.style.rotate = `${Math.max(-16, Math.min(16, e.movementX * 1.5))}deg`;
    const spot = document.elementFromPoint(e.clientX, e.clientY)?.closest("[data-term], [data-year]") ?? null;
    if (spot === over) return;
    over?.classList.remove("over");
    over = spot;
    over?.classList.add("over");
    const why = over && reason(over);
    goose.say(over && why === "" ? "Ooh, cozy." : why ? "Nope." : "Careful with that!");
  };
  const stop = (e) => {
    removeEventListener("pointermove", drag); removeEventListener("pointerup", stop); removeEventListener("pointercancel", stop);
    if (!node.dragged) return;
    setTimeout(() => { node.dragged = false; }, 0);  // the click that follows a drag doesn't count
    const to = e.type === "pointerup" && over && (over.dataset.term ?? firstFit(course, over.dataset.year) ?? over.dataset.year);
    const why = to ? reason(over) : undefined;
    $("page").style.overflow = "";
    if (why === "") return move(course, to);
    if (why) { goose.say("HONK!"); mumble(`${pretty(course)} can't go in ${to}. ${why}.`); }
    node.classList.add("home"); node.style.translate = ""; node.style.rotate = ""; node.classList.remove("held");
    setTimeout(() => { picked = null; draw(); }, calm.matches ? 0 : 340);
  };
  addEventListener("pointermove", drag); addEventListener("pointerup", stop); addEventListener("pointercancel", stop);
}

function list(names) { return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`; }

const move = (course, to) => (isDone(course) ? fixPast({ took: { ...answers.took, [course]: to } }, `Got it, you took ${pretty(course)} in ${to}.`, to) : change("/api/move", { course, to }));
const changePast = (name, kind) => fixPast({ past: { ...answers.past, [name]: kind } }, `Got it, ${name} was ${{ study: "a school term", coop: "a co-op term", off: "off" }[kind]}.`, name);

// Fix where something in the past went. The rest of the plan stays the same.
async function fixPast(edit, said, name) {
  if (busy) return;
  busy = true;
  try { await keep({ ...await post("/api/plan", { ...asked(), ...edit }), edit, said }, name); }
  catch (error) { picked = null; draw(); talk(error.message); } finally { busy = false; }
}
const add = (course, name) => change("/api/add", { course, term: name });

/* ---------- other changes ---------- */

// Save a changed plan, show it, and offer Undo. With a term, the notebook opens at its year.
async function keep(next, name = "") {
  past.push(structuredClone(answers));
  if (next.saved) {
    const { requirements, after, terms, off, spec, load, year, sequence, exp_grade, transcript, took } = next.saved;
    if (year && year !== answers.year) answers.done.year = true;  // they picked this one
    Object.assign(answers, { wants: requirements, after, spec, load, year: year || answers.year, sequence, expGrade: exp_grade, took });
    // the finished classes can change too
    answers.taken = answers.taken.filter((t) => t.course in transcript);
    for (const course of Object.keys(transcript)) if (!answers.taken.some((t) => t.course === course)) answers.taken.push({ course, grade: null });
    answers.terms = [...terms.map((t) => ({ name: t.name, season: t.season, kind: t.coop ? "coop" : "study" })),
      ...off.map((n) => ({ name: n, season: n[0], kind: "off" }))].sort((a, b) => when(a.name) - when(b.name));
  }
  Object.assign(answers, next.edit);
  saveAnswers(answers);
  original = next;
  await swap(() => show(next));
  if (name && page !== "all" && page !== "electives") turn(yearOf(name));
  $("log").querySelectorAll(".ideas").forEach((n) => n.remove());
  // stop filling a kind of spot once it's full
  if (part && !next.terms.some((t) => t.slots.includes(part))) aim();
  if (next.said) talk(next.said, ["Undo", undo]);
}

// Ask the server for a change. If it can't be done, nothing changes and the goose says why.
async function change(path, more) {
  if (busy) return;
  busy = true;
  try {
    const next = await post(path, { ...asked(), ...more });
    await keep(next, more.to ?? next.terms.find((t) => t.courses.includes(more.course))?.name);
  } catch (error) { picked = null; draw(); talk(error.message); } finally { busy = false; }
}

async function undo() {
  if (busy || !past.length) return;
  busy = true;
  const now = structuredClone(answers);
  const before = { after: {}, ...past.at(-1) };
  try {
    Object.assign(answers, before);
    const next = await post("/api/plan", asked());
    past.pop();
    saveAnswers(answers);
    original = next;
    await swap(() => show(next));
    talk("Okay, I took that back.", ...(past.length ? [["Undo More", undo]] : []));
  } catch (error) { Object.assign(answers, now); talk(error.message); } finally { busy = false; }
}

const remove = (course) => change("/api/remove", { course });
const addRequired = () => change("/api/required", {});
const switchTerm = (name, kind) => change("/api/term", { to: name, kind });
const when = (name) => Number(yearOf(name)) * 3 + YEAR.indexOf(seasonOf(name));

// Change the plan, and let only the books that moved slide to their new shelf. Everything else stays still.
async function swap(edit) {
  const books = () => new Map([...$("page").querySelectorAll(".tome[data-course]")].map((node) => [node.dataset.course, node]));
  const middle = (node) => { const box = node.getBoundingClientRect(); return [box.x + box.width / 2, box.y + box.height / 2]; };
  const before = new Map([...books()].map(([course, node]) => [course, middle(node)]));
  await edit();
  if (calm.matches) return;
  for (const [course, node] of books()) {
    const old = before.get(course), [x, y] = middle(node);
    if (!old || Math.hypot(old[0] - x, old[1] - y) < 3) continue;
    // let the book cross into its new scene without being cut off
    const home = node.closest(".scene");
    home.classList.add("rolling");
    node.animate([{ translate: `${old[0] - x}px ${old[1] - y}px` }, { translate: "0 0" }], { duration: 480, easing: "cubic-bezier(.3, .8, .3, 1)" }).finished
      .catch(() => {}).then(() => home.classList.remove("rolling"));
  }
}

/* ---------- a class's card ---------- */

async function openCard(course) {
  const planned = result.details[course];
  let info = planned;
  if (!planned) {
    try { info = await post("/api/course", { ...asked(), course, term: goal }); } catch (error) { return talk(error.message); }
  }
  $("d-code").textContent = pretty(course);
  $("d-name").textContent = info.name;
  $("d-link").href = info.link;

  const lines = [];
  if (planned) lines.push(...planned.groups.map((group) => (group.planned ? `You'll have ${pretty(group.met)} from ${group.planned}.` : `You have ${pretty(group.met)}${answers.taken.some((t) => t.course === group.met && t.grade === null) ? "" : ` with ${group.grade}%`}.`)));
  else if (answers.taken.some((t) => t.course === course)) lines.push("You've already finished this one.");
  else if (info.why) lines.push(info.why);
  const rules = (planned ? planned.groups.map((group) => group.rule) : info.needs ? info.needs.split(" AND ").map((rule) => rule.slice(1, -1)) : []).map((rule) => `Needs ${rule}.`);
  if (!rules.length) rules.push("There are no prerequisites.");
  if (info.coreqs.length) rules.push(`Take it with or after ${info.coreqs.join(" or ")}.`);
  if (info.antireqs.length) rules.push(`You can't get credit for this and ${info.antireqs.join(", ")}.`);
  if (info.note) rules.push(`Check this one yourself: ${info.note}.`);
  const text = (words) => el("p", { textContent: spaced(words) });
  const tell = (words) => () => { $("details").close(); ask(words); };
  const other = planned?.advanced ? [text(`There's a harder version, ${planned.advanced}. It covers more, and you usually need high marks to get in.`), button("Ask the Goose to Switch", tell(`Switch ${pretty(course)} to the advanced version`), "link")]
    : planned?.normal ? [text(`This is the advanced version of ${planned.normal}.`), button("Switch Back to Normal", tell(`Switch ${pretty(course)} back to the normal version`), "link")] : [];
  $("d-rules").replaceChildren(...lines.map(text), el("h3", { textContent: "Requirements" }), ...rules.map(text), ...(other.length ? [el("h3", { textContent: planned.advanced ? "Advanced Version" : "Normal Version" }), ...other] : []));

  $("d-drop").hidden = $("d-remove").hidden = !planned || Boolean(result.dropped);
  $("d-add").hidden = Boolean(planned) || !info.fits || Boolean(result.dropped);
  $("d-add").textContent = `Add to ${info.fits}`;
  $("d-add").onclick = () => { $("details").close(); add(course, info.fits); };
  $("d-drop").disabled = false;
  $("d-drop").onclick = async () => {
    $("d-drop").disabled = true;
    try {
      const next = await post("/api/drop", { ...asked(), course });
      $("details").close();
      swap(() => show(next));
    } catch (error) {
      $("d-rules").replaceChildren(el("p", { textContent: error.message }));
    }
  };
  $("d-remove").onclick = () => { $("details").close(); remove(course); };
  $("details").showModal();
}

// A term's card: its classes with their full names, and what kind of term it is.
function openTerm(term) {
  $("t-name").textContent = term.name;
  const row = (code, name, action) => el("button", { type: "button", className: "row", onclick: () => { $("term").close(); action(); } }, el("b", { textContent: code }), el("span", { textContent: name }));
  $("t-rows").replaceChildren(...(term.coop ? [el("p", { textContent: isPast(term.name) ? "You were working this term, so there are no classes." : "You're working this term, so there are no classes." })]
    : [...term.courses.map((c) => row(pretty(c), nameOf(c), () => openCard(c))),
      ...(result.dropped ? [] : term.slots.map((slot) => row("Pick", spotNames(slot)[1], () => fill(slot, term.name))))]));
  const over = isPast(term.name), set = over ? changePast : switchTerm;
  // finished classes need at least one school term to be in
  const last = over && !term.coop && result.past.filter((t) => t.kind === "study").length === 1;
  $("t-kind").textContent = over ? (term.coop ? "I Was in School" : "I Was on Co-op") : term.coop ? "Make It a Study Term" : "Make It a Co-op Term";
  $("t-off").textContent = over ? "It Was Off" : "Take It Off";
  $("t-kind").hidden = $("t-off").hidden = Boolean(result.dropped) || last;
  $("t-kind").onclick = () => { $("term").close(); set(term.name, term.coop ? "study" : "coop"); };
  $("t-off").onclick = () => { $("term").close(); set(term.name, "off"); };
  $("term").showModal();
}

$("t-close").onclick = () => $("term").close();
$("term").onclick = (event) => { if (event.target === $("term")) $("term").close(); };
$("ask").onsubmit = (event) => { event.preventDefault(); ask(); };
$("d-close").onclick = () => $("details").close();
$("details").onclick = (event) => { if (event.target === $("details")) $("details").close(); };

/* ---------- start ---------- */

addEventListener("keydown", (event) => {
  if (!result || $("details").open || $("term").open || event.target.tagName === "INPUT") return;
  if (event.key === "Escape" && picked) pick(picked);
  const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
  const to = by && pageOrder()[pageOrder().indexOf(page) + by];
  if (to) turn(to);
});

function noPlan(title, words) {
  $("title").textContent = title;
  $("fine").hidden = false;
  $("fine").replaceChildren(el("p", { textContent: words }), el("a", { className: "button go", href: "/", textContent: "Get Started" }));
}

if (ready) {
  // the plan still works if the course list doesn't load
  const courses = fetch("/api/catalog").then((reply) => reply.json()).then((found) => { all = found; }).catch(() => {});
  Promise.all([post("/api/plan", asked()), courses]).then(([plan]) => {
    original = plan;
    // remember the guess, so later changes don't move the past around
    answers.past ??= Object.fromEntries(plan.past.map((t) => [t.name, t.kind]));
    // and keep every finished class where it is, so changing one doesn't shuffle the rest
    answers.took = Object.fromEntries(plan.past.flatMap((t) => t.courses.map((course) => [course, t.name])));
    answers.level ||= plan.level;
    saveAnswers(answers);
    show(plan);
    aim();
    const end = plan.terms.findLast((t) => t.courses.length || t.slots.length);
    const late = end && Number(yearOf(end.name)) > answers.year;
    const extra = plan.terms.some((t) => !t.coop && !t.label);  // school terms after 4B
    // most students finish 5 classes in every school term before this one
    const now = plan.terms.find((t) => /^\d[AB]$/.test(t.label))?.label ?? "1A";
    const short = (Number(now[0]) * 2 - (now[1] === "A" ? 2 : 1)) * 5 - answers.taken.length;
    const told = answers.taken.length ? `only told me about ${answers.taken.length}` : "haven't told me about any";
    const why = short > 0 ? `This plan runs until ${end?.name}, because most people starting ${now} have finished ${short + answers.taken.length} classes and you ${told}. If you've done more, add them and you'll graduate sooner.`
      : !late ? `Everything you still need takes more than eight school terms, so this plan ends in ${end?.name}.`
      : `I couldn't make ${answers.year} work, so this plan ends in ${end?.name}.`;
    const guess = plan.past.some((t) => t.courses.length) ? "\nI guessed when you took your finished classes. If one's in the wrong term, drag it to the right one." : "";
    const grades = answers.taken.some((t) => t.grade === null) ? `\nI also guessed ${answers.expGrade}% for classes without a grade. If that's off, tell me your average.` : "";
    talk((answers.changed ? `${answers.changed}\n` : "") + HELLO + guess + grades, ["Fill Every Book for Me", () => ask("Fill every open spot for me")]);
    if (late || extra) talk(why, ...(short > 0 ? [["Add My Finished Classes", () => { answers.done.taken = false; saveAnswers(answers); location.href = "/"; }]] : []), ["Fill Every Book for Me", () => ask("Fill every open spot for me")]);
  }).catch((error) => noPlan("Something Went Wrong", error.message));
} else {
  noPlan("No Plan Yet", "Answer a few quick questions and the goose will make you one.");
}
