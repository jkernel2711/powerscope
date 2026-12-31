// Hands-on checks. Sound and video stay inside this page.
{
  const said = {};
  const mark = () => {
    $$("[data-part]").forEach((a) => $$(".say button", a).forEach((b) => b.setAttribute("aria-pressed", said[a.dataset.part] === b.textContent)));
    const n = Object.keys(said).length, bad = Object.values(said).filter((v) => v === "Faulty").length;
    if (n) $("#checkLine").textContent = `${n} of 6 checked${bad ? `, ${bad} faulty` : n === 6 ? ". Everything works." : ", all working so far."}`;
  };
  $$("[data-part]").forEach((a) => {
    a.insertAdjacentHTML("beforeend", '<div class="say"><button class="btn">Works</button><button class="btn">Faulty</button></div>');
    $(".say", a).onclick = (e) => { if (!e.target.matches("button")) return; said[a.dataset.part] = e.target.textContent; mark(); api("checks", said).catch((x) => toast(x.message)); };
  });
  api("checks").then((d) => { Object.assign(said, d); mark(); }).catch(() => {});

  // screen
  const COLOURS = ["#f00", "#0f0", "#00f", "#fff", "#000", "#808080"], sheet = $("#paint");
  let colour = 0;
  const fill = () => { sheet.style.background = COLOURS[colour]; const s = $("span", sheet); s.textContent = `${colour + 1} of ${COLOURS.length}. Click for the next, Esc to leave.`; s.hidden = false; clearTimeout(fill.t); fill.t = setTimeout(() => (s.hidden = true), 1600); };
  const leave = () => { sheet.hidden = true; if (document.fullscreenElement) document.exitFullscreen(); };
  const next = () => (++colour < COLOURS.length ? fill() : leave());
  $("#screenGo").onclick = (e) => { e.target.blur(); colour = 0; sheet.hidden = false; fill(); sheet.requestFullscreen?.().catch(() => {}); };
  sheet.onclick = next;
  addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) sheet.hidden = true; });
  addEventListener("keydown", (e) => { if (sheet.hidden) return; e.preventDefault(); e.key === "Escape" ? leave() : next(); });

  // speakers
  let audio;
  $$("[data-tone]").forEach((b) => (b.onclick = () => {
    audio ||= new AudioContext();
    audio.resume();
    const side = +b.dataset.tone, t = audio.currentTime, end = t + (side ? 1.2 : 5), osc = audio.createOscillator(), vol = audio.createGain(), pan = audio.createStereoPanner();
    pan.pan.value = side;
    osc.frequency.setValueAtTime(side ? 440 : 80, t);
    if (!side) osc.frequency.exponentialRampToValueAtTime(10000, end);
    vol.gain.setValueAtTime(0, t); vol.gain.linearRampToValueAtTime(0.2, t + 0.05); vol.gain.setValueAtTime(0.2, end - 0.1); vol.gain.linearRampToValueAtTime(0, end);
    osc.connect(vol).connect(pan).connect(audio.destination);
    osc.start(t); osc.stop(end);
  }));

  // microphone and camera
  const open = {};
  const close = (kind) => { open[kind]?.getTracks().forEach((t) => t.stop()); open[kind] = null; $(kind === "mic" ? "#micGo" : "#camGo").textContent = "Start"; if (kind === "cam") $("#video").hidden = true; };
  const begin = async (kind, want, note) => {
    if (open[kind]) { close(kind); return null; }
    try { open[kind] = await navigator.mediaDevices.getUserMedia(want); } catch (e) { note.textContent = `Could not start it: ${e.message}`; return null; }
    if (page() !== "check") { close(kind); return null; }
    note.textContent = open[kind].getTracks()[0].label;
    return open[kind];
  };
  $("#micGo").onclick = async () => {
    const stream = await begin("mic", { audio: true }, $("#micNote"));
    if (!stream) return;
    $("#micGo").textContent = "Stop";
    const ctx = new AudioContext(), ear = ctx.createAnalyser(), c = $("#wave"), g = c.getContext("2d"), data = new Uint8Array(ear.fftSize);
    ctx.createMediaStreamSource(stream).connect(ear);
    c.width = c.clientWidth;
    (function draw() {
      g.clearRect(0, 0, c.width, 56);
      if (open.mic !== stream) return ctx.close();
      ear.getByteTimeDomainData(data);
      g.strokeStyle = getComputedStyle($(".btn.hot")).backgroundColor; g.lineWidth = 2; g.beginPath();
      data.forEach((v, i) => g.lineTo((i / data.length) * c.width, 28 + ((v - 128) / 128) * 80));
      g.stroke();
      requestAnimationFrame(draw);
    })();
  };
  $("#camGo").onclick = async () => {
    const stream = await begin("cam", { video: { width: { ideal: 1920 } } }, $("#camNote"));
    if (!stream) return;
    $("#camGo").textContent = "Stop";
    $("#video").srcObject = stream; $("#video").hidden = false;
  };
  addEventListener("hashchange", () => { if (page() !== "check") ["mic", "cam"].forEach((k) => open[k] && close(k)); });

  // keyboard: code:label:width
  const ROWS = ["Escape:esc:1.5 F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12", "Backquote:` 1 2 3 4 5 6 7 8 9 0 Minus:- Equal:= Backspace:delete:1.6", "Tab:tab:1.6 Q W E R T Y U I O P BracketLeft:[ BracketRight:] Backslash:\\",
    "CapsLock:caps:1.9 A S D F G H J K L Semicolon:; Quote:' Enter:return:1.9", "ShiftLeft:shift:2.5 Z X C V B N M Comma:, Period:. Slash:/ ShiftRight:shift:2.5",
    "ControlLeft:control AltLeft:option MetaLeft:cmd:1.3 Space:space:5.4 MetaRight:cmd:1.3 AltRight:option ArrowLeft:← ArrowUp:↑ ArrowDown:↓ ArrowRight:→"];
  const board = $("#keys");
  board.innerHTML = ROWS.map((r) => `<div class="keyrow">${r.split(" ").map((k) => { const [code, label = code, w = 1] = k.split(":"); return `<span class="key" style="--w:${w}" data-key="${/^\d$/.test(code) ? "Digit" + code : /^[A-Z]$/.test(code) ? "Key" + code : code}">${esc(label)}</span>`; }).join("")}</div>`).join("");
  board.onkeydown = (e) => { e.preventDefault(); $(`[data-key="${e.code}"]`, board)?.classList.add("hit", "down"); const n = $$(".hit", board).length, all = $$(".key", board).length; $("#keyNote").textContent = n === all ? "Every key answered." : `${n} of ${all} keys. The top row may need fn held down.`; };
  board.onkeyup = (e) => $(`[data-key="${e.code}"]`, board)?.classList.remove("down");
  board.onblur = () => $$(".down", board).forEach((k) => k.classList.remove("down"));

  // trackpad
  const pad = $("#pad"), art = $("canvas", pad), pen = art.getContext("2d");
  $("#did").innerHTML = ["Draw", "Click", "Right-click", "Double-click", "Scroll"].map((n) => `<span class="tag none" data-did="${n}">${n}</span>`).join("");
  const did = (n) => ($(`[data-did="${n}"]`).className = "tag good");
  let from = null;
  pad.onpointermove = (e) => {
    const b = art.getBoundingClientRect(), to = [e.clientX - b.left, e.clientY - b.top];
    if (art.width !== Math.round(b.width)) { art.width = b.width; art.height = b.height; }
    if (from) { pen.strokeStyle = getComputedStyle($(".btn.hot")).backgroundColor; pen.lineWidth = 3; pen.lineCap = "round"; pen.beginPath(); pen.moveTo(...from); pen.lineTo(...to); pen.stroke(); did("Draw"); }
    from = to;
  };
  pad.onpointerleave = () => (from = null);
  pad.onclick = () => did("Click"); pad.ondblclick = () => did("Double-click");
  pad.oncontextmenu = (e) => { e.preventDefault(); did("Right-click"); };
  pad.addEventListener("wheel", (e) => { e.preventDefault(); did("Scroll"); }, { passive: false });
}
