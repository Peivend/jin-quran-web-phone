# Standalone Jin Phone App

This is a separate local app copied from the Jin page surface. It does not expose tools, uploads, mic controls, or the other agent tabs. It keeps the language selector.

Run it from the workspace root:

```bash
jin_mobile_app/scripts/run_phone_app.sh
```

Then open one of the printed URLs.

For your phone, keep the Mac and phone on the same Wi-Fi and open:

```text
http://<your-mac-lan-ip>:8787/
```

The app uses the existing Jin engine and Arabic Qur'an identity memory from `quran_advisor`, but keeps its own lightweight chat list in `jin_mobile_app/memory/chat_sessions.json`.

## Phone-local model

Opening this app from a phone is not the same thing as running the model on the phone. The current app is a local-network web app: the phone opens the UI, while inference still runs on the Mac.

True phone-local inference needs:

1. A quantized phone model bundle, preferably GGUF for the first pass.
2. A native phone runtime, such as an iOS or Android app embedding an on-device LLM engine.
3. The same Jin prompt/memory contract wired to that native runtime.

The bundle target is:

```text
jin_mobile_app/model/jin-phone-model.gguf
```

After you have a `.gguf` model file, copy it into the app manifest with:

```bash
jin_mobile_app/scripts/prepare_phone_model_bundle.py /path/to/model.gguf
```

The current recommended first phone target is the `old_phone` 0.5B target from:

```text
quran_advisor/models/mobile_abliterated_targets.json
```
