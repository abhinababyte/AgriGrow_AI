"""Shared configuration and state helpers for the Adaption hackathon pipeline."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT_DIR / ".adaption_state.json"
STATE_LOCK = ROOT_DIR / ".adaption_state.lock"

load_dotenv(ROOT_DIR / ".env")


def require_adaption_key() -> str:
    """Return ADAPTION_API_KEY from environment or raise a clear setup error."""
    key = os.environ.get("ADAPTION_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "ADAPTION_API_KEY is not set. Create an API key at "
            "https://adaptionlabs.ai/app/settings?tab=api_keys and add it to .env "
            "or export ADAPTION_API_KEY in your shell."
        )
    return key


def load_state() -> dict[str, Any]:
    """Load persisted Adaption dataset and AutoScientist run IDs."""
    if not STATE_FILE.exists():
        return {}
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def save_state(updates: dict[str, Any]) -> dict[str, Any]:
    """Merge updates into .adaption_state.json safely across concurrent scripts."""
    deadline = time.monotonic() + 10.0
    fd = None
    while time.monotonic() < deadline:
        try:
            fd = os.open(STATE_LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            time.sleep(0.05)
    try:
        state = load_state()
        state.update(updates)
        STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
        return state
    finally:
        if fd is not None:
            os.close(fd)
            STATE_LOCK.unlink(missing_ok=True)
