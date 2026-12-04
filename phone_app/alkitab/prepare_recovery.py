"""Convert the exported chat and reader data without modifying the original."""
import argparse
import base64
import binascii
import json
import plistlib
from pathlib import Path


PREFERENCES = "com.khosrow.jin.jinTestflightApp.plist"


def image_uri(encoded: str) -> str | None:
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        subtype = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        subtype = "jpeg"
    elif data.startswith((b"GIF87a", b"GIF89a")):
        subtype = "gif"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        subtype = "webp"
    else:
        return None
    return f"data:image/{subtype};base64,{encoded}"


def prepare(container: Path, destination: Path) -> None:
    library = container / "Library"
    with (library / "Application Support" / "alkitab-chats.json").open(encoding="utf-8") as file:
        original = json.load(file)
    with (library / "Preferences" / PREFERENCES).open("rb") as file:
        preferences = plistlib.load(file)

    sessions = []
    for index, chat in enumerate(original, start=1):
        messages = []
        for message in chat["messages"]:
            images = [uri for raw in message.get("images", []) if (uri := image_uri(raw))]
            messages.append({
                "content": message["text"],
                "role": message["role"],
                "original_id": message["id"],
                "memoryEligible": message.get("memoryEligible", False),
                "images": images,
            })
        sessions.append({
            "id": index,
            "original_id": chat["id"],
            "title": chat["title"],
            "messages": messages,
            "persona": "jin",
            "updated_at": len(original) - index,
        })

    quran = json.loads(preferences.get("jin.local.quran.recitation.state.v1", "{}"))
    gospel = {
        "originalScrollOffset": preferences.get("jin.local.gospel.scroll.offset.v1", 0),
        "originalBookmarks": json.loads(preferences.get("jin.local.gospel.bookmarks.v1", "[]")),
    }
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, value in {
        "chats.json": {"next_id": len(sessions) + 1, "sessions": sessions},
        "reader-state.json": {"quran": quran, "gospel": gospel},
    }.items():
        with (destination / name).open("x", encoding="utf-8") as file:
            json.dump(value, file, ensure_ascii=False)

    print(f"Prepared {len(sessions)} chats, {sum(len(s['messages']) for s in sessions)} messages, "
          f"{sum(len(m['images']) for s in sessions for m in s['messages'])} image attachments, "
          f"and {len(quran.get('bookmarks', []))} Qur’an bookmarks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("container", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    prepare(args.container, args.destination)
