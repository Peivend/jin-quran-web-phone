from __future__ import annotations

import json
import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
JOBS_DIR = ROOT / "output" / "jin_chat_jobs"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def write_status(job_dir: Path, payload: dict[str, object]) -> None:
    path = job_dir / "status.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def main() -> int:
    job_id = "".join(ch for ch in (sys.argv[1] if len(sys.argv) > 1 else "") if ch.isalnum())
    if not job_id:
        return 2
    job_dir = JOBS_DIR / job_id
    try:
        body = json.loads((job_dir / "input.json").read_text(encoding="utf-8"))
        pid = os.getpid()
        write_status(job_dir, {"status": "running", "job_id": job_id, "pid": pid, "pgid": os.getpgrp() if os.name != "nt" else pid})
        from web_server import run_jin_chat

        result = run_jin_chat(body)
        write_status(job_dir, {"status": "done", "job_id": job_id, "result": result})
        return 0
    except Exception as exc:
        write_status(job_dir, {"status": "error", "job_id": job_id, "error": str(exc)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
