(function () {
  const INSTRUCTIONS = `
    <p>Before we begin the actual tasks, you can have a <b>1.5 min practice
    conversation</b> with Ella to become familiar with how to interact with
    her.</p>
    <p>There are <b>no right or wrong ways</b> to talk to Ella. Please talk
    to her naturally, as you would normally talk to a conversational
    partner.</p>
    <p><b>Feel free to interrupt Ella</b> if you want. Sometimes Ella
    can&rsquo;t hear you well, so you may want to increase your volume and
    continue talking to interrupt her. It may or may not yield.</p>
    <p>If you are ready, press the <b>&ldquo;Start conversation&rdquo;</b>
    button. The conversation will automatically end after 1.5 min.</p>`;

  const stageText = document.getElementById("stage-text");
  const stageEmoji = document.getElementById("stage-emoji");
  let latestMeta = null;

  function render() {
    const meta = latestMeta || {};
    const startedAt = meta.started_at;
    if (!startedAt) {
      stageEmoji.innerHTML = "&#x1F399;&#xFE0F;";
      stageText.textContent = "Read the instructions on the left, then " +
        "press “Start conversation” when you are ready.";
      return;
    }
    const durationMs = (meta.duration_s || 90) * 1000;
    if (Date.now() - startedAt < durationMs) {
      stageEmoji.innerHTML = "&#x1F4AC;";
      stageText.textContent = "You are talking with Ella. " +
        "The conversation ends automatically.";
    } else {
      stageEmoji.innerHTML = "&#x2705;";
      stageText.textContent = "Practice complete - thank you! " +
        "Please wait for the researcher.";
    }
  }
  setInterval(render, 500);

  EllaCore.boot({
    task: "practice",
    title: "Practice Conversation",
    instructionsHTML: INSTRUCTIONS,
    startLabel: "Start conversation",
    announcements: false,
    endModal: false,
    showCountdown: false,
    endTitle: "Practice complete",
    endMessage: "Thank you. Please wait for the researcher to continue.",
    onDoc(doc) { latestMeta = (doc && doc.meta) || {}; render(); },
  });
})();
