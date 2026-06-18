from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT / "output" / "image_lab" / "verified_generations"
TRAINING_DIR = ROOT / "output" / "image_lab" / "training_runs"
GENERATION_REQUEST_DIR = ROOT / "output" / "image_lab" / "generation_requests"
MIN_VERIFIED = 24
TARGET_SCORE = 0.86
DEFAULT_COMFY_URL = "http://127.0.0.1:8188"
COLOR_DIRECTIVE = (
    "rich saturated color, Persian illuminated manuscript palette, lapis lazuli blue, turquoise cyan, "
    "saffron gold, pomegranate red, emerald green, violet enamel, luminous colored inks, crisp color contrast"
)
COLOR_NEGATIVE_DIRECTIVE = "monochrome, grayscale, black and white, desaturated, dull colors, washed out"
CHECKPOINT_REJECT_TERMS = (
    "3d",
    "hunyuan_3d",
    "video",
    "svd",
    "animatediff",
    "depth",
    "control",
    "upscale",
    "vae",
    "clip",
    "t5",
    "encoder",
)
CHECKPOINT_PREFER_TERMS = (
    "sdxl",
    "sd_xl",
    "stable-diffusion",
    "stable_diffusion",
    "flux",
    "dreamshaper",
    "juggernaut",
    "realistic",
    "epicrealism",
    "photon",
    "pony",
    "checkpoint",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def comfy_url() -> str:
    return os.environ.get("QURAN_ADVISOR_COMFYUI_URL", DEFAULT_COMFY_URL).rstrip("/")


def comfy_status() -> dict[str, object]:
    url = comfy_url()
    try:
        with urllib.request.urlopen(f"{url}/system_stats", timeout=3) as response:
            raw = response.read().decode("utf-8")
        return {"ok": True, "url": url, "status": "connected", "raw": json.loads(raw)}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {"ok": False, "url": url, "status": "unavailable", "error": str(exc)}


def comfy_get(path: str, timeout: int = 10) -> dict[str, object]:
    url = f"{comfy_url()}{path}"
    with urllib.request.urlopen(url, timeout=timeout) as response:
        raw = response.read().decode("utf-8")
    return json.loads(raw)


def available_checkpoints() -> list[str]:
    try:
        info = comfy_get("/object_info/CheckpointLoaderSimple", timeout=5)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError):
        return []
    node = info.get("CheckpointLoaderSimple", {}) if isinstance(info, dict) else {}
    required = node.get("input", {}).get("required", {}) if isinstance(node, dict) else {}
    ckpt = required.get("ckpt_name", [])
    if isinstance(ckpt, list) and ckpt and isinstance(ckpt[0], list):
        return [str(name) for name in ckpt[0]]
    return []


def compatible_checkpoints(checkpoints: list[str] | None = None) -> list[str]:
    items = checkpoints if checkpoints is not None else available_checkpoints()
    filtered = [item for item in items if not _has_any(item, CHECKPOINT_REJECT_TERMS)]
    preferred = [item for item in filtered if _has_any(item, CHECKPOINT_PREFER_TERMS)]
    return preferred or filtered


def _has_any(text: str, terms: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in terms)


def verified_items() -> list[dict[str, object]]:
    if not DATASET_DIR.exists():
        return []
    items = []
    for path in sorted(DATASET_DIR.glob("*.json")):
        try:
            items.append(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return items


def dataset_status() -> dict[str, object]:
    items = verified_items()
    count = len(items)
    progress = min(100, round((count / MIN_VERIFIED) * 100))
    trained_score = _latest_trained_score()
    trained_ready = trained_score >= TARGET_SCORE
    return {
        "verified_count": count,
        "minimum_for_training": MIN_VERIFIED,
        "progress_percent": progress,
        "ready_to_train": count >= MIN_VERIFIED,
        "target_score": TARGET_SCORE,
        "trained_score": trained_score,
        "generate_enabled": trained_ready,
        "generate_state": "green" if trained_ready else "grey",
        "dataset_path": str(DATASET_DIR),
        "training_path": str(TRAINING_DIR),
    }


def verify_generation(prompt: str, image_path: str, notes: str = "", score: float | None = None) -> dict[str, object]:
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    item_id = f"verified-{len(verified_items()) + 1:05d}"
    record = {
        "id": item_id,
        "created_at": _now(),
        "prompt": prompt.strip(),
        "image_path": image_path.strip(),
        "notes": notes.strip(),
        "score": score,
        "status": "verified",
        "authority_boundary": "Image data may improve generation behavior only; Qur'an identity/reality is unchanged.",
    }
    path = DATASET_DIR / f"{item_id}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "record": record, "path": str(path), "dataset": dataset_status()}


def start_training(label: str = "comfyui-image-model") -> dict[str, object]:
    status = dataset_status()
    TRAINING_DIR.mkdir(parents=True, exist_ok=True)
    run_id = f"train-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    run_path = TRAINING_DIR / f"{run_id}.json"
    run = {
        "id": run_id,
        "label": label,
        "created_at": _now(),
        "status": "blocked" if not status["ready_to_train"] else "ready_to_run",
        "dataset_path": status["dataset_path"],
        "verified_count": status["verified_count"],
        "minimum_for_training": status["minimum_for_training"],
        "command": "Configure the approved ComfyUI training workflow, then run it from this dataset path.",
        "note": "The UI uses Train as the primary action. Generate turns green only after a trained score reaches target.",
    }
    run_path.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": status["ready_to_train"], "run": run, "path": str(run_path), "dataset": status}


def record_generation_request(model: str, prompt: str) -> dict[str, object]:
    GENERATION_REQUEST_DIR.mkdir(parents=True, exist_ok=True)
    request_id = f"generate-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')}"
    record = {
        "id": request_id,
        "created_at": _now(),
        "model": model.strip(),
        "prompt": prompt.strip(),
        "status": "queued_for_comfyui_workflow",
        "note": "Candidate generation request recorded for review and possible dataset verification.",
    }
    path = GENERATION_REQUEST_DIR / f"{request_id}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "record": record, "path": str(path)}


def generate_candidate(
    prompt: str,
    checkpoint: str = "",
    negative_prompt: str = "low quality, blurry, distorted text",
    width: int = 512,
    height: int = 512,
    steps: int = 8,
    seed: int | None = None,
    wait_seconds: int = 20,
) -> dict[str, object]:
    status = comfy_status()
    if not status["ok"]:
        return {"ok": False, "status": "comfyui_unavailable", "comfyui": status}
    checkpoints = available_checkpoints()
    compatible = compatible_checkpoints(checkpoints)
    chosen = checkpoint.strip() or (compatible[0] if compatible else "")
    if not chosen:
        return {
            "ok": False,
            "status": "no_compatible_checkpoint",
            "output": (
                "ComfyUI is running, but no compatible 2D image checkpoint was discovered for the basic workflow. "
                "Type a checkpoint manually to override, or install an SDXL/Flux-style image checkpoint."
            ),
            "comfyui": status,
            "checkpoints": checkpoints,
            "compatible_checkpoints": compatible,
        }
    effective_prompt = colorize_prompt(prompt)
    effective_negative = colorize_negative_prompt(negative_prompt)
    request = queue_workflow(
        build_basic_workflow(
            prompt=effective_prompt,
            checkpoint=chosen,
            negative_prompt=effective_negative,
            width=width,
            height=height,
            steps=steps,
            seed=seed if seed is not None else int(time.time() * 1000) % 2_147_483_647,
        )
    )
    prompt_id = str(request.get("prompt_id", ""))
    images = wait_for_images(prompt_id, timeout_seconds=wait_seconds) if prompt_id else []
    record = record_generation_request(chosen, effective_prompt)
    return {
        "ok": bool(prompt_id),
        "status": "completed" if images else "queued",
        "prompt_id": prompt_id,
        "checkpoint": chosen,
        "effective_prompt": effective_prompt,
        "effective_negative_prompt": effective_negative,
        "images": images,
        "request": record,
        "dataset": dataset_status(),
        "compatible_checkpoints": compatible,
    }


def colorize_prompt(prompt: str) -> str:
    text = prompt.strip()
    if _has_any(text, ("color", "colour", "palette", "lapis", "turquoise", "gold", "red", "emerald")):
        return text
    return f"{text}, {COLOR_DIRECTIVE}" if text else COLOR_DIRECTIVE


def colorize_negative_prompt(negative_prompt: str) -> str:
    text = negative_prompt.strip()
    if _has_any(text, ("monochrome", "grayscale", "desaturated", "dull colors")):
        return text
    return f"{text}, {COLOR_NEGATIVE_DIRECTIVE}" if text else COLOR_NEGATIVE_DIRECTIVE


def queue_workflow(workflow: dict[str, object]) -> dict[str, object]:
    payload = json.dumps({"prompt": workflow, "client_id": str(uuid.uuid4())}).encode("utf-8")
    request = urllib.request.Request(
        f"{comfy_url()}/prompt",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def wait_for_images(prompt_id: str, timeout_seconds: int = 45) -> list[dict[str, str]]:
    deadline = time.time() + max(1, timeout_seconds)
    while time.time() < deadline:
        try:
            history = comfy_get(f"/history/{urllib.parse.quote(prompt_id)}", timeout=5)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(1)
            continue
        images = images_from_history(history, prompt_id)
        if images:
            return images
        time.sleep(1)
    return []


def images_from_history(history: dict[str, object], prompt_id: str) -> list[dict[str, str]]:
    entry = history.get(prompt_id, {}) if isinstance(history, dict) else {}
    outputs = entry.get("outputs", {}) if isinstance(entry, dict) else {}
    images: list[dict[str, str]] = []
    if not isinstance(outputs, dict):
        return images
    for node_output in outputs.values():
        if not isinstance(node_output, dict):
            continue
        for image in node_output.get("images", []):
            if not isinstance(image, dict):
                continue
            filename = str(image.get("filename", ""))
            subfolder = str(image.get("subfolder", ""))
            image_type = str(image.get("type", "output"))
            query = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": image_type})
            images.append(
                {
                    "filename": filename,
                    "subfolder": subfolder,
                    "type": image_type,
                    "url": f"{comfy_url()}/view?{query}",
                    "reference": f"{image_type}:{subfolder}/{filename}".replace("//", "/"),
                }
            )
    return images


def build_basic_workflow(
    prompt: str,
    checkpoint: str,
    negative_prompt: str,
    width: int,
    height: int,
    steps: int,
    seed: int,
) -> dict[str, object]:
    is_turbo = "turbo" in checkpoint.lower()
    safe_steps = min(steps, 4) if is_turbo else steps
    cfg = 1.5 if is_turbo else 7.0
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": prompt}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": negative_prompt}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0],
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
                "seed": seed,
                "steps": safe_steps,
                "cfg": cfg,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
            },
        },
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": "jin_candidate"}},
    }


def _latest_trained_score() -> float:
    score_path = TRAINING_DIR / "latest_score.json"
    if not score_path.exists():
        return 0.0
    try:
        data = json.loads(score_path.read_text(encoding="utf-8"))
        return float(data.get("score", 0.0))
    except (json.JSONDecodeError, TypeError, ValueError):
        return 0.0
