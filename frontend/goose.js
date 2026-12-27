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
    transcript: Object.fromEntries(answers.taken.map((t) => [t.course, t.grade ?? answers.expGrade ?? 70])),
    requirements: answers.wants,
    terms: answers.terms.filter((t) => t.kind !== "off").map((t) => ({ name: t.name, season: t.season, coop: t.kind === "coop" })),
    off: answers.terms.filter((t) => t.kind === "off").map((t) => t.name),
    exp_grade: answers.expGrade,
    spec: answers.spec,
    sequence: answers.sequence ?? "",
    year: answers.year,
    load: answers.load,
    level: answers.level ?? "",
    took: answers.took ?? {},
    ...(answers.past ? { past: answers.past } : {}),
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
    <svg viewBox="0 -12 310 354" aria-hidden="true">
      <g class="all" transform="translate(310 0) scale(-1 1)">
        <g class="leg far"><path class="line" d="M160 270L166 316"/><g transform="translate(162 326) scale(.9)"><path class="foot" d="M-5-14h11C16-8 34 0 45 9c4 4 0 8-5 7Q29 10 22 17c-3 4-8 4-10 0Q3 10-6 16c-5 3-10 2-10-3C-14 4-9-4-5-14z"/><path class="line toes" d="M6-3L31 9M0-1L8 11"/></g></g>
        <g class="leg"><path class="line" d="M120 270L116 316"/><g transform="translate(110 326) scale(.9)"><path class="foot" d="M-5-14h11C16-8 34 0 45 9c4 4 0 8-5 7Q29 10 22 17c-3 4-8 4-10 0Q3 10-6 16c-5 3-10 2-10-3C-14 4-9-4-5-14z"/><path class="line toes" d="M6-3L31 9M0-1L8 11"/></g></g>
        <path class="tail" d="M52 246C36 230 22 228 6 236c6 8 4 10-2 16 10 2 10 6 8 12 16 4 30 0 44-6z"/>
        <path class="body" d="M46 250C62 216 112 200 164 212c34 8 42 36 22 56-26 26-98 28-124 6-8-6-18-14-16-24z"/>
        <path class="belly" d="M53 264c42 14 96 8 144-16-1 8-5 14-11 20-26 26-98 28-124 6-4-3-7-6-9-10z"/>
        <path class="line" d="M46 250C62 216 112 200 164 212c34 8 42 36 22 56-26 26-98 28-124 6-8-6-18-14-16-24z"/>
        <path class="neck" d="M168 238C226 236 236 196 196 178 150 158 148 128 196 116 220 110 201 90 208 54"/>
        <g class="wing"><path d="M150 226C128 212 92 214 54 230c6 5 9 6 14 7-6 4-6 6-3 11 6 1 10 1 15 0-3 5-1 9 4 12C112 268 142 256 154 240c4-6 2-11-4-14z"/><path class="line quill" d="M92 236c8 5 18 6 27 3M106 226c7 4 15 4 22 1"/></g>
        <g class="lead"><g class="head">
          <path class="beak low" d="M22 13C44 18 62 20 76 20c0 9-8 14-19 14-15 0-26-6-37-12z"/>
          <path class="beak" d="M24-14C52-16 80-9 98 4c6 8 0 15-10 15C64 21 42 21 22 19z"/>
          <path class="line hair" d="M-14-40c-8-8-6-18 4-22M-2-42c2-10 9-14 16-11"/>
          <path class="dark" d="M-4-42C24-42 42-24 40 0 38 26 18 40-6 38-30 36-46 20-44-6-42-28-26-42-4-42z"/>
          <path class="cheek" d="M-30 10C-28-4-12-6 0 4 10 14 4 32-10 32-22 30-32 24-30 10z"/>
          <g class="open">
            <circle class="eye" cx="27" cy="-25" r="16"/><circle class="eye" cx="-6" cy="-27" r="20.5"/>
            <g class="pupil" data-x="25" data-y="-24" data-r="6"><circle cx="25" cy="-24" r="6"/><circle class="glint" cx="27" cy="-26.5" r="2"/></g>
            <g class="pupil" data-x="-3" data-y="-26" data-r="7.5"><circle cx="-3" cy="-26" r="7.5"/><circle class="glint" cx="-.5" cy="-29" r="2.5"/></g>
          </g>
          <path class="shut" d="M-19-25c6 7 18 7 24 0M18-24c5 5 12 5 17 0"/>
          <path class="brow" d="M-24-48L8-36M42-46L18-35"/>
        </g></g>
      </g>
    </svg>
  </button>
  <span class="shout" role="status"></span>`;

const SLEEP_AFTER = 25_000;

// The neck is one thick line that code bends again and again. The head sits on
// its end, so when the head moves, the neck follows like a noodle.
function bendNeck(perch) {
  const neck = perch.querySelector(".neck"), lead = perch.querySelector(".lead"), shout = perch.querySelector(".shout");
  const FOOT = [168, 238], TOP = [208, 54];  // where the neck starts, and where it ends at rest
  // how far each point of the line sits from a straight neck, and how far up it is
  const BENDS = [[168, 238], [226, 236], [236, 196], [196, 178], [150, 158], [148, 128], [196, 116], [220, 110], [201, 90], [208, 54]]
    .map(([x, y]) => { const up = (238 - y) / 184; return [up, x - 168 - up * 40]; });
  const reach = document.body.classList.contains("chat-page") ? 1 : .3;  // little room above the goose on the plan page
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const head = perch.querySelector(".head");
  const pupils = [...perch.querySelectorAll(".pupil")].map((node) => ({ node, x: +node.dataset.x, y: +node.dataset.y, reach: node.dataset.r * .9 }));
  let farX = 0, farY = 0, gazeX = 0, gazeY = 0, tilt = 0;  // where to look, and where it is looking right now
  let x = 0, y = 0, speedX = 0, speedY = 0, leanX = 0, leanY = 0, tall = 0, wobbly = 0, last;

  function put(t) {
    const tip = [TOP[0] + x, TOP[1] + y], high = FOOT[1] - tip[1];
    const curl = Math.max(.15, Math.min(1.5, 1 - (high - 184) / 110));  // a stretched neck goes straight
    const points = BENDS.map(([up, side]) => {
      const sway = still ? 0 : Math.sin(t * 1.7 - up * 5) * 7 * Math.sin(up * Math.PI);
      return `${(FOOT[0] + up * (tip[0] - FOOT[0]) + side * curl + sway).toFixed(1)} ${(FOOT[1] - up * high).toFixed(1)}`;
    });
    neck.setAttribute("d", `M${points[0]}C${points.slice(1).join(" ")}`);
    lead.setAttribute("transform", `translate(${tip[0].toFixed(1)} ${(tip[1] - 14).toFixed(1)}) rotate(14) scale(.86)`);
    if (reach === 1) shout.style.translate = `0 ${(Math.min(y, 0) * perch.offsetWidth / 310).toFixed(1)}px`;
  }

  function face(part, asleep) {
    gazeX += (farX - gazeX) * part; gazeY += (farY - gazeY) * part;
    for (const eye of pupils) {
      const dx = gazeX - eye.x, dy = gazeY - eye.y, far = Math.hypot(dx, dy) || 1, move = Math.min(eye.reach, far / 12);
      eye.node.setAttribute("transform", `translate(${((dx / far) * move).toFixed(2)} ${((dy / far) * move).toFixed(2)})`);
    }
    tilt += ((asleep ? 16 : Math.max(-12, Math.min(12, gazeY / 45))) - tilt) * part * .7;
    head.setAttribute("transform", `rotate(${tilt.toFixed(2)})`);
  }

  function tick(now) {
    requestAnimationFrame(tick);
    const past = Math.min((now - (last ?? now)) / 1000, .03), t = now / 1000;
    last = now;
    tall = Math.max(0, tall - past);
    const asleep = perch.classList.contains("asleep"), walking = perch.classList.contains("walking");
    const goalX = asleep ? 34 : leanX + Math.sin(t * 1.1) * 4 + (walking ? 12 + Math.sin(t * 12) * 9 : 0);
    const goalY = asleep ? 62 + Math.sin(t * 1.3) * 4 : tall ? -95 * reach : leanY + Math.sin(t * 1.9) * 3 + (walking ? Math.cos(t * 12) * 5 : 0);
    // a loose spring, so the head overshoots and wobbles
    const poked = now < wobbly, pull = asleep ? 14 : poked ? 130 : 45, drag = asleep ? 6 : poked ? 7 : 9;
    speedX += ((goalX - x) * pull - speedX * drag) * past; x += speedX * past;
    speedY += ((goalY - y) * pull - speedY * drag) * past; y += speedY * past;
    face(1 - Math.exp(-past * 9), asleep);
    put(t);
  }
  put(0);
  if (!still) requestAnimationFrame(tick);
  return {
    watch(across, down) {
      farX = across; farY = down;
      leanX = Math.max(-16, Math.min(22, across / 30)); leanY = Math.max(-14 * reach, Math.min(20, down / 30));
      if (still) face(1, false);
    },
    stretch() { tall = .28; wobbly = performance.now() + 1800; },
  };
}

function wakeGoose(perch) {
  perch.innerHTML = GOOSE;
  const bird = perch.querySelector(".bird");
  const head = perch.querySelector(".head");
  const shout = perch.querySelector(".shout");
  const nod = bendNeck(perch);
  let pokes = 0;
  let calm, quiet, nap;

  // Look at a spot on the screen. bendNeck moves the eyes and head there smoothly.
  function look(x, y) {
    const spot = new DOMPoint(x, y).matrixTransform(perch.querySelector(".all").getScreenCTM().inverse());
    nod.watch(spot.x - 214, spot.y - 40);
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
    say(pokes >= 8 ? "Fine. 8:30 classes only." : pokes >= 5 ? "Stop that. Go study." : "HONK!");
    perch.classList.remove("honking");
    void perch.offsetWidth;  // restart the animation
    perch.classList.add("honking");
    nod.stretch();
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
