(function () {
  const cfg = window.ELLA_CFG;
  const UI_VERSION = "v2026-08-25.3";
  const PAGES = { practice: "practice.html",
                  task2: "task2.html", task3: "task3.html" };
  const NAMES = { practice: "Practice conversation",
                  task2: "Desert survival kit", task3: "Arctic survival kit" };
  const ALIVE_WINDOW_MS = 9000;

  let audioCtx = null;
  function ensureAudio() {
    try {
      if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      if (audioCtx && audioCtx.state === "suspended") audioCtx.resume();
    } catch (e) { }
  }
  document.addEventListener("click", ensureAudio, { capture: true });
  function playAlert() {
    if (!audioCtx || audioCtx.state !== "running") return;
    const t0 = audioCtx.currentTime;
    [0, 0.28, 0.56].forEach((off) => {
      const o = audioCtx.createOscillator();
      const g = audioCtx.createGain();
      o.type = "square";
      o.frequency.value = 880;
      g.gain.setValueAtTime(0.0001, t0 + off);
      g.gain.exponentialRampToValueAtTime(0.25, t0 + off + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + off + 0.22);
      o.connect(g).connect(audioCtx.destination);
      o.start(t0 + off);
      o.stop(t0 + off + 0.25);
    });
  }

  function dbUrl(path) {
    return path ? `${cfg.dbUrl}/${cfg.ns}/${path}.json` : `${cfg.dbUrl}/${cfg.ns}.json`;
  }
  async function dbWrite(method, path, value) {
    let r;
    try {
      r = await fetch(dbUrl(path), { method, body: JSON.stringify(value) });
    } catch (e) {
      alert(`Could not reach the study database (${method} ${path}): ${e}`);
      return false;
    }
    if (!r.ok) {
      alert(`Database write refused (${method} ${path}): HTTP ${r.status}`);
      return false;
    }
    return true;
  }
  const dbPut = (path, value) => dbWrite("PUT", path, value);
  const dbPatch = (path, value) => dbWrite("PATCH", path, value);
  async function dbGet(path) {
    const r = await fetch(dbUrl(path), { cache: "no-store" });
    return r.ok ? r.json() : null;
  }

  function dbListen(path, cb) {
    let doc = null;
    let es = null;
    let retry = 1000;

    async function poll() {
      try {
        const r = await fetch(dbUrl(path), { cache: "no-store" });
        if (r.ok) {
          const j = await r.json();
          if (j !== null) { doc = j; cb(doc); }
        }
      } catch (e) { }
    }
    setInterval(poll, 2500);
    poll();

    function apply(rel, data, merge) {
      const keys = rel.split("/").filter(Boolean);
      if (keys.length === 0) {
        if (merge && doc && typeof doc === "object" && data) {
          Object.assign(doc, data);
        } else {
          doc = data;
        }
        return;
      }
      if (doc === null || typeof doc !== "object") doc = {};
      let node = doc;
      for (let i = 0; i < keys.length - 1; i++) {
        if (typeof node[keys[i]] !== "object" || node[keys[i]] === null) node[keys[i]] = {};
        node = node[keys[i]];
      }
      const last = keys[keys.length - 1];
      if (merge && typeof node[last] === "object" && node[last] && data) {
        Object.assign(node[last], data);
      } else if (data === null) {
        delete node[last];
      } else {
        node[last] = data;
      }
    }

    function connect() {
      es = new EventSource(dbUrl(path));
      const handler = (merge) => (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (merge && msg.data && typeof msg.data === "object") {
            const base = msg.path.replace(/\/+$/, "");
            for (const [k, v] of Object.entries(msg.data)) {
              apply(base + "/" + k, v, false);
            }
          } else {
            apply(msg.path, msg.data, false);
          }
          cb(doc);
        } catch (e) { }
      };
      es.addEventListener("put", handler(false));
      es.addEventListener("patch", handler(true));
      es.onerror = () => {
        es.close();
        setTimeout(connect, retry);
        retry = Math.min(retry * 2, 10000);
      };
      es.onopen = () => { retry = 1000; };
    }
    connect();
  }

  let SCHEDULE = null;
  let SCHEDULE_ERR = null;
  async function loadSchedule() {
    if (SCHEDULE) return SCHEDULE;
    try {
      const r = await fetch("schedule.json", { cache: "no-store" });
      if (!r.ok) { SCHEDULE_ERR = `HTTP ${r.status}`; SCHEDULE = {}; }
      else { SCHEDULE = await r.json(); SCHEDULE_ERR = null; }
    } catch (e) { SCHEDULE_ERR = String(e); SCHEDULE = {}; }
    return SCHEDULE;
  }
  function nextTask(session, current) {
    if (!session || !Array.isArray(session.order)) return undefined;
    if (current === "practice") return session.order[0] || null;
    const i = session.order.indexOf(current);
    if (i < 0) return undefined;
    return session.order[i + 1] || null;
  }
  async function setParticipant(pid) {
    const sched = await loadSchedule();
    const key = String(pid).trim().replace(/^p/i, "").replace(/^0+(?=\d)/, "");
    const row = sched[key];
    if (!row) {
      if (SCHEDULE_ERR || !Object.keys(sched).length) {
        alert(`schedule.json could not be loaded from this web server ` +
              `(${SCHEDULE_ERR || "empty"}). Pull the latest UI repo and serve ` +
              `from its root (python3 -m http.server 8080 in the repo folder).`);
      } else {
        alert(`Participant "${pid}" is not in schedule.json (known ids: ` +
              `${Object.keys(sched).slice(0, 6).join(", ")}…). Regenerate it ` +
              `from docs/Human Study Schedule.xlsx with scripts/xlsx_to_schedule.py.`);
      }
      return false;
    }
    const ok = await dbPut("session", {
      pid: key, order: row.order, models: row.models || null,
      sequence: row.sequence || null, step: 0, set_at: { ".sv": "timestamp" },
      current: "practice",
    });
    if (!ok) return false;
    const el = document.getElementById("session-info");
    if (el) el.textContent = `Participant ${key} set · order: ` +
      row.order.map((t) => NAMES[t]).join(" → ");
    return { pid: key, order: row.order, models: row.models || null,
             sequence: row.sequence || null };
  }
  function stepLabel(session, task) {
    if (!session || !session.order) return "";
    if (task === "practice") return "Practice";
    const i = session.order.indexOf(task);
    if (i < 0) return "";
    return `Task ${i + 1} of 2`;
  }

  function taskDuration(task) {
    return (cfg.durations && cfg.durations[task]) || cfg.durationS || 300;
  }

  function buildPanel(root, opts) {
    const d = taskDuration(opts.task);
    const mmss = `${Math.floor(d / 60)}:${String(d % 60).padStart(2, "0")}`;
    root.innerHTML = `
      <div class="panel">
        <h1>${opts.title}</h1>
        <div class="instructions">${opts.instructionsHTML}</div>
        <button id="start-btn" class="start-btn" disabled>${opts.startLabel || "Start task"}</button>
        <div id="start-status" class="start-status">Waiting for the robot to be ready&hellip;</div>
        ${opts.task === "practice" ? "" : ('<button id="reset-btn" class="reset-btn" title="Researcher: reset timer">&#x27F3;</button>' + '<button id="proceed-btn" class="reset-btn proceed-btn" title="Researcher: finish this task now (user done early)">&#x23ED;</button>')}
        <div id="session-info" class="session-info"></div>
        <div class="ui-version">${UI_VERSION}</div>
      </div>
      <div id="countdown" class="countdown hidden">${mmss}</div>
      <div id="modal" class="modal hidden"><div id="modal-text" class="modal-text"></div></div>`;

    document.getElementById("start-btn").onclick = () => {
      const b = document.getElementById("start-btn");
      if (b.disabled) return;
      dbPatch(`${opts.task}/meta`, {
        started_at: { ".sv": "timestamp" },
        duration_s: taskDuration(opts.task),
      });
      dbPatch("session", { current: opts.task });
    };
    const resetBtn = document.getElementById("reset-btn");
    if (resetBtn) resetBtn.onclick = () => {
      if (!confirm("Reset the task timer?")) return;
      dbPatch(`${opts.task}/meta`, { started_at: null });
    };
    const proceedBtn = document.getElementById("proceed-btn");
    if (proceedBtn) proceedBtn.onclick = () => {
      if (!confirm("Finish this task now and proceed? (Use only if the "
                   + "participant has completed the task before time is up.)")) return;
      const durMs = taskDuration(opts.task) * 1000;
      dbPatch(`${opts.task}/meta`, { started_at: Date.now() - durMs - 120000 });
    };
  }

  function questionnaireHTML(opts, session) {
    const q = opts.questionnaires;
    if (!q) return opts.endOverlayHTML || "";
    const link = (href, label, sub) =>
      `<a class="quiz-link" target="_blank" rel="noopener" href="${href}">` +
      `${label}<small>${sub}</small></a>`;
    const i = session && Array.isArray(session.order)
      ? session.order.indexOf(opts.task) : -1;
    if (i === 0)
      return `<p>Please complete the post-task questionnaire:</p>` +
        link(q.first, "Post-task questionnaire", "first-task questionnaire");
    if (i === 1)
      return `<p>Please complete the post-task questionnaire:</p>` +
        link(q.second, "Post-task questionnaire", "second-task questionnaire");
    return `<p>Please complete the questionnaire that matches which task ` +
      `this was <b>for you</b>:</p>` +
      link(q.first, "If this was your FIRST task", "first-task questionnaire") +
      link(q.second, "If this was your SECOND task", "second-task questionnaire");
  }

  function showEndScreen(opts, session) {
    if (document.getElementById("end-screen")) return;
    const nxt = nextTask(session, opts.task);
    let nextHTML;
    if (nxt === undefined) {
      nextHTML = `<div class="end-note">No session set &mdash; set the participant on the start page.</div>`;
    } else if (nxt === null) {
      nextHTML = `<button id="next-btn" class="next-btn">New session (researcher)</button>`;
    } else {
      nextHTML = `<button id="next-btn" class="next-btn">Next task: ${NAMES[nxt]} (researcher)</button>`;
    }
    const title = opts.endTitle || (opts.task === "practice" ? "Practice complete" : "Task complete");
    const msg = opts.endMessage || (opts.task === "practice"
      ? "Thank you. Please wait for the researcher to continue."
      : "Thank you. Please complete the questionnaire for this task, then wait for the researcher to continue.");
    const screen = document.createElement("div");
    screen.id = "end-screen";
    screen.className = "end-screen";
    screen.innerHTML = `
      <div class="end-card">
        <h2>${title}</h2>
        <p>${msg}</p>
        ${questionnaireHTML(opts, session)}
        <div class="end-researcher">${nextHTML}</div>
      </div>`;
    document.body.appendChild(screen);
    const btn = document.getElementById("next-btn");
    if (btn) {
      btn.onclick = async () => {
        if (nxt === null) {
          await dbPatch("session", { current: "done", step: 3 });
          window.location.href = `start.html?s=${Date.now()}`;
          return;
        }
        const step = session.order.indexOf(nxt) + 1;
        await dbPatch("session", { step, current: "waiting:" + nxt });
        await dbPatch(`${nxt}/meta`, { started_at: null });
        window.location.href = `${PAGES[nxt]}?s=${Date.now()}`;
      };
    }
  }

  function makeTimer(opts, state) {
    let announced = { t180: false, t90: false, t0: false };
    let lastStartedAt = null;
    let modalTimeout = null;

    function showModal(text, persistent) {
      const modal = document.getElementById("modal");
      document.getElementById("modal-text").textContent = text;
      modal.classList.remove("hidden");
      playAlert();
      clearTimeout(modalTimeout);
      if (!persistent) {
        modal.onclick = () => modal.classList.add("hidden");
        modalTimeout = setTimeout(() => modal.classList.add("hidden"), 8000);
      } else {
        modal.onclick = null;
      }
    }

    function endNow(silent) {
      if (!silent && opts.endModal !== false) {
        showModal(opts.endText || "Time is up. Please stop here.",
                  opts.endModalPersistent !== false);
      }
      showEndScreen(opts, state.session);
      if (opts.onTimeUp) opts.onTimeUp();
    }

    function tick(meta) {
      const startBtn = document.getElementById("start-btn");
      const status = document.getElementById("start-status");
      const countdown = document.getElementById("countdown");
      const startedAt = meta && meta.started_at;

      if (!startedAt) {
        startBtn.classList.remove("hidden");
        countdown.classList.add("hidden");
        document.getElementById("modal").classList.add("hidden");
        const es = document.getElementById("end-screen");
        if (es) { es.remove(); if (opts.onReset) opts.onReset(); }
        const enable = state.alive();
        startBtn.disabled = !enable;
        status.textContent = enable
          ? "Ready."
          : "Waiting for the robot to be ready…";
        status.classList.toggle("ready", enable);
        announced = { t180: false, t90: false, t0: false };
        lastStartedAt = null;
        return;
      }
      startBtn.classList.add("hidden");
      status.textContent = "";

      const durationMs = ((meta.duration_s || taskDuration(opts.task)) * 1000);
      const remaining = durationMs - (Date.now() - startedAt);

      if (lastStartedAt !== startedAt) {
        lastStartedAt = startedAt;
        announced = {
          t180: remaining < 178000,
          t90: remaining < 88000,
          t0: remaining < -2000,
        };
        if (announced.t0) endNow(true);
        else if (opts.onStarted) opts.onStarted();
      }

      if (remaining <= 180000 && opts.showCountdown !== false) {
        countdown.classList.remove("hidden");
        const r = Math.max(0, Math.ceil(remaining / 1000));
        countdown.textContent = `${Math.floor(r / 60)}:${String(r % 60).padStart(2, "0")}`;
      } else {
        countdown.classList.add("hidden");
      }

      if (remaining <= 0 && !announced.t0) {
        announced.t0 = true;
        endNow(false);
      } else if (opts.announcements === false) {
      } else if (remaining <= 90000 && remaining > 0 && !announced.t90) {
        announced.t90 = true;
        showModal("Only 90 seconds left. Hurry up!", false);
      } else if (remaining <= 180000 && remaining > 90000 && !announced.t180) {
        announced.t180 = true;
        showModal(opts.announcement3min, false);
      }
    }
    return { tick };
  }

  window.EllaCore = {
    dbPut, dbPatch, dbGet, dbListen, loadSchedule, nextTask, setParticipant,
    PAGES, NAMES, UI_VERSION,
    boot(opts) {
      const state = {
        session: null,
        seq: undefined, seqInit: false, seqChangedAt: 0, aliveEver: false,
        bootAt: Date.now(),
        alive() { return (Date.now() - this.seqChangedAt) < ALIVE_WINDOW_MS; },
      };
      buildPanel(document.getElementById("side"), opts);
      const timer = makeTimer(opts, state);
      let latest = null;
      loadSchedule();
      dbListen("session", (s) => {
        state.session = s || null;
        const el = document.getElementById("session-info");
        if (el) el.textContent = s && s.pid
          ? `Participant ${s.pid} · ${stepLabel(s, opts.task)}` : "No participant set";
      });
      dbListen(opts.task, (doc) => {
        const meta = (doc && doc.meta) || {};
        if (!state.seqInit) {
          state.seqInit = true;
          state.seq = meta.alive_seq;
        } else if (meta.alive_seq !== state.seq) {
          state.seq = meta.alive_seq;
          state.seqChangedAt = Date.now();
          if (meta.alive_seq !== undefined) state.aliveEver = true;
        }
        if (!state.aliveEver && !meta.started_at) return;
        latest = doc || {};
        if (opts.onDoc) opts.onDoc(latest);
      });
      setInterval(() => timer.tick(latest && latest.meta), 250);
    },
  };
})();
