(() => {
  const ui = id => document.getElementById(id);
  const tabs = [...document.querySelectorAll("[data-page]")];
  const selection = ui("readerSelection");
  const bookmarks = ui("readerBookmarks");
  const text = ui("readerText");
  const surah = ui("recitationSurah");
  const ayah = ui("recitationAyah");
  const audio = ui("recitationAudio");
  const status = ui("recitationStatus");
  const quran = new Map();
  for (const { surah, ayah, text } of window.kitabQuran) {
    if (!quran.has(String(surah))) quran.set(String(surah), []);
    quran.get(String(surah)).push([ayah, text]);
  }
  for (const select of [selection, surah]) {
    select.replaceChildren(...[...quran.keys()].map(key => new Option(`Surah ${key}`, key)));
  }

  let page = "home";
  let state;
  const load = window.jinNativeRequest("readReader").then(raw => {
    const stored = JSON.parse(raw || "{}");
    const reading = { surah: 1, ayah: 1, bookmarks: [], ...stored.quran };
    state = {
      ...stored,
      quran: reading,
      recitation: { surah: reading.surah, ayah: reading.ayah, seconds: 0, ...stored.recitation },
    };
  });

  function report(error) { ui("gatewayStatus").textContent = error.message; }
  function save() {
    window.jinNativeRequest("writeReader", { content: JSON.stringify(state) }).catch(report);
  }

  function currentVerse() {
    const top = text.getBoundingClientRect().top;
    const verse = [...text.children].find(element => element.getBoundingClientRect().bottom > top + 1);
    return Number(verse?.dataset.verse || 1);
  }

  function bookmarkList() {
    bookmarks.replaceChildren(new Option("Saved bookmarks", ""));
    state.quran.bookmarks.forEach((bookmark, index) => {
      bookmarks.add(new Option(bookmark.title || `${bookmark.surah}:${bookmark.ayah}`, String(index)));
    });
  }

  function render(verse = 1) {
    text.replaceChildren(...(quran.get(selection.value) || []).map(([number, content]) => {
      const row = document.createElement("p");
      row.dataset.verse = number;
      const label = document.createElement("small");
      label.textContent = number;
      row.append(label, document.createTextNode(content));
      return row;
    }));
    const anchor = [...text.children].find(row => Number(row.dataset.verse) === verse);
    text.scrollTop = anchor ? anchor.offsetTop - text.offsetTop : 0;
  }

  function rememberPosition() {
    Object.assign(state.quran, { surah: Number(selection.value), ayah: currentVerse() });
    save();
  }

  let pending;
  text.addEventListener("scroll", () => {
    clearTimeout(pending);
    pending = setTimeout(() => {
      if (page === "quran") rememberPosition();
    }, 350);
  });

  function fillAyahs(selected) {
    ayah.replaceChildren(...(quran.get(surah.value) || []).map(([number]) => new Option(`Ayah ${number}`, number)));
    if ([...ayah.options].some(option => option.value === String(selected))) ayah.value = String(selected);
  }

  function setAudio(seconds = 0) {
    const pad = number => String(number).padStart(3, "0");
    const file = `${pad(surah.value)}${pad(ayah.value)}.mp3`;
    const url = window.jinConfig.audioRoot + file;
    if (audio.getAttribute("src") === url) return;
    audio.pause();
    audio.src = url;
    status.textContent = "";
    ui("recitationVerse").textContent = quran.get(surah.value)?.find(([number]) => number === Number(ayah.value))?.[1] || "";
    audio.onloadedmetadata = () => {
      if (seconds > 0 && seconds < audio.duration) audio.currentTime = seconds;
    };
    Object.assign(state.recitation, { surah: Number(surah.value), ayah: Number(ayah.value), seconds });
    save();
  }

  function savePlayback() {
    if (audio.readyState < 1) return;
    state.recitation.seconds = audio.ended ? 0 : audio.currentTime;
    save();
  }

  audio.addEventListener("pause", savePlayback);
  audio.addEventListener("seeked", savePlayback);
  audio.addEventListener("error", () => {
    status.textContent = "Could not load the recording. Check your internet connection and try again.";
  });
  surah.addEventListener("change", () => { fillAyahs(1); setAudio(); });
  ayah.addEventListener("change", () => setAudio());

  const panels = {
    home: ui("kitabHome"),
    chat: document.querySelector(".chat-window"),
    gospel: ui("kitabGospel"),
    transparency: ui("kitabTransparency"),
    quran: ui("kitabReader"),
    recitement: ui("kitabRecitement"),
  };

  async function show(next) {
    await load;
    if (page === "quran") rememberPosition();
    if (page === "recitement") { savePlayback(); audio.pause(); }
    page = next;
    tabs.filter(tab => tab.hasAttribute("aria-pressed"))
      .forEach(tab => tab.setAttribute("aria-pressed", String(tab.dataset.page === page)));
    for (const [key, element] of Object.entries(panels)) element.hidden = key !== page;
    if (page === "quran") {
      selection.value = quran.has(String(state.quran.surah)) ? String(state.quran.surah) : "1";
      bookmarkList();
      render(state.quran.ayah);
    }
    if (page === "recitement") {
      surah.value = quran.has(String(state.recitation.surah)) ? String(state.recitation.surah) : "1";
      fillAyahs(state.recitation.ayah);
      setAudio(state.recitation.seconds);
    }
  }

  tabs.forEach(tab => tab.addEventListener("click", () => show(tab.dataset.page).catch(report)));
  document.querySelectorAll("[data-source]").forEach(button => {
    button.addEventListener("click", () => window.jinNativeRequest("openSource", { source: button.dataset.source }).catch(report));
  });
  selection.addEventListener("change", () => { render(); rememberPosition(); });
  bookmarks.addEventListener("change", () => {
    if (!bookmarks.value) return;
    const bookmark = state.quran.bookmarks[Number(bookmarks.value)];
    if (!quran.has(String(bookmark.surah))) return;
    selection.value = String(bookmark.surah);
    render(bookmark.ayah);
    rememberPosition();
  });
  ui("readerBookmark").addEventListener("click", () => {
    const verse = currentVerse();
    const list = state.quran.bookmarks;
    const existing = list.find(bookmark => bookmark.surah === Number(selection.value) && bookmark.ayah === verse);
    if (!existing) list.push({ title: `Surah ${selection.value} · ${verse}`, surah: Number(selection.value), ayah: verse });
    bookmarkList();
    bookmarks.value = String(list.indexOf(existing || list.at(-1)));
    save();
  });

  const config = window.jinConfig;
  ui("kitabBuildDetails").textContent = `BUILD
Bundle ID: org.jinquran.alkitab.rebuilt
Target: iPhone, iOS 16.4 or later
Sources: phone_app/alkitab and phone_app/native
Stage: python3 phone_app/alkitab/stage.py
Generate: run xcodegen generate inside phone_app/alkitab
Sign and run AlKitabRebuilt in Xcode.
Qur’an text: main_app/quran_advisor/data/quran_arabic.json

MODEL
${config.model} · ${config.quantization} GGUF
${config.url}
SHA-256: ${config.sha256}

INFERENCE
llama.cpp b12900 · Metal · on-device
Context: 4,096 tokens. Maximum reply: 768 tokens.
Qwen ChatML template with thinking disabled.
Temperature: 0–0.80, default 0.72. Top-k 20 and top-p 0.95 when sampling, greedy at 0.
Each request uses the current message. Saved chats stay on the device.
The app adds “Answer directly in [language]. Do not create a translation section.” before the user message.

JIN PERSONA PROMPT — included in the user message
${config.jin}

YESHUA SYSTEM PROMPT
${config.yeshua}

RECITATION
Mishary Rashid Alafasy · EveryAyah · verse-by-verse MP3, 128 kbps
${config.links.recitation}`;
  load.catch(report);
})();
