(() => {
  const calls = new Map();
  let nextCall = 1;
  let nextJob = 1;
  const jobs = new Map();
  let activeJob = null;

  window.jinNativeReply = (id, value, error) => {
    const call = calls.get(id);
    if (!call) return;
    calls.delete(id);
    if (error) call.reject(new Error(error));
    else call.resolve(value);
  };

  window.jinNativeDelta = (id, text) => calls.get(id)?.onDelta?.(text);

  function native(action, args = {}, onDelta) {
    return new Promise((resolve, reject) => {
      const id = nextCall++;
      const message = { id, action, ...args };
      calls.set(id, { resolve, reject, onDelta });
      try {
        if (window.JinAndroid) window.JinAndroid.request(JSON.stringify(message));
        else window.webkit.messageHandlers.jin.postMessage(message);
      } catch (error) {
        calls.delete(id);
        reject(error);
      }
    });
  }

  window.jinNativeRequest = native;

  function inferLanguage(text) {
    if (/(فارسی|فارسي|برای|چگونه|چیست|می|نمی|است|های|پ|چ|ژ|گ)/u.test(text)) return "Persian / Farsi";
    if (/[\u0600-\u06ff]/u.test(text)) return "Arabic";
    if (/[\u0590-\u05ff]/u.test(text)) return "Hebrew";
    if (/[\u0370-\u03ff\u1f00-\u1fff]/u.test(text)) return "Koine Greek";
    if (/[\u3400-\u9fff]/u.test(text)) return "Chinese";
    if (/\b(og|ikke|jeg|du|det|hva|hvordan|norsk|bokm[aå]l)\b/i.test(text)) return "Norwegian Bokmal";
    if (/\b(y|que|como|donde|para|usted|quiero)\b|español/i.test(text)) return "Spanish";
    return "English";
  }

  const languageReminders = {
    ar: "أجب بالعربية فقط.",
    fa: "فقط به زبان فارسی پاسخ بده.",
    en: "Respond entirely in English.",
    es: "Responde únicamente en español.",
    nb: "Svar bare på norsk bokmål.",
    zh: "请只用中文回答。",
    he: "השב בעברית בלבד.",
    grc: "Ἀπόκριναι μόνον Ἑλληνιστὶ τῇ κοινῇ.",
  };

  let state;
  async function load() {
    if (!state) state = JSON.parse(await native("readChats") || '{"next_id":1,"sessions":[]}');
    return state;
  }

  const loaded = load();
  const save = () => native("writeChats", { content: JSON.stringify(state) });
  function newSession(persona, title) {
    const session = { id: state.next_id++, persona, title, messages: [], updated_at: Date.now() };
    if (window.jinConfig.sessionConversation) session.pendingTitle = true;
    state.sessions.push(session);
    return session;
  }

  function conversationHistory(messages) {
    const earlier = messages.slice(0, -1).filter(message =>
      (message.role === "user" || message.role === "assistant") && message.content?.trim());
    if (!earlier.length) return [];
    const recent = earlier.slice(-8);
    const opening = earlier.length > recent.length ? earlier.find(message => message.role === "user") : null;
    return (opening && !recent.includes(opening) ? [opening, ...recent] : recent)
      .map(({ role, content, truncated, replyLanguage }) => ({
        role, replyLanguage, content: truncated ? content.slice(-320) : content.slice(0, 320),
      }));
  }

  async function nameChat(session, language) {
    const first = session.messages.find(message => message.role === "user")?.content;
    if (!first) return;
    try {
      const result = await native("generate", {
        system: `Write a short chat title in ${language}. Use at most six words. Return only the title.`,
        prompt: first.slice(0, 900),
        temperature: 0,
        maxTokens: 32,
      });
      const title = result.trim().split(/\r?\n/, 1)[0].replace(/^["“‘#\s]+|["”’\s]+$/gu, "").slice(0, 100);
      if (title && session.pendingTitle) {
        session.title = title;
        delete session.pendingTitle;
        await save();
      }
    } catch {
      // Keep the existing title and retry after a later reply.
    }
  }

  async function generate(job, session, body, historyMessages = session.messages) {
    let answerSaved = false;
    try {
      const config = window.jinConfig;
      const selectedLanguage = body.target_language;
      const language = selectedLanguage === "auto" || !selectedLanguage
        ? inferLanguage(body.prompt)
        : config.languages?.[selectedLanguage]?.label ||
          document.getElementById("jinTargetLanguage").selectedOptions[0]?.textContent || "English";
      const memory = await window.covenantMemoryContext?.(body.prompt);
      const languageInstruction = `Answer directly in ${language}. Do not create a translation section.`;
      const instruction = [languageInstruction, memory, `User:\n${body.prompt}`].filter(Boolean).join("\n\n");
      if (job.status === "cancelled") return;
      const isJin = session.persona === "jin";
      const usesRoles = config.sessionConversation;
      const explicitLanguage = selectedLanguage && selectedLanguage !== "auto";
      const turns = usesRoles ? conversationHistory(historyMessages) : [];
      const hasOtherLanguage = explicitLanguage && turns.some(turn =>
        turn.role === "assistant" && turn.replyLanguage !== language);
      const earlierContext = hasOtherLanguage
        ? `The following is background from this same conversation. Keep its facts but use the currently selected language, regardless of the language in these excerpts.\n${JSON.stringify(turns.map(({ role, content }) => ({ role, content })))}`
        : "";
      const selectedLanguageInstruction = explicitLanguage
        ? `Reply language selected by the user: ${language}. Use ${language} for the entire reply. ${languageReminders[selectedLanguage] || ""}`
        : languageInstruction;
      const system = usesRoles
        ? [config[session.persona],
           "The user is the person chatting with you.",
           earlierContext, memory, selectedLanguageInstruction].filter(Boolean).join("\n\n")
        : isJin ? "" : config[session.persona];
      const request = {
        system,
        prompt: usesRoles
          ? explicitLanguage ? `${body.prompt}\n\n[Reply language: ${language}. ${languageReminders[selectedLanguage] || ""}]` : body.prompt
          : isJin ? `${config.jin}\n\n${instruction}` : instruction,
        temperature: body.temperature,
        history: hasOtherLanguage ? [] : turns,
        stream: usesRoles,
        maxTokens: usesRoles ? 1536 : 768,
        scripturePersona: session.persona,
      };
      const segmentLimit = usesRoles ? 4 : 1;
      let output = "";
      let truncated = false;
      for (let segment = 0; segment < segmentLimit && job.status === "running"; segment++) {
        const previous = output;
        const prefix = segment ? [...previous].slice(-1500).join("") : "";
        try {
          const response = await native("generate", { ...request, assistantPrefix: prefix }, chunk => {
            if (job.status === "running") job.partial = ((job.partial || "") + chunk).trimStart();
          });
          if (job.status !== "running") return;
          const added = typeof response === "string" ? response : response.output;
          truncated = typeof response === "object" && response.truncated === true;
          output = previous + added;
          if (!truncated || !added.trim()) break;
        } catch (error) {
          if (job.retryIndex !== undefined || !previous || job.status === "cancelled") throw error;
          output = job.partial || previous;
          truncated = true;
          break;
        }
      }
      output = output.trim();
      if (job.status === "cancelled") return;
      if (!output) throw new Error("The local model returned an empty answer.");
      const reply = { role: "assistant", content: output, truncated, replyLanguage: language };
      if (job.retryIndex !== undefined) {
        const original = session.messages[job.retryIndex];
        const updatedAt = session.updated_at;
        job.status = "saving";
        session.messages[job.retryIndex] = reply;
        session.updated_at = Date.now();
        try {
          await save();
        } catch (error) {
          session.messages[job.retryIndex] = original;
          session.updated_at = updatedAt;
          throw error;
        }
        Object.assign(job, { status: "done", result: { output, truncated } });
        return;
      }
      session.messages.push(reply);
      answerSaved = true;
      session.updated_at = Date.now();
      await save();
      if (job.status === "running" && session.pendingTitle) await nameChat(session, language);
      if (job.status === "running") {
        Object.assign(job, { status: "done", result: { output, truncated } });
      }
    } catch (error) {
      if (job.status !== "cancelled") Object.assign(job, { status: "error", error: error.message });
    } finally {
      try {
        if (job.status === "cancelled" && !answerSaved && job.retryIndex === undefined && job.partial?.trim()) {
          session.messages.push({ role: "assistant", content: job.partial.trim() });
          session.updated_at = Date.now();
          await save();
        }
      } catch (error) {
        job.message = error.message;
      } finally {
        if (job.status === "cancelled") job.cancellationComplete = true;
        activeJob = null;
      }
    }
  }

  window.jinNativeApi = async (path, options = {}) => {
    const url = new URL(path, "https://jin.local");
    const body = JSON.parse(options.body || "{}");
    const id = Number(url.searchParams.get("id"));
    if (url.pathname === "/api/phone/runtime") {
      const status = await native("status");
      const setup = document.getElementById("modelSetup");
      setup.hidden = status.ready;
      document.getElementById("importModel").disabled = !!status.busy;
      document.getElementById("modelSetupMessage").textContent =
        status.error || (status.busy ? "Verifying and importing the 2B model…" : "Download the 2B model once, then import the GGUF file.");
      return status;
    }
    if (url.pathname === "/api/languages") {
      const languages = window.jinConfig.languages;
      if (!languages) throw new Error("Use the bundled language list.");
      await loaded;
      return {
        languages: Object.entries(languages).map(([code, value]) => ({ code, label: value.label })),
        selected: state.replyLanguage,
      };
    }
    await loaded;
    if (url.pathname === "/api/phone/language" && options.method === "POST") {
      if (!window.jinConfig.languages?.[body.language]) throw new Error("Choose a supported language.");
      state.replyLanguage = body.language;
      await save();
      return { ok: true };
    }
    const session = state.sessions.find((item) => item.id === id);
    switch (url.pathname) {
      case "/api/jin/chats/search": {
        const query = (url.searchParams.get("q") || "").trim().toLocaleLowerCase();
        const terms = query.split(/\s+/u).filter(Boolean);
        const sessions = state.sessions.slice().sort((a, b) => b.updated_at - a.updated_at)
          .flatMap(session => {
            const title = session.title || "New chat";
            const titleMatches = terms.every(term => title.toLocaleLowerCase().includes(term));
            const matchingMessage = titleMatches ? null : session.messages.find(message => {
              const content = (message.content || "").toLocaleLowerCase();
              return terms.every(term => content.includes(term));
            });
            if (!titleMatches && !matchingMessage) return [];
            const content = matchingMessage?.content || "";
            const offset = Math.max(0, content.toLocaleLowerCase().indexOf(terms[0]) - 45);
            return [{
              id: session.id, title, persona: session.persona || "jin",
              messageCount: session.messages.length, preview: content.slice(offset, offset + 160),
              messageIndex: matchingMessage ? session.messages.indexOf(matchingMessage) : null,
            }];
          });
        return { sessions };
      }
      case "/api/jin/chats":
        return { sessions: state.sessions
          .filter((item) => item.persona === url.searchParams.get("persona"))
          .sort((a, b) => b.updated_at - a.updated_at)
          .map((item) => ({ ...item, message_count: item.messages.length })) };
      case "/api/jin/chats/new": {
        const created = newSession(body.persona, body.title);
        await save();
        return created;
      }
      case "/api/jin/chat-session":
        if (options.method === "PATCH") {
          const title = String(body.title || "").trim().slice(0, 100);
          if (!session || !title) throw new Error("Enter a chat name.");
          session.title = title;
          delete session.pendingTitle;
          await save();
          return { ok: true };
        }
        if (options.method === "DELETE") {
          state.sessions = state.sessions.filter((item) => item.id !== id);
          await save();
          return { ok: !!session };
        }
        return session || {};
      case "/api/jin/chat/start": {
        if (activeJob) throw new Error("The previous generation is still stopping.");
        const existing = state.sessions.find((item) => item.id === body.session_id && item.persona === body.persona);
        const retryIndex = body.retry_index;
        let historyMessages;
        if (retryIndex !== undefined) {
          if (!Number.isInteger(retryIndex) || existing?.messages[retryIndex]?.role !== "assistant") {
            throw new Error("This reply is no longer available to retry.");
          }
          historyMessages = existing.messages.slice(0, retryIndex);
          const promptIndex = historyMessages.findLastIndex(message => message.role === "user");
          if (promptIndex < 0 || !historyMessages[promptIndex].content?.trim()) {
            throw new Error("This reply has no original user message.");
          }
          historyMessages = historyMessages.slice(0, promptIndex + 1);
          body.prompt = historyMessages[promptIndex].content;
        }
        const chat = existing || newSession(body.persona, body.prompt.replace(/\s+/g, " ").slice(0, 48));
        if (retryIndex === undefined) {
          chat.messages.push({ role: "user", content: body.prompt });
          chat.updated_at = Date.now();
          await save();
        }
        jobs.clear();
        const jobId = String(nextJob++);
        const job = { status: "running", retryIndex };
        jobs.set(jobId, job);
        activeJob = job;
        void generate(job, chat, body, historyMessages);
        return { job_id: jobId, session_id: chat.id };
      }
      case "/api/jin/chat-job":
        return jobs.get(String(id)) || { status: "missing", error: "Chat job is missing." };
      case "/api/jin/chat/cancel": {
        const job = jobs.get(String(body.job_id));
        if (job?.status === "running") {
          Object.assign(job, { status: "cancelled", message: "Stopped." });
          await native("cancel");
        }
        return {};
      }
      default:
        throw new Error("Unknown request.");
    }
  };

  for (const [id, action] of [["downloadModel", "download"], ["importModel", "import"]]) {
    document.getElementById(id).addEventListener("click", async () => {
      try {
        await native(action);
      } catch (error) {
        document.getElementById("modelSetupMessage").textContent = error.message;
      }
    });
  }
})();
