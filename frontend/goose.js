// Things both pages need: small helpers, the saved answers, and the goose.

const $ = (id) => document.getElementById(id);
const SAVE_KEY = "silly-goose-chat";

// Make an element. Text always goes in as text, never as HTML.
function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter((kid) => kid !== null && kid !== undefined));
  return node;
}

function loadAnswers() {
  try { return JSON.parse(localStorage.getItem(SAVE_KEY)); } catch { return null; }
}

function saveAnswers(answers) {
  try { localStorage.setItem(SAVE_KEY, JSON.stringify(answers)); } catch { /* private window */ }
}

// Turn the saved answers into what server.py expects.
function settings(answers) {
  return {
    transcript: Object.fromEntries(answers.taken.map((t) => [t.course, t.grade])),
    requirements: answers.wants,
    terms: answers.terms.filter((t) => t.kind !== "off").map((t) => ({ name: t.name, season: t.season, coop: t.kind === "coop" })),
    off: answers.terms.filter((t) => t.kind === "off").map((t) => t.name),
    exp_grade: answers.expGrade,
    spec: answers.spec,
    sequence: answers.sequence ?? "",
    year: answers.year,
    load: answers.load,
  };
}

async function post(path, data) {
  let response;
  try {
    response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  } catch {
    throw new Error("I can't reach the planner. Check your internet, then try again.");
  }
  const reply = await response.json().catch(() => ({ error: "The planner isn't answering right now. Try again in a minute." }));
  if (!response.ok || reply.error) throw new Error(reply.error);
  return reply;
}

// "CS136L" reads better as "CS 136L"
const pretty = (course) => course.replace(/^([A-Z]+)(\d)/, "$1 $2");

// Headings and buttons use title case.
const SMALL = new Set(["and", "or", "of", "in", "to", "the", "a", "an", "for", "with"]);
const title = (text) => text.replace(/\S+/g, (word, at) => (at && SMALL.has(word) ? word : word[0].toUpperCase() + word.slice(1)));

const spaced = (text) => text.replace(/\b([A-Z]{2,8})(\d{3}[A-Z]?)\b/g, "$1 $2");

// The AI writes **bold**, [links](...) and lists. Build those without using HTML from it.
function rich(text) {
  const link = (href, words) => el("a", { href, textContent: words, target: "_blank", rel: "noopener" });
  const inline = (line) => line.split(/(\*\*[^*]+\*\*|\[[^\]]+\]\(https?:\/\/[^\s]+\)|https?:\/\/[^\s)]+)/g).filter(Boolean).map((part) => {
    const named = part.match(/^\[([^\]]+)\]\((https?:\/\/[^\s]+)\)$/);
    if (named) return link(named[2], named[1]);
    if (/^https?:/.test(part)) return link(part, "Course page");
    if (/^\*\*.+\*\*$/.test(part)) return el("b", { textContent: part.slice(2, -2) });
    return part;
  });
  const blocks = [];
  for (const line of text.split("\n")) {
    const item = line.match(/^(\s*)[-*]\s+(.*)/);
    if (item) {
      if (blocks.at(-1)?.tagName !== "UL") blocks.push(el("ul"));
      const row = el("li", {}, ...inline(item[2]));
      row.style.marginLeft = `${1.2 + item[1].length * 0.6}rem`;
      blocks.at(-1).append(row);
    } else if (line.trim()) {
      blocks.push(el("p", {}, ...inline(line.replace(/^#+\s*/, ""))));
    }
  }
  return blocks;
}

/* ---------- the goose ---------- */

const GOOSE = `
  <button type="button" class="bird" aria-label="Poke the goose">
    <svg class="head" viewBox="0 0 150 124" aria-hidden="true">
      <path class="hair" d="M79 15C75 8 78 3 83 1M85 14c0-7 4-10 9-10"/>
      <path class="beak low" d="M56 57C42 60 27 63 15 65c-2 3 1 5 5 5 14 0 27-1 38-4z"/>
      <path class="beak" d="M55 43C40 45 23 51 8 60c-4 3-2 6 3 6 16-1 32-4 47-6z"/>
      <path class="dark" d="M76 126V84C58 80 49 67 51 50c2-22 18-36 38-35 21 1 31 18 29 42l-4 69z"/>
      <path class="chin" d="M75 68c8-9 24-7 30 5 3 8-2 14-12 14-12 0-24-9-18-19z"/>
      <g class="open">
        <circle class="eye" cx="62" cy="40" r="10"/><circle class="eye" cx="86" cy="38" r="13"/>
        <circle class="pupil" cx="62" cy="40" r="4"/><circle class="pupil" cx="86" cy="38" r="5"/>
      </g>
      <path class="shut" d="M54 42c4 4 11 4 15 0M75 41c6 5 15 5 21 0"/>
      <path class="brow" d="M50 24l16 9M98 20l-18 11"/>
    </svg>
    <span class="neck"></span>
    <svg class="body" viewBox="0 0 400 236" aria-hidden="true">
      <path class="leg" d="M172 160v34M224 158v36"/>
      <path class="boot" d="M158 180h30l-1 42c0 4-2 6-6 6h-41c-7 0-8-9-2-13l19-9z"/>
      <path class="boot" d="M210 180h30l-1 42c0 4-2 6-6 6h-41c-7 0-8-9-2-13l19-9z"/>
      <path class="dark" d="M318 104c22-4 46-20 66-42 5-5 12 0 10 7-8 32-30 60-62 76z"/>
      <path class="feather" d="M74 20C58 56 48 92 66 128c18 34 66 50 122 48 66-2 122-22 156-66 4-6-2-10-10-8-24 6-46 0-72-14-44-24-92-28-128-18-16 4-20-20-20-50z"/>
      <path class="belly" d="M72 132c20 28 64 42 116 41 40-1 76-9 106-25-50 8-160 14-222-16z"/>
      <path class="wing" d="M146 96c40-16 92-6 134 20-32 28-78 36-112 24-22-8-36-34-22-44z"/>
      <path class="dark" d="M76-2h38c0 26 2 44 12 60-8 10-14 2-22 10-8 7-16 0-24 6-8-14-6-46-4-76z"/>
    </svg>
  </button>
  <span class="shout" role="status"></span>`;

const SLEEP_AFTER = 25_000;

function wakeGoose(perch) {
  perch.innerHTML = GOOSE;
  const bird = perch.querySelector(".bird");
  const head = perch.querySelector(".head");
  const shout = perch.querySelector(".shout");
  const pupils = [...perch.querySelectorAll(".pupil")].map((node) => ({ node, x: +node.getAttribute("cx"), y: +node.getAttribute("cy"), reach: +node.getAttribute("r") + 1.5 }));
  let pokes = 0;
  let calm, quiet, nap;

  // Point both eyes at a spot on the screen.
  function look(x, y) {
    const spot = new DOMPoint(x, y).matrixTransform(head.getScreenCTM().inverse());
    for (const eye of pupils) {
      const dx = spot.x - eye.x, dy = spot.y - eye.y;
      const far = Math.hypot(dx, dy) || 1;
      const move = Math.min(eye.reach, far / 12);
      eye.node.style.transform = `translate(${(dx / far) * move}px, ${(dy / far) * move}px)`;
    }
    // tip the head a little, up or down, towards the same spot
    const tilt = Math.max(-9, Math.min(9, (75 - spot.y) / 45));
    head.style.rotate = `${tilt}deg`;
  }

  function stayAwake() {
    if (perch.classList.contains("asleep")) { perch.classList.remove("asleep"); say("Honk?!"); }
    clearTimeout(nap);
    nap = setTimeout(() => { perch.classList.add("asleep"); say("zzz", 1e9); }, SLEEP_AFTER);
  }

  function say(words, time = 1400) {
    shout.textContent = words;
    clearTimeout(quiet);
    quiet = setTimeout(() => { shout.textContent = ""; }, time);
  }

  function poke() {
    stayAwake();
    pokes += 1;
    clearTimeout(calm);
    calm = setTimeout(() => { pokes = 0; perch.classList.remove("angry"); }, 5000);
    perch.classList.toggle("angry", pokes >= 5);
    say(pokes >= 8 ? "I have a union rep." : pokes >= 5 ? "Stop that. Go study." : "HONK!");
    perch.classList.remove("honking");
    void perch.offsetWidth;  // restart the animation
    perch.classList.add("honking");
    honk(pokes);
  }

  addEventListener("pointermove", (event) => { look(event.clientX, event.clientY); stayAwake(); });
  addEventListener("pointerdown", (event) => { look(event.clientX, event.clientY); stayAwake(); });
  addEventListener("keydown", () => {
    stayAwake();
    const box = document.activeElement?.getBoundingClientRect();
    if (box?.width) look(box.left + Math.min(box.width / 2, 160), box.top + box.height / 2);
  });
  bird.addEventListener("click", poke);
  stayAwake();
  return { say };
}

// A short honk, made from two buzzy notes. It only plays when the goose is poked.
let sound;
function honk(pokes) {
  try {
    sound ??= new AudioContext();
    const now = sound.currentTime;
    const volume = sound.createGain();
    volume.gain.setValueAtTime(0, now);
    volume.gain.linearRampToValueAtTime(0.09, now + 0.03);
    volume.gain.exponentialRampToValueAtTime(0.001, now + 0.32);
    volume.connect(sound.destination);
    for (const [pitch, type] of [[300, "sawtooth"], [453, "square"]]) {
      const note = sound.createOscillator();
      note.type = type;
      note.frequency.setValueAtTime(pitch + pokes * 12, now);
      note.frequency.linearRampToValueAtTime(pitch * 0.72, now + 0.3);
      note.connect(volume);
      note.start(now);
      note.stop(now + 0.33);
    }
  } catch { /* no sound on this device */ }
}

const goose = wakeGoose(document.querySelector("[data-goose]"));
