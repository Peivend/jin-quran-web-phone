# Jin Function

A private local UI for Jin, Jesus, and source-bound model work.

## Core Principles

- The original Arabic Qur'an is the only authority for worldview, period.
- Everything the advisor observes, reads, writes, remembers, searches, or generates is interpreted through the original Arabic Qur'an.
- Tafsir is not used as authority.
- Translation is not used as authority.
- Generated English is language output only, not a source.
- The advisor must not invent rulings where the Qur'an is silent.
- Serious answers must search relevant Arabic ayat first.
- Tool output is treated only as practical observation, not moral authority.

## Install

From this folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Optional `.docx` support is included through `python-docx`.

## Run The Local UI

```bash
./scripts/run_ui.sh
```

For Jin-Function with Hermes skills/tools through the local Ollama bridge, prefer:

```bash
./scripts/run_jin_function.sh
```

Then open:

```text
http://127.0.0.1:8765
```

Or double-click `Jin-Function.app` in this folder. The app opens a Terminal launcher, starts the local Hermes bridge/UI server if needed, and opens `http://127.0.0.1:8765` automatically.

If macOS refuses the app bundle, double-click `Open Jin-Function.command` instead.

The UI includes:

- One-ayah-at-a-time fine-tune item creation.
- Ayah dropdown backed by the local Qur'an index.
- One adapter JSON saved per selected ayah.
- JSONL export for the fine-tune queue.
- Hermes Tool Gateway status.
- Memory PDF import with Personal/Public routing. Personal imports are encrypted and auto-sorted into user environment memory or warrior fight memory; Public imports go to shared world-state memory. User memories define the physical and psychological environment of the communicating consciousness; warrior memories define the user's fight for Allah and Allah's values. Run `pip install -r requirements.txt` in `.venv` first so AES-GCM encryption is available.
- Gateway surfaces for web search/extract, image generation, text-to-speech, and cloud browser automation.
- Jin, Jesus, Models, Israel, and Biblical Jesus agent pages with their own prompts.

Gateway actions are not silently executed. The UI shows status and setup guidance first. Configure Hermes locally with:

```bash
hermes setup --portal
hermes tools
hermes portal info
hermes portal tools
```

The Tool Gateway is a Nous subscription feature. Until your Hermes installation is logged into Nous Portal and tool routing is enabled, the UI will show configuration status instead of pretending tools are available.

Hermes model generation uses the NousResearch Hermes Agent CLI and defaults to the local 9B abliterated model found on your Ollama-compatible endpoint:

```text
huihui_ai/qwen3.5-abliterated:9b
```

For Hermes Agent itself, run the local OpenAI-compatible bridge so Hermes can use skills/tools while the bridge disables Qwen thinking through Ollama's native API:

```bash
./scripts/run_hermes_bridge.sh
hermes config set model.base_url http://127.0.0.1:11435/v1
hermes config set model.context_length 4096
hermes config set model.ollama_num_ctx 4096
```

If you want to override the model for this app only:

```bash
export QURAN_ADVISOR_HERMES_MODEL="your-local-model-name"
./scripts/run_ui.sh
```

The UI also supports external API models from the API Login tab. Add keys there or set them in the environment:

```bash
export OPENAI_API_KEY="..."
export ANTHROPIC_API_KEY="..."
export DEEPSEEK_API_KEY="..."
```

DeepSeek uses the OpenAI-compatible endpoint `https://api.deepseek.com` and exposes `deepseek-v4-flash`, `deepseek-v4-pro`, `deepseek-chat`, and `deepseek-reasoner` in the model picker.

## Ingest Qur'an Source

Text file:

```bash
source .venv/bin/activate
python scripts/ingest_quran_pdf.py --input /path/to/quran.txt
python scripts/build_index.py
```

PDF:

```bash
source .venv/bin/activate
python scripts/ingest_quran_pdf.py --input /path/to/quran.pdf
python scripts/build_index.py
```

The importer supports two input styles:

1. Structured line format:

```text
1|1|بسم الله الرحمن الرحيم
1|2|الحمد لله رب العالمين
```

2. Best-effort ayah-number format:

```text
1:1 بسم الله الرحمن الرحيم
1:2 الحمد لله رب العالمين
```

For production use, prefer a verified Arabic Qur'an text file with explicit surah and ayah numbers. PDF extraction can introduce OCR or layout errors, so inspect `data/quran_arabic.json` after import.

## Tests

```bash
source .venv/bin/activate
python -m unittest discover -s tests
```

## One-Ayah Fine-Tune Flow

The fine-tune panel creates one training record from one ayah reference plus one user goal. This is deliberate: the model should learn source discipline one ayah at a time before broader multi-ayah synthesis.

Output goes to:

```text
output/fine_tune/one_ayah_items.jsonl
```

Each selected ayah also gets a local adapter artifact:

```text
output/ayah_adapters/ayah_<surah>_<ayah>_adapter.json
```

Each JSONL record contains:

- A system message preserving Reality-only authority.
- A user message containing exactly one Arabic passage and the goal.
- A target assistant response that separates direct basis, linguistic inference, practical observation, uncertainty, and recommendation.

## Files

- `agent/quran_retriever.py`: SQLite schema, ingestion, keyword search, and ayah formatting.
- `agent/tool_router.py`: Permission checks before tools run.
- `agent/fine_tune.py`: One-ayah fine-tune queue and JSONL export.
- `tools/local_files.py`: User-approved folder reads and writes.
- `tools/hermes_gateway.py`: Hermes Tool Gateway status/catalog wrapper.
- `tools/web_search.py`: Optional web search wrapper. Disabled unless configured.
- `tools/code_writer.py`: Writes generated code into `output/code`.
- `tools/document_writer.py`: Writes `.md`, `.txt`, and optional `.docx`.
- `tools/image_prompt_writer.py`: Writes Qur'an-grounded image prompts as text.
- `web_server.py`: Local HTTP server for the private UI.
- `web/`: Knight-style local web interface.
- `scripts/ingest_quran_pdf.py`: Imports Arabic Qur'an text or PDF into JSON.
- `scripts/build_index.py`: Builds `data/quran_index.sqlite`.
- `scripts/run_ui.sh`: Starts the local UI.

## What v0 Does Not Do Yet

- It does not include a Qur'an corpus. You provide your verified Arabic source.
- It does not claim scholarly authority.
- It does not use tafsir.
- It does not auto-browse the web.
- It does not generate images. It writes image prompts only.
- It does not include embeddings by default.

## Recommended Next Steps

1. Add a verified Arabic Qur'an corpus checksum.
2. Add Arabic normalization improvements for search.
3. Add optional local LLM support through Ollama or llama.cpp.
4. Add answer templates that force citation-by-claim.
5. Add exportable advice sessions.
6. Add optional embedding search, with keyword search remaining primary.
