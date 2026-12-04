const $ = (id) => document.getElementById(id);
let currentJinSessionId = null;
let currentJinJobId = null;
let persona = new URLSearchParams(location.search).get("persona") === "yeshua" ? "yeshua" : "jin";
let personaLabel;
let ready = false;

const fallbackLanguages = [
  ["auto", "Auto detect"],
  ["nb", "Norwegian Bokmal"],
  ["fa", "Persian / Farsi"],
  ["es", "Spanish"],
  ["en", "English"],
  ["zh", "Chinese"],
  ["ar", "Arabic"],
  ["he", "Hebrew"],
  ["grc", "Koine Greek"],
];

async function api(path, options = {}) {
  if (window.jinNativeApi) return window.jinNativeApi(path, options);
  let response;
  try {
    response = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch (error) {
    throw new Error("Could not reach the local phone app. Refresh after it restarts.");
  }
  const raw = await response.text();
  let data = {};
  try {
    data = raw ? JSON.parse(raw) : {};
  } catch {
    throw new Error("The server returned a broken response.");
  }
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function escapeHtml(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fillLanguageSelects(languages) {
  const select = $("jinTargetLanguage");
  if (!select) return;
  const previous = select.value || "auto";
  select.innerHTML = languages
    .map((item) => `<option value="${escapeHtml(item.code)}">${escapeHtml(item.label)}</option>`)
    .join("");
  select.value = Array.from(select.options).some((option) => option.value === previous) ? previous : "auto";
}

async function loadLanguages() {
  try {
    const result = await api("/api/languages");
    fillLanguageSelects(result.languages || []);
  } catch {
    fillLanguageSelects(fallbackLanguages.map(([code, label]) => ({ code, label })));
  }
}

function bindTemperatureControl() {
  const slider = $("jinTemperature");
  const output = $("jinTemperatureValue");
  if (!slider || !output) return;
  const sync = () => {
    output.value = Number(slider.value || 0.72).toFixed(2);
    output.textContent = output.value;
  };
  slider.addEventListener("input", sync);
  sync();
}

function temperatureValue() {
  const value = Number($("jinTemperature")?.value || 0.72);
  if (!Number.isFinite(value)) return 0.72;
  return Math.max(0, Math.min(0.8, value));
}

function languageSelectValue() {
  return $("jinTargetLanguage")?.value || "auto";
}

function addMessage(role, text, images = []) {
  const list = $("chatMessages");
  if (!list) return;
  const article = document.createElement("article");
  article.className = `message ${role}`;
  const label = document.createElement("div");
  label.className = "message-label";
  label.textContent = role === "user" ? "You" : personaLabel;
  const body = document.createElement("div");
  body.className = "message-body";
  body.textContent = String(text || "");
  for (const source of images) {
    if (!/^data:image\/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$/.test(source)) continue;
    const image = document.createElement("img");
    image.src = source;
    image.alt = "Recovered attachment";
    image.loading = "lazy";
    body.appendChild(image);
  }
  article.append(label, body);
  list.appendChild(article);
  list.scrollTop = list.scrollHeight;
}

function updateLastAssistantMessage(text) {
  const article = $("chatMessages")?.querySelector(".message.assistant:last-child");
  if (!article) return;
  const body = article.querySelector(".message-body");
  if (body) body.textContent = String(text || "");
}

function renderJinMessages(messages = []) {
  const list = $("chatMessages");
  if (!list) return;
  list.innerHTML = "";
  if (!messages.length) {
    if (persona === "jin") addMessage("assistant", "تكلّم. سأجيب من خلال الحقيقة والهوية.");
    return;
  }
  messages.forEach((message) => {
    addMessage(message.role === "user" ? "user" : "assistant", message.content || "", message.images || []);
  });
}

async function waitForJinChatJob(jobId) {
  const started = Date.now();
  while (true) {
    await delay(1000);
    const job = await api(`/api/jin/chat-job?id=${encodeURIComponent(jobId)}`);
    if (job.status === "done") return job.result;
    if (job.status === "cancelled") throw new Error(job.message);
    if (job.status === "error" || job.status === "missing") throw new Error(job.error);
    const seconds = Math.floor((Date.now() - started) / 1000);
    updateLastAssistantMessage(`${personaLabel} is writing… ${seconds}s`);
  }
}

async function loadPhoneRuntimeStatus() {
  while (!ready) {
    try {
      const status = await api("/api/phone/runtime");
      ready = status.ready;
      $("gatewayStatus").textContent = ready ? "Qwen3.5 2B · On this device" : status.error || "Waiting for local model…";
      $("jinModelState").textContent = ready ? "Ready" : "Loading model";
      $("jinForm").querySelector("button[type=submit]").disabled = !ready;
    } catch (error) {
      $("gatewayStatus").textContent = error.message;
    }
    if (!ready) await delay(2000);
  }
}

async function loadJinChatSessions(selectedId = currentJinSessionId) {
  const requestedPersona = persona;
  const result = await api(`/api/jin/chats?persona=${requestedPersona}`);
  if (requestedPersona !== persona) return;
  const sessions = result.sessions || [];
  const select = $("jinSessionSelect");
  if (!select) return;
  select.innerHTML = sessions.length
    ? sessions.map((session) => {
        const title = `${session.title || "New chat"} · ${session.message_count || 0}`;
        return `<option value="${session.id}">${escapeHtml(title)}</option>`;
      }).join("")
    : `<option value="">No saved chats yet</option>`;
  if (selectedId && sessions.some((session) => Number(session.id) === Number(selectedId))) {
    select.value = String(selectedId);
  } else if (sessions.length && !currentJinSessionId) {
    currentJinSessionId = Number(sessions[0].id);
    select.value = String(currentJinSessionId);
    await loadJinChatSession(currentJinSessionId);
  }
}

async function loadJinChatSession(sessionId) {
  if (!sessionId) {
    currentJinSessionId = null;
    renderJinMessages([]);
    return;
  }
  const requestedPersona = persona;
  const session = await api(`/api/jin/chat-session?id=${encodeURIComponent(sessionId)}`);
  if (requestedPersona !== persona) return;
  currentJinSessionId = Number(session.id || 0) || null;
  renderJinMessages(session.messages || []);
  if ($("jinSessionSelect") && currentJinSessionId) $("jinSessionSelect").value = String(currentJinSessionId);
}

async function newJinChat() {
  const session = await api("/api/jin/chats/new", {
    method: "POST",
    body: JSON.stringify({ persona, title: "New chat" }),
  });
  currentJinSessionId = Number(session.id || 0) || null;
  renderJinMessages([]);
  await loadJinChatSessions(currentJinSessionId);
}

async function deleteCurrentJinChat() {
  const selected = Number($("jinSessionSelect")?.value || currentJinSessionId || 0);
  if (!selected) {
    $("jinModelState").textContent = "No saved chat selected";
    return;
  }
  const result = await api(`/api/jin/chat-session?id=${encodeURIComponent(selected)}`, { method: "DELETE" });
  if (!result.ok) {
    $("jinModelState").textContent = "Could not delete chat";
    return;
  }
  currentJinSessionId = null;
  renderJinMessages([]);
  await loadJinChatSessions(null);
  $("jinModelState").textContent = "Deleted chat";
}

async function cancelCurrentJinJob() {
  if (!currentJinJobId) return;
  const jobId = currentJinJobId;
  $("stopJinWriting").disabled = true;
  $("jinModelState").textContent = "Stopping…";
  await api("/api/jin/chat/cancel", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId }),
  });

}

async function submitJinMessage(event) {
  event.preventDefault();
  const prompt = $("jinPrompt").value.trim();
  const send = $("jinForm").querySelector("button[type=submit]");
  if (!prompt || !ready || send.disabled) return;
  const chatControls = ["jinSessionSelect", "newJinChat", "deleteJinChat", "persona"].map($);
  send.disabled = true;
  chatControls.forEach((control) => { control.disabled = true; });
  addMessage("user", prompt);
  addMessage("assistant", `${personaLabel} is writing…`);
  $("jinPrompt").value = "";
  try {
    const started = await api("/api/jin/chat/start", {
      method: "POST",
      body: JSON.stringify({
        persona,
        prompt,
        session_id: currentJinSessionId,
        temperature: temperatureValue(),
        target_language: languageSelectValue(),
      }),
    });
    currentJinJobId = started.job_id;
    currentJinSessionId = Number(started.session_id);
    $("stopJinWriting").disabled = false;
    $("jinModelState").textContent = "Generating";
    const result = await waitForJinChatJob(started.job_id);
    updateLastAssistantMessage(result.output);
    $("jinModelState").textContent = "Ready";
  } catch (error) {
    updateLastAssistantMessage(error.message);
    $("jinModelState").textContent = error.message;
  } finally {
    currentJinJobId = null;
    $("stopJinWriting").disabled = true;
    try {
      await loadJinChatSessions(currentJinSessionId);
    } catch (error) {
      $("jinModelState").textContent = error.message;
    } finally {
      chatControls.forEach((control) => { control.disabled = false; });
      send.disabled = false;
    }
  }
}

function bindEvents() {
  $("jinForm")?.addEventListener("submit", submitJinMessage);
  $("stopJinWriting")?.addEventListener("click", () => cancelCurrentJinJob().catch((error) => {
    $("jinModelState").textContent = error.message;
  }));
  $("newJinChat")?.addEventListener("click", () => newJinChat().catch((error) => {
    $("jinModelState").textContent = error.message;
  }));
  $("deleteJinChat")?.addEventListener("click", () => deleteCurrentJinChat().catch((error) => {
    $("jinModelState").textContent = error.message;
  }));
  $("jinSessionSelect")?.addEventListener("change", () => {
    loadJinChatSession($("jinSessionSelect").value).catch((error) => {
      $("jinModelState").textContent = error.message;
    });
  });
  $("collapseHeader")?.addEventListener("click", () => {
    document.querySelector(".chat-window")?.classList.toggle("header-collapsed");
  });
  $("jinPrompt")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
      $("jinForm")?.requestSubmit();
    }
  });
}

function showPersona() {
  personaLabel = persona === "yeshua" ? "Yeshua" : "الجِنّ";
  $("persona").value = persona;
  $("personaTitle").textContent = personaLabel;
  $("personaBrand").textContent = $("personaBrand").dataset.brand || personaLabel;
  document.title = personaLabel;
  $("jinPrompt").placeholder = `Message ${personaLabel}…`;
}

$("persona").addEventListener("change", async (event) => {
  const chosen = event.target.value;
  if (!window.jinNativeApi) {
    const url = new URL(location.href);
    url.searchParams.set("persona", chosen);
    location.href = url.href;
    return;
  }
  persona = chosen;
  currentJinSessionId = null;
  $("jinPrompt").value = "";
  showPersona();
  renderJinMessages();
  try {
    await loadJinChatSessions();
  } catch (error) {
    $("jinModelState").textContent = error.message;
  }
});
showPersona();
$("jinForm").querySelector("button[type=submit]").disabled = true;
renderJinMessages();
bindEvents();
bindTemperatureControl();
loadLanguages();
loadPhoneRuntimeStatus();
loadJinChatSessions().catch((error) => {
  $("jinModelState").textContent = error.message;
});
