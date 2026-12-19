(function () {
  const ITEMS = {
    flashlight: "Flashlight (4-battery size)",
    jackknife: "Jackknife",
    air_map: "Sectional air map of the area",
    raincoat: "Plastic raincoat (large size)",
    compass: "Magnetic compass",
    first_aid: "Compress kit with gauze (first-aid)",
    pistol: ".45 caliber pistol (loaded)",
    parachute: "Parachute (red and white)",
    salt_tablets: "Bottle of salt tablets (1000 tablets)",
    water: "1 quart of water per person",
    animals_book: "Book: 'Edible Animals of the Desert'",
    sunglasses: "Sunglasses (one pair per person)",
    vodka: "2 quarts of 180-proof vodka",
    overcoat: "1 overcoat per person",
    cosmetic_mirror: "Cosmetic mirror",
  };
  const ALL_IDS = Object.keys(ITEMS);
  const KIT_SIZE = 8;

  const INSTRUCTIONS = `
    <p>Your vehicle broke down in a <b>remote desert</b>. No phone service; it
    is very hot by day and cold at night, with little shade. A maintained road
    is ~15–20&nbsp;km away — staying near the vehicle or walking out are both
    options to weigh.</p>
    <p>Only <b>8 of the 15 items</b> fit in the backpack.</p>
    <p><b>Work with Ella:</b> talk through trade-offs and question each
    other's choices. <b>The items under &ldquo;Available items&rdquo; are
    draggable</b> &mdash; <b>drag the ones you choose into the Backpack</b>
    (together with Ella, who can also move items), and <b>arrange them in
    order: top = #1, most important</b>. Keep going until you are told the
    task is over.</p>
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
    EllaCore.dbPut("task2/board", {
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
    task: "task2",
    title: "Desert Survival Kit",
    instructionsHTML: INSTRUCTIONS,
    announcement3min: "You notice smoke coming from the vehicle, and it appears that the vehicle may explode in 3 minutes. Hurry up!",
    onDoc,
    endModalPersistent: false,
    questionnaires: QUESTIONNAIRES,
    onStarted() { sortables.forEach((s) => s.option("disabled", false)); },
    onTimeUp() { sortables.forEach((s) => s.option("disabled", true)); },
    onReset() { sortables.forEach((s) => s.option("disabled", true)); },
  });
})();
