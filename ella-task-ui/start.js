(function () {
  const setupStage = document.getElementById("setup-stage");
  const welcomeStage = document.getElementById("welcome-stage");
  const pidInput = document.getElementById("pid-input");
  const setBtn = document.getElementById("set-btn");
  const orderNote = document.getElementById("order-note");
  document.getElementById("ui-version").textContent = EllaCore.UI_VERSION;

  EllaCore.loadSchedule();

  async function submit() {
    const pid = pidInput.value;
    if (!pid || !pid.trim()) { pidInput.focus(); return; }
    setBtn.disabled = true;
    const session = await EllaCore.setParticipant(pid);
    setBtn.disabled = false;
    if (!session) { pidInput.focus(); return; }
    orderNote.textContent = `Participant ${session.pid} set · order: ` +
      session.order.map((t) => EllaCore.NAMES[t]).join(" → ");
    setupStage.classList.add("hidden");
    welcomeStage.classList.remove("hidden");
  }

  setBtn.onclick = submit;
  pidInput.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); });

  document.getElementById("go-practice").addEventListener("click", async (e) => {
    e.preventDefault();
    try { await EllaCore.dbPatch("practice/meta", { started_at: null }); }
    catch (_) { }
    window.location.href = "practice.html?s=" + Date.now();
  });

  document.getElementById("change-pid").onclick = () => {
    welcomeStage.classList.add("hidden");
    setupStage.classList.remove("hidden");
    pidInput.value = "";
    pidInput.focus();
  };
})();
