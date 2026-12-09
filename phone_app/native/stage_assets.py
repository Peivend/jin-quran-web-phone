"""Stage the shared phone frontend and the main page's persona prompts."""
import ast
import json
import shutil
import sys
from pathlib import Path

PHONE = Path(__file__).resolve().parents[1]
AGENT = PHONE.parent / "main_app" / "quran_advisor" / "agent"


def string_constant(file: str, name: str) -> str:
    for statement in ast.parse((AGENT / file).read_text(encoding="utf-8")).body:
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in statement.targets
        ):
            return ast.literal_eval(statement.value).strip()
    raise ValueError(f"{name} missing from {file}")


def main(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name in ("app.js", "styles.css"):
        shutil.copyfile(PHONE / "web" / name, target / name)
    for name in ("transport.js", "LLAMA-LICENSE.txt"):
        shutil.copyfile(PHONE / "native" / name, target / name)
    source_data = PHONE.parent / "main_app" / "quran_advisor" / "data"
    scripture = target / "scripture"
    scripture.mkdir(parents=True, exist_ok=True)
    for name in (
        "quran_arabic_plain.txt", "quran_arabic_references.txt",
        "new_testament_greek_plain.txt", "new_testament_greek_references.txt",
        "old_testament_hebrew_plain.txt", "old_testament_hebrew_references.txt",
    ):
        shutil.copyfile(source_data / name, scripture / name)
    config = json.loads((PHONE / "phone_model_manifest.json").read_text())
    config.update({
        "jin": string_constant("jin_function.py", "SYSTEM_PROMPT"),
        "yeshua": string_constant("source_agents.py", "YESHUA_SYSTEM_PROMPT"),
        "christ": string_constant("source_agents.py", "CHRIST_SYSTEM_PROMPT"),
    })
    (target / "config.json").write_text(json.dumps(config), encoding="utf-8")
    (target / "config.js").write_text("window.jinConfig = " + json.dumps(config) + ";\n", encoding="utf-8")
    index = (PHONE / "web" / "index.html").read_text(encoding="utf-8")
    index = index.replace('href="/styles.css"', 'href="styles.css"')
    index = index.replace("<head>", """<head>
    <meta http-equiv="Content-Security-Policy" content="connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'" />""")
    index = index.replace('<script src="/app.js"></script>', '\n    '.join(
        f'<script src="{script}.js"></script>' for script in ("config", "transport", "app")
    ))
    index = index.replace(
        '<div class="chat-header-controls">',
        '''<div id="modelSetup" class="native-model-setup" hidden>
            <p id="modelSetupMessage">Download the 2B model once, then import the GGUF file.</p>
            <button id="downloadModel" type="button">Download model</button>
            <button id="importModel" type="button">Import GGUF</button>
          </div>
          <div class="chat-header-controls">''',
    )
    (target / "index.html").write_text(index, encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
