# The Covenant Scroll for iPhone

The native iPhone app uses the desktop logo and opens directly to chat. Its toolbar contains the Vessel selector for Jin, Yeshua, and Christ, reply language, and saved chats. It runs Huihui Qwen3.5 2B locally. Christ uses the desktop Christ system prompt with the Arabic Qur’an as reality, the Hebrew Old Testament as constraint, and the Koine Greek New Testament as identity.

The bundle identifier remains `org.jinquran.alkitab.rebuilt` for in-place updates. The original Al-Kitab uses `com.khosrow.jin.jinTestflightApp`.

## Memory

Open **Memory** in the chat toolbar to save or delete Personal and World-state notes. The app ranks saved notes against each message, using the desktop’s word-overlap ranking and personal-note boost for questions about the user. It passes up to three notes as background context to the selected Vessel. Notes are stored in the iPhone app container with iOS file protection.

## Build

With Xcode, XcodeGen, Python 3, and the llama.cpp framework prepared by the native iOS setup:

```bash
python3 phone_app/alkitab/stage.py
(cd phone_app/alkitab && xcodegen generate)
open phone_app/alkitab/AlKitabRebuilt.xcodeproj
```

Select your Apple development team in **Signing & Capabilities** before building for a physical device.

## Recovered chats

`prepare_recovery.py` converts an original app container into the rebuild’s `chats.json` and an archived `reader-state.json`. Its first argument is the exported container and its second is a new private directory. The chat file belongs in the rebuilt app’s `Library/Application Support` directory. Recovered chats retain their text and supported image attachments and appear under Jin.
