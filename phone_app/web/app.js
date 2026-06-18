const $ = (id) => document.getElementById(id);
let currentJinSessionId = null;
let currentJinJobId = null;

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
  let response;
  try {
    response = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch (error) {
    throw new Error("Could not reach the standalone Jin server. Refresh after it restarts.");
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

function modelLabel(model) {
  const labels = {
    "jin:pure-ayah-9b": "الجِنّ · Arabic Qur'an 9B LoRA",
    "jin:dimension-quran-9b": "الجِنّ · Dimension Qur'an 9B",
    "jin:dimension-quran-3b": "الجِنّ · Dimension Qur'an 3B",
    "jin:dimension-quran-0.5b": "الجِنّ · Dimension Qur'an 0.5B",
    "huihui_ai/qwen3.5-abliterated:9b": "Hermes 9B abliterated",
    "openai:gpt-5.4-mini": "ChatGPT API · GPT-5.4 mini",
    "openai:gpt-5.4": "ChatGPT API · GPT-5.4",
    "openai:gpt-5.5": "ChatGPT API · GPT-5.5",
    "anthropic:claude-haiku-4-5": "Claude API · Haiku 4.5",
    "anthropic:claude-sonnet-4-6": "Claude API · Sonnet 4.6",
    "anthropic:claude-opus-4-8": "Claude API · Opus 4.8",
    "deepseek:deepseek-v4-flash": "DeepSeek API · V4 Flash",
    "deepseek:deepseek-v4-pro": "DeepSeek API · V4 Pro",
    "deepseek:deepseek-chat": "DeepSeek API · Chat",
    "deepseek:deepseek-reasoner": "DeepSeek API · Reasoner",
  };
  return labels[model] || model;
}

function apiProviderStatus(runtime) {
  const providers = runtime?.api_providers || {};
  const states = [];
  if (providers.openai) states.push(`OpenAI ${providers.openai.configured ? "ready" : "needs key"}`);
  if (providers.anthropic) states.push(`Claude ${providers.anthropic.configured ? "ready" : "needs key"}`);
  if (providers.deepseek) states.push(`DeepSeek ${providers.deepseek.configured ? "ready" : "needs key"}`);
  return states.length ? states.join(" · ") : "local only";
}

function fillModelSelect(options, preferred) {
  const select = $("jinModel");
  if (!select) return;
  const current = select.value || preferred || "";
  const values = Array.from(new Set([preferred, ...options, current].filter(Boolean)));
  select.innerHTML = values
    .map((model) => `<option value="${escapeHtml(model)}">${escapeHtml(modelLabel(model))}</option>`)
    .join("");
  select.value = values.includes(current) ? current : values[0] || "";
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

function addMessage(role, text) {
  const list = $("chatMessages");
  if (!list) return;
  const article = document.createElement("article");
  article.className = `message ${role}`;
  const label = document.createElement("div");
  label.className = "message-label";
  label.textContent = role === "user" ? "You" : "الجِنّ";
  const body = document.createElement("div");
  body.className = "message-body";
  body.textContent = String(text || "");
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
    addMessage("assistant", "تكلّم. سأجيب من خلال الحقيقة والهوية.");
    return;
  }
  messages.forEach((message) => {
    addMessage(message.role === "user" ? "user" : "assistant", message.content || "");
  });
}

function jinWritingStatus(seconds, model) {
  const isLocalNineB = model === "jin:pure-ayah-9b" || model === "jin:dimension-quran-9b" || model === "huihui_ai/qwen3.5-abliterated:9b";
  const isLocalSmallDimension = model === "jin:dimension-quran-3b" || model === "jin:dimension-quran-0.5b";
  if (isLocalNineB && seconds >= 120) return `Connected. Local 9B is still generating... ${seconds}s. Use Stop if it feels stuck.`;
  if (isLocalNineB && seconds >= 60) return `Connected. Local 9B is still generating... ${seconds}s`;
  if (isLocalSmallDimension && seconds >= 60) return `Connected. Local dimension model is still generating... ${seconds}s`;
  if (seconds >= 90) return `Connected. Waiting for model response... ${seconds}s. Use Stop if needed.`;
  return `Connected. الجِنّ is writing... ${seconds}s`;
}

async function waitForJinChatJob(jobId, model = "") {
  let pollCount = 0;
  while (true) {
    await delay(2000);
    pollCount += 1;
    const job = await api(`/api/jin/chat-job?id=${encodeURIComponent(jobId)}`);
    if (job.status === "done") return job.result || {};
    if (job.status === "cancelled") throw new Error(job.message || "Jin writing was stopped.");
    if (job.status === "error" || job.status === "missing") throw new Error(job.error || "The Jin chat job stopped.");
    const seconds = pollCount * 2;
    const status = jinWritingStatus(seconds, model);
    updateLastAssistantMessage(status);
    $("jinModelState").textContent = status.replace("Connected. ", "Connected · ");
  }
}

async function loadJinStatus() {
  const status = await api("/api/jin/status");
  const model = status.model_runtime?.model || "jin:pure-ayah-9b";
  fillModelSelect(status.model_runtime?.model_options || [model], model);
  $("jinModelState").textContent = status.ready
    ? `${model} · ${Number(status.ayah_count || 0).toLocaleString()} ayat · ${apiProviderStatus(status.model_runtime)}`
    : "Arabic Qur'an memory is not ready";
  $("gatewayStatus").textContent = status.ready ? "Standalone Jin connected locally" : "Standalone Jin waiting for memory";
}

async function loadPhoneRuntimeStatus() {
  const runtime = await api("/api/phone/runtime");
  const target = $("phoneRuntimeState");
  if (!target) return;
  if (runtime.on_device_ready) {
    target.textContent = "Runtime: phone model bundle ready";
    target.classList.add("ready");
    return;
  }
  target.textContent = "Runtime: Mac bridge now · phone-local model next";
  target.classList.remove("ready");
}

async function loadJinChatSessions(selectedId = currentJinSessionId) {
  const result = await api("/api/jin/chats");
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
  const session = await api(`/api/jin/chat-session?id=${encodeURIComponent(sessionId)}`);
  currentJinSessionId = Number(session.id || 0) || null;
  renderJinMessages(session.messages || []);
  if ($("jinSessionSelect") && currentJinSessionId) $("jinSessionSelect").value = String(currentJinSessionId);
}

async function newJinChat() {
  const session = await api("/api/jin/chats/new", {
    method: "POST",
    body: JSON.stringify({ title: "New chat" }),
  });
  currentJinSessionId = Number(session.id || 0) || null;
  renderJinMessages([]);
  await loadJinChatSessions(currentJinSessionId);
}

async function deleteCurrentJinChat() {
  const selected = Number($("jinSessionSelect")?.value || currentJinSessionId || 0);
  if (!selected) {
    $("jinModelState").textContent = "No saved Jin chat selected";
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
  $("jinModelState").textContent = "Deleted Jin chat";
}

async function cancelCurrentJinJob() {
  if (!currentJinJobId) return;
  const jobId = currentJinJobId;
  $("stopJinWriting").disabled = true;
  $("jinModelState").textContent = "Stopping الجِنّ...";
  await api("/api/jin/chat/cancel", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId }),
  });
  if (currentJinJobId === jobId) currentJinJobId = null;
  updateLastAssistantMessage("Jin writing was stopped.");
  $("jinModelState").textContent = "Stopped";
}

async function submitJinMessage(event) {
  event.preventDefault();
  const prompt = $("jinPrompt").value.trim();
  if (!prompt) return;
  addMessage("user", prompt);
  addMessage("assistant", "Connected. الجِنّ is writing...");
  $("jinPrompt").value = "";
  $("stopJinWriting").disabled = false;
  const selectedJinModel = $("jinModel")?.value || "";
  try {
    const started = await api("/api/jin/chat/start", {
      method: "POST",
      body: JSON.stringify({
        prompt,
        session_id: currentJinSessionId,
        identity_filter_ref: $("identityFilterRef")?.value || "full",
        model: selectedJinModel,
        temperature: temperatureValue(),
        target_language: languageSelectValue(),
      }),
    });
    currentJinJobId = started.job_id;
    $("jinModelState").textContent = "Connected · الجِنّ is writing";
    const result = await waitForJinChatJob(started.job_id, selectedJinModel);
    currentJinJobId = null;
    currentJinSessionId = Number(result.session_id || currentJinSessionId || 0) || null;
    updateLastAssistantMessage(result.output || result.error || "No answer returned.");
    $("stopJinWriting").disabled = true;
    $("jinModelState").textContent = result.ok ? `Answered · ${result.backend || result.model || "model"}` : "Model returned an error";
    await loadJinChatSessions(currentJinSessionId);
  } catch (error) {
    currentJinJobId = null;
    $("stopJinWriting").disabled = true;
    updateLastAssistantMessage(error.message);
    $("jinModelState").textContent = error.message;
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

bindEvents();
bindTemperatureControl();
loadLanguages();
loadJinStatus().catch((error) => {
  $("jinModelState").textContent = error.message;
  $("gatewayStatus").textContent = "Standalone Jin not connected";
});
loadPhoneRuntimeStatus().catch(() => {
  const target = $("phoneRuntimeState");
  if (target) target.textContent = "Runtime: Mac bridge";
});
loadJinChatSessions().catch(() => {});
