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

  function native(action, args = {}) {
    return new Promise((resolve, reject) => {
      const id = nextCall++;
      const message = { id, action, ...args };
      calls.set(id, { resolve, reject });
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

  let state;
  async function load() {
    if (!state) state = JSON.parse(await native("readChats") || '{"next_id":1,"sessions":[]}');
    return state;
  }

  const loaded = load();
  const save = () => native("writeChats", { content: JSON.stringify(state) });
  function newSession(persona, title) {
    const session = { id: state.next_id++, persona, title, messages: [], updated_at: Date.now() };
    state.sessions.push(session);
    return session;
  }

  async function generate(job, session, body) {
    try {
      const language = body.target_language === "auto"
        ? inferLanguage(body.prompt)
        : document.getElementById("jinTargetLanguage").selectedOptions[0].textContent;
      const instruction = `Answer directly in ${language}. Do not create a translation section.\n\nUser:\n${body.prompt}`;
      const isJin = session.persona === "jin";
      const output = (await native("generate", {
        system: isJin ? "" : window.jinConfig.yeshua,
        prompt: isJin ? `${window.jinConfig.jin}\n\n${instruction}` : instruction,
        temperature: body.temperature,
      })).trim();
      if (job.status === "cancelled") return;
      if (!output) throw new Error("The local model returned an empty answer.");
      session.messages.push({ role: "assistant", content: output });
      session.updated_at = Date.now();
      await save();
      if (job.status === "running") {
        Object.assign(job, { status: "done", result: { output } });
      }
    } catch (error) {
      if (job.status === "running") Object.assign(job, { status: "error", error: error.message });
    } finally {
      activeJob = null;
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
    if (url.pathname === "/api/languages") throw new Error("Use the bundled language list.");
    await loaded;
    const session = state.sessions.find((item) => item.id === id);
    switch (url.pathname) {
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
        if (options.method === "DELETE") {
          state.sessions = state.sessions.filter((item) => item.id !== id);
          await save();
          return { ok: !!session };
        }
        return session || {};
      case "/api/jin/chat/start": {
        if (activeJob) throw new Error("The previous generation is still stopping.");
        const existing = state.sessions.find((item) => item.id === body.session_id && item.persona === body.persona);
        const chat = existing || newSession(body.persona, body.prompt.replace(/\s+/g, " ").slice(0, 48));
        chat.messages.push({ role: "user", content: body.prompt });
        chat.updated_at = Date.now();
        await save();
        jobs.clear();
        const jobId = String(nextJob++);
        const job = { status: "running" };
        jobs.set(jobId, job);
        activeJob = job;
        void generate(job, chat, body);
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
