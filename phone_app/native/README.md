# Native phone apps

The Covenant Scroll for Android uses the same chat interface as the [Covenant Scroll iPhone target](../alkitab/README.md). It includes Jin, Yeshua, and Christ, per-chat context, saved memory notes, streamed Markdown replies, and global chat and bookmark search. It stores conversations and bookmarks in the app’s private device storage.

## First launch

1. Tap **Download model** to get the 1.27 GB GGUF in your browser, or transfer the verified file from `phone_app/model/jin-phone-model.gguf` to the phone.
2. Tap **Import GGUF** and select the downloaded file. The app verifies the SHA-256 hash before moving its copy into private storage. Allow space for both copies during import.
3. Choose Jin, Yeshua, or Christ and send a message in The Covenant Scroll. The first message also loads the model. Chat works offline after import.

The native apps run llama.cpp in-process. Android uses an ARM64 CPU backend. iPhone uses Metal. There is no separate runtime or server to install.

## Android APK

Requires JDK 17, Gradle 8.10.2, Python 3, and an Android SDK with platform 35, build-tools 35.0.0, NDK 28.2.13676358, and CMake 3.22.1.

```bash
bash phone_app/native/prepare_runtime.sh android
gradle -p phone_app/native/android :app:assembleDebug
```

Install `phone_app/native/android/app/build/outputs/apk/debug/app-debug.apk` on a 64-bit ARM phone running Android 9 or later. This is a debug-signed APK suitable for sideloading.

## Original Jin Quran iPhone target

Requires Xcode on macOS, XcodeGen, and Python 3.

```bash
bash phone_app/native/prepare_runtime.sh ios
open phone_app/native/ios/JinQuran.xcodeproj
```

In Xcode, select your Apple development team under **Signing & Capabilities**. Select the connected iPhone and run **JinQuran**. The project targets iOS 16.4 or later. An installable IPA for other phones requires appropriate Apple distribution signing and provisioning.

The **Phone apps** workflow builds the Android APK and an unsigned iPhone app for compiler and linker verification.
