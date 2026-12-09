(() => {
  const ui = id => document.getElementById(id);
  const native = window.jinNativeRequest;
  const editor = ui("bookmarkEditor");
  const search = ui("bookmarkSearch");
  const results = ui("bookmarkResults");
  const form = ui("bookmarkForm");
  const vessels = { jin: "Jin", yeshua: "Yeshua", christ: "Christ" };
  const attached = new WeakMap();
  let bookmarks;
  let editing;
  let saving = false;

  const loaded = native("readBookmarks").then(raw => {
    bookmarks = raw ? JSON.parse(raw) : [];
    return bookmarks;
  });
  function report(error) { ui("jinModelState").textContent = error.message; }
  loaded.catch(report);

  function button(icon, label) {
    const element = document.createElement("button");
    element.type = "button";
    element.className = "message-icon";
    element.append(ui(icon).content.cloneNode(true));
    element.setAttribute("aria-label", label);
    element.title = label;
    return element;
  }

  function paint(article, icon) {
    const entry = bookmarks.find(item => item.key === article.dataset.bookmarkKey);
    icon.classList.toggle("has-bookmark", Boolean(entry));
    icon.style.setProperty("--bookmark-color", entry?.color || "");
    icon.setAttribute("aria-label", entry ? "Edit bookmark" : "Bookmark message");
    icon.title = entry ? "Edit bookmark" : "Bookmark message";
  }

  window.attachCovenantBookmarkActions = (article, record) => {
    if (!article || attached.has(article)) return;
    const key = `${record.sessionId}:${record.index}`;
    article.dataset.bookmarkKey = key;
    const controls = document.createElement("div");
    controls.className = "message-actions";

    const bookmark = button("bookmarkIcon", "Bookmark message");
    bookmark.classList.add("message-bookmark");
    const copy = button("copyIcon", "Copy message");
    const retry = button("retryIcon", "Retry reply");
    retry.classList.add("message-retry");
    retry.addEventListener("click", () => window.retryCovenantReply(article, record));
    controls.append(retry, bookmark, copy);
    article.append(controls);
    attached.set(article, bookmark);
    loaded.then(() => paint(article, bookmark)).catch(() => { bookmark.disabled = true; });

    bookmark.addEventListener("click", async () => {
      try {
        await loaded;
        const entry = bookmarks.find(item => item.key === key);
        editing = { ...record, key };
        ui("bookmarkTitle").value = entry?.title || "";
        ui("bookmarkNotes").value = entry?.notes || "";
        ui("bookmarkColor").value = entry?.color || "#f0c060";
        ui("deleteBookmark").hidden = !entry;
        ui("bookmarkEditorStatus").textContent = "";
        editor.showModal();
      } catch (error) { report(error); }
    });

    copy.addEventListener("click", async () => {
      try {
        const text = article.querySelector(".message-body").innerText;
        await native("copyText", { text });
        copy.classList.add("copied");
        copy.setAttribute("aria-label", "Copied");
        setTimeout(() => {
          copy.classList.remove("copied");
          copy.setAttribute("aria-label", "Copy message");
        }, 1200);
      } catch (error) { report(error); }
    });
  };

  function renderSearch() {
    if (!bookmarks) return;
    const terms = ui("bookmarkQuery").value.toLocaleLowerCase().trim().split(/\s+/u).filter(Boolean);
    const matches = [...bookmarks].reverse().filter(item => {
      const corpus = [item.title, item.notes, item.content, item.chatTitle, vessels[item.persona]].join(" ").toLocaleLowerCase();
      return terms.every(term => corpus.includes(term));
    });
    results.replaceChildren();
    if (!matches.length) {
      results.textContent = bookmarks.length ? "No matching bookmarks." : "No bookmarks yet.";
      return;
    }
    for (const item of matches) {
      const result = document.createElement("button");
      result.type = "button";
      result.className = "bookmark-result";
      const dot = document.createElement("span");
      dot.className = "bookmark-dot";
      dot.style.backgroundColor = item.color;
      dot.setAttribute("aria-hidden", "true");
      const title = document.createElement("strong");
      title.textContent = item.title;
      const description = document.createElement("small");
      description.textContent = [vessels[item.persona], item.chatTitle].filter(Boolean).join(" · ");
      const preview = document.createElement("span");
      preview.textContent = (item.notes || item.content).slice(0, 180);
      result.append(dot, title, description, preview);
      result.addEventListener("click", async () => {
        try {
          if (await window.openCovenantChat(item.sessionId, item.index)) {
            search.close();
          } else {
            ui("bookmarkSearchStatus").textContent = "The original chat is unavailable.";
            ui("bookmarkPreview").textContent = item.content;
          }
        } catch (error) { ui("bookmarkSearchStatus").textContent = error.message; }
      });
      results.append(result);
    }
  }

  async function save(next) {
    if (saving) return;
    saving = true;
    const submit = form.querySelector('button[type="submit"]');
    submit.disabled = true;
    ui("deleteBookmark").disabled = true;
    try {
      await native("writeBookmarks", { content: JSON.stringify(next) });
      bookmarks = next;
      for (const article of document.querySelectorAll("[data-bookmark-key]")) {
        const icon = attached.get(article);
        if (icon) paint(article, icon);
      }
      editor.close();
    } catch (error) {
      ui("bookmarkEditorStatus").textContent = error.message;
    } finally {
      submit.disabled = false;
      ui("deleteBookmark").disabled = false;
      saving = false;
    }
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    const title = ui("bookmarkTitle").value.trim();
    if (!editing || !title) return;
    const entry = {
      ...editing, title,
      notes: ui("bookmarkNotes").value.trim(),
      color: ui("bookmarkColor").value,
    };
    void save([...bookmarks.filter(item => item.key !== entry.key), entry]);
  });
  ui("deleteBookmark").addEventListener("click", () => {
    if (editing) void save(bookmarks.filter(item => item.key !== editing.key));
  });
  ui("closeBookmarkEditor").addEventListener("click", () => editor.close());
  ui("closeBookmarkSearch").addEventListener("click", () => search.close());
  const openSearch = async () => {
    if (search.open) return;
    ui("bookmarkQuery").value = "";
    ui("bookmarkSearchStatus").textContent = "";
    ui("bookmarkPreview").textContent = "";
    results.replaceChildren();
    ui("openBookmarkSearch").blur();
    search.showModal();
    ui("bookmarkQuery").focus();
    try {
      await loaded;
      renderSearch();
    } catch (error) { ui("bookmarkSearchStatus").textContent = error.message; }
  };
  ui("openBookmarkSearch").addEventListener("focus", openSearch);
  ui("openBookmarkSearch").addEventListener("click", openSearch);
  ui("bookmarkQuery").addEventListener("input", () => {
    ui("bookmarkSearchStatus").textContent = "";
    ui("bookmarkPreview").textContent = "";
    renderSearch();
  });
})();
