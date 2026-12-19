(function () {
  const C = window.EllaCore;
  const docs = { session: null, practice: null, task2: null, task3: null };
  const seqs = {};
  const ITEMS = {
    task2: { flashlight: "Flashlight", jackknife: "Jackknife", air_map: "Air map",
      raincoat: "Raincoat", compass: "Compass", first_aid: "First-aid kit",
      pistol: "Pistol", parachute: "Parachute", salt_tablets: "Salt tablets",
      water: "Water", animals_book: "Animals book", sunglasses: "Sunglasses",
      vodka: "Vodka", overcoat: "Overcoat", cosmetic_mirror: "Cosmetic mirror" },
    task3: { compass: "Compass", food_bars: "Food bars", shelter_tarp: "Shelter tarp",
      sat_messenger: "Satellite messenger", flashlight: "Flashlight", cord: "Utility cord",
      matches: "Matches", water_bottle: "Water bottle", whistle: "Whistle",
      cooking_pot: "Cooking pot", first_aid: "First-aid kit", sleeping_bag: "Sleeping bag",
      signal_panel: "Signal panel", camp_stove: "Camp stove", area_map: "Area map" },
  };
  const MODEL_LAUNCH = { Baseline: "condition:=baseline",
                         Ours: "condition:=pace_matching" };
  const TASK_LAUNCH = { task2: "desert_task.launch.py", task3: "arctic_task.launch.py" };

  function listen(page) {
    C.dbListen(page, (d) => {
      docs[page] = d || {};
      const seq = d && d.meta && d.meta.alive_seq;
      const s = seqs[page] || (seqs[page] = { seq: undefined, at: 0, init: false });
      if (!s.init) { s.init = true; s.seq = seq; }
      else if (seq !== s.seq) { s.seq = seq; s.at = Date.now(); }
    });
  }
  ["session", "practice", "task2", "task3"].forEach(listen);

  const mmss = (ms) => { const r = Math.max(0, Math.ceil(ms / 1000));
    return `${Math.floor(r / 60)}:${String(r % 60).padStart(2, "0")}`; };
  const hhmm = (t) => new Date(t).toLocaleTimeString();

  function pageCard(page, session) {
    const d = docs[page] || {};
    const meta = d.meta || {};
    const s = seqs[page] || {};
    const alive = s.at && (Date.now() - s.at) < 9000;
    const started = meta.started_at;
    const dur = (meta.duration_s || ((window.ELLA_CFG.durations || {})[page]) || 300) * 1000;
    let phase, big = "";
    if (!started) { phase = alive ? ["on", "launched · not started"] : ["off", "no launch"]; big = "&mdash;"; }
    else {
      const rem = dur - (Date.now() - started);
      if (rem > 0) { phase = ["run", "RUNNING"]; big = mmss(rem) + " left"; }
      else { phase = ["on", "finished"]; big = "done"; }
    }
    let order = "";
    if (session && session.order) {
      const i = page === "practice" ? -1 : session.order.indexOf(page);
      if (page === "practice") order = "step 0";
      else if (i >= 0) order = `step ${i + 1}` + (session.models ? ` · ${session.models[i]}` : "");
    }
    const isCurrent = session && (session.current === page || session.current === "waiting:" + page);
    let board = "";
    if (ITEMS[page]) {
      const kit = ((d.board || {}).kit || []).filter((k) => ITEMS[page][k]);
      board = `<div class="kv"><b>Backpack</b> ${kit.length}/8${(d.board || {}).by ? ` · last change by ${(d.board || {}).by}` : ""}</div>` +
        (kit.length ? `<ol>${kit.map((k) => `<li>${ITEMS[page][k]}</li>`).join("")}</ol>` : "");
    }
    const hb = s.at ? `${Math.round((Date.now() - s.at) / 1000)} s ago` : "never";
    return `<div class="card ${isCurrent ? "current" : ""}">
      <h2>${C.NAMES[page] || page} <span class="pill ${phase[0]}">${phase[1]}</span>
        ${order ? `<span class="pill">${order}</span>` : ""}</h2>
      <div class="big">${big}</div>
      <div class="kv"><b>Bridge heartbeat:</b> ${alive ? "alive" : "dead"} (${hb})<br>
        <b>Started:</b> ${started ? hhmm(started) : "&mdash;"} &nbsp; <b>Duration:</b> ${Math.round(dur / 1000)} s</div>
      ${board}
    </div>`;
  }

  function sessionCard() {
    const s = docs.session;
    if (!s || !s.pid) return `<div class="card"><h2>Session</h2>
      <div class="kv">No participant set. Open start.html and enter the participant ID.</div></div>`;
    const steps = ["practice", ...(s.order || [])];
    const cur = (s.current || "").replace("waiting:", "");
    const list = steps.map((t, i) => {
      const model = i > 0 && s.models ? ` (${s.models[i - 1]})` : "";
      const mark = t === cur ? " &#x25C0; current" : "";
      return `<li>${C.NAMES[t] || t}${model}${mark}</li>`;
    }).join("");
    let next = "";
    const waiting = (s.current || "").startsWith("waiting:");
    const idx = steps.indexOf(cur);
    const upcoming = waiting ? cur : steps[idx + 1];
    if (s.current === "done") next = "Session finished &mdash; start a new one from the practice page.";
    else if (upcoming) {
      const mi = (s.order || []).indexOf(upcoming);
      const model = mi >= 0 && s.models ? s.models[mi] : null;
      next = `<b>${waiting ? "Now launch" : "Up next"}:</b> ${C.NAMES[upcoming]}` +
        (model ? ` &mdash; ${model}: ${TASK_LAUNCH[upcoming] || ""} ${MODEL_LAUNCH[model] || model}` : "") +
        (upcoming === "practice" ? " &mdash; pace_matching.launch.py condition:=baseline" : "");
    }
    return `<div class="card"><h2>Session <span class="pill on">Participant ${s.pid}</span>
        ${s.sequence ? `<span class="pill">sequence ${s.sequence}</span>` : ""}</h2>
      <div class="kv"><b>Order</b></div><ol>${list}</ol>
      ${next ? `<div class="next">${next}</div>` : ""}</div>`;
  }

  function render() {
    document.getElementById("clock").textContent = new Date().toLocaleTimeString();
    const s = docs.session;
    const pages = ["practice", ...((s && s.order) || ["task2", "task3"])];
    document.getElementById("cards").innerHTML =
      sessionCard() + pages.map((p) => pageCard(p, s)).join("");
  }
  setInterval(render, 1000);
  render();
})();
