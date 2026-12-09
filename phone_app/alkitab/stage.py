"""Stage the chat-only iPhone app and its desktop branding."""
import ast
import json
import re
import shutil
import sys
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "native"))
from stage_assets import AGENT, main as stage_native

LOGO = HERE.parents[1] / "main_app/quran_advisor/web/assets/logo.png"


def main(target: Path, android_resources: Path | None = None) -> None:
    stage_native(target)
    index = target / "index.html"
    html = index.read_text(encoding="utf-8")
    toolbar_selector = re.search(r'<select id="persona".*?</select>', html, re.S)[0]
    toolbar_selector = toolbar_selector.replace(
        "</select>", '  <option value="christ">Christ</option>\n              </select>'
    )
    html = re.sub(r'\s*<header class="topbar">.*?</header>', "", html, count=1, flags=re.S)
    html = re.sub(r'\s*<details class="temperature-control">.*?</details>', "", html, count=1, flags=re.S)
    html = html.replace("<title>الجِنّ</title>", "<title>The Covenant Scroll</title>")
    html = html.replace('id="jinModelState">Ready check pending', 'id="jinModelState" data-hide-ready role="status">')
    html = html.replace('<main class="app-shell">', '<main class="app-shell covenant-chat">')
    html = html.replace('<h1 id="personaTitle">الجِنّ</h1>', '''<h1 class="covenant-title"><img src="logo.png" alt="" />The Covenant Scroll</h1>''')
    html = html.replace('            <span id="jinModelState"', '            <h2 id="vesselTitle" class="vessel-title" data-vessel="jin">الجِنّ</h2>\n            <span id="jinModelState"', 1)
    html = html.replace('>Collapse</button>', ''' aria-label="Collapse toolbar" aria-controls="chatToolbar" aria-expanded="true"><span class="toolbar-chevron" aria-hidden="true"></span></button>''')
    html = html.replace('<div class="chat-header-controls">', f'''<div class="chat-header-controls" id="chatToolbar">
            <p id="vesselScriptures" class="vessel-scriptures"></p>
            <input id="openChatSearch" class="toolbar-search" type="search" placeholder="Search Chats" aria-label="Search Chats" aria-haspopup="dialog" />
            <label class="identity-picker">
              <span>Vessel</span>
              {toolbar_selector}
            </label>''')
    html = html.replace('<select id="persona" aria-label="Choose who to chat with">', '<select id="persona" aria-label="Vessel">')
    html = html.replace('<label class="chat-picker">\n              <span>Saved chat</span>',
                        '<div class="chat-picker">\n              <label for="jinSessionSelect">Saved chat</label>', 1)
    html = html.replace('<select id="jinSessionSelect"', '<span class="chat-name-control"><select id="jinSessionSelect"', 1)
    html = html.replace('Current unsaved chat</option>\n              </select>', '''Current unsaved chat</option>
              </select>
              <button id="renameJinChat" type="button" aria-label="Rename chat" title="Rename chat" disabled>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="m3 17 13.6-13.6a2 2 0 0 1 2.8 0l1.2 1.2a2 2 0 0 1 0 2.8L7 21l-5 1zM14 6l4 4"/>
                </svg>
              </button></span>''', 1)
    html = html.replace('</button></span>\n            </label>', '</button></span>\n            </div>', 1)
    html = html.replace('<button id="newJinChat"', '''<div class="memory-actions">
              <button id="toggleMemory" type="button" aria-label="Use saved memory notes" aria-pressed="true" disabled>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="m5 12 4 4L19 6"/>
                </svg>
              </button>
              <button id="openMemory" type="button" aria-haspopup="dialog">Memory</button>
            </div>
            <button id="newJinChat"''', 1)
    html = html.replace('id="deleteJinChat" class="delete-chat-button" type="button">Delete</button>', '''id="deleteJinChat" class="delete-chat-button" type="button">Delete</button>
            <input id="openBookmarkSearch" class="toolbar-search" type="search" placeholder="Search Bookmarks" aria-label="Search Bookmarks" aria-haspopup="dialog" />''', 1)
    html = html.replace('</main>', '''
      <template id="bookmarkIcon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true">
          <path d="M6 4h12v17l-6-4-6 4z"/>
        </svg>
      </template>
      <template id="retryIcon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M3 4v6h6M3.5 10a8.5 8.5 0 1 1 1 7"/>
        </svg>
      </template>
      <template id="copyIcon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true">
          <rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 5V4a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v11a1 1 0 0 0 1 1h1"/>
        </svg>
      </template>
      <dialog id="bookmarkEditor" class="bookmark-dialog" aria-labelledby="bookmarkEditorHeading">
        <div class="memory-heading">
          <h2 id="bookmarkEditorHeading">Bookmark</h2>
          <button type="button" id="closeBookmarkEditor" aria-label="Close bookmark editor">×</button>
        </div>
        <form id="bookmarkForm">
          <label>Title <input id="bookmarkTitle" required maxlength="120" /></label>
          <label>Notes <textarea id="bookmarkNotes" rows="3" maxlength="2000"></textarea></label>
          <label class="bookmark-color-label">Color <input type="color" id="bookmarkColor" value="#f0c060" /></label>
          <div class="rename-actions">
            <button type="button" id="deleteBookmark" aria-label="Delete bookmark" title="Delete bookmark" hidden>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
                <path d="M5 6h14m-9 0V4h4v2m-7 0 1 14h8l1-14m-7 4v6m4-6v6"/>
              </svg>
            </button>
            <button type="submit">Save</button>
          </div>
          <p id="bookmarkEditorStatus" role="status"></p>
        </form>
      </dialog>
      <dialog id="chatSearch" class="bookmark-dialog" aria-labelledby="chatSearchHeading">
        <div class="memory-heading">
          <h2 id="chatSearchHeading">Chats</h2>
          <button type="button" id="closeChatSearch" aria-label="Close chat search">×</button>
        </div>
        <input id="chatQuery" type="search" placeholder="Search Chats" aria-label="Search all chats" />
        <p id="chatSearchStatus" role="status"></p>
        <div id="chatSearchResults" class="search-results"></div>
      </dialog>
      <dialog id="bookmarkSearch" class="bookmark-dialog" aria-labelledby="bookmarkSearchHeading">
        <div class="memory-heading">
          <h2 id="bookmarkSearchHeading">Bookmarks</h2>
          <button type="button" id="closeBookmarkSearch" aria-label="Close bookmark search">×</button>
        </div>
        <input id="bookmarkQuery" type="search" placeholder="Search Bookmarks" aria-label="Search all bookmarks" />
        <p id="bookmarkSearchStatus" role="status"></p>
        <div id="bookmarkResults" class="search-results"></div>
        <p id="bookmarkPreview"></p>
      </dialog>
      <dialog id="renameChatDialog" aria-labelledby="renameChatHeading">
        <h2 id="renameChatHeading">Rename chat</h2>
        <form id="renameChatForm">
          <label>Chat name <input id="chatName" required maxlength="100" /></label>
          <div class="rename-actions">
            <button type="button" id="cancelRenameChat">Cancel</button>
            <button type="submit">Save</button>
          </div>
          <p id="renameChatStatus" role="status"></p>
        </form>
      </dialog>
      <dialog id="memoryDialog" aria-labelledby="memoryHeading">
        <div class="memory-heading">
          <h2 id="memoryHeading">Memory</h2>
          <button type="button" id="closeMemory">Close</button>
        </div>
        <form id="memoryForm">
          <label>Memory type
            <select id="memoryKind">
              <option value="personal">Personal memory</option>
              <option value="world_state">World-state memory</option>
            </select>
          </label>
          <label>Title <input id="memoryTitle" maxlength="120" /></label>
          <label>Note <textarea id="memoryContent" required maxlength="2000" rows="3"></textarea></label>
          <button type="submit">Save Memory</button>
        </form>
        <p id="memoryStatus" role="status"></p>
        <div id="memoryList"></div>
      </dialog>
    </main>''')
    html = html.replace('<script src="app.js"></script>', '<script src="memory.js"></script>\n    <script src="app.js"></script>')
    html = html.replace('<link rel="stylesheet" href="styles.css" />', '<link rel="stylesheet" href="styles.css" />\n    <link rel="stylesheet" href="katex/katex.min.css" />\n    <link rel="stylesheet" href="kitab.css" />')
    html = html.replace("<html lang=\"en\">", '<html lang="en" class="covenant-page">', 1)
    html = re.sub(r'\s*<button id="stopJinWriting".*?</button>', "", html, count=1)
    html = html.replace('placeholder="Message الجِنّ..." rows="3"', 'placeholder="Message الجِنّ..." rows="1"')
    html = html.replace('<button type="submit">Send</button>', '''<button id="composerAction" type="submit" aria-label="Send" title="Send">
            <svg class="composer-send" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M22 2 9.5 14.5M22 2l-8 20-4.5-7.5L2 10l20-8z"/>
            </svg>
            <svg class="composer-stop" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <rect x="1" y="1" width="22" height="22" rx="3"/>
            </svg>
          </button>''')
    html = html.replace('<script src="app.js"></script>',
                        '<script src="markdown-it.umd.min.js"></script>\n'
                        '    <script src="katex/katex.min.js"></script>\n'
                        '    <script src="markdown.js"></script>\n    <script src="bookmarks.js"></script>\n    <script src="chat-search.js"></script>\n    <script src="app.js"></script>')
    index.write_text(html, encoding="utf-8")
    config_path = target / "config.js"
    tree = ast.parse((AGENT / "translation.py").read_text(encoding="utf-8"))
    languages = next(ast.literal_eval(node.value) for node in tree.body
                     if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == "SUPPORTED_LANGUAGES")
    config_js = config_path.read_text(encoding="utf-8")
    config_path.write_text(config_js + "window.jinConfig.sessionConversation = true;\n" +
                           "window.jinConfig.languages = " + json.dumps(languages) + ";\n", encoding="utf-8")
    for asset in ("kitab.css", "memory.js", "markdown.js", "bookmarks.js", "chat-search.js"):
        shutil.copyfile(HERE / asset, target / asset)
    for asset in ("markdown-it.umd.min.js", "markdown-it-LICENSE.txt"):
        shutil.copyfile(HERE / "vendor" / asset, target / asset)
    shutil.copytree(HERE / "vendor/katex", target / "katex", dirs_exist_ok=True)
    shutil.copyfile(LOGO, target / "logo.png")
    if android_resources is not None:
        icon = android_resources / "drawable-nodpi"
        icon.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(LOGO, icon / "covenant_logo.png")
    else:
        icon = HERE / "Branding.xcassets" / "AppIcon.appiconset"
        icon.mkdir(parents=True, exist_ok=True)
        subprocess.run(["sips", "-z", "1024", "1024", str(LOGO), "--out", str(icon / "logo.png")],
                       check=True, stdout=subprocess.DEVNULL)
        (icon / "Contents.json").write_text(json.dumps({
            "images": [{"filename": "logo.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}],
            "info": {"author": "xcode", "version": 1},
        }), encoding="utf-8")
    for obsolete in ("kitab.js", "reader-data.js", "original-icon.png"):
        (target / obsolete).unlink(missing_ok=True)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        main(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        main(HERE / "Assets")
