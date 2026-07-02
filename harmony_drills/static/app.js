const state = {
  bootstrap: null,
  session: null,
  exercise: null,
  paused: false,
  submitting: false,
  audio: {},
};

const settingsView = document.getElementById("settings-view");
const gameView = document.getElementById("game-view");
const summaryView = document.getElementById("summary-view");

async function request(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.error || "Request failed.");
  }
  return payload;
}

function showView(name) {
  settingsView.classList.toggle("hidden", name !== "settings");
  gameView.classList.toggle("hidden", name !== "game");
  summaryView.classList.toggle("hidden", name !== "summary");
}

function renderSettings() {
  const defaults = state.bootstrap.defaults;
  const statsTable = renderStatsTable(state.bootstrap.aggregateStats);
  settingsView.innerHTML = `
    <p class="eyebrow">Harmony Drills</p>
    <h1 class="title">Hear the key. Hear the harmony. Answer in numbers.</h1>
    <p class="subtitle">
      Each practice session stays in one key. Each drill begins from that tonal center and
      runs continuously with immediate retries.
    </p>
    <form id="settings-form">
      <div class="settings-grid">
        <label class="field">
          <span>Practice Key</span>
          <select name="keyChoice">
            ${state.bootstrap.keys
              .map(
                (key) =>
                  `<option value="${key}" ${key === defaults.keyChoice ? "selected" : ""}>${
                    key === "random" ? "Random" : key
                  }</option>`
              )
              .join("")}
          </select>
        </label>
        <label class="field">
          <span>Drill Count</span>
          <input type="number" min="1" max="200" name="exerciseCount" value="${defaults.exerciseCount}" />
        </label>
        <label class="field">
          <span>Sequence Length</span>
          <input type="number" min="1" max="8" name="sequenceLength" value="${defaults.sequenceLength}" />
        </label>
        <div class="field">
          <span>Chord Vocabulary</span>
          <div class="toggle-row">
            <label class="toggle-chip">
              <input type="checkbox" name="includeSevenths" ${defaults.includeSevenths ? "checked" : ""} />
              <span>Mix in diatonic 7ths</span>
            </label>
          </div>
        </div>
      </div>
      <fieldset class="checkbox-field">
        <legend>Allowed Degrees</legend>
        <div class="degree-grid">
          ${[1, 2, 3, 4, 5, 6, 7]
            .map(
              (degree) => `
              <label class="degree-chip">
                <input type="checkbox" name="allowedDegrees" value="${degree}" ${
                  defaults.allowedDegrees.includes(degree) ? "checked" : ""
                } />
                <span>${degree}</span>
              </label>
            `
            )
            .join("")}
        </div>
      </fieldset>
      <div class="actions">
        <button type="submit" class="primary">Start Practice</button>
      </div>
      ${statsTable}
      <div id="settings-error"></div>
    </form>
  `;

  document.getElementById("settings-form").addEventListener("submit", startSession);
}

function renderStatsTable(stats) {
  if (!stats.length) {
    return `<div class="status-strip"><span>No recorded answers yet.</span></div>`;
  }
  return `
    <table class="table">
      <thead>
        <tr>
          <th>Degree</th>
          <th>Attempts</th>
          <th>Correct</th>
          <th>Accuracy</th>
        </tr>
      </thead>
      <tbody>
        ${stats
          .map(
            (row) => `
            <tr>
              <td>${row.degree}</td>
              <td>${row.attempts}</td>
              <td>${row.correct}</td>
              <td>${row.accuracy}%</td>
            </tr>
          `
          )
          .join("")}
      </tbody>
    </table>
  `;
}

async function startSession(event) {
  event.preventDefault();
  const formElement = event.currentTarget;
  const submitButton = formElement.querySelector('button[type="submit"]');
  const form = new FormData(event.currentTarget);
  const allowedDegrees = form.getAll("allowedDegrees").map((value) => Number(value));
  const payload = {
    keyChoice: form.get("keyChoice"),
    exerciseCount: Number(form.get("exerciseCount")),
    sequenceLength: Number(form.get("sequenceLength")),
    includeSevenths: form.get("includeSevenths") === "on",
    allowedDegrees,
  };
  try {
    if (submitButton) {
      submitButton.disabled = true;
      submitButton.textContent = "Rendering Practice...";
    }
    const result = await request("/api/sessions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.session = result.session;
    state.exercise = result.exercise;
    state.paused = false;
    showView("game");
    renderGame();
    loadExerciseAudio(state.exercise);
    playAudio("full");
  } catch (error) {
    document.getElementById("settings-error").innerHTML = `<div class="error-banner">${error.message}</div>`;
    if (submitButton) {
      submitButton.disabled = false;
      submitButton.textContent = "Start Practice";
    }
  }
}

function renderGame() {
  const current = state.session.currentExerciseIndex + 1;
  gameView.innerHTML = `
    <div class="topbar">
      <div>
        <p class="eyebrow">Practice Session</p>
        <h2 class="title">${state.session.keyName}</h2>
        <div class="session-meta">
          <span>Drill ${current} / ${state.session.exerciseCount}</span>
          <span>Sequence length ${state.exercise.sequenceLength}</span>
          <span>${state.session.includeSevenths ? "Triads + diatonic 7ths" : "Triads only"}</span>
        </div>
      </div>
      <div class="topbar-actions">
        <button class="secondary" id="context-button">Replay Scale</button>
        <button class="secondary" id="tonic-button">Replay Tonic</button>
        <button class="secondary" id="sequence-button">Replay Sequence</button>
        <button class="ghost" id="full-button">Replay Full</button>
        <button class="ghost" id="pause-button">${state.paused ? "Resume" : "Pause"}</button>
        <button class="ghost" id="finish-button">End Practice</button>
      </div>
    </div>
    <div class="prompt-shell">
      <div class="answers" id="answer-row"></div>
      <div class="legend">
        <span><span class="keycap">1-7</span> answer</span>
        <span><span class="keycap">C</span> scale</span>
        <span><span class="keycap">T</span> tonic</span>
        <span><span class="keycap">R</span> sequence</span>
        <span><span class="keycap">Space</span> full</span>
      </div>
      <div id="game-error"></div>
    </div>
  `;

  document.getElementById("context-button").addEventListener("click", () => playAudio("context"));
  document.getElementById("tonic-button").addEventListener("click", () => playAudio("tonic"));
  document.getElementById("sequence-button").addEventListener("click", () => playAudio("sequence"));
  document.getElementById("full-button").addEventListener("click", () => playAudio("full"));
  document.getElementById("pause-button").addEventListener("click", togglePause);
  document.getElementById("finish-button").addEventListener("click", finishSession);
  renderAnswerInputs();
}

function renderAnswerInputs() {
  const row = document.getElementById("answer-row");
  row.innerHTML = "";
  for (let index = 0; index < state.exercise.sequenceLength; index += 1) {
    const input = document.createElement("input");
    input.className = "answer-box";
    input.dataset.index = String(index);
    input.inputMode = "numeric";
    input.maxLength = 1;
    input.autocomplete = "off";
    input.addEventListener("input", onAnswerInput);
    input.addEventListener("keydown", onAnswerKeyDown);
    row.appendChild(input);
  }
  const first = row.querySelector("input");
  if (first) {
    first.focus();
  }
}

function collectAnswers() {
  return Array.from(document.querySelectorAll(".answer-box")).map((input) => input.value.trim());
}

function focusInput(index) {
  const input = document.querySelector(`.answer-box[data-index="${index}"]`);
  if (input) {
    input.focus();
    input.select();
  }
}

function onAnswerInput(event) {
  const input = event.currentTarget;
  input.value = input.value.replace(/[^1-7]/g, "").slice(0, 1);
  if (!input.value) {
    return;
  }
  input.classList.add("pending");
  const index = Number(input.dataset.index);
  if (index < state.exercise.sequenceLength - 1) {
    focusInput(index + 1);
  }
  maybeSubmit();
}

function onAnswerKeyDown(event) {
  const index = Number(event.currentTarget.dataset.index);
  if (event.key === "ArrowLeft") {
    event.preventDefault();
    focusInput(Math.max(0, index - 1));
    return;
  }
  if (event.key === "ArrowRight") {
    event.preventDefault();
    focusInput(Math.min(state.exercise.sequenceLength - 1, index + 1));
    return;
  }
  if (event.key === "Backspace" && !event.currentTarget.value && index > 0) {
    focusInput(index - 1);
    return;
  }
  if (event.key === "Enter") {
    event.preventDefault();
    maybeSubmit(true);
  }
}

function maybeSubmit(force = false) {
  if (state.submitting) {
    return;
  }
  const answers = collectAnswers();
  if (!force && answers.some((value) => !value)) {
    return;
  }
  if (answers.some((value) => !value)) {
    return;
  }
  submitAnswers(answers);
}

async function submitAnswers(answers) {
  state.submitting = true;
  try {
    const result = await request("/api/submit", {
      method: "POST",
      body: JSON.stringify({ answers }),
    });
    await applyFeedback(result.correctMask, result.status);
    if (result.status === "correct") {
      state.session = result.session;
      state.exercise = result.exercise;
      renderGame();
      loadExerciseAudio(state.exercise);
      if (!state.paused) {
        playAudio("sequence");
      }
    } else if (result.status === "incorrect") {
      if (!state.paused) {
        playAudio("sequence");
      }
    } else if (result.status === "completed") {
      stopAudio();
      state.session = null;
      state.exercise = null;
      state.bootstrap.aggregateStats = result.aggregateStats;
      renderSummary(result.summary, result.aggregateStats);
      showView("summary");
    }
  } catch (error) {
    document.getElementById("game-error").innerHTML = `<div class="error-banner">${error.message}</div>`;
  } finally {
    state.submitting = false;
  }
}

function applyFeedback(correctMask, status) {
  const inputs = Array.from(document.querySelectorAll(".answer-box"));
  inputs.forEach((input, index) => {
    input.classList.remove("pending");
    input.classList.toggle("correct", correctMask[index]);
    input.classList.toggle("incorrect", !correctMask[index]);
  });

  return new Promise((resolve) => {
    setTimeout(() => {
      if (status === "incorrect") {
        let firstWrong = null;
        inputs.forEach((input, index) => {
          if (!correctMask[index]) {
            input.value = "";
            input.classList.remove("incorrect");
            if (firstWrong === null) {
              firstWrong = index;
            }
          }
        });
        if (firstWrong !== null) {
          focusInput(firstWrong);
        }
      }
      resolve();
    }, status === "incorrect" ? 650 : 380);
  });
}

function loadExerciseAudio(exercise) {
  stopAudio();
  state.audio = {
    context: new Audio(exercise.audio.context),
    tonic: new Audio(exercise.audio.tonic),
    sequence: new Audio(exercise.audio.sequence),
    full: new Audio(exercise.audio.full),
  };
}

function stopAudio() {
  Object.values(state.audio).forEach((audio) => {
    audio.pause();
    audio.currentTime = 0;
  });
}

function playAudio(kind) {
  if (!state.audio[kind]) {
    return;
  }
  stopAudio();
  state.audio[kind].play().catch(() => {});
}

function togglePause() {
  state.paused = !state.paused;
  stopAudio();
  const pauseButton = document.getElementById("pause-button");
  if (pauseButton) {
    pauseButton.textContent = state.paused ? "Resume" : "Pause";
  }
}

async function finishSession() {
  try {
    stopAudio();
    const result = await request("/api/finish", {
      method: "POST",
      body: JSON.stringify({}),
    });
    state.session = null;
    state.exercise = null;
    state.bootstrap.aggregateStats = result.aggregateStats;
    renderSummary(result.summary, result.aggregateStats);
    showView("summary");
  } catch (error) {
    document.getElementById("game-error").innerHTML = `<div class="error-banner">${error.message}</div>`;
  }
}

function renderSummary(summary, aggregateStats) {
  summaryView.innerHTML = `
    <p class="eyebrow">Practice Summary</p>
    <h2 class="title">${summary.keyName}</h2>
    <p class="subtitle">
      ${summary.status === "completed" ? "Practice complete." : "Practice ended early."}
    </p>
    <div class="summary-grid">
      <div class="stat-card">
        <span class="stat-label">Solved Drills</span>
        <span class="stat-value">${summary.solvedExercises} / ${summary.exerciseCount}</span>
      </div>
      <div class="stat-card">
        <span class="stat-label">Chord Accuracy</span>
        <span class="stat-value">${summary.chordAccuracy}%</span>
      </div>
      <div class="stat-card">
        <span class="stat-label">Attempts</span>
        <span class="stat-value">${summary.attemptCount}</span>
      </div>
    </div>
    <div class="actions">
      <button class="primary" id="new-session-button">New Practice</button>
    </div>
    <h3 class="eyebrow">By Degree</h3>
    ${renderStatsTable(aggregateStats)}
  `;
  document.getElementById("new-session-button").addEventListener("click", () => {
    renderSettings();
    showView("settings");
  });
}

document.addEventListener("keydown", (event) => {
  if (gameView.classList.contains("hidden")) {
    return;
  }
  if (event.key === "c" || event.key === "C") {
    playAudio("context");
  } else if (event.key === "t" || event.key === "T") {
    playAudio("tonic");
  } else if (event.key === "r" || event.key === "R") {
    playAudio("sequence");
  } else if (event.key === " ") {
    event.preventDefault();
    playAudio("full");
  }
});

async function init() {
  try {
    state.bootstrap = await request("/api/bootstrap");
    renderSettings();
    showView("settings");
  } catch (error) {
    settingsView.innerHTML = `<div class="error-banner">${error.message}</div>`;
  }
}

init();
