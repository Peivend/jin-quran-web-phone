"""Stage Al-Kitab's app assets. Personal recovery data is transferred separately."""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "native"))
from stage_assets import main as stage_native

DATA = HERE.parents[1] / "main_app" / "quran_advisor" / "data"
LINKS = {
    "gospel": "https://www.facebook.com/profile.php?id=1340636215",
    "recitation": "https://www.everyayah.com/recitations_ayat.html",
    "model": "https://huggingface.co/mradermacher/Huihui-Qwen3.5-2B-abliterated-GGUF",
    "runtime": "https://github.com/ggml-org/llama.cpp/releases/tag/b12900",
}
AUDIO_ROOT = "https://www.everyayah.com/data/Alafasy_128kbps/"


def main() -> None:
    target = HERE / "Assets"
    stage_native(target)
    index = target / "index.html"
    html = index.read_text(encoding="utf-8")
    html = html.replace("<title>الجِنّ</title>", "<title>Al-Kitab Rebuilt</title>")
    html = html.replace("connect-src 'none';", "connect-src 'none'; media-src https://www.everyayah.com https://everyayah.com;")
    html = html.replace('<span class="diamond"></span>', '<img class="kitab-icon" src="original-icon.png" alt="" />')
    html = html.replace('id="personaBrand">الجِنّ', 'id="personaBrand" data-brand="Al-Kitab">Al-Kitab')
    html = html.replace('<section class="chat-window">', '''<nav class="kitab-navigation" aria-label="Al-Kitab">
        <button type="button" data-page="home" aria-pressed="true">Home</button>
        <button type="button" data-page="chat" aria-pressed="false">Chat</button>
      </nav>
      <section id="kitabHome" class="kitab-panel">
        <h1>Al-Kitab</h1>
        <div class="kitab-links">
          <button type="button" data-page="gospel">Gospel of Peivend</button>
          <button type="button" data-page="transparency">Transparency</button>
          <button type="button" data-page="quran">Qur’an</button>
          <button type="button" data-page="recitement">Recitement</button>
        </div>
      </section>
      <section id="kitabGospel" class="kitab-panel" hidden>
        <h1>Gospel of Peivend</h1>
        <button type="button" data-source="gospel">Open Gospel of Peivend</button>
      </section>
      <section id="kitabTransparency" class="kitab-panel" hidden>
        <h1>Transparency</h1>
        <pre id="kitabBuildDetails"></pre>
        <div class="reader-actions">
          <button type="button" data-source="model">Model files</button>
          <button type="button" data-source="runtime">llama.cpp release</button>
        </div>
      </section>
      <section id="kitabRecitement" class="kitab-panel" hidden>
        <h1>Recitement</h1>
        <div class="reader-actions">
          <label>Surah <select id="recitationSurah"></select></label>
          <label>Ayah <select id="recitationAyah"></select></label>
        </div>
        <p id="recitationVerse" lang="ar" dir="rtl"></p>
        <audio id="recitationAudio" controls preload="none"></audio>
        <p id="recitationStatus" role="status"></p>
        <p>Recited by Mishary Rashid Alafasy. Verse audio streamed from <button type="button" data-source="recitation">EveryAyah</button>.</p>
      </section>
      <section id="kitabReader" class="kitab-reader" hidden>
        <h1 id="readerTitle">القرآن الكريم</h1>
        <label for="readerSelection">Surah</label>
        <select id="readerSelection"></select>
        <div class="reader-actions">
          <button type="button" id="readerBookmark">Save bookmark</button>
          <select id="readerBookmarks" aria-label="Saved bookmarks"></select>
        </div>
        <article id="readerText" tabindex="0" dir="rtl" lang="ar"></article>
      </section>
      <section class="chat-window" hidden>''')
    html = html.replace('<link rel="stylesheet" href="styles.css" />', '<link rel="stylesheet" href="styles.css" />\n    <link rel="stylesheet" href="kitab.css" />')
    html = html.replace('<script src="app.js"></script>', '<script src="app.js"></script>\n    <script src="reader-data.js"></script>\n    <script src="kitab.js"></script>')
    index.write_text(html, encoding="utf-8")
    for name in ("kitab.css", "kitab.js", "original-icon.png"):
        shutil.copyfile(HERE / name, target / name)

    config_path = target / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config.update({"links": LINKS, "audioRoot": AUDIO_ROOT})
    config_path.write_text(json.dumps(config), encoding="utf-8")
    (target / "config.js").write_text("window.jinConfig = " + json.dumps(config) + ";\n", encoding="utf-8")
    quran = json.loads((DATA / "quran_arabic.json").read_text(encoding="utf-8"))
    (target / "reader-data.js").write_text(
        "window.kitabQuran = " + json.dumps(quran, ensure_ascii=False) + ";\n", encoding="utf-8",
    )


if __name__ == "__main__":
    main()
