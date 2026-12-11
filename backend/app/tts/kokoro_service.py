"""Offline local female neural TTS via kokoro-onnx (CPU ONNX, 0 GB GPU VRAM)."""

from __future__ import annotations

import io
import logging
import threading
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)

KOKORO_MODEL_FILENAME = "kokoro-v1.0.onnx"
KOKORO_VOICES_FILENAME = "voices-v1.0.bin"

KOKORO_MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
    "model-files-v1.0/kokoro-v1.0.onnx"
)
KOKORO_VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
    "model-files-v1.0/voices-v1.0.bin"
)

KOKORO_FEMALE_VOICES: dict[str, dict[str, str]] = {
    "af_heart": {"label": "Heart · Warm & Natural", "lang": "en-us"},
    "af_bella": {"label": "Bella · Expressive & Friendly", "lang": "en-us"},
    "af_sky": {"label": "Sky · Bright & Clear", "lang": "en-us"},
    "bf_emma": {"label": "Emma · Warm British", "lang": "en-gb"},
}

_KOKORO_LOCK = threading.Lock()
_KOKORO_INSTANCE: tuple[Path, Path, Any] | None = None


def get_kokoro_paths(tts_dir: Path) -> tuple[Path, Path]:
    """Return `(model_path, voices_path)` inside `tts_dir`."""
    return tts_dir / KOKORO_MODEL_FILENAME, tts_dir / KOKORO_VOICES_FILENAME


def is_kokoro_ready(tts_dir: Path) -> bool:
    """Return True if both Kokoro ONNX weights and voices binary exist on disk."""
    model_path, voices_path = get_kokoro_paths(tts_dir)
    return (
        model_path.is_file()
        and voices_path.is_file()
        and model_path.stat().st_size > 1024
        and voices_path.stat().st_size > 1024
    )


def download_kokoro_assets(tts_dir: Path) -> tuple[Path, Path]:
    """Download `kokoro-v1.0.onnx` and `voices-v1.0.bin` atomically into `tts_dir`."""
    tts_dir.mkdir(parents=True, exist_ok=True)
    model_path, voices_path = get_kokoro_paths(tts_dir)

    targets = [
        (KOKORO_MODEL_URL, model_path),
        (KOKORO_VOICES_URL, voices_path),
    ]
    for url, dest in targets:
        if dest.is_file() and dest.stat().st_size > 1024:
            logger.info("Kokoro asset already present: %s", dest)
            continue
        tmp_dest = dest.with_suffix(dest.suffix + ".tmp")
        logger.info("Downloading %s -> %s", url, dest)
        with httpx.stream("GET", url, follow_redirects=True, timeout=180.0) as resp:
            resp.raise_for_status()
            with tmp_dest.open("wb") as f:
                for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
        tmp_dest.replace(dest)
        logger.info("Saved %s (%.1f MB)", dest.name, dest.stat().st_size / (1024 * 1024))

    return model_path, voices_path


def _get_kokoro_engine(tts_dir: Path):
    """Return cached Kokoro instance for `tts_dir`."""
    global _KOKORO_INSTANCE
    model_path, voices_path = get_kokoro_paths(tts_dir)
    if not is_kokoro_ready(tts_dir):
        raise FileNotFoundError(
            f"Kokoro assets missing in {tts_dir}. Run `python -m app.cli setup-voice`."
        )

    with _KOKORO_LOCK:
        if (
            _KOKORO_INSTANCE is not None
            and _KOKORO_INSTANCE[0] == model_path
            and _KOKORO_INSTANCE[1] == voices_path
        ):
            return _KOKORO_INSTANCE[2]

        from kokoro_onnx import Kokoro  # type: ignore[import-untyped]

        engine = Kokoro(str(model_path), str(voices_path))
        _KOKORO_INSTANCE = (model_path, voices_path, engine)
        return engine


def synthesize_kokoro_wav(
    *,
    tts_dir: Path,
    text: str,
    voice: str = "af_heart",
    speed: float = 1.02,
) -> bytes:
    """Synthesize `text` into 16-bit PCM WAV bytes using local Kokoro-ONNX."""
    import soundfile as sf  # type: ignore[import-untyped]

    voice_id = voice if voice in KOKORO_FEMALE_VOICES else "af_heart"
    lang = KOKORO_FEMALE_VOICES[voice_id]["lang"]
    engine = _get_kokoro_engine(tts_dir)

    samples, sample_rate = engine.create(
        text.strip(),
        voice=voice_id,
        speed=speed,
        lang=lang,
    )
    buf = io.BytesIO()
    sf.write(buf, samples, sample_rate, format="WAV", subtype="PCM_16")
    return buf.getvalue()
