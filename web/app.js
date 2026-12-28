const $ = (id) => document.getElementById(id);
const paper = $("paper"), thumb = $("thumb"), marks = $("marks"), value = $("value");
let pages = [], page, under = null, touched = false, run = 0;

const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

const note = (f) => (f.state !== "check" ? "" : f.why + (f.really ? `. Really ${f.really}` : ""));

function say(field, text, gone, more = "") {
  $("note").textContent = more;
  $("field").textContent = field;
  value.textContent = text;
  value.className = (gone ? "gone " : "") + (text.length > 11 ? "long" : "");
}

// Rest the pad of the thumb on a point given in page pixels.
function put(x, y) {
  const w = innerWidth > 820 ? paper.clientWidth * .43 : Math.min(paper.clientWidth * .54, 300), h = w * 1500 / 620;
  const px = x / page.w * paper.clientWidth, py = y / page.h * paper.clientHeight;
  thumb.style.translate = `${px - w * .161}px ${py - h * .06}px`;
}

function at(x, y) {
  const padX = page.w * .03, padY = page.h * .014;
  return page.fields.find(({ box, at: spot }) => { const b = box || spot; return b && x > b[0] - padX && x < b[2] + padX && y > b[1] - padY && y < b[3] + padY; });
}

const mid = (b) => [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];

function cover(f) {
  if (f === under) return;
  const left = under;
  if (f && left) mark(left);
  under = f;
  if (f && f.box) return say(f.name, f.covered || f.answer, f.thumb === "lifted");
  if (f) { mark(f); return say(f.name, f.answer, false, note(f)); }
  say(left.name, left.answer, false, note(left));
  mark(left);
}

function mark(f) {
  const id = "m-" + f.name.replace(/\W/g, "-");
  if ($(id) || (f.state === "blank" && !f.at && !f.box && !f.y)) return;
  const b = (f.state === "check" && f.at) || f.box || f.at, el = document.createElement("div");
  el.id = id;
  el.className = "mark " + f.state;
  const x = b ? b[2] : page.w * .53, y = b ? (b[1] + b[3]) / 2 : f.y;
  el.style.left = Math.min(90, (x / page.w) * 100 + (f.state === "stamped" ? (page.fields.indexOf(f) % 2 ? 8.5 : 4.5) : 2)) + "%";
  el.style.top = (y / page.h) * 100 + "%";
  el.style.setProperty("--tilt", ((f.name.length * 37) % 50) - 25 + "deg");
  if (f.state !== "stamped") el.textContent = f.state === "check" ? "Check" : "Not found";
  marks.append(el);
}

function open(i) {
  run++;
  page = pages[i];
  under = null;
  marks.replaceChildren();
  paper.style.setProperty("--shape", `${page.w}/${page.h}`);
  $("scan").src = page.image;
  $("scan").alt = page.alt;
  [...$("pages").children].forEach((b, j) => b.setAttribute("aria-current", j === i));
  for (const f of page.fields) {
    if (!f.box) continue;
    const s = document.createElement("button"), b = f.box;
    s.className = "spot";
    s.setAttribute("aria-label", "Cover " + f.name);
    s.style.cssText = `left:${b[0] / page.w * 100}%;top:${b[1] / page.h * 100}%;width:${(b[2] - b[0]) / page.w * 100}%;height:${(b[3] - b[1]) / page.h * 100}%`;
    s.onfocus = () => { if (s.matches(":focus-visible")) { stop(); put(...mid(b)); cover(f); } };
    s.onblur = () => cover(null);
    marks.append(s);
  }
  const f = page.fields.filter((f) => f.box).at(-1) || page.fields[0];
  if (!f) { say("Fields", "none", false); return null; }
  say(f.name, f.answer, false);
  put(page.w * .56, page.h * .95);
  return f;
}

function stop() { touched = true; run++; }

function move(e) {
  stop();
  thumb.classList.add("held");
  const r = $("scan").getBoundingClientRect();
  const x = (e.clientX - r.left) / r.width * page.w, y = (e.clientY - r.top) / r.height * page.h;
  put(x, y);
  cover(at(x, y) || null);
}
paper.addEventListener("pointermove", move);
paper.addEventListener("pointerdown", move);
paper.addEventListener("pointerleave", () => {
  thumb.classList.remove("held");
  cover(null);
  put(page.w * .56, page.h * .95);
});

$("check").onclick = async () => {
  stop();
  const mine = run;
  thumb.classList.remove("held");
  for (const f of page.fields) {
    if (mine !== run) return;
    if (f.box) { put(...mid(f.box)); cover(f); await wait(calm ? 0 : 420); if (mine !== run) return; cover(null); }
    else { say(f.name, f.answer, false, note(f)); mark(f); }
    await wait(calm ? 0 : f.state === "check" ? 900 : 150);
  }
  put(page.w * .56, page.h * .95);
  say("signed", `${page.fields.filter((f) => f.state === "stamped").length} of ${page.fields.length}`, false);
};

// Once, before anyone touches it: show what a thumb does.
async function show(f) {
  if (!f || !f.box) return;
  const mine = run;
  await wait(1300);
  if (touched || mine !== run) return;
  put(...mid(f.box));
  await wait(520);
  if (touched || mine !== run) return;
  cover(f);
  await wait(2000);
  if (touched || mine !== run) return;
  put(page.w * .56, page.h * .95);
  cover(null);
}

function shelve(p) {
  p.fields.forEach((f, i) => {
    if (f.box || f.at || p.id.startsWith("cord")) return;
    const near = (k) => p.fields[k] && (p.fields[k].box || p.fields[k].at), a = near(i - 1), b = near(i + 1);
    f.y = a && b ? (mid(a)[1] + mid(b)[1]) / 2 : a ? mid(a)[1] + 70 : b ? mid(b)[1] - 70 : p.h / 2;
  });
  const i = pages.push(p) - 1, b = document.createElement("button");
  b.style.backgroundImage = `url(${p.image})`;
  b.setAttribute("aria-label", p.alt + ", " + p.condition);
  b.onclick = () => { stop(); open(i); };
  $("pages").append(b);
  return i;
}

fetch("pages.json").then((r) => r.json()).then((d) => { d.forEach(shelve); show(open(0)); });

// With Patram running behind this page, anyone can add a page of their own.
fetch("live.json").then((r) => r.json()).then((on) => { $("add").hidden = !on; });
$("add").onclick = () => $("file").click();
$("file").onchange = async () => {
  const file = $("file").files[0];
  if (!file) return;
  stop();
  marks.replaceChildren();
  $("scan").src = file.type === "application/pdf" ? "" : URL.createObjectURL(file);
  document.body.classList.add("busy");
  say("Patram is", "reading", false);
  try {
    const r = await fetch("check", { method: "POST", body: file }), p = await r.json();
    if (!r.ok) throw new Error(p.error);
    open(shelve(p));
    $("check").click();
  } catch (e) { say(e.message || "Try again", "stopped", false); }
  document.body.classList.remove("busy");
  $("file").value = "";
};
