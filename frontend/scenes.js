// The drawings on the plan page: one landscape per season, the nest, and the co-op desk.

// Each landscape is 500 wide and 170 tall. The sky is the page colour behind it.
const LAND = {
  Winter: `
    <path class="far" d="M-10 118C60 84 120 92 180 108S330 82 400 98s80 8 120 0v80H-10z" fill="#eef7fb"/>
    <path d="M-10 142c90-26 180-18 270-8s170 0 250-12v60H-10z" fill="#fff"/>
    <g fill="#7fae9b"><path d="M452 132l-22 0 12-18-8 0 12-18-7 0 13-22 13 22-7 0 12 18-8 0 12 18z"/><path d="M484 138l-17 0 9-14-6 0 9-14-5 0 10-17 10 17-5 0 9 14-6 0 9 14z"/></g>
    <path d="M452 132v12M484 138v10"/>
    <path class="snowcap" d="M445 82l7-8 8 8c-5 3-10 3-15 0zM478 98l6-7 6 7c-4 3-8 3-12 0z" fill="#fff"/>`,
  Spring: `
    <circle cx="452" cy="60" r="16" fill="#ffc931"/>
    <path class="far" d="M-10 116c70-30 150-26 220-8s170-14 300-4v80H-10z" fill="#cfe3bd"/>
    <path d="M-10 142c100-22 190-16 270-8s160 2 250-10v60H-10z" fill="#b5d692"/>
    <g fill="none"><path d="M452 140c0-14-2-22-4-32M466 140c0-16 2-26 6-38M481 142c0-12 0-18 3-26"/></g>
    <g fill="#ffa99c"><path d="M448 108c-9-2-10-12-5-16l5 5 6-5c5 5 3 14-6 16z"/><path d="M484 116c-8-2-9-10-4-14l5 4 5-4c4 4 2 12-6 14z"/></g>
    <path d="M472 102c-9-2-10-12-5-16l5 5 6-5c5 5 3 14-6 16z" fill="#fff"/>`,
  Fall: `
    <path class="far" d="M-10 118c80-28 160-20 230-8s170-16 290-6v80H-10z" fill="#f7cf94"/>
    <path d="M-10 142c90-24 190-14 270-8s160 2 250-10v60H-10z" fill="#dd9d57"/>
    <g transform="translate(90 28) scale(.8)">
    <path d="M452 136c2-18 2-32 0-48M452 108l13-12M452 116l-11-10" fill="none" stroke-width="5"/>
    <path d="M452 34c22-6 40 10 36 28 12 12 2 34-16 32-10 10-30 10-38 0-20 2-30-18-18-32-6-18 14-34 36-28z" fill="#ec7f4b"/>
    </g>
    <g fill="#ffc931"><path d="M412 148c4-7 11-7 14-2-4 6-10 6-14 2zM482 150c3-6 10-7 13-2-3 6-9 6-13 2z"/></g>`,
};
const SKY = { Winter: "#cbe5f5", Spring: "#dccdf6", Fall: "#ffe3b3" };
const GROUND = { Winter: "#fff", Spring: "#b5d692", Fall: "#dd9d57" };

const land = (season) => `<svg class="land" viewBox="0 0 500 170" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">${LAND[season]}</svg>`;

// The back rim sits behind the eggs, and the bowl in front of them.
const NEST = `<svg class="straw back" viewBox="0 0 300 60" preserveAspectRatio="none" aria-hidden="true">
  <path d="M8 18C36 4 264 4 292 18C264 34 36 34 8 18z"/>
</svg>
<svg class="straw" viewBox="0 0 300 60" preserveAspectRatio="none" aria-hidden="true">
  <path class="bowl" d="M8 18C36 34 264 34 292 18C290 42 254 58 204 58H96C46 58 10 42 8 18z"/>
  <path class="twig" d="M13 28C46 43 254 43 287 28M24 40C64 52 236 52 276 40"/>
  <path class="twig" d="M34 28l12 8M72 32l12 8M112 34l12 8M176 42l12-8M216 40l12-8M254 36l12-8M62 45l10 7M104 48l10 6M186 54l10-6M228 52l10-7"/>
</svg>`;

const DESK = `<svg class="desk" viewBox="0 0 190 104" aria-hidden="true">
  <path d="M22 66v36M168 66v36" stroke-width="6"/>
  <path d="M8 58c58-3 116-3 174 0l-1 11c-57 3-115 3-172 0z" fill="#e2bb78"/>
  <path d="M64 18c22-2 44-2 66 0 3 0 4 2 4 4l-3 34H63l-3-34c0-2 1-4 4-4z" fill="#fff"/>
  <path d="M75 30h34M75 39h22" />
  <path d="M148 40h16l-2 17h-12zM164 44c8-1 8 9-1 9" fill="#ffa99c"/>
  <path d="M153 33c-3-4 3-6 0-10M160 33c-3-4 3-6 0-10" fill="none"/>
  <path d="M22 50h24v7H22zM25 43h20v7H25z" fill="#bfe3f4"/>
</svg>`;

const CAP = `<svg class="desk" viewBox="0 0 130 104" aria-hidden="true">
  <path d="M34 48v26c14 14 48 14 62 0V48" fill="#4a4658"/>
  <path d="M65 18l56 24-56 24L9 42z" fill="#5d5870"/>
  <path d="M65 42c20 2 38 6 42 12v24" fill="none" stroke="#e9a800" stroke-width="4"/>
  <path d="M102 78h10l2 14h-14z" fill="#ffc931"/>
</svg>`;

const BAG = `<svg class="desk" viewBox="0 0 130 104" aria-hidden="true">
  <path d="M48 32V20c0-4 3-6 6-6h22c3 0 6 2 6 6v12" fill="none" stroke-width="5"/>
  <path d="M22 32h86c4 0 7 3 7 7v46c0 4-3 7-7 7H22c-4 0-7-3-7-7V39c0-4 3-7 7-7z" fill="#ffa99c"/>
  <path d="M36 32v60M94 32v60"/>
  <path d="M56 54h18v14H56z" fill="#fff"/>
</svg>`;
