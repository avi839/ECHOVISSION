"""Safe upload handling: streamed size limit, magic-byte check, FFprobe validation."""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.config import Settings
from app.pipeline import media
from app.schemas import MediaInfo

CHUNK = 1024 * 1024


async def save_and_validate(upload: UploadFile, settings: Settings) -> tuple[str, Path, MediaInfo]:
    original = Path(upload.filename or "upload").name[:200]
    ext = Path(original).suffix.lower()
    if ext not in settings.allowed_extensions:
        raise HTTPException(415, f"Unsupported file extension '{ext}'. Allowed: "
                                 f"{', '.join(settings.allowed_extensions)}")
    job_id = uuid.uuid4().hex
    dest_dir = settings.uploads_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    # Server-generated name; the user-supplied filename is never used as a path.
    dest = dest_dir / f"{job_id}{ext}"
    size = 0
    head = b""
    try:
        with open(dest, "wb") as f:
            while True:
                chunk = await upload.read(CHUNK)
                if not chunk:
                    break
                if len(head) < 64:
                    head += chunk[: 64 - len(head)]
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise HTTPException(413, f"File exceeds the {settings.max_upload_mb} MB limit.")
                f.write(chunk)
        if size == 0:
            raise HTTPException(400, "The uploaded file is empty.")
        container = media.sniff_container(head)
        if container is None or container not in media.EXTENSION_CONTAINERS.get(ext, set()):
            raise HTTPException(415, "File content does not match a supported video container "
                                     f"for '{ext}'.")
        try:
            info = media.probe(dest)
            media.verify_decodable(dest)
        except media.MediaError as exc:
            raise HTTPException(422, str(exc)) from exc
        if info.duration > settings.max_duration_sec:
            raise HTTPException(422, f"Video is {info.duration:.1f}s long; the limit is "
                                     f"{settings.max_duration_sec:.0f}s.")
        if info.duration < settings.min_duration_sec:
            raise HTTPException(422, "Video is too short to analyse.")
        if info.width * info.height > 3840 * 2160:
            raise HTTPException(422, "Resolution above 4K is not supported.")
        return job_id, dest, info
    except BaseException:
        if dest.exists():
            os.remove(dest)
        raise
