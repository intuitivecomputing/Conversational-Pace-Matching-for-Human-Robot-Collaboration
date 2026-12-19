(function () {
  const ITEMS = {
    compass: "Magnetic compass",
    food_bars: "High-calorie food bars",
    shelter_tarp: "Emergency shelter tarp",
    sat_messenger: "Emergency satellite messenger",
    flashlight: "Flashlight (with spare batteries)",
    cord: "15-meter utility cord",
    matches: "Waterproof matches",
    water_bottle: "Insulated water bottle",
    whistle: "Emergency whistle",
    cooking_pot: "Metal cooking pot",
    first_aid: "First-aid kit with gauze",
    sleeping_bag: "Insulated sleeping bag",
    signal_panel: "Orange signal panel",
    camp_stove: "Compact camp stove",
    area_map: "Sectional map of the area",
  };
  const ALL_IDS = Object.keys(ITEMS);
  const KIT_SIZE = 8;

  const INSTRUCTIONS = `
    <p>Your snowmobile broke down in the <b>Arctic</b>, about 25&nbsp;km from a
    staffed research station. No reliable phone service; it is late afternoon,
    already below freezing, with strong wind and heavy snow expected overnight
    and worsening visibility. You wear winter clothing but are not equipped
    for several days outdoors. Staying near the snowmobile or heading for the
    station are both options to weigh — and the weather may shift an item's
    value over time.</p>
    <p>Only <b>8 of the 15 items</b> fit in the backpack.</p>
    <p><b>Work with Ella:</b> talk through trade-offs and question each
    other's choices. <b>The items under &ldquo;Available items&rdquo; are
    draggable</b> &mdash; <b>drag the ones you choose into the Backpack</b>
    (together with Ella, who can also move items), and <b>arrange them in
    order: top = #1, most important</b>. Keep going until you are told the
    task is over. Ella is familiar with the task context, so you can start
    the discussion right away.</p>
    <p><b>Your goal:</b> by the end, agree on a final kit:</p>
    <ul>
      <li>Select <b>8 of the 15</b> items together</li>
      <li>Rank them <b>#1 (most important) to #8 (least)</b></li>
      <li>Talk through disagreements until you both agree</li>
    </ul>`;

  const kitEl = document.getElementById("kit");
  const benchEl = document.getElementById("bench");
  let dragging = false;
  let pendingDoc = null;
  let lastRendered = "";
  let localWriteUntil = 0;
  let lastBoardVersion = 0;

  function cardHTML(id, rank) {
    return `<div class="item" data-id="${id}">
      <span class="rank">${rank ? "#" + rank : ""}</span>
      <span>${ITEMS[id]}</span><span class="badge">Ella</span></div>`;
  }

  function render(board) {
    const kit = (board.kit || []).filter((id) => ITEMS[id]);
    const bench = (board.bench || ALL_IDS.filter((i) => !kit.includes(i)))
      .filter((id) => ITEMS[id]);
    const sig = JSON.stringify([kit, bench]);
    if (sig === lastRendered) return;
    lastRendered = sig;
    kitEl.innerHTML = kit.map((id, i) => cardHTML(id, i + 1)).join("");
    benchEl.innerHTML = bench.map((id) => cardHTML(id, 0)).join("");
  }

  function highlightEllaBoard(ids) {
    document.querySelectorAll(".item.ella-moved, .item.ella-suggest")
      .forEach((el) => el.classList.remove("ella-moved", "ella-suggest"));
    (ids || []).forEach((id) => {
      const el = document.querySelector('.item[data-id="' + id + '"]');
      if (!el) return;
      if (el.parentElement.id !== "kit") return;
      el.classList.add("ella-moved");
      setTimeout(() => el.classList.remove("ella-moved"), 4000);
    });
  }

  function pushState() {
    const kit = [...kitEl.children].map((el) => el.dataset.id);
    const bench = [...benchEl.children].map((el) => el.dataset.id);
    lastRendered = JSON.stringify([kit, bench]);
    localWriteUntil = Date.now() + 1500;
    kitEl.querySelectorAll(".item .rank").forEach((el, i) => { el.textContent = "#" + (i + 1); });
    benchEl.querySelectorAll(".item .rank").forEach((el) => { el.textContent = ""; });
    EllaCore.dbPut("task3/board", {
      kit, bench, by: "user", at: { ".sv": "timestamp" },
    });
  }

  const common = {
    group: { name: "items" },
    animation: 150,
    disabled: true,
    onStart() { dragging = true; },
    onEnd() {
      dragging = false;
      pushState();
      if (pendingDoc) { const d = pendingDoc; pendingDoc = null; onDoc(d); }
    },
  };
  const sortables = [
    new Sortable(kitEl, { ...common,
      group: { name: "items", put: () => kitEl.children.length < KIT_SIZE } }),
    new Sortable(benchEl, common),
  ];

  function onDoc(doc) {
    if (dragging || Date.now() < localWriteUntil) { pendingDoc = doc; return; }
    const board = (doc && doc.board) || {};
    const version = typeof board.at === "number" ? board.at : 0;
    if (version < lastBoardVersion) return;
    const isNew = version > lastBoardVersion;
    lastBoardVersion = version;
    render(board);
    if (board.by === "ella" && isNew) highlightEllaBoard(board.highlight);
  }

  const QUESTIONNAIRES = {
    first: "#post-task-questionnaire",
    second: "#post-task-questionnaire",
  };

  EllaCore.boot({
    task: "task3",
    title: "Arctic Survival Kit",
    instructionsHTML: INSTRUCTIONS,
    announcement3min: "The wind is rising sharply — a whiteout will hit in about 3 minutes. Hurry up!",
    onDoc,
    endModalPersistent: false,
    questionnaires: QUESTIONNAIRES,
    onStarted() { sortables.forEach((s) => s.option("disabled", false)); },
    onTimeUp() { sortables.forEach((s) => s.option("disabled", true)); },
    onReset() { sortables.forEach((s) => s.option("disabled", true)); },
  });
})();
