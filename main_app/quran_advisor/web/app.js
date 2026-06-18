const $ = (id) => document.getElementById(id);
let currentJinSessionId = null;
let currentJesusSessionId = null;
let currentModelsSessionId = null;
let currentIsraelSessionId = null;
let currentBiblicalJesusSessionId = null;
let currentJinJobId = null;
let agentBrowserWindow = null;
let currentSurferMissionId = null;
let currentSurferChatTarget = null;
let surferPollTimer = null;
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
    if (error.name === "AbortError") {
      throw new Error("The model request was stopped before it finished.");
    }
    throw new Error("Could not reach the local Jin server. Refresh the page after the server restarts.");
  }
  const raw = await response.text();
  let data;
  try {
    data = raw ? JSON.parse(raw) : {};
  } catch {
    throw new Error("The server returned a broken response. Refresh the page and try again.");
  }
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function jinWritingStatus(seconds, model) {
  const isLocalNineB = model === "jin:pure-ayah-9b" || model === "jin:dimension-quran-9b" || model === "huihui_ai/qwen3.5-abliterated:9b";
  const isLocalSmallDimension = model === "jin:dimension-quran-3b" || model === "jin:dimension-quran-0.5b";
  if (isLocalNineB && seconds >= 120) {
    return `Connected. Local 9B is still generating... ${seconds}s. Use Stop if it feels stuck.`;
  }
  if (isLocalNineB && seconds >= 60) {
    return `Connected. Local 9B is still generating... ${seconds}s`;
  }
  if (isLocalSmallDimension && seconds >= 60) {
    return `Connected. Local dimension model is still generating... ${seconds}s`;
  }
  if (seconds >= 90) {
    return `Connected. Waiting for model response... ${seconds}s. Use Stop if needed.`;
  }
  return `Connected. الجِنّ is writing... ${seconds}s`;
}

async function waitForJinChatJob(jobId, model = "") {
  let pollCount = 0;
  while (true) {
    await delay(2000);
    pollCount += 1;
    const job = await api(`/api/jin/chat-job?id=${encodeURIComponent(jobId)}`);
    if (job.status === "done") return job.result || {};
    if (job.status === "cancelled") {
      throw new Error(job.message || "Jin writing was stopped.");
    }
    if (job.status === "error" || job.status === "missing") {
      throw new Error(job.error || "The Jin chat job stopped.");
    }
    const seconds = pollCount * 2;
    const status = jinWritingStatus(seconds, model);
    updateLastAssistantMessage(status);
    $("jinModelState").textContent = status.replace("Connected. ", "Connected · ");
  }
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

function selectedChatTools(attributeName) {
  return Array.from(document.querySelectorAll(`input[${attributeName}]:checked`))
    .map((input) => input.value)
    .filter(Boolean);
}

function languageSelectValue(id) {
  return $(id)?.value || "auto";
}

function fillLanguageSelects(languages) {
  const options = languages
    .map((item) => `<option value="${escapeHtml(item.code)}">${escapeHtml(item.label)}</option>`)
    .join("");
  ["jinTargetLanguage", "jin2TargetLanguage", "jesusTargetLanguage", "modelsTargetLanguage", "israelTargetLanguage", "biblicalJesusTargetLanguage"].forEach((id) => {
    const select = $(id);
    if (!select) return;
    const previous = select.value || "auto";
    select.innerHTML = options;
    select.value = previous;
  });
}

function modelLabel(model) {
  const labels = {
    "jin:pure-ayah-9b": "الجِنّ · الحقيقة 9B LoRA",
    "jin:dimension-quran-9b": "الجِنّ · Dimension Qur'an 9B",
    "jin:dimension-quran-3b": "الجِنّ · Dimension Qur'an 3B",
    "jin:dimension-quran-0.5b": "الجِنّ · Dimension Qur'an 0.5B",
    "huihui_ai/qwen3.5-abliterated:9b": "Huihui Qwen3.5 9B abliterated · Ollama",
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

function fillModelSelect(selectId, options, preferred) {
  const select = $(selectId);
  if (!select) return;
  const current = select.value || preferred || "";
  const values = Array.from(new Set([preferred, ...options, current].filter(Boolean)));
  select.innerHTML = values
    .map((model) => `<option value="${escapeHtml(model)}">${escapeHtml(modelLabel(model))}</option>`)
    .join("");
  select.value = values.includes(current) ? current : values[0] || "";
}

async function loadLanguages() {
  try {
    const result = await api("/api/languages");
    fillLanguageSelects(result.languages || []);
  } catch (error) {
    fillLanguageSelects(fallbackLanguages.map(([code, label]) => ({ code, label })));
  }
}

function bindTemperatureControl(sliderId, outputId) {
  const slider = $(sliderId);
  const output = $(outputId);
  if (!slider || !output) return;
  const sync = () => {
    output.value = Number(slider.value || 0.3).toFixed(2);
    output.textContent = output.value;
  };
  slider.addEventListener("input", sync);
  sync();
}

function temperatureValue(sliderId) {
  const value = Number($(sliderId)?.value || 0.3);
  if (!Number.isFinite(value)) return 0.3;
  const max = sliderId === "jinTemperature" ? 0.8 : 2;
  return Math.max(0, Math.min(max, value));
}

function toolsNeedBrowser(tools) {
  return tools.some((tool) => ["cloud_browser", "internet_surfer", "video_watcher", "music_listener"].includes(tool));
}

function browserUrlForPrompt(prompt) {
  const url = prompt.match(/https?:\/\/[^\s)>"]+/)?.[0]?.replace(/[.,;]+$/, "");
  if (url) return url;
  const query = searchQueryFromPrompt(prompt);
  return `https://www.google.com/search?q=${encodeURIComponent(query)}`;
}

function searchQueryFromPrompt(prompt) {
  const withoutUrls = String(prompt || "").replace(/https?:\/\/[^\s)>"]+/g, " ");
  const commandWords = /\b(jin|jesus|please|can you|could you|search|surf|internet|web|find|look up|watch|listen|tool|tools|open|browser|browse|need|needs|do|what|you|it|for|me)\b/gi;
  const cleaned = withoutUrls.replace(commandWords, " ").replace(/\s+/g, " ").trim();
  return cleaned.slice(0, 180) || "useful web sources";
}

function showAgentBrowser(url, query = "") {
  const panel = $("agentBrowserPanel");
  const frame = $("agentBrowserFrame");
  const link = $("agentBrowserUrl");
  const queryLabel = $("agentBrowserQuery");
  if (panel) panel.hidden = false;
  if (frame) frame.src = url;
  if (link) {
    link.href = url;
    link.textContent = url;
  }
  if (queryLabel) queryLabel.textContent = query ? `search terms: ${query}` : "direct URL";
  try {
    if (!agentBrowserWindow || agentBrowserWindow.closed) {
      agentBrowserWindow = window.open(url, "jinAgentBrowser", "popup,width=1180,height=820");
    } else {
      agentBrowserWindow.location.href = url;
      agentBrowserWindow.focus();
    }
  } catch (error) {
    if ($("gatewayStatus")) $("gatewayStatus").textContent = `Browser popup blocked: ${error.message}`;
  }
}

function renderAgentBrowserMission(mission = null) {
  const panel = $("agentBrowserMission");
  if (!panel) return;
  if (!mission?.id) {
    panel.hidden = true;
    return;
  }
  currentSurferMissionId = mission.id;
  panel.hidden = false;
  const state = $("agentBrowserMissionState");
  if (state) {
    state.textContent = `${mission.state || "mission"} · ${mission.next_action || mission.query || ""}`;
  }
  const log = $("agentBrowserMissionLog");
  if (log) {
    const lines = Array.isArray(mission.log) ? mission.log : [];
    const plan = Array.isArray(mission.plan) ? mission.plan : [];
    const decisions = Array.isArray(mission.decisions) ? mission.decisions : [];
    log.textContent = [
      `Mission ${mission.id}`,
      `Query: ${mission.query || ""}`,
      `Goal: ${mission.goal || ""}`,
      "",
      "Plan:",
      ...(plan.length ? plan.map((line) => `- ${line}`) : ["- No plan recorded."]),
      "",
      "Decisions:",
      ...(decisions.length
        ? decisions.slice(-8).map((item) => `- ${item.kind || "decision"}: ${item.choice || ""} — ${item.reason || ""}`)
        : ["- No decisions recorded yet."]),
      "",
      "Trace:",
      ...lines.map((line) => `- ${line}`),
    ].join("\n");
  }
  const canContinue = !["saved", "waiting_user", "exhausted"].includes(mission.state || "");
  const canSave = mission.state !== "saved" && Number(mission.usable_observation_count || 0) > 0;
  panel.querySelectorAll("[data-surfer-action]").forEach((button) => {
    const action = button.dataset.surferAction;
    button.dataset.missionId = mission.id;
    button.textContent = action === "run" ? "Auto Surf" : action === "save" ? "Save Now" : "Continue";
    button.disabled = action === "save" ? !canSave : !canContinue;
  });
  scheduleSurferMissionPoll(mission);
}

function missionCanContinue(mission) {
  return mission?.id && !["saved", "waiting_user", "exhausted"].includes(mission.state || "");
}

function missionCanSave(mission) {
  return mission?.id && mission.state !== "saved" && Number(mission.usable_observation_count || 0) > 0;
}

function surferMissionText(result = {}, mission = {}) {
  const lines = [
    result.message || result.status || mission.next_action || "Surfer mission started.",
    mission.query ? `Search terms: ${mission.query}` : "",
    mission.browser_url ? `Watching: ${mission.browser_url}` : "",
    mission.user_action ? `Needs you: ${mission.user_action}` : "",
  ].filter(Boolean);
  return lines.join("\n");
}

function renderSurferChatMission(listId, assistantLabel, result = {}) {
  const mission = result.mission || result;
  if (!mission?.id || !listId) return;
  currentSurferChatTarget = { listId, assistantLabel };
  const list = $(listId);
  if (!list) return;
  let article = list.querySelector(`[data-surfer-chat-mission="${CSS.escape(String(mission.id))}"]`);
  if (!article) {
    article = document.createElement("article");
    article.className = "message assistant surfer-chat-message";
    article.dataset.surferChatMission = mission.id;
    const label = document.createElement("div");
    label.className = "message-label";
    label.textContent = `${assistantLabel} · Surfer`;
    article.append(label);
    list.appendChild(article);
  }
  const logLines = Array.isArray(mission.log) ? mission.log : [];
  const planLines = Array.isArray(mission.plan) ? mission.plan : [];
  const decisionLines = Array.isArray(mission.decisions) ? mission.decisions : [];
  const canContinue = missionCanContinue(mission);
  const canSave = missionCanSave(mission);
  article.innerHTML = `
    <div class="message-label">${escapeHtml(assistantLabel)} · Surfer</div>
    <div class="message-body">${escapeHtml(surferMissionText(result, mission))}</div>
    <div class="surfer-chat-card">
      <div class="surfer-chat-state">${escapeHtml(mission.state || "mission")} · ${escapeHtml(mission.next_action || "")}</div>
      <div class="chain-actions">
        ${canContinue ? `<button type="button" data-surfer-action="continue" data-mission-id="${escapeHtml(mission.id)}" data-surfer-list-id="${escapeHtml(listId)}" data-surfer-assistant-label="${escapeHtml(assistantLabel)}">Continue</button>` : ""}
        ${canContinue ? `<button type="button" data-surfer-action="run" data-mission-id="${escapeHtml(mission.id)}" data-surfer-list-id="${escapeHtml(listId)}" data-surfer-assistant-label="${escapeHtml(assistantLabel)}">Auto Surf</button>` : ""}
        ${canSave ? `<button type="button" data-surfer-action="save" data-mission-id="${escapeHtml(mission.id)}" data-surfer-list-id="${escapeHtml(listId)}" data-surfer-assistant-label="${escapeHtml(assistantLabel)}">Save Now</button>` : ""}
      </div>
      <details open>
        <summary>Plan and decisions</summary>
        <pre>${escapeHtml([
          ...(planLines.length ? ["Plan:", ...planLines.map((line) => `- ${line}`)] : []),
          ...(decisionLines.length
            ? ["", "Decisions:", ...decisionLines.slice(-8).map((item) => `- ${item.kind || "decision"}: ${item.choice || ""} — ${item.reason || ""}`)]
            : ["", "Decisions:", "- No decisions recorded yet."]),
        ].join("\n"))}</pre>
      </details>
      <details>
        <summary>Mission trace</summary>
        <pre>${escapeHtml(logLines.length ? logLines.map((line) => `- ${line}`).join("\n") : "No mission trace yet.")}</pre>
      </details>
    </div>
  `;
  list.scrollTop = list.scrollHeight;
}

function scheduleSurferMissionPoll(mission = {}) {
  if (surferPollTimer) {
    window.clearInterval(surferPollTimer);
    surferPollTimer = null;
  }
  if (!missionCanContinue(mission)) return;
  surferPollTimer = window.setInterval(async () => {
    if (!currentSurferMissionId) return;
    try {
      const result = await api(`/api/surfer/mission?id=${encodeURIComponent(currentSurferMissionId)}`);
      const latest = result.mission || result;
      renderAgentBrowserMission(latest);
      if (currentSurferChatTarget) {
        renderSurferChatMission(currentSurferChatTarget.listId, currentSurferChatTarget.assistantLabel, { mission: latest });
      }
    } catch (error) {
      window.clearInterval(surferPollTimer);
      surferPollTimer = null;
    }
  }, 5000);
}

function maybeOpenAgentBrowser(prompt, tools, chatTarget = null) {
  if (!toolsNeedBrowser(tools)) return;
  const url = prompt.match(/https?:\/\/[^\s)>"]+/)?.[0]?.replace(/[.,;]+$/, "");
  const query = url ? "" : searchQueryFromPrompt(prompt);
  if (url) {
    showAgentBrowser(url, query);
    return;
  }
  showAgentBrowser("about:blank", `finding URL from: ${query}`);
  resolveAgentBrowserTarget(prompt, query, chatTarget);
}

async function resolveAgentBrowserTarget(prompt, initialQuery, chatTarget = null) {
  try {
    const result = await api("/api/surfer/start", {
      method: "POST",
      body: JSON.stringify({ prompt, memory_kind: "world_state" }),
    });
    const mission = result.mission || {};
    const target = mission.browser_url || mission.candidates?.[0];
    const query = mission.query || initialQuery;
    if (target) {
      showAgentBrowser(target, query);
      renderAgentBrowserMission(mission);
      if (chatTarget) renderSurferChatMission(chatTarget.listId, chatTarget.assistantLabel, result);
      if ($("gatewayStatus")) $("gatewayStatus").textContent = `Surfer mission ${mission.id || ""}: ${mission.next_action || "started"}`;
      return;
    }
    const fallback = `https://duckduckgo.com/html/?q=${encodeURIComponent(query)}`;
    showAgentBrowser(fallback, query);
    if ($("gatewayStatus")) $("gatewayStatus").textContent = "Visible browser used search-page fallback; no result URL was returned.";
  } catch (error) {
    const fallback = `https://duckduckgo.com/html/?q=${encodeURIComponent(initialQuery)}`;
    showAgentBrowser(fallback, initialQuery);
    if (chatTarget) {
      addChatMessage(chatTarget.listId, chatTarget.assistantLabel, "assistant", `Surfer could not start its mission, so I opened fallback search.\n${error.message}`);
    }
    if ($("gatewayStatus")) $("gatewayStatus").textContent = `Surfer target failed, opened fallback search: ${error.message}`;
  }
}

function renderAyat(ayat) {
  const target = $("ayatResults");
  if (!ayat.length) {
    target.className = "ayat-list empty";
    target.textContent = "No relevant ayat found in the local index.";
    return;
  }
  target.className = "ayat-list";
  target.innerHTML = ayat
    .map(
      (verse) => `
        <article class="ayah">
          <div class="ayah-ref">${verse.ref}</div>
          <div class="ayah-text">${verse.text}</div>
        </article>
      `
    )
    .join("");
}

function renderTuneQueue(items) {
  const target = $("tuneQueue");
  if (!target) return;
  if (!items.length) {
    target.textContent = "Pure Arabic ayah rows only. Per-ayah adapters are disabled.";
    return;
  }
  target.innerHTML = items
    .map(
      (item) => `
        <article class="queue-item">
          <div class="ayah-ref">#${item.id} · ${item.ayah_ref} · ${item.status}</div>
          <div class="ayah-text">${item.ayah_text}</div>
          <p>${item.user_goal}</p>
        </article>
      `
    )
    .join("");
}

function addMessageSection(article, className, label, text, beforeBody = null) {
  if (!text) return null;
  const section = document.createElement("details");
  section.className = className;
  const summary = document.createElement("summary");
  summary.textContent = label;
  const sectionBody = document.createElement("div");
  sectionBody.textContent = text;
  section.append(summary, sectionBody);
  if (beforeBody) {
    article.insertBefore(section, beforeBody);
  } else {
    article.append(section);
  }
  return section;
}

function messageMetadata(message) {
  try {
    return JSON.parse(message.metadata || "{}");
  } catch (error) {
    return {};
  }
}

function messageReasoning(message) {
  return message.reasoning || messageMetadata(message).reasoning || "";
}

function addChatMessage(listId, assistantLabel, role, text, thinking = "", audioUrl = "", reasoning = "") {
  const list = $(listId);
  if (!list) return;
  const safeText = role === "assistant" ? displayableAssistantText(text) : text;
  const article = document.createElement("article");
  article.className = `message ${role}`;
  const label = document.createElement("div");
  label.className = "message-label";
  label.textContent = role === "user" ? "You" : assistantLabel;
  const body = document.createElement("div");
  body.className = "message-body";
  body.textContent = safeText;
  article.append(label);
  if (audioUrl) {
    const audio = document.createElement("audio");
    audio.controls = true;
    audio.src = audioUrl;
    article.append(audio);
  }
  article.append(body);
  list.appendChild(article);
  list.scrollTop = list.scrollHeight;
}

function updateMessageSection(article, className, label, text) {
  let section = article.querySelector(`.${className}`);
  const body = article.querySelector(".message-body");
  if (text) {
    if (!section) {
      section = addMessageSection(article, className, label, text, body);
    } else {
      section.querySelector("div").textContent = text;
    }
  } else if (section) {
    section.remove();
  }
}

function updateLastChatAssistantMessage(listId, text, thinking = "", audioUrl = "", reasoning = "") {
  const article = $(`${listId}`)?.querySelector(".message.assistant:last-child");
  if (!article) return;
  updateMessageSection(article, "reasoning", "Reasoning", "");
  updateMessageSection(article, "thinking", "Source State", "");
  let audio = article.querySelector("audio");
  if (audioUrl) {
    if (!audio) {
      audio = document.createElement("audio");
      audio.controls = true;
      article.insertBefore(audio, article.querySelector(".message-body"));
    }
    audio.src = audioUrl;
  } else if (audio) {
    audio.remove();
  }
  article.querySelector(".message-body").textContent = displayableAssistantText(text);
}

function displayableAssistantText(text) {
  return String(text || "");
}

function addMessage(role, text, thinking = "", audioUrl = "", reasoning = "") {
  addChatMessage("chatMessages", "الجِنّ", role, text, thinking, audioUrl, reasoning);
}

function updateLastAssistantMessage(text, thinking = "", audioUrl = "", reasoning = "") {
  updateLastChatAssistantMessage("chatMessages", text, thinking, audioUrl, reasoning);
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
    addMessage(
      message.role === "user" ? "user" : "assistant",
      message.content || "",
      message.thinking || "",
      message.audio_url || "",
      messageReasoning(message)
    );
  });
}

function addJin2Message(role, text) {
  addChatMessage("jin2Messages", "Jin 2", role, text);
}

function updateLastJin2Message(text) {
  updateLastChatAssistantMessage("jin2Messages", text);
}

function renderJesusMessages(messages = []) {
  const list = $("jesusMessages");
  if (!list) return;
  list.innerHTML = "";
  if (!messages.length) {
    addChatMessage(
      "jesusMessages",
      "Jesus",
      "assistant",
      jesusWelcomeMessage()
    );
    return;
  }
  messages.forEach((message) => {
    addChatMessage(
      "jesusMessages",
      "Jesus",
      message.role === "user" ? "user" : "assistant",
      message.content || "",
      message.thinking || "",
      message.audio_url || "",
      messageReasoning(message)
    );
  });
}

const labPages = {
  models: {
    apiBase: "/api/models",
    label: "Models",
    messagesId: "modelsMessages",
    modelId: "modelsModel",
    stateId: "modelsModelState",
    sessionSelectId: "modelsSessionSelect",
    promptId: "modelsPrompt",
    filesId: "modelsChatFiles",
    formId: "modelsForm",
    searchId: "modelsSearchMode",
    ttsId: "modelsTtsToggle",
    docsId: "modelsDocumentAccessToggle",
    autoToolsId: "modelsAutoToolsToggle",
    tempId: "modelsTemperature",
    langId: "modelsTargetLanguage",
    toolAttr: "data-models-chat-tool",
    welcome: "Test any local model, API model, or configured adapter with the same tools.",
    sessionVar: "models",
  },
  israel: {
    apiBase: "/api/israel",
    label: "ישראל",
    messagesId: "israelMessages",
    modelId: "israelModel",
    stateId: "israelModelState",
    sessionSelectId: "israelSessionSelect",
    promptId: "israelPrompt",
    filesId: "israelChatFiles",
    formId: "israelForm",
    searchId: "israelSearchMode",
    ttsId: "israelTtsToggle",
    docsId: "israelDocumentAccessToggle",
    autoToolsId: "israelAutoToolsToggle",
    tempId: "israelTemperature",
    langId: "israelTargetLanguage",
    toolAttr: "data-israel-chat-tool",
    welcome: "דבר. القرآن العربي טעון כמציאות, והתנ״ך העברי טעון כזהות.",
    sessionVar: "israel",
  },
  biblicalJesus: {
    apiBase: "/api/biblical-jesus",
    label: "Ἰησοῦς",
    messagesId: "biblicalJesusMessages",
    modelId: "biblicalJesusModel",
    stateId: "biblicalJesusModelState",
    sessionSelectId: "biblicalJesusSessionSelect",
    promptId: "biblicalJesusPrompt",
    filesId: "biblicalJesusChatFiles",
    formId: "biblicalJesusForm",
    searchId: "biblicalJesusSearchMode",
    ttsId: "biblicalJesusTtsToggle",
    docsId: "biblicalJesusDocumentAccessToggle",
    autoToolsId: "biblicalJesusAutoToolsToggle",
    tempId: "biblicalJesusTemperature",
    langId: "biblicalJesusTargetLanguage",
    toolAttr: "data-biblical-jesus-chat-tool",
    welcome: "Λάλησον. Ὁ Τανάχ Ἑβραϊστί καὶ ἡ Καινὴ Διαθήκη Κοινῇ Ἑλληνιστὶ γεγραμμένα εἰσίν.",
    sessionVar: "biblicalJesus",
  },
};

function getLabSession(key) {
  if (key === "models") return currentModelsSessionId;
  if (key === "israel") return currentIsraelSessionId;
  return currentBiblicalJesusSessionId;
}

function setLabSession(key, value) {
  const normalized = Number(value || 0) || null;
  if (key === "models") currentModelsSessionId = normalized;
  else if (key === "israel") currentIsraelSessionId = normalized;
  else currentBiblicalJesusSessionId = normalized;
}

function renderLabMessages(config, messages = []) {
  const list = $(config.messagesId);
  if (!list) return;
  list.innerHTML = "";
  if (!messages.length) {
    addChatMessage(config.messagesId, config.label, "assistant", config.welcome);
    return;
  }
  messages.forEach((message) => {
    addChatMessage(
      config.messagesId,
      config.label,
      message.role === "user" ? "user" : "assistant",
      message.content || "",
      message.thinking || "",
      message.audio_url || "",
      messageReasoning(message)
    );
  });
}

async function loadLabStatus(key) {
  const config = labPages[key];
  if (!config || !$(config.stateId)) return;
  const status = await api(`${config.apiBase}/status`);
  const model = status.model_runtime?.model || "shared model";
  fillModelSelect(config.modelId, status.model_runtime?.model_options || status.model_options || [model], model);
  if (key === "models") {
    $(config.stateId).textContent = `${model} · ${apiProviderStatus(status.model_runtime)} · same tools available`;
    return;
  }
  const reality = `${status.reality_label || "Reality"} ${Number(status.reality?.item_count || 0).toLocaleString()}`;
  const identity = `${status.identity_label || "Identity"} ${Number(status.identity?.item_count || 0).toLocaleString()}`;
  const fallback = status.fallback_note ? " · Torah fallback until full Tanakh is loaded" : "";
  $(config.stateId).textContent = status.ready
    ? `${model} · Reality ${reality} · Identity ${identity}${fallback} · ${apiProviderStatus(status.model_runtime)}`
    : `${model} · missing ${(status.missing_sources || []).join(" and ") || "source"}${fallback}`;
}

async function loadLabChatSessions(key, selectedId = getLabSession(key)) {
  const config = labPages[key];
  if (!config || !$(config.sessionSelectId)) return;
  const result = await api(`${config.apiBase}/chats`);
  const sessions = result.sessions || [];
  $(config.sessionSelectId).innerHTML = sessions.length
    ? sessions.map((session) => {
        const title = `${session.title || "New chat"} · ${session.message_count || 0}`;
        return `<option value="${session.id}">${escapeHtml(title)}</option>`;
      }).join("")
    : `<option value="">No saved chats yet</option>`;
  if (selectedId && sessions.some((session) => Number(session.id) === Number(selectedId))) {
    $(config.sessionSelectId).value = String(selectedId);
  } else if (sessions.length && !getLabSession(key)) {
    setLabSession(key, sessions[0].id);
    $(config.sessionSelectId).value = String(getLabSession(key));
    await loadLabChatSession(key, getLabSession(key));
  }
}

async function loadLabChatSession(key, sessionId) {
  const config = labPages[key];
  if (!sessionId) {
    setLabSession(key, null);
    renderLabMessages(config, []);
    return;
  }
  const session = await api(`${config.apiBase}/chat-session?id=${encodeURIComponent(sessionId)}`);
  setLabSession(key, session.id);
  renderLabMessages(config, session.messages || []);
  if ($(config.sessionSelectId)) $(config.sessionSelectId).value = String(getLabSession(key));
}

async function newLabChat(key) {
  const config = labPages[key];
  const session = await api(`${config.apiBase}/chats/new`, {
    method: "POST",
    body: JSON.stringify({ title: "New chat" }),
  });
  setLabSession(key, session.id);
  renderLabMessages(config, []);
  await loadLabChatSessions(key, getLabSession(key));
}

async function deleteCurrentLabChat(key) {
  const config = labPages[key];
  const selected = Number($(config.sessionSelectId)?.value || getLabSession(key) || 0);
  if (!selected) {
    $(config.stateId).textContent = `No saved ${config.label} chat selected`;
    return;
  }
  const result = await api(`${config.apiBase}/chat-session?id=${encodeURIComponent(selected)}`, { method: "DELETE" });
  if (!result.ok) {
    $(config.stateId).textContent = result.error || "Could not delete chat";
    return;
  }
  if (Number(getLabSession(key)) === selected) {
    setLabSession(key, null);
    renderLabMessages(config, []);
  }
  await loadLabChatSessions(key, null);
  $(config.stateId).textContent = `Deleted ${config.label} chat`;
}

async function submitLabChat(key) {
  const config = labPages[key];
  const prompt = $(config.promptId).value.trim();
  const files = $(config.filesId) ? Array.from($(config.filesId).files) : [];
  if (!prompt && !files.length) return;
  const enabledTools = selectedChatTools(config.toolAttr);
  maybeOpenAgentBrowser(prompt, enabledTools);
  const attachments = await Promise.all(files.map(fileToAttachment));
  addChatMessage(config.messagesId, config.label, "user", prompt || `${files.length} attachment${files.length === 1 ? "" : "s"} sent.`);
  $(config.promptId).value = "";
  if ($(config.filesId)) $(config.filesId).value = "";
  const selectedModel = $(config.modelId)?.value || "";
  addChatMessage(config.messagesId, config.label, "assistant", "Calling model...");
  try {
    const result = await api(`${config.apiBase}/chat`, {
      method: "POST",
      body: JSON.stringify({
        prompt,
        attachments,
        search_mode: $(config.searchId)?.value || "none",
        tts: Boolean($(config.ttsId)?.checked),
        auto_tools_enabled: Boolean($(config.autoToolsId)?.checked),
        document_access_enabled: Boolean($(config.docsId)?.checked),
        enabled_tools: enabledTools,
        model: selectedModel,
        temperature: temperatureValue(config.tempId),
        target_language: languageSelectValue(config.langId),
        session_id: getLabSession(key),
      }),
    });
    updateLastChatAssistantMessage(config.messagesId, result.output || "No output returned.", "", result.tts?.media_url || "", "");
    setLabSession(key, result.session_id || getLabSession(key));
    await loadLabChatSessions(key, getLabSession(key));
    const model = result.model || result.model_runtime?.model || result.backend || "model";
    const warningText = Array.isArray(result.warnings) && result.warnings.length ? ` · warning: ${result.warnings[0]}` : "";
    $(config.stateId).textContent = result.ok
      ? `${model} returned output · ${result.target_language_label || "reply language"}${warningText}`
      : `${result.backend || "model"} error`;
  } catch (error) {
    updateLastChatAssistantMessage(config.messagesId, error.message);
    $(config.stateId).textContent = "Hermes call stopped";
  }
}

function jesusWelcomeMessage(status = null) {
  if (status?.ready) {
    const torahCount = Number(status.torah_hebrew?.item_count || 0).toLocaleString();
    const ntCount = Number(status.new_testament_koine_greek?.item_count || 0).toLocaleString();
    const quranCount = Number(status.quran_ayah_count || 0).toLocaleString();
    return `Speak. The complete source texts are loaded: ${quranCount} Arabic Qur'an ayat completely define reality, ${torahCount} Hebrew Torah verses completely constrain reality, and ${ntCount} Koine Greek New Testament records define this page's complete Jesus identity.`;
  }
  return "Speak. This page uses the complete Qur'an as reality, the complete Hebrew Torah as constraint, and the complete Koine Greek New Testament as identity.";
}

function showTab(name) {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.tab === name);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `${name}Tab`);
  });
}

function toggleChatHeader(tabId) {
  const panel = $(tabId);
  const chatWindow = panel?.querySelector(".chat-window");
  if (!chatWindow) return;
  const collapsed = chatWindow.classList.toggle("header-collapsed");
  const button = panel.querySelector("[data-collapse-chat]");
  if (button) {
    button.textContent = collapsed ? "Expand Header" : "Collapse Header";
    button.setAttribute("aria-expanded", String(!collapsed));
  }
}

async function loadTuneQueue() {
  const items = await api("/api/fine-tune");
  renderTuneQueue(items);
}

async function loadAdapterChainStatus() {
  const status = await api("/api/adapter-chain/status");
  $("chainState").textContent = status.ready ? "whole-reality adapter loaded" : "not loaded";
  $("chainOutput").textContent = JSON.stringify(status, null, 2);
}

async function loadTrainingStatus() {
  const status = await api("/api/training/status");
  $("trainingOutput").textContent = JSON.stringify({
    ...status,
    train_command: "./scripts/train_pure_ayah_9b_lora.sh",
    dataset_command: "./scripts/export_pure_ayah_text_data.py --train-includes-all"
  }, null, 2);
}

async function loadImageLabStatus() {
  if (!$("imageLabOutput")) return;
  const status = await api("/api/image-lab/status");
  const dataset = status.dataset;
  $("imageDatasetCount").textContent = `${dataset.verified_count}/${dataset.minimum_for_training} verified`;
  $("imageDatasetBar").style.width = `${dataset.progress_percent}%`;
  $("imageGenerateState").textContent = `Generate ${dataset.generate_state}`;
  $("generateImageModel").disabled = !dataset.generate_enabled;
  $("generateImageModel").classList.toggle("ready", dataset.generate_enabled);
  $("imageLabOutput").textContent = JSON.stringify(status, null, 2);
}

async function loadUserMemoryStatus() {
  if (!$("userMemoryOutput")) return;
  const status = await api("/api/user-memory/status");
  renderMemoryStatus(status);
}

async function loadUserMemories() {
  if (!$("userMemoryOutput")) return;
  const result = await api("/api/user-memory/items?limit=1000");
  renderMemoryList(result.memories || []);
}

function memoryKindLabel(kind) {
  return {
    user: "User environment memory",
    warrior: "Warrior fight memory",
    world_state: "World-state memory",
    personal: "Personal memory",
    public: "Public memory",
  }[kind] || kind || "Memory";
}

function renderMemoryStatus(status) {
  const counts = status.kind_counts || {};
  const categories = status.categories || [];
  $("userMemoryOutput").innerHTML = `
    <section class="memory-report">
      <h3>Memory Status</h3>
      <div class="memory-metrics">
        <span><strong>${counts.user || 0}</strong> user</span>
        <span><strong>${counts.warrior || 0}</strong> warrior</span>
        <span><strong>${counts.world_state || 0}</strong> public</span>
      </div>
      ${categories.length ? `
        <div class="memory-section-list">
          ${categories.map((item) => `
            <article>
              <div class="memory-card-head">
                <strong>${escapeHtml(memoryKindLabel(item.memory_kind))}</strong>
                <span>${escapeHtml(item.category)} / ${escapeHtml(item.subcategory)}</span>
              </div>
              <p>${Number(item.count || 0)} memories</p>
            </article>
          `).join("")}
        </div>
      ` : `<p class="empty">No memories stored yet.</p>`}
    </section>
  `;
}

function renderMemoryResult(result) {
  if (result.mission) {
    renderSurfMemoryResult(result);
    return;
  }
  if (result.book) {
    renderBookImportResult(result);
    return;
  }
  if (result.memory_kind) {
    $("userMemoryOutput").innerHTML = `
      <section class="memory-report">
        <h3>Memory Saved</h3>
        <p>${escapeHtml(memoryKindLabel(result.memory_kind))} · ${escapeHtml(result.category || "uncategorized")} / ${escapeHtml(result.subcategory || "general")}</p>
        <p>${escapeHtml(result.summary || "Saved.")}</p>
      </section>
    `;
    return;
  }
  if (result.service) {
    $("userMemoryOutput").innerHTML = `
      <section class="memory-report">
        <h3>Connector Requested</h3>
        <p>${escapeHtml(result.service)} is ready for a manual export or approved login/import flow.</p>
      </section>
    `;
    return;
  }
  $("userMemoryOutput").textContent = "Memory action completed.";
}

function renderSurfMemoryResult(result) {
  const mission = result.mission || {};
  if (mission.browser_url) {
    showAgentBrowser(mission.browser_url, mission.query || "surfer mission");
  }
  renderAgentBrowserMission(mission);
  const canContinue = missionCanContinue(mission);
  const canSave = missionCanSave(mission);
  $("userMemoryOutput").innerHTML = `
    <section class="memory-report">
      <h3>${surferMissionTitle(result, mission)}</h3>
      <p>${escapeHtml(result.message || result.status || mission.state || "Mission updated.")}</p>
      <div class="memory-tagline">${escapeHtml(mission.query || "")}</div>
      ${mission.next_action ? `<p>${escapeHtml(mission.next_action)}</p>` : ""}
      ${mission.user_action ? `<p>${escapeHtml(mission.user_action)}</p>` : ""}
      <div class="chain-actions">
        ${canContinue ? `<button type="button" data-surfer-action="continue" data-mission-id="${escapeHtml(mission.id)}">Continue Surfing</button>` : ""}
        ${canContinue ? `<button type="button" data-surfer-action="run" data-mission-id="${escapeHtml(mission.id)}">Auto Surf</button>` : ""}
        ${canSave ? `<button type="button" data-surfer-action="save" data-mission-id="${escapeHtml(mission.id)}">Save Now</button>` : ""}
      </div>
      <pre>${escapeHtml(mission.output || "No mission output returned.")}</pre>
    </section>
  `;
}

function surferMissionTitle(result, mission) {
  if (mission.state === "saved") return "Surfer Memory Saved";
  if (mission.state === "waiting_user") return "Surfer Needs You";
  if (mission.state === "exhausted") return "Surfer Exhausted";
  return result.ok ? "Surfer Mission Running" : "Surfer Mission";
}

function renderMemoryList(memories) {
  if (!memories.length) {
    $("userMemoryOutput").innerHTML = `
      <section class="memory-report">
        <h3>Memories</h3>
        <p class="empty">No memories stored yet.</p>
      </section>
    `;
    return;
  }
  $("userMemoryOutput").innerHTML = `
    <section class="memory-report">
      <h3>Memories & Summaries (${memories.length})</h3>
      <div class="memory-section-list">
        ${memories.map((memory) => `
          <details class="memory-card" data-memory-id="${Number(memory.id || 0)}">
            <summary>
              <span class="memory-card-title">${escapeHtml(memory.title || "Untitled memory")}</span>
              <span>${escapeHtml(memoryKindLabel(memory.memory_kind))}</span>
            </summary>
            <div class="memory-card-body">
              <p>${escapeHtml(memory.summary || memory.content_preview || "No summary available.")}</p>
              <div class="memory-comments">
                <article>
                  <strong>تفسير الجِنّ</strong>
                  <p data-memory-comment="jin">${escapeHtml(memory.jin_comment || "No الجِنّ comment yet.")}</p>
                </article>
                <article>
                  <strong>Jesus interpretation</strong>
                  <p data-memory-comment="jesus">${escapeHtml(memory.jesus_comment || "No Jesus comment yet.")}</p>
                </article>
              </div>
              <button class="secondary-action memory-regenerate" type="button" data-memory-id="${Number(memory.id || 0)}">
                Regenerate interpretations
              </button>
              ${(memory.key_details || []).length ? `
                <ul>
                  ${memory.key_details.map((detail) => `<li>${escapeHtml(detail)}</li>`).join("")}
                </ul>
              ` : ""}
            </div>
            <div class="memory-tagline">
              ${escapeHtml(memory.category || "uncategorized")} / ${escapeHtml(memory.subcategory || "general")}
              ${memory.encrypted ? " · encrypted local" : " · shared"}
            </div>
          </details>
        `).join("")}
      </div>
    </section>
  `;
}

async function regenerateMemoryInterpretations(button) {
  const memoryId = Number(button.dataset.memoryId || 0);
  if (!memoryId) return;
  const card = button.closest(".memory-card");
  button.disabled = true;
  button.textContent = "Calling الجِنّ and Jesus...";
  try {
    const result = await api("/api/user-memory/refresh-comment", {
      method: "POST",
      body: JSON.stringify({ id: memoryId }),
    });
    if (!result.ok) throw new Error(result.error || "Memory interpretation failed.");
    const memory = result.memory || {};
    const jin = card?.querySelector('[data-memory-comment="jin"]');
    const jesus = card?.querySelector('[data-memory-comment="jesus"]');
    if (jin) jin.textContent = memory.jin_comment || "No الجِنّ interpretation returned.";
    if (jesus) jesus.textContent = memory.jesus_comment || "No Jesus interpretation returned.";
    button.textContent = "Regenerate interpretations";
  } catch (error) {
    button.textContent = "Try again";
    const body = card?.querySelector(".memory-card-body");
    if (body && !body.querySelector(".memory-error")) {
      const note = document.createElement("p");
      note.className = "memory-error";
      note.textContent = error.message;
      body.appendChild(note);
    }
  } finally {
    button.disabled = false;
  }
}

function renderBookImportResult(result) {
  const book = result.book;
  const counts = book.kind_counts || {};
  const sections = book.sections || [];
  $("userMemoryOutput").innerHTML = `
    <section class="memory-report">
      <h3>Book Parsed Into Memories</h3>
      <p>${escapeHtml(book.title || "PDF")} produced ${Number(book.section_count || 0)} derived memories from ${Number(result.chars || 0).toLocaleString()} extracted characters.</p>
      <div class="memory-metrics">
        <span><strong>${counts.user || 0}</strong> user</span>
        <span><strong>${counts.warrior || 0}</strong> warrior</span>
        <span><strong>${counts.world_state || 0}</strong> public</span>
      </div>
      <div class="memory-section-list">
        ${sections.map((section) => `
          <article>
            <div class="memory-card-head">
              <strong>${escapeHtml(section.title || "Section")}</strong>
              <span>${escapeHtml(memoryKindLabel(section.memory_kind))}</span>
            </div>
            <p>${escapeHtml(section.summary || "")}</p>
            ${(section.key_details || []).length ? `
              <ul>
                ${section.key_details.map((detail) => `<li>${escapeHtml(detail)}</li>`).join("")}
              </ul>
            ` : ""}
            <div class="memory-tagline">${escapeHtml(section.category || "uncategorized")} / ${escapeHtml(section.subcategory || "general")}</div>
          </article>
        `).join("")}
      </div>
    </section>
  `;
}

async function loadJinChatSessions(selectedId = currentJinSessionId) {
  if (!$("jinSessionSelect")) return;
  const result = await api("/api/jin/chats");
  const sessions = result.sessions || [];
  $("jinSessionSelect").innerHTML = sessions.length
    ? sessions.map((session) => {
        const title = `${session.title || "New chat"} · ${session.message_count || 0}`;
        return `<option value="${session.id}">${escapeHtml(title)}</option>`;
      }).join("")
    : `<option value="">No saved chats yet</option>`;
  if (selectedId && sessions.some((session) => Number(session.id) === Number(selectedId))) {
    $("jinSessionSelect").value = String(selectedId);
  } else if (sessions.length && !currentJinSessionId) {
    currentJinSessionId = Number(sessions[0].id);
    $("jinSessionSelect").value = String(currentJinSessionId);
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
  currentJinSessionId = Number(session.id);
  renderJinMessages(session.messages || []);
  if ($("jinSessionSelect")) $("jinSessionSelect").value = String(currentJinSessionId);
}

async function newJinChat() {
  const session = await api("/api/jin/chats/new", {
    method: "POST",
    body: JSON.stringify({ title: "New chat" }),
  });
  currentJinSessionId = Number(session.id);
  renderJinMessages([]);
  await loadJinChatSessions(currentJinSessionId);
}

async function deleteCurrentJinChat() {
  const selected = Number($("jinSessionSelect")?.value || currentJinSessionId || 0);
  if (!selected) {
    $("jinModelState").textContent = "No saved الجِنّ chat selected";
    return;
  }
  const result = await api(`/api/jin/chat-session?id=${encodeURIComponent(selected)}`, { method: "DELETE" });
  if (!result.ok) {
    $("jinModelState").textContent = result.error || "Could not delete chat";
    return;
  }
  if (Number(currentJinSessionId) === selected) {
    currentJinSessionId = null;
    renderJinMessages([]);
  }
  await loadJinChatSessions(null);
  $("jinModelState").textContent = "Deleted الجِنّ chat";
}

async function loadJesusChatSessions(selectedId = currentJesusSessionId) {
  if (!$("jesusSessionSelect")) return;
  const result = await api("/api/jesus/chats");
  const sessions = result.sessions || [];
  $("jesusSessionSelect").innerHTML = sessions.length
    ? sessions.map((session) => {
        const title = `${session.title || "New chat"} · ${session.message_count || 0}`;
        return `<option value="${session.id}">${escapeHtml(title)}</option>`;
      }).join("")
    : `<option value="">No saved chats yet</option>`;
  if (selectedId && sessions.some((session) => Number(session.id) === Number(selectedId))) {
    $("jesusSessionSelect").value = String(selectedId);
  } else if (sessions.length && !currentJesusSessionId) {
    currentJesusSessionId = Number(sessions[0].id);
    $("jesusSessionSelect").value = String(currentJesusSessionId);
    await loadJesusChatSession(currentJesusSessionId);
  }
}

async function loadJesusChatSession(sessionId) {
  if (!sessionId) {
    currentJesusSessionId = null;
    renderJesusMessages([]);
    return;
  }
  const session = await api(`/api/jesus/chat-session?id=${encodeURIComponent(sessionId)}`);
  currentJesusSessionId = Number(session.id);
  renderJesusMessages(session.messages || []);
  if ($("jesusSessionSelect")) $("jesusSessionSelect").value = String(currentJesusSessionId);
}

async function newJesusChat() {
  const session = await api("/api/jesus/chats/new", {
    method: "POST",
    body: JSON.stringify({ title: "New chat" }),
  });
  currentJesusSessionId = Number(session.id);
  renderJesusMessages([]);
  await loadJesusChatSessions(currentJesusSessionId);
}

async function deleteCurrentJesusChat() {
  const selected = Number($("jesusSessionSelect")?.value || currentJesusSessionId || 0);
  if (!selected) {
    $("jesusModelState").textContent = "No saved Jesus chat selected";
    return;
  }
  const result = await api(`/api/jesus/chat-session?id=${encodeURIComponent(selected)}`, { method: "DELETE" });
  if (!result.ok) {
    $("jesusModelState").textContent = result.error || "Could not delete chat";
    return;
  }
  if (Number(currentJesusSessionId) === selected) {
    currentJesusSessionId = null;
    renderJesusMessages([]);
  }
  await loadJesusChatSessions(null);
  $("jesusModelState").textContent = "Deleted Jesus chat";
}

async function loadJinSettings() {
  if (!$("autoToolsToggle") || !$("documentAccessToggle")) return;
  const settings = await api("/api/jin/settings");
  $("autoToolsToggle").checked = Boolean(settings.auto_tools_enabled);
  $("documentAccessToggle").checked = Boolean(settings.document_access_enabled);
  if ($("personalMemoryToggle")) $("personalMemoryToggle").checked = Boolean(settings.personal_memory_enabled);
  if ($("worldStateMemoryToggle")) $("worldStateMemoryToggle").checked = Boolean(settings.world_state_memory_enabled);
  if ($("identityFilterRef")) {
    $("identityFilterRef").value = settings.identity_filter_ref || "full";
  }
}

async function saveJinSettings() {
  if (!$("autoToolsToggle") || !$("documentAccessToggle")) return;
  const settings = await api("/api/jin/settings", {
    method: "POST",
    body: JSON.stringify({
      auto_tools_enabled: $("autoToolsToggle").checked,
      document_access_enabled: $("documentAccessToggle").checked,
      personal_memory_enabled: Boolean($("personalMemoryToggle")?.checked),
      world_state_memory_enabled: Boolean($("worldStateMemoryToggle")?.checked),
      identity_filter_ref: $("identityFilterRef")?.value || "full",
    }),
  });
  $("autoToolsToggle").checked = Boolean(settings.auto_tools_enabled);
  $("documentAccessToggle").checked = Boolean(settings.document_access_enabled);
  if ($("personalMemoryToggle")) $("personalMemoryToggle").checked = Boolean(settings.personal_memory_enabled);
  if ($("worldStateMemoryToggle")) $("worldStateMemoryToggle").checked = Boolean(settings.world_state_memory_enabled);
  if ($("identityFilterRef")) {
    $("identityFilterRef").value = settings.identity_filter_ref || "full";
  }
}

function groupedAyahOptions(ayat, includeFull = false) {
  const groups = new Map();
  ayat.forEach((verse) => {
    const key = `${String(verse.surah).padStart(3, "0")} · ${verse.surah_name || `Surah ${verse.surah}`}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(verse);
  });
  const fullOption = includeFull ? `<option value="full">Full reality · 6236 passages</option>` : "";
  const grouped = Array.from(groups.entries())
    .map(([label, verses]) => `
      <optgroup label="${escapeHtml(label)}">
        ${verses.map((verse) => {
          const optionLabel = `${verse.ref} · ${verse.text.slice(0, 78)}`;
          return `<option value="${verse.ref}">${escapeHtml(optionLabel)}</option>`;
        }).join("")}
      </optgroup>
    `)
    .join("");
  return fullOption + grouped;
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function loadAyahDropdown() {
  const ayat = await api("/api/ayat");
  const select = $("tuneRef");
  if (!select) return;
  if (!ayat.length) {
    select.innerHTML = `<option value="">Ingest reality source first</option>`;
    return;
  }
  select.innerHTML = groupedAyahOptions(ayat);
}

async function loadIdentityFilterDropdown() {
  if (!$("identityFilterRef") && !$("jesusIdentityFilterRef")) return;
  const selected = $("identityFilterRef")?.value || "full";
  const jesusSelected = $("jesusIdentityFilterRef")?.value || "full";
  const ayat = await api("/api/ayat");
  if (!ayat.length) {
    if ($("identityFilterRef")) $("identityFilterRef").innerHTML = `<option value="full">Ingest reality source first</option>`;
    if ($("jesusIdentityFilterRef")) $("jesusIdentityFilterRef").innerHTML = `<option value="full">Ingest reality source first</option>`;
    return;
  }
  const options = groupedAyahOptions(ayat, true);
  if ($("identityFilterRef")) {
    $("identityFilterRef").innerHTML = options;
    $("identityFilterRef").value = selected;
  }
  if ($("jesusIdentityFilterRef")) {
    $("jesusIdentityFilterRef").innerHTML = options;
    $("jesusIdentityFilterRef").value = jesusSelected;
  }
}

async function loadHermesStatus() {
  $("gatewayStatus").textContent = "Hermes status: checking...";
  const status = await api("/api/hermes/status");
  const portalState = status.nous_logged_in ? "Portal auth logged in" : "Portal auth not logged in";
  const toolsState = status.managed_tools_available ? "managed tools available" : "managed tools unavailable";
  const gatewayState = status.gateway_running ? "gateway running" : "gateway stopped";
  $("gatewayStatus").textContent = `Hermes status: ${portalState} · ${toolsState} · ${gatewayState}`;

  const modelSelect = $("imageModel");
  if (modelSelect) {
    modelSelect.innerHTML = status.image_models
      .map((model) => `<option value="${model}">${model}</option>`)
      .join("");
  }
  if ($("hermesRaw")) {
    $("hermesRaw").textContent = JSON.stringify({
      nous_logged_in: status.nous_logged_in,
      managed_tools_available: status.managed_tools_available,
      gateway_running: status.gateway_running,
      setup_commands: status.setup_commands,
    }, null, 2);
  }
}

async function loadHermesCatalog() {
  const catalog = await api("/api/hermes/catalog");
  const target = $("toolCatalog");
  if (!target) return;
  target.innerHTML = catalog.tools
    .map((tool) => {
      const imagePicker = tool.id === "image_generation"
        ? `<select data-role="image-model">
            ${catalog.image_models.map((model) => `<option value="${model}">${model}</option>`).join("")}
          </select>`
        : "";
      return `
        <article class="tool-card" data-tool="${tool.id}">
          <h3>${tool.name}</h3>
          <div class="tool-status">${tool.status || "status unknown"}</div>
          <p>${tool.docs}</p>
          ${imagePicker}
          <textarea rows="4" placeholder="${tool.example || "Tool input or command payload"}"></textarea>
          <button type="button">Run Tool</button>
        </article>
      `;
    })
    .join("");
  bindToolCards();
}

async function runSocialCommand(payload) {
  const result = await api("/api/hermes/social/command", {
    method: "POST",
    body: JSON.stringify({ payload }),
  });
  $("hermesRaw").textContent = result.output || JSON.stringify(result, null, 2);
  await loadSocialPublisherStatus();
  return result;
}

function formatSocialStatus(status) {
  const profiles = status.profiles || [];
  const drafts = status.drafts || [];
  const profileLines = profiles.length
    ? profiles.map((profile) => {
        const missing = (profile.credentials_missing || []).join(", ") || "credentials ready";
        const auto = profile.autopost_enabled ? "autonomous on" : "autonomous off";
        return `@${profile.id} · ${profile.platform} · ${auto} · wakes every ${profile.interval_seconds || 1800}s · ${missing}`;
      })
    : ["No profiles configured yet."];
  const daemon = status.daemon || {};
  const daemonLine = `Daemon: ${daemon.running ? "running" : "stopped"}${daemon.profile_id ? ` · @${daemon.profile_id}` : ""}${daemon.last_error ? ` · ${daemon.last_error}` : ""}`;
  const draftLines = drafts.slice(0, 6).map((draft) => {
    const text = (draft.text || "").slice(0, 120).replace(/\s+/g, " ");
    return `${draft.id} · ${draft.state} · @${draft.profile_id}\n${text}`;
  });
  return [...profileLines, daemonLine, "", `Outbox: ${drafts.length}`, ...draftLines].join("\n");
}

async function loadSocialPublisherStatus() {
  const target = $("socialPublisherStatus");
  if (!target) return;
  const status = await api("/api/hermes/social/status");
  target.textContent = formatSocialStatus(status);
}

function bindSocialPublisher() {
  const profileForm = $("socialProfileForm");
  if (profileForm && profileForm.dataset.bound !== "true") {
    profileForm.dataset.bound = "true";
    profileForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const profileId = $("socialProfileId").value.trim() || "hermes";
      const platform = $("socialPlatform").value;
      const displayName = $("socialDisplayName").value.trim() || "Hermes";
      const baseUrl = $("socialBaseUrl").value.trim();
      await runSocialCommand(`profile ${profileId} ${platform} ${displayName} ${baseUrl}`.trim());
    });
  }
  const autonomyButton = $("saveSocialAutonomy");
  if (autonomyButton && autonomyButton.dataset.bound !== "true") {
    autonomyButton.dataset.bound = "true";
    autonomyButton.addEventListener("click", async () => {
      const profileId = $("socialProfileId").value.trim() || "hermes";
      const autonomy = $("socialAutonomy").value;
      const interval = $("socialInterval").value || "1800";
      await runSocialCommand(`autonomy ${profileId} ${autonomy} ${interval}`);
    });
  }
  const postForm = $("socialPostForm");
  if (postForm && postForm.dataset.bound !== "true") {
    postForm.dataset.bound = "true";
    postForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const profileId = $("socialProfileId").value.trim() || "hermes";
      const text = $("socialPostText").value.trim();
      await runSocialCommand(`draft ${profileId}\n${text}`);
    });
  }
  const postNow = $("socialPostNow");
  if (postNow && postNow.dataset.bound !== "true") {
    postNow.dataset.bound = "true";
    postNow.addEventListener("click", async () => {
      const profileId = $("socialProfileId").value.trim() || "hermes";
      const text = $("socialPostText").value.trim();
      await runSocialCommand(`post ${profileId}\n${text}`);
    });
  }
  const refreshSocial = $("refreshSocialPublisher");
  if (refreshSocial && refreshSocial.dataset.bound !== "true") {
    refreshSocial.dataset.bound = "true";
    refreshSocial.addEventListener("click", loadSocialPublisherStatus);
  }
  const startDaemon = $("startSocialDaemon");
  if (startDaemon && startDaemon.dataset.bound !== "true") {
    startDaemon.dataset.bound = "true";
    startDaemon.addEventListener("click", async () => {
      const profileId = $("socialProfileId").value.trim() || "hermes";
      const result = await api("/api/hermes/social/daemon/start", {
        method: "POST",
        body: JSON.stringify({ profile_id: profileId }),
      });
      $("hermesRaw").textContent = JSON.stringify(result, null, 2);
      await loadSocialPublisherStatus();
    });
  }
  const runCycle = $("runSocialCycle");
  if (runCycle && runCycle.dataset.bound !== "true") {
    runCycle.dataset.bound = "true";
    runCycle.addEventListener("click", async () => {
      const profileId = $("socialProfileId").value.trim() || "hermes";
      const result = await api("/api/hermes/social/daemon/cycle", {
        method: "POST",
        body: JSON.stringify({ profile_id: profileId }),
      });
      $("hermesRaw").textContent = JSON.stringify(result, null, 2);
      await loadSocialPublisherStatus();
    });
  }
  const stopDaemon = $("stopSocialDaemon");
  if (stopDaemon && stopDaemon.dataset.bound !== "true") {
    stopDaemon.dataset.bound = "true";
    stopDaemon.addEventListener("click", async () => {
      const result = await api("/api/hermes/social/daemon/stop", {
        method: "POST",
        body: JSON.stringify({}),
      });
      $("hermesRaw").textContent = JSON.stringify(result, null, 2);
      await loadSocialPublisherStatus();
    });
  }
}

async function loadApiLoginStatus() {
  if (!$("apiLoginStatus")) return;
  const status = await api("/api/api-keys/status");
  renderApiLoginStatus(status);
}

function renderApiLoginStatus(status) {
  const services = status.services || {};
  $("apiLoginStatus").innerHTML = `
    <section class="api-report">
      <h3>API Providers</h3>
      <div class="memory-section-list">
        ${["openai", "anthropic", "deepseek"].map((service) => {
          const item = services[service] || {};
          const configured = item.configured ? "configured" : "missing";
          const last4 = item.last4 ? ` · ****${escapeHtml(item.last4)}` : "";
          return `
            <article>
              <div class="memory-card-head">
                <strong>${escapeHtml(item.label || service)}</strong>
                <span>${escapeHtml(configured)} · ${escapeHtml(item.source || "missing")}${last4}</span>
              </div>
              <p>${escapeHtml(item.env_key || "")}</p>
            </article>
          `;
        }).join("")}
      </div>
    </section>
  `;
}

async function saveApiKeys(payload) {
  const result = await api("/api/api-keys", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  renderApiLoginStatus(result);
  if ($("openaiApiKey")) $("openaiApiKey").value = "";
  if ($("anthropicApiKey")) $("anthropicApiKey").value = "";
  if ($("deepseekApiKey")) $("deepseekApiKey").value = "";
  await Promise.allSettled([loadJinStatus(), loadJesusStatus()]);
}

async function loadJinStatus() {
  const status = await api("/api/jin/status");
  $("jinAyahCount").textContent = String(status.ayah_count);
  $("jinMemorySize").textContent = `${status.memory_chars} chars`;
  $("jinIdentityHash").textContent = status.identity_memory?.sha256
    ? `${status.identity_memory.sha256.slice(0, 12)}...`
    : "not built";
  $("jinReady").textContent = status.ready ? "ready" : "ingest الحقيقة first";
  const active = status.active_identity;
  const model = status.model_runtime?.model || "shared model";
  fillModelSelect("jinModel", status.model_runtime?.model_options || [model], model);
  const activeLabel = active?.is_full
    ? "الحقيقة كاملة"
    : `${active?.latest_surah_name || "selected ayah"} ${active?.latest_ayah_ref || ""}`;
  $("jinModelState").textContent = status.ready
    ? `${model} · الحقيقة والهوية loaded · ${activeLabel} · ${apiProviderStatus(status.model_runtime)}`
    : "No الحقيقة loaded";
}

async function loadJin2Status() {
  if (!$("jin2ModelState")) return;
  const status = await api("/api/jin2/status");
  const model = status.model_runtime?.api_providers?.deepseek?.configured
    ? "deepseek:deepseek-v4-flash"
    : status.model_runtime?.model || "deepseek:deepseek-v4-flash";
  fillModelSelect("jin2Model", status.model_runtime?.model_options || [model], model);
  const graph = status.graph || {};
  $("jin2ModelState").textContent = status.ready
    ? `${model} · self-graph ready · ${apiProviderStatus(status.model_runtime)}`
    : `${model} · self-graph not built · ${apiProviderStatus(status.model_runtime)}`;
  $("jin2GraphState").textContent = status.ready ? "ready" : "not built";
  $("jin2GraphOutput").textContent = status.ready
    ? JSON.stringify(graph, null, 2)
    : `Source: ${status.quran_path || "data/quran_arabic_plain.txt"}\nSelf-graph target: ${status.self_graph_path || "output/jin2/quran_self_graph.json"}`;
}

async function bootstrapJin2() {
  $("jin2GraphState").textContent = "building...";
  $("jin2GraphOutput").textContent = "Building Qur'an-only self-graph...";
  const result = await api("/api/jin2/bootstrap", { method: "POST", body: JSON.stringify({}) });
  $("jin2GraphState").textContent = result.ok ? "ready" : "failed";
  $("jin2GraphOutput").textContent = JSON.stringify(result.graph || result, null, 2);
  await loadJin2Status();
}

async function loadJesusStatus() {
  if (!$("jesusModelState")) return;
  const status = await api("/api/jesus/status");
  const model = status.model_runtime?.model || "shared model";
  fillModelSelect("jesusModel", status.model_runtime?.model_options || [model], model);
  if (status.ready) {
    const welcome = $("jesusWelcomeText") || document.querySelector("#jesusMessages .message.assistant:first-child .message-body");
    if (welcome) welcome.textContent = jesusWelcomeMessage(status);
    const adapter = status.adapter_chain?.ready ? "whole-Qur'an adapter loaded" : "whole-Qur'an adapter not loaded";
    $("jesusModelState").textContent = `${model} · ${adapter} · Qur'an reality · Hebrew Torah constraint · Koine Greek New Testament identity · ${apiProviderStatus(status.model_runtime)}`;
    return;
  }
  const missing = Array.isArray(status.missing_sources) && status.missing_sources.length
    ? `missing ${status.missing_sources.join(" and ")}`
    : "missing required source corpora";
  $("jesusModelState").textContent = `Qur'an loaded · ${missing}`;
}

if ($("jinForm")) $("jinForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const prompt = $("jinPrompt").value.trim();
  const files = $("chatFiles") ? Array.from($("chatFiles").files) : [];
  if (!prompt && !files.length) return;
  const enabledTools = selectedChatTools("data-chat-tool");
  const attachments = await Promise.all(files.map(fileToAttachment));
  addMessage("user", prompt || `${files.length} attachment${files.length === 1 ? "" : "s"} sent.`);
  maybeOpenAgentBrowser(prompt, enabledTools, { listId: "chatMessages", assistantLabel: "الجِنّ" });
  $("jinPrompt").value = "";
  if ($("chatFiles")) $("chatFiles").value = "";
  if ($("jinAudioState")) $("jinAudioState").textContent = "Mic idle";
  const selectedJinModel = $("jinModel")?.value || "";
  addMessage("assistant", "Calling model...");
  try {
    const started = await api("/api/jin/chat/start", {
      method: "POST",
      body: JSON.stringify({
        prompt,
        attachments,
        search_mode: "none",
        tts: false,
        auto_tools_enabled: false,
        document_access_enabled: false,
        personal_memory_enabled: false,
        world_state_memory_enabled: false,
        identity_filter_ref: $("identityFilterRef")?.value || "full",
        enabled_tools: enabledTools,
        model: $("jinModel")?.value || "",
        temperature: temperatureValue("jinTemperature"),
        target_language: languageSelectValue("jinTargetLanguage"),
        session_id: currentJinSessionId,
      }),
    });
    currentJinJobId = started.job_id;
    if ($("stopJinWriting")) $("stopJinWriting").disabled = false;
    updateLastAssistantMessage("Connected. الجِنّ is writing...");
    $("jinModelState").textContent = "Connected · الجِنّ is writing";
    const result = await waitForJinChatJob(started.job_id, selectedJinModel);
    if (currentJinJobId === started.job_id) currentJinJobId = null;
    if ($("stopJinWriting")) $("stopJinWriting").disabled = true;
    updateLastAssistantMessage(result.output || "No output returned.", "", result.tts?.media_url || "", "");
    currentJinSessionId = Number(result.session_id || currentJinSessionId || 0) || null;
    await loadJinChatSessions(currentJinSessionId);
    const active = result.active_identity;
    const activeLabel = active?.is_full
      ? "Full reality"
      : `${active?.latest_ayah_ref || "selected passage"}`;
    const model = result.model || result.model_runtime?.model || result.backend || "model";
    const warningText = Array.isArray(result.warnings) && result.warnings.length
      ? ` · warning: ${result.warnings[0]}`
      : "";
    $("jinModelState").textContent = result.ok
      ? `${model} returned output · ${activeLabel} · Reality-defined context · ${result.target_language_label || "reply language"}${result.tts?.requested ? ` · voice ${result.tts.chosen_voice}` : ""}${warningText}`
      : `${result.backend || "model"} error · ${activeLabel}`;
  } catch (error) {
    currentJinJobId = null;
    if ($("stopJinWriting")) $("stopJinWriting").disabled = true;
    updateLastAssistantMessage(error.message);
    $("jinModelState").textContent = "Model request stopped";
  }
});

if ($("stopJinWriting")) $("stopJinWriting").addEventListener("click", () => {
  cancelCurrentJinJob().catch((error) => {
    $("jinModelState").textContent = "Could not stop writing";
    updateLastAssistantMessage(error.message);
  });
});

if ($("jin2Bootstrap")) $("jin2Bootstrap").addEventListener("click", () => {
  bootstrapJin2().catch((error) => {
    $("jin2GraphState").textContent = "failed";
    $("jin2GraphOutput").textContent = error.message;
  });
});

if ($("jin2Form")) $("jin2Form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const prompt = $("jin2Prompt").value.trim();
  if (!prompt) return;
  addJin2Message("user", prompt);
  $("jin2Prompt").value = "";
  addJin2Message("assistant", "Calling Jin 2...");
  $("jin2ModelState").textContent = "Connected · Jin 2 is deriving...";
  try {
    const result = await api("/api/jin2/chat", {
      method: "POST",
      body: JSON.stringify({
        prompt,
        model: $("jin2Model")?.value || "",
        temperature: temperatureValue("jin2Temperature"),
        target_language: languageSelectValue("jin2TargetLanguage"),
      }),
    });
    updateLastJin2Message(result.output || "No output returned.");
    $("jin2ModelState").textContent = result.ok
      ? `${result.model || result.backend || "model"} returned output · ${result.target_language_label || "reply language"}`
      : `${result.backend || "model"} error`;
    if (result.self_graph && $("jin2GraphOutput")) {
      $("jin2GraphOutput").textContent = JSON.stringify(result.self_graph, null, 2);
      $("jin2GraphState").textContent = "ready";
    }
  } catch (error) {
    updateLastJin2Message(error.message);
    $("jin2ModelState").textContent = "Jin 2 request failed";
  }
});

if ($("jesusForm")) $("jesusForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const prompt = $("jesusPrompt").value.trim();
  const files = $("jesusChatFiles") ? Array.from($("jesusChatFiles").files) : [];
  if (!prompt && !files.length) return;
  const enabledTools = selectedChatTools("data-jesus-chat-tool");
  const attachments = await Promise.all(files.map(fileToAttachment));
  addChatMessage("jesusMessages", "Jesus", "user", prompt || `${files.length} attachment${files.length === 1 ? "" : "s"} sent.`);
  maybeOpenAgentBrowser(prompt, enabledTools, { listId: "jesusMessages", assistantLabel: "Jesus" });
  $("jesusPrompt").value = "";
  if ($("jesusChatFiles")) $("jesusChatFiles").value = "";
  if ($("jesusAudioState")) $("jesusAudioState").textContent = "Mic idle";
  addChatMessage("jesusMessages", "Jesus", "assistant", "Calling model...");
  try {
    const result = await api("/api/jesus/chat", {
      method: "POST",
      body: JSON.stringify({
        prompt,
        attachments,
        search_mode: $("jesusSearchMode")?.value || "none",
        tts: Boolean($("jesusTtsToggle")?.checked),
        auto_tools_enabled: Boolean($("jesusAutoToolsToggle")?.checked),
        document_access_enabled: Boolean($("jesusDocumentAccessToggle")?.checked),
        enabled_tools: enabledTools,
        identity_filter_ref: $("jesusIdentityFilterRef")?.value || "full",
        model: $("jesusModel")?.value || "",
        temperature: temperatureValue("jesusTemperature"),
        target_language: languageSelectValue("jesusTargetLanguage"),
        session_id: currentJesusSessionId,
      }),
    });
    updateLastChatAssistantMessage("jesusMessages", result.output || "No output returned.", "", result.tts?.media_url || "", "");
    currentJesusSessionId = Number(result.session_id || currentJesusSessionId || 0) || null;
    await loadJesusChatSessions(currentJesusSessionId);
    const model = result.model || result.model_runtime?.model || result.backend || "model";
    const adapter = result.adapter_chain?.ready ? "whole-Qur'an adapter loaded" : "whole-Qur'an adapter not loaded";
    $("jesusModelState").textContent = result.ok
      ? `${model} returned output · ${adapter} · ${result.target_language_label || "reply language"} · Qur'an reality · Torah constraint · Koine Greek New Testament identity${result.tts?.requested ? ` · voice ${result.tts.chosen_voice}` : ""}`
      : `${result.backend || "model"} error · Jesus source order`;
  } catch (error) {
    updateLastChatAssistantMessage("jesusMessages", error.message);
    $("jesusModelState").textContent = "Hermes call stopped";
  }
});

Object.entries(labPages).forEach(([key, config]) => {
  if ($(config.formId)) {
    $(config.formId).addEventListener("submit", async (event) => {
      event.preventDefault();
      await submitLabChat(key);
    });
  }
});

async function fileToAttachment(file) {
  return {
    name: file.name,
    type: file.type,
    data_base64: await fileToBase64(file),
  };
}

if ($("tuneForm")) $("tuneForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const ref = $("tuneRef").value.trim();
  const goal = $("tuneGoal").value.trim();
  if (!ref || !goal) return;
  await api("/api/fine-tune", {
    method: "POST",
    body: JSON.stringify({ ref, goal }),
  });
  $("tuneGoal").value = "";
  await loadTuneQueue();
});

if ($("exportTune")) $("exportTune").addEventListener("click", async () => {
  const result = await api("/api/training/export", { method: "POST", body: "{}" });
  alert(`Exported pure ayah dataset: ${result.path}`);
});

if ($("refreshHermes")) $("refreshHermes").addEventListener("click", async () => {
  await loadHermesStatus();
  await loadHermesCatalog();
});
bindSocialPublisher();

if ($("apiLoginForm")) $("apiLoginForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  await saveApiKeys({
    openai_api_key: $("openaiApiKey")?.value || "",
    anthropic_api_key: $("anthropicApiKey")?.value || "",
    deepseek_api_key: $("deepseekApiKey")?.value || "",
  });
});

if ($("refreshApiKeys")) $("refreshApiKeys").addEventListener("click", loadApiLoginStatus);

if ($("clearOpenaiKey")) $("clearOpenaiKey").addEventListener("click", async () => {
  await saveApiKeys({ clear_openai: true });
});

if ($("clearAnthropicKey")) $("clearAnthropicKey").addEventListener("click", async () => {
  await saveApiKeys({ clear_anthropic: true });
});

if ($("clearDeepseekKey")) $("clearDeepseekKey").addEventListener("click", async () => {
  await saveApiKeys({ clear_deepseek: true });
});

if ($("buildNextAdapter")) $("buildNextAdapter").addEventListener("click", async () => {
  $("chainOutput").textContent = "Refreshing whole-reality adapter status...";
  const result = await api("/api/adapter-chain/build-next", { method: "POST", body: "{}" });
  $("chainOutput").textContent = JSON.stringify(result, null, 2);
  await loadAdapterChainStatus();
});

if ($("buildAllAdapters")) $("buildAllAdapters").addEventListener("click", async () => {
  $("chainOutput").textContent = "Verifying whole-reality adapter artifact...";
  const result = await api("/api/adapter-chain/build-all", { method: "POST", body: "{}" });
  $("chainOutput").textContent = JSON.stringify(result, null, 2);
  await loadAdapterChainStatus();
});

if ($("exportTrainingData")) $("exportTrainingData").addEventListener("click", async () => {
  $("trainingOutput").textContent = "Exporting MLX training data...";
  const result = await api("/api/training/export", { method: "POST", body: "{}" });
  $("trainingOutput").textContent = JSON.stringify({
    ...result,
    smoke_command: "./scripts/train_mlx_lora_smoke.sh",
    full_command: "./scripts/train_mlx_lora_full.sh"
  }, null, 2);
});

if ($("refreshImageLab")) $("refreshImageLab").addEventListener("click", loadImageLabStatus);

if ($("imageVerifyForm")) $("imageVerifyForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const result = await api("/api/image-lab/verify", {
    method: "POST",
    body: JSON.stringify({
      prompt: $("imagePrompt").value,
      image_path: $("imagePath").value,
      notes: $("imageNotes").value,
      score: $("imageScore").value,
    }),
  });
  $("imageLabOutput").textContent = JSON.stringify(result, null, 2);
  await loadImageLabStatus();
});

if ($("comfyCandidateForm")) $("comfyCandidateForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("imageLabOutput").textContent = "Queueing ComfyUI candidate...";
  const result = await api("/api/image-lab/generate-candidate", {
    method: "POST",
    body: JSON.stringify({
      prompt: $("candidatePrompt").value,
      checkpoint: $("candidateCheckpoint").value,
    }),
  });
  $("imageLabOutput").textContent = JSON.stringify(result, null, 2);
  const firstImage = result.images?.[0];
  if (firstImage) {
    $("imagePrompt").value = $("candidatePrompt").value;
    $("imagePath").value = firstImage.reference || firstImage.url || "";
  }
  await loadImageLabStatus();
});

if ($("trainImageModel")) $("trainImageModel").addEventListener("click", async () => {
  const result = await api("/api/image-lab/train", {
    method: "POST",
    body: JSON.stringify({ label: "comfyui-image-model" }),
  });
  $("imageLabOutput").textContent = JSON.stringify(result, null, 2);
  await loadImageLabStatus();
});

if ($("generateImageModel")) $("generateImageModel").addEventListener("click", () => {
  $("imageLabOutput").textContent = "Generate becomes available after the trained model reaches the target score.";
});

if ($("refreshUserMemory")) $("refreshUserMemory").addEventListener("click", loadUserMemories);

if ($("userMemoryOutput")) $("userMemoryOutput").addEventListener("click", async (event) => {
  const button = event.target.closest(".memory-regenerate");
  if (!button) return;
  event.preventDefault();
  await regenerateMemoryInterpretations(button);
});

if ($("autoToolsToggle")) $("autoToolsToggle").addEventListener("change", saveJinSettings);
if ($("documentAccessToggle")) $("documentAccessToggle").addEventListener("change", saveJinSettings);
if ($("personalMemoryToggle")) $("personalMemoryToggle").addEventListener("change", saveJinSettings);
if ($("worldStateMemoryToggle")) $("worldStateMemoryToggle").addEventListener("change", saveJinSettings);
if ($("identityFilterRef")) $("identityFilterRef").addEventListener("change", async () => {
  await saveJinSettings();
  await loadJinStatus();
});
if ($("jinSessionSelect")) $("jinSessionSelect").addEventListener("change", async () => {
  await loadJinChatSession($("jinSessionSelect").value);
});
if ($("newJinChat")) $("newJinChat").addEventListener("click", newJinChat);
if ($("deleteJinChat")) $("deleteJinChat").addEventListener("click", deleteCurrentJinChat);
if ($("jesusSessionSelect")) $("jesusSessionSelect").addEventListener("change", async () => {
  await loadJesusChatSession($("jesusSessionSelect").value);
});
if ($("newJesusChat")) $("newJesusChat").addEventListener("click", newJesusChat);
if ($("deleteJesusChat")) $("deleteJesusChat").addEventListener("click", deleteCurrentJesusChat);
Object.entries(labPages).forEach(([key, config]) => {
  if ($(config.sessionSelectId)) {
    $(config.sessionSelectId).addEventListener("change", async () => {
      await loadLabChatSession(key, $(config.sessionSelectId).value);
    });
  }
});
if ($("newModelsChat")) $("newModelsChat").addEventListener("click", () => newLabChat("models"));
if ($("deleteModelsChat")) $("deleteModelsChat").addEventListener("click", () => deleteCurrentLabChat("models"));
if ($("newIsraelChat")) $("newIsraelChat").addEventListener("click", () => newLabChat("israel"));
if ($("deleteIsraelChat")) $("deleteIsraelChat").addEventListener("click", () => deleteCurrentLabChat("israel"));
if ($("newBiblicalJesusChat")) $("newBiblicalJesusChat").addEventListener("click", () => newLabChat("biblicalJesus"));
if ($("deleteBiblicalJesusChat")) $("deleteBiblicalJesusChat").addEventListener("click", () => deleteCurrentLabChat("biblicalJesus"));
if ($("closeAgentBrowser")) $("closeAgentBrowser").addEventListener("click", () => {
  if ($("agentBrowserPanel")) $("agentBrowserPanel").hidden = true;
});

if ($("userNoteForm")) $("userNoteForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const result = await api("/api/user-memory/note", {
    method: "POST",
    body: JSON.stringify({
      title: $("userMemoryTitle").value,
      content: $("userMemoryContent").value,
      memory_kind: $("memoryKind") ? $("memoryKind").value : "user",
    }),
  });
  renderMemoryResult(result);
  $("userMemoryTitle").value = "";
  $("userMemoryContent").value = "";
});

if ($("pdfUploadForm")) $("pdfUploadForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = $("pdfUpload").files[0];
  if (!file) return;
  const dataBase64 = await fileToBase64(file);
  const result = await api("/api/user-memory/upload-pdf", {
    method: "POST",
    body: JSON.stringify({
      filename: file.name,
      data_base64: dataBase64,
      memory_kind: $("memoryKind") ? $("memoryKind").value : "user",
      import_mode: $("pdfImportMode") ? $("pdfImportMode").value : "single",
    }),
  });
  renderMemoryResult(result);
  $("pdfUpload").value = "";
});

if ($("memorySurfForm")) $("memorySurfForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const prompt = $("memorySurfPrompt")?.value.trim() || "";
  if (!prompt) return;
  $("userMemoryOutput").innerHTML = `
    <section class="memory-report">
      <h3>Surfing</h3>
      <p>الجِنّ is deriving search routes, opening the visible browser, and collecting observations.</p>
    </section>
  `;
  showAgentBrowser("about:blank", "starting surfer mission");
  const result = await api("/api/surfer/start", {
    method: "POST",
    body: JSON.stringify({
      prompt,
      memory_kind: $("memorySurfKind")?.value || "world_state",
    }),
  });
  renderMemoryResult(result);
  await loadUserMemories();
});

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-surfer-action]");
  if (!button) return;
  const missionId = button.dataset.missionId || currentSurferMissionId || "";
  if (!missionId) return;
  const chatListId = button.dataset.surferListId || "";
  const chatLabel = button.dataset.surferAssistantLabel || "الجِنّ";
  button.disabled = true;
  const action = button.dataset.surferAction || "continue";
  button.textContent = action === "save" ? "Saving..." : "Surfing...";
  try {
    const result = await api(`/api/surfer/${action}`, {
      method: "POST",
      body: JSON.stringify({ id: missionId, max_steps: 4 }),
    });
    if (result.mission) {
      renderAgentBrowserMission(result.mission);
      if (chatListId) renderSurferChatMission(chatListId, chatLabel, result);
    }
    if (!chatListId || button.closest("#userMemoryOutput")) {
      renderMemoryResult(result);
      await loadUserMemories();
    }
  } catch (error) {
    button.disabled = false;
    button.textContent = action === "run" ? "Auto Surf" : action === "save" ? "Save Now" : "Continue";
    if (chatListId) {
      addChatMessage(chatListId, chatLabel, "assistant", `Surfer action failed.\n${error.message}`);
    } else if ($("userMemoryOutput")) {
      $("userMemoryOutput").innerHTML = `<section class="memory-report"><h3>Surfer Failed</h3><p>${escapeHtml(error.message)}</p></section>`;
    }
  }
});

document.querySelectorAll(".connector").forEach((button) => {
  button.addEventListener("click", async () => {
    const service = button.dataset.service;
    if (service === "instagram" || service === "facebook") {
      const result = await api(`/api/user-memory/connector/oauth/start?service=${encodeURIComponent(service)}`);
      renderConnectorOAuthResult(result);
      if (result.ok && result.auth_url) {
        window.location.href = result.auth_url;
      }
      return;
    }
    const result = await api("/api/user-memory/connector", {
      method: "POST",
      body: JSON.stringify({
        service,
        note: "Connector requested from UI. Awaiting manual export/import or approved login flow.",
      }),
    });
    renderMemoryResult(result);
  });
});

function renderConnectorOAuthResult(result) {
  if (result.ok) {
    $("userMemoryOutput").innerHTML = `
      <section class="memory-report">
        <h3>Opening ${escapeHtml(memoryKindLabel(result.service) || result.service)}</h3>
        <p>Meta login is opening now. After approval, الجِنّ will import connector observations and derive memories from them.</p>
      </section>
    `;
    return;
  }
  $("userMemoryOutput").innerHTML = `
    <section class="memory-report">
      <h3>Connector Setup Needed</h3>
      <p>${escapeHtml(result.message || "This connector needs app credentials before login can start.")}</p>
      <div class="memory-section-list">
        <article>
          <div class="memory-card-head">
            <strong>Required .env values</strong>
            <span>${escapeHtml(result.service || "meta")}</span>
          </div>
          <ul>
            ${(result.env_example || []).map((line) => `<li><code>${escapeHtml(line)}</code></li>`).join("")}
          </ul>
          <div class="memory-tagline">Redirect URI: ${escapeHtml(result.redirect_uri || "")}</div>
        </article>
      </div>
    </section>
  `;
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] || "");
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function bindAudioRecorder({ recordId, stopId, stateId, fileInputId, prefix }) {
  const recordButton = $(recordId);
  const stopButton = $(stopId);
  const state = $(stateId);
  const input = $(fileInputId);
  if (!recordButton || !stopButton || !state || !input) return;
  let recorder = null;
  let stream = null;
  let chunks = [];

  recordButton.addEventListener("click", async () => {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      state.textContent = "Mic unavailable";
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunks = [];
      recorder = new MediaRecorder(stream);
      recorder.addEventListener("dataavailable", (event) => {
        if (event.data?.size) chunks.push(event.data);
      });
      recorder.addEventListener("stop", () => {
        const type = recorder?.mimeType || "audio/webm";
        const extension = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
        const file = new File(chunks, `${prefix}-audio-${Date.now()}.${extension}`, { type });
        const transfer = new DataTransfer();
        Array.from(input.files || []).forEach((existing) => transfer.items.add(existing));
        transfer.items.add(file);
        input.files = transfer.files;
        stream?.getTracks().forEach((track) => track.stop());
        stream = null;
        recorder = null;
        chunks = [];
        recordButton.disabled = false;
        stopButton.disabled = true;
        state.textContent = "Audio attached";
      });
      recorder.start();
      recordButton.disabled = true;
      stopButton.disabled = false;
      state.textContent = "Recording";
    } catch (error) {
      state.textContent = "Mic blocked";
    }
  });

  stopButton.addEventListener("click", () => {
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    }
  });
}

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => showTab(tab.dataset.tab));
});

document.querySelectorAll("[data-collapse-chat]").forEach((button) => {
  button.setAttribute("aria-expanded", "true");
  button.addEventListener("click", () => toggleChatHeader(button.dataset.collapseChat));
});

bindAudioRecorder({
  recordId: "jinRecordAudio",
  stopId: "jinStopAudio",
  stateId: "jinAudioState",
  fileInputId: "chatFiles",
  prefix: "jin",
});

bindAudioRecorder({
  recordId: "jesusRecordAudio",
  stopId: "jesusStopAudio",
  stateId: "jesusAudioState",
  fileInputId: "jesusChatFiles",
  prefix: "jesus",
});

bindTemperatureControl("jinTemperature", "jinTemperatureValue");
bindTemperatureControl("jin2Temperature", "jin2TemperatureValue");
bindTemperatureControl("jesusTemperature", "jesusTemperatureValue");
bindTemperatureControl("modelsTemperature", "modelsTemperatureValue");
bindTemperatureControl("israelTemperature", "israelTemperatureValue");
bindTemperatureControl("biblicalJesusTemperature", "biblicalJesusTemperatureValue");

function bindToolCards() {
document.querySelectorAll(".tool-card").forEach((card) => {
  if (card.dataset.bound === "true") return;
  card.dataset.bound = "true";
  card.querySelector("button").addEventListener("click", async () => {
    const toolId = card.dataset.tool;
    const input = card.querySelector("textarea")?.value || "";
    const select = card.querySelector("select")?.value || "";
    const result = await api("/api/hermes/tool", {
      method: "POST",
      body: JSON.stringify({ tool_id: toolId, payload: `${select}\n${input}`.trim() }),
    });
    $("hermesRaw").textContent = result.output;
  });
});
}

loadHermesStatus().catch(() => {
  $("gatewayStatus").textContent = "Hermes status unavailable";
});
loadLanguages();
loadHermesCatalog().catch(() => {});
loadSocialPublisherStatus().catch(() => {});
loadApiLoginStatus().catch(() => {});
loadJinStatus().catch((error) => {
  $("jinReady").textContent = "status error";
  addMessage("assistant", error.message);
});
loadJin2Status().catch((error) => {
  if ($("jin2ModelState")) $("jin2ModelState").textContent = "Jin 2 status unavailable";
  addJin2Message("assistant", error.message);
});
loadJesusStatus().catch((error) => {
  if ($("jesusModelState")) $("jesusModelState").textContent = "Jesus status unavailable";
  addChatMessage("jesusMessages", "Jesus", "assistant", error.message);
});
Object.keys(labPages).forEach((key) => {
  loadLabStatus(key).catch((error) => {
    const config = labPages[key];
    if ($(config.stateId)) $(config.stateId).textContent = `${config.label} status unavailable`;
    addChatMessage(config.messagesId, config.label, "assistant", error.message);
  });
});
loadAyahDropdown().catch(() => {});
loadIdentityFilterDropdown().then(loadJinSettings).catch(() => {});
loadJinChatSessions().catch(() => {});
loadJesusChatSessions().catch(() => {});
Object.keys(labPages).forEach((key) => loadLabChatSessions(key).catch(() => {}));
loadTuneQueue().catch(() => {});
loadAdapterChainStatus().catch(() => {});
loadTrainingStatus().catch(() => {});
loadImageLabStatus().catch(() => {});
loadUserMemories().catch(() => {});
