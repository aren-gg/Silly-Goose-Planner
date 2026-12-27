// The campus behind the front page. It is not a picture: code redraws it many
// times a second from a real 3D layout (in metres), so the view can turn, the
// day can become night, and the goose can walk.
const campus = (() => {
  const canvas = document.getElementById("campus");
  const pen = canvas.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const small = matchMedia("(max-width: 64rem)");
  const perch = document.querySelector(".perch");
  const INK = "#292733";

  // the scene is laid out on a 1600 x 900 sheet, then scaled to fit the window
  const FOCUS = 800, MIDDLE = 560, HORIZON = 690, EYE = 1.7, NEAR = 3, PIVOT = 4;
  const STEP = .08;  // metres the goose waddles after each answer: tiny, so the sign stays in view

  /* ---------- colours for each time of day ---------- */
  const names = ["top", "mid", "low", "grass", "brick", "right", "left", "ribR", "ribL", "glass", "far", "near", "orange", "cloud", "stone", "sign"];
  const paint = (codes) => Object.fromEntries(names.map((name, i) => [name, codes.split(" ")[i].match(/../g).map((h) => parseInt(h, 16))]));
  const DAY = paint("86c6f2 c5e6f8 fff0c9 b5d98f edcfb6 fbf5e8 d6ccba e4dac7 bfb4a1 6f8ba3 b9dba0 8cbf68 eba25a ffffff d9cfbe 292733");
  const GOLD = paint("8d9fe4 f8b7a8 ffd98c bcbf74 efbc96 ffe2b4 c9a691 f1ca98 b2927f 8a7f9c cbbf80 a6ac5a ea8a4a ffe6d8 e2c1a1 3a2a3c");
  const NIGHT = paint("172049 363c7c 7d6cab 41636a 6a6287 8f8bb1 5d5a85 827ea6 535079 363d6b 43627c 3c6b68 a0667a 5b609a 7d7a9f ffe9ae");
  const mix = (a, b, t) => a + (b - a) * t;
  const blend = (a, b, t) => Object.fromEntries(names.map((n) => [n, a[n].map((v, i) => mix(v, b[n][i], t))]));
  const css = (c, more = 0) => `rgb(${c.map((v) => Math.round(Math.max(0, Math.min(255, v + more)))).join()})`;
  const ease = (t) => t * t * (3 - 2 * t);
  // seconds, look, how dark (0 is day, 1 is night)
  const CLOCK = [[0, DAY, 0], [20, DAY, 0], [29, GOLD, .1], [34, GOLD, .1], [42, NIGHT, 1], [58, NIGHT, 1], [65, GOLD, .1], [72, DAY, 0]];
  function timeOfDay(t) {
    const now = t % 72, i = CLOCK.findIndex(([at], n) => n && now <= at);
    const [a, b] = [CLOCK[i - 1], CLOCK[i]], part = ease((now - a[0]) / (b[0] - a[0]));
    return [blend(a[1], b[1], part), mix(a[2], b[2], part)];
  }

  /* ---------- the camera ---------- */
  let turn = 0, walked = 0, lift = 0, sin = 0, cos = 1;
  const eye = ([x, y, z]) => { x -= walked; z -= PIVOT; return [cos * x - sin * z, y, PIVOT + sin * x + cos * z]; };
  const flat = ([x, y, z]) => [MIDDLE + (FOCUS * x) / z, HORIZON + lift + (FOCUS * (EYE - y)) / z];
  const see = (point) => flat(eye(point));
  const size = (point) => FOCUS / eye(point)[2];  // sheet units in one metre
  const spot = (sheetX, z) => ((sheetX - MIDDLE) * z) / FOCUS;  // the x that lands there at the start

  // add a flat shape in the world to a path, cutting off what is behind the camera
  function shape(path, points) {
    let list = points.map(eye);
    if (list.some((p) => p[2] < NEAR)) {
      const cut = [];
      list.forEach((a, i) => {
        const b = list[(i + 1) % list.length];
        if (a[2] >= NEAR) cut.push(a);
        if ((a[2] >= NEAR) !== (b[2] >= NEAR)) { const t = (NEAR - a[2]) / (b[2] - a[2]); cut.push(a.map((v, k) => mix(v, b[k], t))); }
      });
      list = cut;
    }
    list.forEach((p, i) => path[i ? "lineTo" : "moveTo"](...flat(p)));
    if (list.length) path.closePath();
    return path;
  }
  function draw(path, fill, line = 3, colour = INK) {
    if (fill) { pen.fillStyle = fill; pen.fill(path, "evenodd"); }
    if (line) { pen.lineWidth = line; pen.strokeStyle = colour; pen.stroke(path); }
  }
  function placed(x, y, scale, art) { pen.save(); pen.translate(x, y); pen.scale(scale, scale); art(); pen.restore(); }
  const chance = (a, b = 0) => { const s = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return s - Math.floor(s); };

  /* ---------- the sign ---------- */
  const TALL = 1.45, THICK = .34, WALL = .55;
  const LETTERS = {  // outlines, then the holes
    W: [1.32, [[0, 1.45, .25, 1.45, .4, .52, .55, 1.45, .77, 1.45, .92, .52, 1.07, 1.45, 1.32, 1.45, 1.06, 0, .79, 0, .66, .8, .53, 0, .26, 0]]],
    A: [.98, [[0, 0, .24, 0, .32, .3, .66, .3, .74, 0, .98, 0, .62, 1.45, .36, 1.45], [.37, .51, .61, .51, .49, 1.02]]],
    T: [.94, [[.35, 0, .59, 0, .59, 1.22, .94, 1.22, .94, 1.45, 0, 1.45, 0, 1.22, .35, 1.22]]],
    E: [.84, [[0, 0, .84, 0, .84, .23, .24, .23, .24, .61, .74, .61, .74, .84, .24, .84, .24, 1.22, .84, 1.22, .84, 1.45, 0, 1.45]]],
    R: [.92, [[0, 0, .24, 0, .24, .5, .4, .5, .65, 0, .92, 0, .64, .55, .88, .74, .88, 1.22, .66, 1.45, 0, 1.45], [.24, .73, .53, .73, .64, .83, .64, 1.12, .54, 1.22, .24, 1.22]]],
    L: [.8, [[0, 0, .8, 0, .8, .23, .24, .23, .24, 1.45, 0, 1.45]]],
    O: [.98, [[.26, 0, .72, 0, .98, .28, .98, 1.17, .72, 1.45, .26, 1.45, 0, 1.17, 0, .28], [.35, .23, .63, .23, .74, .37, .74, 1.08, .63, 1.22, .35, 1.22, .24, 1.08, .24, .37]]],
  };
  const FROM = [spot(150, 10.5), 10.5], TO = [spot(655, 17), 17];
  const LONG = Math.hypot(TO[0] - FROM[0], TO[1] - FROM[1]), ALONG = [(TO[0] - FROM[0]) / LONG, (TO[1] - FROM[1]) / LONG];
  const on = (u, y, back = 0) => [FROM[0] + ALONG[0] * u - ALONG[1] * back, y, FROM[1] + ALONG[1] * u + ALONG[0] * back];
  const SIGN = [136, 672];  // its two ends on the sheet
  const FIT_END = 712;  // everything left of this stays clear of the questions
  const WORD = [];
  { const wide = [..."WATERLOO"].reduce((sum, ch) => sum + LETTERS[ch][0], 0), gap = (LONG - .5 - wide) / 7;
    let u = .25;
    for (const ch of "WATERLOO") {
      WORD.push(LETTERS[ch][1].map((loop) => Array.from({ length: loop.length / 2 }, (_, i) => [u + loop[i * 2], WALL + loop[i * 2 + 1]])));
      u += LETTERS[ch][0] + gap;
    } }

  function sign(look, dark) {
    const box = (u1, u2, y1, y2, back) => shape(new Path2D(), [on(u1, y1, back), on(u2, y1, back), on(u2, y2, back), on(u1, y2, back)]);
    draw(shape(new Path2D(), [on(-.15, WALL), on(LONG + .15, WALL), on(LONG + .15, WALL, .8), on(-.15, WALL, .8)]), css(look.stone, 26));
    const sides = new Path2D(), front = new Path2D();
    for (const loops of WORD) for (const loop of loops) {
      loop.forEach((a, i) => { const b = loop[(i + 1) % loop.length]; shape(sides, [on(...a, .1), on(...b, .1), on(...b, .1 + THICK), on(...a, .1 + THICK)]); });
      shape(front, loop.map((p) => on(...p, .1)));
    }
    if (dark > .02) { pen.save(); pen.globalAlpha = dark * .5; draw(front, null, 22, "rgba(255,214,120,.35)"); draw(front, null, 12, "rgba(255,226,150,.5)"); pen.restore(); }
    pen.fillStyle = css(look.sign.map((v, i) => mix(v, look.brick[i], .42))); pen.fill(sides, "nonzero");
    draw(sides, null, 1.4);
    draw(front, null, 7, "#fff"); draw(front, css(look.sign), 1.6);
    draw(box(-.15, LONG + .15, 0, WALL, 0), css(look.stone));
    const cracks = new Path2D();
    for (let i = 1; i < 4; i++) { cracks.moveTo(...see(on((i * LONG) / 4, 0))); cracks.lineTo(...see(on((i * LONG) / 4, WALL))); }
    draw(cracks, null, 1.6);
  }

  /* ---------- the Dana Porter Library, seen from its corner ---------- */
  const DEEP = 60, CORNER = [spot(330, DEEP), DEEP], RIGHT = [21.8, 19.6], LEFT = [-19.6, 21.8], ROOF = 28.6, FLOOR = 10.4;
  function library(look, dark, t) {
    const side = (dir, wider) => (part, y) => [
      CORNER[0] - (RIGHT[0] + LEFT[0]) * wider + dir[0] * part * (1 + 2 * wider), y,
      CORNER[1] - (RIGHT[1] + LEFT[1]) * wider + dir[1] * part * (1 + 2 * wider)];
    const pane = (path, wall, a, b, low, high) => shape(path, [wall(a, low), wall(b, low), wall(b, high), wall(a, high)]);
    const lamp = css([mix(look.glass[0], 255, dark), mix(look.glass[1], 217, dark), mix(look.glass[2], 128, dark)]);
    for (const [dir, wallColour, ribs, id] of [[LEFT, look.left, look.ribL, 1], [RIGHT, look.right, look.ribR, 2]]) {
      const tower = side(dir, 0), floor = (ROOF - FLOOR) / 7;
      draw(pane(new Path2D(), tower, 0, 1, FLOOR, ROOF), css(wallColour));
      const rib = new Path2D(), off = new Path2D(), lit = new Path2D(), shiny = new Path2D(), glint = (t * .22) % 3.2 - .5;
      for (let c = 0; c < 13; c++) {
        pane(rib, tower, (c + .06) / 13, (c + .3) / 13, FLOOR, ROOF - .3);
        for (let r = 0; r < 7; r++) {
          // someone is always up late: each window goes on and off by itself
          const seat = c * 7 + r + id * 100, busy = chance(seat, Math.floor(t / 9 + chance(seat) * 9)) > .42;
          const bright = Math.abs(c / 13 + (id - 1) + r * .035 - glint) < .13;
          pane(dark < .5 && bright ? shiny : busy ? lit : off, tower, (c + .42) / 13, (c + .86) / 13, FLOOR + r * floor + .5, FLOOR + (r + 1) * floor - .55);
        }
      }
      draw(rib, css(ribs), 0); draw(off, css(look.glass), 0); draw(lit, lamp, 0); draw(shiny, css(look.glass, 74), 0);
      draw(pane(new Path2D(), tower, 0, 1, FLOOR, ROOF), null);
    }
    for (const [dir, colour] of [[LEFT, look.left], [RIGHT, look.right]]) {
      const low = side(dir, .2), glass = new Path2D();
      draw(pane(new Path2D(), low, 0, 1, 0, 5), css(look.left, -26));
      draw(pane(new Path2D(), low, 0, 1, 5, 9), css(colour, -8));
      for (let c = 0; c < 16; c++) pane(glass, low, (c + .2) / 16, (c + .74) / 16, 5.5, 8.5);
      draw(glass, lamp, 0);
      draw(pane(new Path2D(), low, 0, 1, 9, 9.8), "#4a4658");
    }
  }

  /* ---------- trees, clouds, lamps ---------- */
  const LEAVES = [[-36, -44, 25], [36, -46, 26], [-20, -74, 26], [18, -80, 29], [-12, -42, 28], [14, -40, 28]];
  const SHINE = [[-26, -80, 13], [10, -92, 14], [-44, -50, 9], [30, -56, 11]];
  function tree(x, z, scale, colour, t, line = INK) {
    const [px, py] = see([x, 0, z]);
    if (px < -120 || px > 3000) return;
    placed(px, py, scale, () => {
      draw(new Path2D("M-7 4L-5-44h10L7 4z"), "#8a6650", 3, line);
      const blob = (list, more) => { const p = new Path2D(); list.forEach(([a, b, r], i) => { const s = Math.sin(t * .9 + x + i * .8) * -b * .028; p.moveTo(a + s + r + more, b); p.arc(a + s, b, r + more, 0, 7); }); return p; };
      pen.fillStyle = line; pen.fill(blob(LEAVES, 3), "nonzero");
      pen.fillStyle = css(colour); pen.fill(blob(LEAVES, 0), "nonzero");
      pen.fillStyle = css(colour, 17); pen.fill(blob(SHINE, 0), "nonzero");
    });
  }
  const CLOUD = new Path2D("M-120 0c-34 0-38-42-6-46-4-34 40-48 60-22 14-40 78-38 88 2 26-18 62 0 56 30 34 0 36 36 6 36z");

  /* ---------- only by day ---------- */
  // a balloon in Waterloo's gold and black, floating over the questions
  function balloon(t, seen) {
    const x = small.matches ? (wide * .86 - shiftX) / scale : (wide * .74 - shiftX) / scale + Math.sin(t * .09) * 90;
    const y = small.matches ? 335 : Math.max(-shiftY / scale + 105, (cardTop - shiftY) / scale - 150);
    placed(x - turn * 800, y + lift * .8 + Math.sin(t * .5) * 9, small.matches ? .5 : .85, () => {
      pen.globalAlpha = Math.min(1, seen * 1.6); pen.rotate(Math.sin(t * .4) * .04);
      draw(new Path2D("M-22 58L-11 92M22 58L11 92"), null, 2.4);
      const skin = new Path2D("M0-78C46-78 70-46 66-10 62 22 36 42 24 62H-24C-36 42-62 22-66-10-70-46-46-78 0-78z");
      draw(skin, "#ffc931", 0);
      draw(new Path2D("M0-78C-26-78-46-46-43-10-40 22-24 42-15 62H-24C-36 42-62 22-66-10-70-46-46-78 0-78zM0-78C-10-78-16-46-15-10-14 22-8 42-5 62H5C8 42 14 22 15-10 16-46 10-78 0-78zM0-78C26-78 46-46 43-10 40 22 24 42 15 62H24C36 42 62 22 66-10 70-46 46-78 0-78z"), INK, 0);
      draw(skin, null, 3.4);
      draw(new Path2D("M-13 90h26l-3 20h-20z"), "#c98f5a", 3); draw(new Path2D("M-12 97h24"), null, 2);
      pen.globalAlpha = 1;
    });
  }
  // little flowers nodding on the lawn
  function daisies(t, seen) {
    pen.globalAlpha = seen;
    for (let i = 0; i < 34; i++) {
      const z = 21 + chance(i, 8) * 16, [x, y] = see([spot(-100 + chance(i, 7) * 1900, z), 0, z]), k = size([0, 0, z]) / 30;
      placed(x + Math.sin(t * 1.5 + x * .02) * 2.2, y - 7 * k, k, () => {
        pen.fillStyle = "#fff"; pen.beginPath(); for (let a = 0; a < 5; a++) { const w = a * 1.257; pen.moveTo(0, 0); pen.arc(Math.cos(w) * 3.4, Math.sin(w) * 3.4, 2.7, 0, 7); } pen.fill();
        pen.fillStyle = "#ffc931"; pen.beginPath(); pen.arc(0, 0, 2.2, 0, 7); pen.fill();
      });
    }
    pen.globalAlpha = 1;
  }
  // a campus squirrel hops in, stops for a look, then runs away again
  function squirrel(t, seen) {
    const now = (t + 13) % 18, z = 12.5, stop = 960;
    if (small.matches || now > 9) return;
    const part = now < 3 ? now / 3 : now < 6 ? 1 : 1 - (now - 6) / 3, moving = now < 3 || now >= 6;
    const [x, y] = see([spot(mix(1900, stop, part), z), 0, z]), hop = moving ? Math.abs(Math.sin(now * 9)) : 0;
    placed(x, y - hop * 20, .95, () => {
      pen.globalAlpha = seen; pen.scale(now < 6 ? -1 : 1, 1); pen.rotate(moving ? Math.cos(now * 9) * .16 : -.12);
      const flick = Math.sin(t * 5) * (moving ? 2 : 5);
      draw(new Path2D(`M-16-4C-40-2-52-24-40-42-34-54-18-52-18-42-28-42-32-32-24-26-18-22-14-16-12-8z`), "#5d5870", 3);
      draw(new Path2D("M-18 0C-22-18-8-28 6-24 18-20 20-8 16 0z"), "#4a4658", 3);
      draw(new Path2D(`M8-22C6-36 16-42 24-38 34-36 40-28 36-24 30-18 14-14 8-22zM16-38l${1 + flick * .2}-10 6 8z`), "#4a4658", 3);
      pen.fillStyle = "#fff"; pen.beginPath(); pen.arc(26, -30, 3.4, 0, 7); pen.fill();
      pen.fillStyle = INK; pen.beginPath(); pen.arc(27, -30, 1.8, 0, 7); pen.fill();
      if (!moving) draw(new Path2D("M26-14c6-2 10 2 8 8-4 4-10 2-10-2z"), "#d99a55", 2.4);
      pen.globalAlpha = 1;
    });
  }
  const LAMPS = [[spot(118, 11.6), 11.6], [spot(698, 19.5), 19.5], [spot(1432, 13), 13], [26, 17]];
  const POST = 5;
  function lampPost([x, z], dark) {
    const [px, py] = see([x, 0, z]), [, top] = see([x, POST, z]), k = size([x, 0, z]) / 73;
    placed(px, py, k, () => {
      const up = (top - py) / k;
      draw(new Path2D(`M-4.5 ${up + 24}h9L6.5-34h-13z`), "#4a4658");
      draw(new Path2D("M-10-38h20l4 38Q0 7-14 0z"), "#4a4658");
      pen.translate(0, up);
      if (dark > .02) {
        const glow = pen.createRadialGradient(0, -8, 20, 0, -8, 170);
        glow.addColorStop(0, `rgba(255,226,140,${.62 * dark})`); glow.addColorStop(1, "rgba(255,226,140,0)");
        pen.fillStyle = glow; pen.fillRect(-170, -178, 340, 340);
      }
      const globe = new Path2D(); globe.arc(0, -8, 30, 0, 7);
      draw(globe, css([255, mix(246, 233, dark), mix(214, 158, dark)]));
      draw(new Path2D("M-17-14c2-9 8-14 16-15 3 0 3 4 0 5-6 1-9 5-11 11-1 4-6 3-5-1z"), "#fff", 0);
      draw(new Path2D("M-15 17h30l-5 13h-20z"), "#4a4658"); draw(new Path2D("M-13-35c3-7 23-7 26 0z"), "#4a4658");
    });
  }
  // the question box is a campus sign: two sturdy posts bolted to stone blocks
  function boardPosts(look) {
    const y = see([0, 0, 16.5])[1];
    for (const x of board.posts) placed(x, y, 1, () => {
      const up = board.middle - y - lift;  // the top hides behind the box
      draw(new Path2D(`M-7 ${up}h14V-14h-14z`), "#4a4658");
      draw(new Path2D(`M-7 ${up}h4.5V-14h-4.5z`), "#6b6780", 0);
      draw(new Path2D(`M-7 ${up}h14V-14h-14z`), null);
      draw(new Path2D("M-13-22h26v8h-26z"), "#4a4658");
      draw(new Path2D("M-24-14h48v18h-48z"), css(look.stone));
      draw(new Path2D("M-24-14l7-6h34l7 6z"), css(look.stone, 14));
      draw(new Path2D("M-13-26h26v9h-26z"), "#4a4658");
    });
  }
  const BULBS = ["#ffd24a", "#ff9fb0", "#a9d9f0", "#bfe09a"];
  function lights(t, dark) {
    const [a, b] = LAMPS, hang = (part) => [mix(a[0], b[0], part), POST - .62 - Math.sin(Math.PI * part) * 1.1 + Math.sin(t * .8 + part * 5) * .05, mix(a[1], b[1], part)];
    const wire = new Path2D();
    for (let i = 0; i <= 24; i++) wire[i ? "lineTo" : "moveTo"](...see(hang(i / 24)));
    draw(wire, null, 2.4);
    for (let i = 1; i <= 9; i++) {
      const at = hang(i / 10), [x, y] = see(at), k = size(at) / 62;
      placed(x, y, k, () => {
        pen.rotate(Math.sin(t * 1.3 + i) * .16);
        if (dark > .02) {
          const shine = dark * (.65 + .35 * Math.sin(t * 2 + i * 1.7)), glow = pen.createRadialGradient(0, 17, 3, 0, 17, 46);
          glow.addColorStop(0, `rgba(255,232,170,${.75 * shine})`); glow.addColorStop(1, "rgba(255,232,170,0)");
          pen.fillStyle = glow; pen.fillRect(-46, -29, 92, 92);
        }
        draw(new Path2D("M0 0v5M0 4c10 6 12 20 0 26-12-6-10-20 0-26z"), BULBS[i % 4], 2.6);
      });
    }
  }

  /* ---------- the brick plaza ---------- */
  const PLAZA = [[-60, 0, 2], [-30, 0, 8.6], [-9.6, 0, 11.3], [-6.2, 0, 13.4], [3, 0, 19.5], [16, 0, 24], [70, 0, 26], [70, 0, 2]];
  const SLANT = [Math.cos(-.32), Math.sin(-.32)];
  const tile = (a, b) => [a * SLANT[0] - b * SLANT[1], 0, a * SLANT[1] + b * SLANT[0]];
  function plaza(look) {
    const edge = shape(new Path2D(), PLAZA), tones = [new Path2D(), new Path2D(), new Path2D()], joints = new Path2D();
    draw(edge, css(look.brick), 0);
    pen.save(); pen.clip(edge);
    for (let row = 0; row < 24; row++) {
      const near = row * 1.05 - 3, far = near + 1.05;
      for (let col = -18; col < 26; col++) {
        const left = col * 2.1 + (row % 2) * 1.05, corners = [tile(left, near), tile(left + 2.1, near), tile(left + 2.1, far), tile(left, far)];
        const middle = eye(tile(left + 1.05, near + .5));
        if (middle[2] < 3.4 || Math.abs(middle[0]) > middle[2] * 1.7 + 3) continue;
        const tone = Math.floor(chance(col, row) * 5);
        if (tone < 3) shape(tones[tone], corners);
        if (middle[2] < 17) shape(joints, corners);
      }
    }
    draw(tones[0], css(look.brick, 9), 0); draw(tones[1], css(look.brick, -9), 0); draw(tones[2], css(look.brick, 4), 0);
    draw(joints, null, 1.6, css(look.brick, -26));
    pen.restore();
    draw(edge, null);
  }
  function blowingLeaves(t) {
    for (let i = 0; i < 6; i++) {
      const part = (t * (.035 + chance(i) * .02) + chance(i, 5)) % 1, x = mix(-14, 22, part) + walked, z = 8 + chance(i, 2) * 8;
      const [px, py] = see([x, .12 + Math.abs(Math.sin(t * 1.4 + i * 2)) * .5, z]);
      placed(px, py, size([x, 0, z]) / 75, () => { pen.rotate(t * 1.6 + i); draw(new Path2D("M-13 0C-6-10 6-10 14 0 6 9-6 9-13 0zM-13 0H8"), ["#eb9a4f", "#e07b4a", "#f0bf5a"][i % 3], 2); });
    }
  }

  /* ---------- one frame ---------- */
  let wide = 0, high = 0, sharp = 1, scale = 1, shiftX = 0, shiftY = 0;
  let board;  // where the question box's posts stand, or nothing on small screens
  let cardTop = 0;  // the top of the question card
  let words;  // where the title and text sit, so stars and clouds stay off them
  function measure() {
    const guide = document.querySelector(".guide").getBoundingClientRect();
    words = { left: guide.left - 8, right: guide.right + 8, top: guide.top + scrollY - 8, bottom: guide.bottom + scrollY + 8 };
    cardTop = document.querySelector(".chat").getBoundingClientRect().top + scrollY;
    sharp = Math.min(devicePixelRatio || 1, 2);
    wide = document.documentElement.clientWidth;
    const flock = document.querySelector(".flock").getBoundingClientRect(), floor = Math.round(flock.bottom + scrollY);
    const [start, end] = SIGN;  // the whole WATERLOO sign always has to fit
    if (small.matches) {  // a phone shows the left part, sitting just above the questions
      high = floor + 60; scale = Math.max(800, wide) / 1600; shiftY = floor - 900 * scale;
      shiftX = Math.max(12 - start * scale, Math.min(0, wide / 2 - 504 * scale));
      perch.parentElement.style.setProperty("--sign-end", `${end * scale + shiftX - flock.left + 6}px`);
    } else {  // the goose stands left of the sign, and the questions are right of it
      const goose = flock.left + perch.offsetWidth + 20, chat = document.querySelector(".chat").getBoundingClientRect().left - 34;
      high = innerHeight; scale = Math.min(Math.max(wide / 1600, high / 900), Math.max(.45, (chat - goose) / (FIT_END - start)));
      scale = Math.max(.45, Math.min(scale, (high - words.bottom) / 577));  // the library stays below the text
      shiftX = goose - start * scale; shiftY = high - 900 * scale;
    }
    const box = document.querySelector(".chat").getBoundingClientRect(), across = (part) => (box.left + box.width * part - shiftX) / scale;
    board = !small.matches && box.width > 99 && { posts: [across(.14), across(.86)], middle: (box.top + box.height / 2 - shiftY) / scale };
    if (canvas.width !== Math.round(wide * sharp) || canvas.height !== Math.round(high * sharp)) {
      canvas.width = Math.round(wide * sharp); canvas.height = Math.round(high * sharp);
      canvas.style.width = `${wide}px`; canvas.style.height = `${high}px`;
    }
  }

  const FAR_TREES = [[-90, 1], [30, .85], [150, .95], [800, .9], [930, 1.05], [1070, .9], [1200, 1.1], [1340, .95], [1470, 1.15], [1620, 1], [1760, .9], [1900, 1.1]];
  let wasNight, lastBrick;
  function frame(t) {
    const [look, dark] = timeOfDay(t);
    sin = Math.sin(turn); cos = Math.cos(turn);
    pen.setTransform(sharp, 0, 0, sharp, 0, 0);
    const horizon = shiftY + (HORIZON + lift) * scale, sky = pen.createLinearGradient(0, 0, 0, horizon);
    sky.addColorStop(0, css(look.top)); sky.addColorStop(.58, css(look.mid)); sky.addColorStop(1, css(look.low));
    pen.fillStyle = sky; pen.fillRect(0, 0, wide, high);
    pen.lineJoin = pen.lineCap = "round";
    if (dark > .05) for (let i = 0; i < 90; i++) {
      const x = ((chance(i) * wide * 1.1 - turn * 800 * scale) % wide + wide) % wide, y = chance(i, 1) * horizon * .8;
      if (x > words.left && x < words.right && y > words.top && y < words.bottom) continue;
      pen.globalAlpha = dark * (.35 + .65 * Math.abs(Math.sin(t * .7 + i)));
      pen.fillStyle = "#fff8dc"; pen.beginPath(); pen.arc(x, y, .7 + chance(i, 2) * 1.3, 0, 7); pen.fill();
    }
    pen.globalAlpha = 1;
    pen.setTransform(sharp * scale, 0, 0, sharp * scale, sharp * shiftX, sharp * shiftY);
    const above = (y) => (small.matches ? y : (y * .6 - shiftY) / scale);  // high up, over the text
    const under = Math.max(400, (words.bottom - shiftY) / scale + 50);
    for (const [x, y, s, speed] of [[1420, above(170), 1, 7], [small.matches ? 330 : -90, under, .55, 4], [2150, above(130), .7, 5]]) {
      placed(((x + t * speed + 200) % 2300) - 200 - turn * 800, y + lift * .8, s, () => {
        draw(CLOUD, css(look.cloud), 0);
        pen.save(); pen.clip(CLOUD); pen.globalAlpha = .55 * (1 - dark);
        pen.fillStyle = css(look.mid, -8); pen.beginPath(); pen.ellipse(-20, 14, 190, 30, -.04, 0, 7); pen.fill(); pen.restore();
        draw(CLOUD, null, 3);
      });
    }
    if (dark < 1) balloon(t, 1 - dark);
    const line = css(look.far, -62);
    FAR_TREES.forEach(([x, s], i) => tree(spot(x, 110), 110, s, i % 2 ? look.far : look.far.map((v) => v + 9), t, line));
    library(look, dark, t);
    draw(new Path2D(`M-2500 ${HORIZON + 6 + lift}H5000V${1300 + lift}H-2500z`), css(look.grass));
    tree(spot(592, 44), 44, 1.25, look.near, t); tree(spot(668, 41), 41, 1.1, look.orange, t); tree(spot(-60, 40), 40, 1.3, look.near, t); tree(spot(1690, 44), 44, 1.25, look.near, t);
    lampPost(LAMPS[1], dark); if (small.matches) lampPost(LAMPS[3], dark);  // the chat's own posts stand here on big screens
    if (dark < 1) daisies(t, 1 - dark);
    plaza(look);
    if (board) boardPosts(look);
    lights(t, dark); sign(look, dark);
    lampPost(LAMPS[0], dark); if (small.matches) lampPost(LAMPS[2], dark);
    if (dark < 1) squirrel(t, 1 - dark);
    blowingLeaves(t);

    // the page follows the sky: pale words at night, and matching bricks below
    const night = dark > .36, brick = css(look.brick);
    if (night !== wasNight) document.body.classList.toggle("night", wasNight = night);
    if (brick !== lastBrick) document.body.style.setProperty("--brick", lastBrick = brick);
  }

  /* ---------- keeping it moving ---------- */
  let step = 0, start, last, landed = still;
  function tick(now) {
    requestAnimationFrame(tick);
    if (document.hidden) { last = undefined; return; }
    start ??= now;
    const past = Math.min((now - (last ?? now)) / 1000, .1), t = (now - start) / 1000;
    last = now;
    if (!landed) {  // the page opens looking at the sky, then comes down to campus
      const part = Math.min(t / 1.7, 1), left = (1 - part) ** 3;
      lift = 420 * left; perch.style.translate = `0 ${lift * scale}px`;
      if (part === 1) { landed = true; lift = 0; }
    }
    if (landed) perch.style.translate = "";
    const goal = step * STEP, gap = goal - walked;
    walked = Math.abs(gap) < .001 ? goal : walked + Math.sign(gap) * Math.min(Math.abs(gap), past * STEP);
    perch.classList.toggle("walking", walked !== goal);
    frame(clock = t);
  }
  measure();
  let clock = 6;  // changing the size wipes the canvas, so paint it again straight away
  const refit = () => { measure(); frame(clock); };
  new ResizeObserver(refit).observe(document.body);
  addEventListener("resize", refit);
  let first = true;
  return {
    // how many questions are answered, so the goose knows how far to walk
    walkTo(answered) {
      step = answered;
      if (first || still) walked = step * STEP;
      measure();
      if (first || still) frame(6);  // paint at once, even in a tab nobody is looking at yet
      if (first && !still) requestAnimationFrame(tick);
      first = false;
    },
    // for checking one moment of the day
    show(t) { landed = true; lift = 0; frame(t); },
  };
})();
