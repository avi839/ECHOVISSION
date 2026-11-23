"""API tests: upload validation, job lifecycle, results, report, feedback, delete.

Uses a temporary storage dir. The full-pipeline test generates a short clip
with FFmpeg and needs model weights in models_cache (skipped otherwise).
"""
import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config

MODELS = config.BACKEND_DIR / "models_cache"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ECHOVISION_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("ECHOVISION_DATABASE_PATH", str(tmp_path / "storage" / "t.db"))
    monkeypatch.setenv("ECHOVISION_MODELS_DIR", str(MODELS))
    monkeypatch.setenv("ECHOVISION_MAX_DURATION_SEC", "20")
    config.get_settings.cache_clear()
    from app.main import app
    with TestClient(app) as c:
        yield c
    config.get_settings.cache_clear()


def make_clip(path: Path, seconds: float = 3.0, audio: bool = True) -> Path:
    args = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
            f"testsrc=size=320x240:rate=25:duration={seconds}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-shortest"]
    args += ["-pix_fmt", "yuv420p", str(path)]
    subprocess.run(args, check=True)
    return path


def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["checks"]["ffmpeg"] is True


def test_rejects_bad_extension(client):
    r = client.post("/api/v1/videos", files={"file": ("x.exe", b"MZ\x90\x00", "video/mp4")})
    assert r.status_code == 415


def test_rejects_disguised_file(client):
    r = client.post("/api/v1/videos", files={"file": ("fake.mp4", b"hello world" * 100, "video/mp4")})
    assert r.status_code == 415


def test_rejects_corrupt_container(client):
    data = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 2000
    r = client.post("/api/v1/videos", files={"file": ("bad.mp4", data, "video/mp4")})
    assert r.status_code == 422


def test_rejects_too_long(client, tmp_path):
    clip = make_clip(tmp_path / "long.mp4", seconds=25)
    r = client.post("/api/v1/videos", files={"file": ("long.mp4", clip.read_bytes(), "video/mp4")})
    assert r.status_code == 422 and "limit" in r.json()["detail"]


def test_rejects_invalid_options(client, tmp_path):
    clip = make_clip(tmp_path / "c.mp4", seconds=1)
    r = client.post("/api/v1/videos", data={"options": json.dumps({"frame_interval_sec": 0.01})},
                    files={"file": ("c.mp4", clip.read_bytes(), "video/mp4")})
    assert r.status_code == 422


def test_translation_endpoints_validate(client):
    langs = client.get("/api/v1/translation/languages").json()
    assert "ta" in langs["languages"] and "CC-BY-NC" in langs["model"]
    jid = "0" * 32
    assert client.post(f"/api/v1/jobs/{jid}/translations", json={"target": "ta"}).status_code == 404
    assert client.get(f"/api/v1/jobs/{jid}/report?format=objects").status_code == 404


def test_unknown_job_and_path_traversal(client):
    assert client.get("/api/v1/jobs/" + "0" * 32).status_code == 404
    assert client.get("/api/v1/jobs/..%2F..%2Fetc").status_code == 404
    assert client.get("/api/v1/jobs/" + "0" * 32 + "/thumbnail").status_code == 404
    assert client.get("/api/v1/jobs/" + "0" * 32 + "/frames/..%2Fresult.json").status_code == 404


@pytest.mark.skipif(not ((MODELS / "yamnet.h5").exists() and (MODELS / "yolo11n.pt").exists())
                    or shutil.which("ffmpeg") is None, reason="models or ffmpeg missing")
def test_full_job_lifecycle(client, tmp_path):
    clip = make_clip(tmp_path / "clip.mp4", seconds=3)
    r = client.post("/api/v1/videos", files={"file": ("clip.mp4", clip.read_bytes(), "video/mp4")})
    assert r.status_code == 202, r.text
    job_id = r.json()["job_id"]
    deadline = time.time() + 240
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(1)
    assert job["status"] == "completed", job
    res = client.get(f"/api/v1/jobs/{job_id}/results").json()
    assert res["overall_outcome"] in ("consistent", "potential_mismatch", "insufficient_evidence")
    assert res["segments"] and res["media"]["has_audio"] is True
    assert client.get(f"/api/v1/jobs/{job_id}/report").headers["content-type"] == "application/pdf"
    assert client.get(f"/api/v1/jobs/{job_id}/report?format=json").status_code == 200
    obj = client.get(f"/api/v1/jobs/{job_id}/report?format=objects")
    assert obj.status_code == 200 and obj.headers["content-type"] == "application/pdf"
    assert res["object_report"] is not None
    # testsrc + sine has no speech -> nothing to translate
    assert client.post(f"/api/v1/jobs/{job_id}/translations", json={"target": "ta"}).status_code == 409
    assert client.post(f"/api/v1/jobs/{job_id}/translations", json={"target": "xx"}).status_code == 422
    kf = res["segments"][0]["keyframe"]
    assert client.get(f"/api/v1/jobs/{job_id}/frames/{kf}").status_code == 200
    assert client.get(f"/api/v1/jobs/{job_id}/video").status_code == 200
    th = client.get(f"/api/v1/jobs/{job_id}/thumbnail")
    assert th.status_code == 200 and th.headers["content-type"] == "image/jpeg" and len(th.content) > 500
    listed = next(j for j in client.get("/api/v1/jobs").json() if j["job_id"] == job_id)
    assert listed["preview"] is not None and "objects" in listed["preview"]
    fb = client.post(f"/api/v1/jobs/{job_id}/feedback",
                     json={"segment_index": 0, "verdict": "uncertain", "comment": "test"})
    assert fb.status_code == 201
    assert len(client.get(f"/api/v1/jobs/{job_id}/feedback").json()) == 1
    assert client.delete(f"/api/v1/jobs/{job_id}").status_code == 204
    assert client.get(f"/api/v1/jobs/{job_id}").status_code == 404
