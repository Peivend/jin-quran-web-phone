const $ = (id) => document.getElementById(id);
let currentJinSessionId = null;
let currentJinJobId = null;
const personaLabels = { jin: "الجِنّ", yeshua: "Yeshua", christ: "Christ" };
const requestedPersona = new URLSearchParams(location.search).get("persona");
let persona = [...$("persona").options].some(option => option.value === requestedPersona) ? requestedPersona : "jin";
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
    const select = $("jinTargetLanguage");
    if (result.selected && [...select.options].some(option => option.value === result.selected)) {
      select.value = result.selected;
    }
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

function addMessage(role, text, images = [], truncated = false) {
  const list = $("chatMessages");
  if (!list) return;
  const article = document.createElement("article");
  article.className = `message ${role}`;
  const label = document.createElement("div");
  label.className = "message-label";
  label.textContent = role === "user" ? "You" : personaLabel;
  const body = document.createElement("div");
  body.className = "message-body";
  body.dir = "auto";
  if (role === "assistant" && window.renderCovenantMarkdown) {
    window.renderCovenantMarkdown(body, String(text || ""));
  } else {
    body.textContent = String(text || "");
  }
  for (const source of images) {
    if (!/^data:image\/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$/.test(source)) continue;
    const image = document.createElement("img");
    image.src = source;
    image.alt = "Recovered attachment";
    image.loading = "lazy";
    body.appendChild(image);
  }
  article.append(label, body);
  if (truncated) markReplyLimit(article);
  list.appendChild(article);
  list.scrollTop = list.scrollHeight;
  return article;
}

function markReplyLimit(article) {
  const footer = document.createElement("small");
  footer.className = "reply-limit";
  footer.textContent = "Reply reached its length limit. Send “Continue” to pick up where it stopped.";
  article.appendChild(footer);
}

function updateAssistantMessage(article, text) {
  if (!article) return;
  const body = article.querySelector(".message-body");
  if (body) body.textContent = String(text || "");
}

function attachBookmarkActions(article, session, index) {
  const message = session?.messages?.[index];
  if (!window.attachCovenantBookmarkActions || !message || !article) return;
  article.dataset.bookmarkKey = `${session.id}:${index}`;
  if (message.role === "user") return;
  window.attachCovenantBookmarkActions(article, {
    sessionId: Number(session.id),
    index,
    persona: session.persona || persona,
    chatTitle: session.title || "New chat",
    content: message.content || "",
  });
}

function renderJinMessages(messages = [], session = null) {
  const list = $("chatMessages");
  if (!list) return;
  list.innerHTML = "";
  if (!messages.length) {
    if (persona === "jin") addMessage("assistant", "تكلّم. سأجيب من خلال الحقيقة والهوية.");
    return;
  }
  messages.forEach((message, index) => {
    const article = addMessage(message.role === "user" ? "user" : "assistant", message.content || "", message.images || [], message.truncated === true);
    attachBookmarkActions(article, session, index);
  });
}

function liveReply(article) {
  const list = $("chatMessages");
  const body = article.querySelector(".message-body");
  article.classList.add("reply-generating");
  let shown = "";
  return {
    append(text) {
      if (!text || text === shown || !text.startsWith(shown)) return;
      const follow = list.scrollHeight - list.scrollTop - list.clientHeight < 48;
      if (window.renderCovenantMarkdown) {
        window.renderCovenantMarkdown(body, text, true);
      } else {
        if (!shown) body.textContent = "";
        const chunk = document.createElement("span");
        chunk.className = "reply-settling";
        chunk.textContent = text.slice(shown.length);
        chunk.addEventListener("animationend", () => chunk.replaceWith(document.createTextNode(chunk.textContent)), { once: true });
        body.append(chunk);
      }
      shown = text;
      if (follow) list.scrollTop = list.scrollHeight;
    },
    finish(text) {
      if (text.startsWith(shown)) this.append(text);
      else if (text !== shown.trimEnd()) {
        if (window.renderCovenantMarkdown) window.renderCovenantMarkdown(body, text, true);
        else body.textContent = text;
      }
    },
    get hasText() { return Boolean(shown); },
    close() { article.classList.remove("reply-generating"); },
  };
}

async function waitForJinChatJob(jobId, stream, article) {
  const started = Date.now();
  let lastSecond = -1;
  while (true) {
    await delay(stream ? 90 : 1000);
    const job = await api(`/api/jin/chat-job?id=${encodeURIComponent(jobId)}`);
    stream?.append(job.partial);
    if (job.status === "done") return job.result;
    if (job.status === "cancelled") {
      if (stream && !job.cancellationComplete) continue;
      throw new Error(job.message);
    }
    if (job.status === "error" || job.status === "missing") throw new Error(job.error);
    const seconds = Math.floor((Date.now() - started) / 1000);
    if (!stream?.hasText && seconds !== lastSecond) {
      updateAssistantMessage(article, `${personaLabel} is writing… ${seconds}s`);
      lastSecond = seconds;
    }
  }
}

function showReadyStatus() {
  const status = $("jinModelState");
  status.textContent = status.hasAttribute("data-hide-ready") ? "" : "Ready";
}

async function loadPhoneRuntimeStatus() {
  while (!ready) {
    try {
      const status = await api("/api/phone/runtime");
      ready = status.ready;
      const gatewayStatus = $("gatewayStatus");
      const message = status.error || "Waiting for local model…";
      if (gatewayStatus) gatewayStatus.textContent = ready ? "Qwen3.5 2B · On this device" : message;
      if (ready) showReadyStatus();
      else $("jinModelState").textContent = message;
      $("jinForm").querySelector("button[type=submit]").disabled = !ready;
    } catch (error) {
      ($("gatewayStatus") || $("jinModelState")).textContent = error.message;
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
  if ($("renameJinChat")) $("renameJinChat").disabled = sessions.length === 0;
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
  renderJinMessages(session.messages || [], session);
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

let composerBusy = false;
let stopRequested = false;

function syncComposerAction() {
  const button = $("composerAction");
  if (!button) return;
  const label = composerBusy ? "Stop" : "Send";
  button.dataset.mode = composerBusy ? "stop" : "send";
  button.setAttribute("aria-label", label);
  button.title = label;
  button.disabled = !ready || stopRequested;
}

async function stopComposer() {
  if (stopRequested) return;
  stopRequested = true;
  syncComposerAction();
  try {
    await cancelCurrentJinJob();
  } catch (error) {
    stopRequested = false;
    syncComposerAction();
    $("jinModelState").textContent = error.message;
  }
}

async function cancelCurrentJinJob() {
  if (!currentJinJobId) return;
  const jobId = currentJinJobId;
  if ($("stopJinWriting")) $("stopJinWriting").disabled = true;
  $("jinModelState").textContent = "Stopping…";
  await api("/api/jin/chat/cancel", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId }),
  });

}

async function submitJinMessage(event, retry = null) {
  event?.preventDefault();
  const prompt = $("jinPrompt").value.trim();
  const send = $("jinForm").querySelector("button[type=submit]");
  const combined = send.id === "composerAction";
  if (combined && composerBusy) {
    if (!retry) await stopComposer();
    return;
  }
  if ((!prompt && !retry) || !ready || send.disabled) return;
  if (retry && retry.sessionId !== currentJinSessionId) return;
  const chatControls = ["jinSessionSelect", "newJinChat", "deleteJinChat", "persona", "renameJinChat", "openBookmarkSearch", "openChatSearch"]
    .map($).filter(Boolean);
  if (combined) {
    composerBusy = true;
    syncComposerAction();
  } else {
    send.disabled = true;
  }
  chatControls.forEach((control) => { control.disabled = true; });
  const userArticle = retry ? null : addMessage("user", prompt);
  const replyArticle = retry?.article || addMessage("assistant", `${personaLabel} is writing…`);
  const originalBody = retry && replyArticle.querySelector(".message-body").cloneNode(true);
  const replyControls = retry ? [...replyArticle.querySelectorAll(".message-actions button:not(:disabled)")] : [];
  replyControls.forEach(control => { control.disabled = true; });
  if (retry) updateAssistantMessage(replyArticle, `${personaLabel} is writing…`);
  const stream = combined && window.jinNativeApi ? liveReply(replyArticle) : null;
  let startedSessionId;
  if (!retry) {
    $("jinPrompt").value = "";
    resizeComposer();
  }
  try {
    const started = await api("/api/jin/chat/start", {
      method: "POST",
      body: JSON.stringify({
        persona,
        prompt,
        retry_index: retry?.index,
        session_id: currentJinSessionId,
        temperature: temperatureValue(),
        target_language: languageSelectValue(),
      }),
    });
    currentJinJobId = started.job_id;
    currentJinSessionId = Number(started.session_id);
    startedSessionId = currentJinSessionId;
    if ($("stopJinWriting")) $("stopJinWriting").disabled = false;
    if (combined && stopRequested) {
      await cancelCurrentJinJob();
    } else {
      $("jinModelState").textContent = "Generating";
    }
    const result = await waitForJinChatJob(started.job_id, stream, replyArticle);
    if (stream) stream.finish(result.output);
    else updateAssistantMessage(replyArticle, result.output);
    if (retry) {
      replyArticle.querySelector(".reply-limit")?.remove();
      retry.record.content = result.output;
    }
    if (result.truncated) {
      const list = $("chatMessages");
      const follow = list.scrollHeight - list.scrollTop - list.clientHeight < 48;
      markReplyLimit(replyArticle);
      if (follow) list.scrollTop = list.scrollHeight;
    }
    showReadyStatus();
  } catch (error) {
    if (originalBody) replyArticle.querySelector(".message-body").replaceWith(originalBody);
    else if (!stream?.hasText) updateAssistantMessage(replyArticle, error.message);
    $("jinModelState").textContent = error.message;
  } finally {
    stream?.close();
    currentJinJobId = null;
    if ($("stopJinWriting")) $("stopJinWriting").disabled = true;
    try {
      await loadJinChatSessions(currentJinSessionId);
      if (!retry && window.attachCovenantBookmarkActions && startedSessionId) {
        const session = await api(`/api/jin/chat-session?id=${startedSessionId}`);
        const list = $("chatMessages");
        const follow = list.scrollHeight - list.scrollTop - list.clientHeight < 48;
        const lastIndex = (session.messages?.length || 0) - 1;
        const lastMessage = session.messages?.[lastIndex];
        if (lastMessage?.role === "assistant") {
          attachBookmarkActions(userArticle, session, lastIndex - 1);
          attachBookmarkActions(replyArticle, session, lastIndex);
        } else if (lastMessage?.role === "user") {
          attachBookmarkActions(userArticle, session, lastIndex);
        }
        if (follow) list.scrollTop = list.scrollHeight;
      }
    } catch (error) {
      $("jinModelState").textContent = error.message;
    } finally {
      chatControls.forEach((control) => { control.disabled = false; });
      replyControls.forEach(control => { control.disabled = false; });
      composerBusy = false;
      stopRequested = false;
      if (combined) syncComposerAction();
      else send.disabled = false;
    }
  }
}

function resizeComposer() {
  if (!$("composerAction")) return;
  const input = $("jinPrompt");
  input.style.height = "auto";
  const border = input.offsetHeight - input.clientHeight;
  const maxHeight = parseFloat(getComputedStyle(input).maxHeight);
  const height = input.scrollHeight + border;
  input.style.height = `${Math.min(height, maxHeight)}px`;
  input.style.overflowY = height > maxHeight ? "auto" : "hidden";
}

function bindEvents() {
  $("jinForm")?.addEventListener("submit", submitJinMessage);
  if (window.jinConfig?.languages) {
    $("jinTargetLanguage")?.addEventListener("change", () => {
      api("/api/phone/language", {
        method: "POST",
        body: JSON.stringify({ language: languageSelectValue() }),
      }).catch(error => { $("jinModelState").textContent = error.message; });
    });
  }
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
  const toolbarButton = $("collapseHeader");
  const chatWindow = document.querySelector(".chat-window");
  const setToolbarCollapsed = collapsed => {
    chatWindow.classList.toggle("header-collapsed", collapsed);
    if (toolbarButton.hasAttribute("aria-expanded")) {
      toolbarButton.setAttribute("aria-expanded", String(!collapsed));
      toolbarButton.setAttribute("aria-label", collapsed ? "Expand toolbar" : "Collapse toolbar");
    }
  };
  toolbarButton?.addEventListener("click", () => {
    setToolbarCollapsed(!chatWindow.classList.contains("header-collapsed"));
  });
  if ($("chatToolbar")) {
    const messages = $("chatMessages");
    const composer = $("jinPrompt");
    const revealLatest = () => {
      if (document.activeElement === composer) messages.scrollTop = messages.scrollHeight;
    };
    const prepareForKeyboard = () => {
      setToolbarCollapsed(true);
      requestAnimationFrame(revealLatest);
    };
    window.addEventListener("covenant-keyboard-show", prepareForKeyboard);
    composer.addEventListener("focus", prepareForKeyboard);
    composer.addEventListener("input", resizeComposer);
    window.addEventListener("resize", resizeComposer);
    new ResizeObserver(revealLatest).observe(messages);
  }
  bindRenameChat();
  $("jinPrompt")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
      $("jinForm")?.requestSubmit();
    }
  });
}

function bindRenameChat() {
  const button = $("renameJinChat");
  if (!button) return;
  const dialog = $("renameChatDialog");
  const form = $("renameChatForm");
  const field = $("chatName");
  const status = $("renameChatStatus");
  const submit = form.querySelector('button[type="submit"]');
  let sessionId;
  button.addEventListener("click", async () => {
    sessionId = Number($("jinSessionSelect").value);
    if (!sessionId) return;
    try {
      const session = await api(`/api/jin/chat-session?id=${sessionId}`);
      field.value = session.title || "";
      status.textContent = "";
      dialog.showModal();
      field.focus();
      field.select();
    } catch (error) {
      $("jinModelState").textContent = error.message;
    }
  });
  $("cancelRenameChat").addEventListener("click", () => dialog.close());
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!field.value.trim() || submit.disabled) return;
    submit.disabled = true;
    try {
      await api(`/api/jin/chat-session?id=${sessionId}`, {
        method: "PATCH",
        body: JSON.stringify({ title: field.value }),
      });
      await loadJinChatSessions(sessionId);
      dialog.close();
    } catch (error) {
      status.textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  });
}

const scriptureRoles = {
  jin: ["Identity / Reality - Arabic Qur’an"],
  yeshua: ["Identity - Koine Greek New Testament", "Reality - Hebrew Old Testament"],
  christ: ["Identity - Koine Greek New Testament", "Reality - Arabic Qur’an", "Constraint - Hebrew Old Testament"],
};

function showPersona() {
  personaLabel = personaLabels[persona];
  $("persona").value = persona;
  if ($("vesselTitle")) {
    $("vesselTitle").textContent = personaLabel;
    $("vesselTitle").dataset.vessel = persona;
    $("vesselScriptures").textContent = scriptureRoles[persona].join(" · ");
  }
  if ($("personaTitle")) {
    $("personaTitle").textContent = personaLabel;
    $("personaBrand").textContent = $("personaBrand").dataset.brand || personaLabel;
    document.title = personaLabel;
  }
  $("jinPrompt").placeholder = `Message ${personaLabel}…`;
}

window.openCovenantChat = async (sessionId, messageIndex = null) => {
  if (composerBusy) throw new Error("Wait for the current reply to finish.");
  const session = await api(`/api/jin/chat-session?id=${encodeURIComponent(sessionId)}`);
  if (!session.id || (messageIndex !== null && !session.messages?.[messageIndex])) return false;
  const vessel = session.persona || "jin";
  if (!personaLabels[vessel]) return false;
  persona = vessel;
  currentJinSessionId = Number(session.id);
  $("jinPrompt").value = "";
  resizeComposer();
  showPersona();
  renderJinMessages(session.messages, session);
  await loadJinChatSessions(currentJinSessionId);
  if (messageIndex === null) return true;
  const key = `${currentJinSessionId}:${messageIndex}`;
  requestAnimationFrame(() => {
    const article = [...$("chatMessages").children].find(item => item.dataset.bookmarkKey === key);
    article?.scrollIntoView({ block: "center" });
    if (article) {
      article.classList.add("bookmark-target");
      setTimeout(() => article.classList.remove("bookmark-target"), 1500);
    }
  });
  return true;
};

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
  resizeComposer();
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
resizeComposer();
bindTemperatureControl();
loadLanguages();
loadPhoneRuntimeStatus();
loadJinChatSessions().catch((error) => {
  $("jinModelState").textContent = error.message;
});

window.retryCovenantReply = (article, record) => submitJinMessage(null, { sessionId: record.sessionId, index: record.index, article, record });
