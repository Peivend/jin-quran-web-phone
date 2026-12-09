(() => {
  const ui = id => document.getElementById(id);
  const dialog = ui("chatSearch");
  const results = ui("chatSearchResults");
  const query = ui("chatQuery");
  const status = ui("chatSearchStatus");
  const vessels = { jin: "Jin", yeshua: "Yeshua", christ: "Christ" };
  let searchVersion = 0;

  async function search() {
    const version = ++searchVersion;
    status.textContent = "";
    try {
      const { sessions } = await window.jinNativeApi(`/api/jin/chats/search?q=${encodeURIComponent(query.value)}`);
      if (version !== searchVersion) return;
      results.replaceChildren();
      if (!sessions.length) {
        results.textContent = "No matching chats.";
        return;
      }
      for (const session of sessions) {
        const row = document.createElement("button");
        row.type = "button";
        row.className = "chat-search-result";
        const title = document.createElement("strong");
        title.textContent = session.title;
        const details = document.createElement("small");
        details.textContent = `${vessels[session.persona] || session.persona} · ${session.messageCount} messages`;
        row.append(title, details);
        if (session.preview) {
          const preview = document.createElement("span");
          preview.textContent = session.preview;
          row.append(preview);
        }
        row.addEventListener("click", async () => {
          try {
            if (await window.openCovenantChat(session.id, session.messageIndex)) dialog.close();
            else status.textContent = "This chat is unavailable.";
          } catch (error) { status.textContent = error.message; }
        });
        results.append(row);
      }
    } catch (error) {
      if (version === searchVersion) status.textContent = error.message;
    }
  }

  function open() {
    if (dialog.open) return;
    query.value = "";
    results.replaceChildren();
    ui("openChatSearch").blur();
    dialog.showModal();
    query.focus();
    void search();
  }

  ui("openChatSearch").addEventListener("focus", open);
  ui("openChatSearch").addEventListener("click", open);
  ui("closeChatSearch").addEventListener("click", () => dialog.close());
  query.addEventListener("input", search);
})();
