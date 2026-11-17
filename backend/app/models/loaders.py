"""Lazy model loaders. Models are only loaded inside the worker process."""
from __future__ import annotations

import gc
import shutil
import urllib.request
from pathlib import Path

from app.config import Settings

YAMNET_WEIGHTS_URL = "https://storage.googleapis.com/audioset/yamnet.h5"


def ensure_yamnet_weights(settings: Settings) -> Path:
    path = settings.models_dir / "yamnet.h5"
    if not path.exists():
        tmp = path.with_suffix(".part")
        with urllib.request.urlopen(YAMNET_WEIGHTS_URL, timeout=120) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        tmp.replace(path)
    return path


def load_audio_model(settings: Settings):
    from app.models.yamnet_torch import load_yamnet

    return load_yamnet(ensure_yamnet_weights(settings))


def yolo_weights_path(settings: Settings) -> Path:
    return settings.models_dir / settings.yolo_model


def load_visual_model(settings: Settings):
    from ultralytics import YOLO

    local = yolo_weights_path(settings)
    if local.exists():
        return YOLO(str(local))
    model = YOLO(settings.yolo_model)  # downloads into CWD on first use
    downloaded = Path(settings.yolo_model)
    if downloaded.exists() and not local.exists():
        shutil.move(str(downloaded), local)
        return YOLO(str(local))
    return model


def release(*_models) -> None:
    """Drop references and collect garbage between pipeline stages."""
    gc.collect()
