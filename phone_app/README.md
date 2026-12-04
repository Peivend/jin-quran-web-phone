# Jin and Yeshua phone web launcher

For the installable Android and iPhone apps, see the [native setup guide](native/README.md).

The phone app uses the existing Jin and Yeshua prompt builders and language selection. Choose **Jin** or **Yeshua** in the top-right dropdown. Each has its own saved chats, and existing phone chats appear under Jin.

Both use the same Huihui Qwen3.5 2B Q4_K_M weights through llama.cpp. This is the base abliterated model with the page's persona prompts. The desktop's specialized 9B adapters and full-corpus training are separate from these weights.

## Run on Android

Use Termux on a 64-bit Android phone and keep the checkout in Termux's private storage. Install Python, curl, and a llama.cpp build with Qwen3.5 support:

```bash
pkg install python curl llama-cpp
```

From the repo root in Termux, run:

```bash
python3 phone_app/scripts/prepare_phone_model_bundle.py
bash ./run_phone_app.sh
```

The first command downloads and verifies the 1.27 GB GGUF. You can also copy the verified `phone_app/model/jin-phone-model.gguf` from your computer into the same path on the phone. For a build from source, set `JIN_PHONE_LLAMA_SERVER` to the absolute path to its `llama-server` executable.

Open **http://127.0.0.1:8787/** in the browser **on the phone**. Keep the launcher running in Termux. The UI, chat storage, and model run on the phone, and chat works offline after setup. This launch path targets Android. It requires a local runtime and a Python host if used on another platform.

Saved chats live in `phone_app/memory/chat_sessions.json`. Stop dismisses the pending response and discards its output. The runtime may finish the generation in the background.
