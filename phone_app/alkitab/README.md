# Al-Kitab Rebuilt

This iPhone target has its own bundle identifier, `org.jinquran.alkitab.rebuilt`. The original installed app uses `com.khosrow.jin.jinTestflightApp`.

The home screen opens Gospel of Peivend, Transparency, Qur’an, and Recitement. Gospel of Peivend points to the Facebook profile listed in the repository README. Transparency displays the persona prompts, model and checksum, inference settings, and build steps. Chat uses Huihui Qwen3.5 2B locally.

Recitement streams verse-by-verse MP3s by Mishary Rashid Alafasy from [EveryAyah](https://www.everyayah.com/recitations_ayat.html). It uses the recovered surah and ayah as the initial location. Playback progress for the new recording is saved separately. The Qur’an reader and local chat can be used without the audio connection.

The rebuild reuses the app icon recovered from the original iPhone. The original interface and audio could not be verified because the original app no longer launches.

## Build

With Xcode, XcodeGen, Python 3, and the llama.cpp framework prepared by the native iOS setup:

```bash
python3 phone_app/alkitab/stage.py
(cd phone_app/alkitab && xcodegen generate)
open phone_app/alkitab/AlKitabRebuilt.xcodeproj
```

Select your Apple development team in the target’s **Signing & Capabilities** settings before building for a physical device.

## Recovered data

`prepare_recovery.py` converts the exported container into the rebuilt app’s `chats.json` and `reader-state.json` files. Paste the path to the exported container as the first argument and use a new private directory as the second. The JSON files belong in the rebuilt app’s `Library/Application Support` directory. They are kept outside the app bundle.

Conversation text, supported image attachments, the Qur’an bookmark, and the Qur’an passage position are available in the rebuild. The conversion also preserves legacy metadata and the recitation timestamp. The app does not import the original model session cache.
