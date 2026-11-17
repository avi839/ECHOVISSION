from pathlib import Path

import numpy as np
import pytest

from app.config import get_settings
from app.pipeline.ontology import load_ontology

ONTO = load_ontology()
COCO = {"person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
        "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat",
        "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack",
        "umbrella", "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball",
        "kite", "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket",
        "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
        "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair",
        "couch", "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
        "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
        "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier",
        "toothbrush"}


def test_every_yamnet_class_has_a_category():
    assert len(ONTO.yamnet_labels) == 521
    assert set(ONTO.yamnet_labels) == set(ONTO.label_to_category)


def test_all_source_labels_are_real_coco_classes():
    for cat in ONTO.categories.values():
        assert set(cat.sources) <= COCO, cat.name
        assert 0.0 <= cat.offscreen_prior <= 1.0


@pytest.mark.parametrize("label,expected", [
    ("Bark", "dog"), ("Meow", "cat"), ("Speech", "speech"), ("Clapping", "hands"),
    ("Vehicle horn, car horn, honking", "car"), ("Chirp, tweet", "bird"),
    ("Jet engine", "aircraft"), ("Silence", "silence"), ("Pop music", "music"),
    ("Gunshot, gunfire", "explosion_gunshot"), ("Traffic noise, roadway noise", "traffic"),
])
def test_key_mappings(label, expected):
    assert ONTO.label_to_category[label] == expected


WEIGHTS = get_settings().models_dir / "yamnet.h5"


@pytest.mark.skipif(not WEIGHTS.exists(), reason="YAMNet weights not downloaded")
def test_yamnet_port_sanity():
    from app.models.yamnet_torch import load_yamnet
    m = load_yamnet(WEIGHTS)
    s, e = m.infer(np.zeros(16000 * 2, np.float32))
    assert s.shape[1] == 521 and e.shape[1] == 1024
    assert ONTO.yamnet_labels[int(s.mean(0).argmax())] == "Silence"
    # 3 s of audio -> patches at 0.48 s hop
    s, _ = m.infer(np.zeros(16000 * 3, np.float32))
    assert s.shape[0] == 6


SAMPLE = Path(__file__).resolve().parents[2] / "eval" / "samples" / "src" / "miaow_16k.wav"


@pytest.mark.skipif(not (WEIGHTS.exists() and SAMPLE.exists()), reason="sample/weights missing")
def test_yamnet_recognises_official_cat_sample():
    import soundfile as sf
    from app.models.yamnet_torch import load_yamnet
    wav, sr = sf.read(str(SAMPLE), dtype="float32")
    assert sr == 16000
    s, _ = load_yamnet(WEIGHTS).infer(wav)
    top = [ONTO.yamnet_labels[i] for i in np.argsort(-s.mean(0))[:5]]
    assert "Cat" in top
