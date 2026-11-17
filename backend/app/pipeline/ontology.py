"""Compatibility ontology between AudioSet sound classes and COCO object classes.

Every YAMNet class is mapped to an EchoVision *category* by walking up the
official AudioSet ontology graph and taking the nearest ancestor that is an
anchor of some category (ties broken by category order in the JSON). This
gives full, auditable coverage of all 521 classes without hand-labelling each
one, while the category -> COCO-source table stays small enough to review.
"""
from __future__ import annotations

import csv
import json
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "ontology_data"


# Categories in one family share parent labels in AudioSet (e.g. 'Bird' also
# fires 'Animal'), so their scores are correlated. Fusion takes the max within
# a family and only combines independent families with noisy-OR.
FAMILIES = {
    "human": {"speech", "human_vocal", "singing", "human_locomotion", "human_body", "hands",
              "crowd"},
    "animal": {"dog", "cat", "horse", "cattle", "sheep_goat", "pig", "fowl", "bird",
               "wild_animal", "insect", "small_animal", "animal_generic"},
    "vehicle": {"car", "truck", "bus", "motorcycle", "road_vehicle_generic", "traffic",
                "emergency_siren", "train", "aircraft", "boat", "bicycle", "skateboard"},
    "nature": {"wind_weather", "water_nature", "fire"},
    "domestic": {"door", "kitchen", "microwave", "water_tap", "toilet", "hair_dryer",
                 "toothbrush", "scissors", "typing", "telephone", "clock",
                 "household_appliance", "small_objects", "glass", "liquid"},
}
FAMILY_OF = {c: f for f, cats in FAMILIES.items() for c in cats}


def family_of(category: str) -> str:
    return FAMILY_OF.get(category, category)


@dataclass(frozen=True)
class Category:
    name: str
    description: str
    kind: str  # informative | context | non_informative
    sources: dict[str, float]
    offscreen_prior: float
    context_boost: dict[str, float] = field(default_factory=dict)

    @property
    def groundable(self) -> bool:
        """True if at least one COCO class could visually confirm the source."""
        return bool(self.sources)


@dataclass
class Ontology:
    categories: dict[str, Category]
    label_to_category: dict[str, str]
    street_context: set[str]
    outdoor_context: set[str]
    media_devices: dict[str, float]
    yamnet_labels: list[str]

    def category_of(self, audio_label: str) -> Category:
        name = self.label_to_category.get(audio_label, "generic_sound")
        return self.categories[name]

    def compatibility(self, category: str, visual_label: str) -> float:
        cat = self.categories.get(category)
        if cat is None:
            return 0.0
        return float(cat.sources.get(visual_label, 0.0))

    def visual_category(self, coco_label: str) -> str:
        if coco_label in self.media_devices:
            return "media_device"
        if coco_label == "person":
            return "person"
        if coco_label in {"dog", "cat", "horse", "sheep", "cow", "elephant", "bear",
                          "zebra", "giraffe", "bird"}:
            return "animal"
        if coco_label in {"car", "truck", "bus", "motorcycle", "bicycle", "train",
                          "airplane", "boat"}:
            return "vehicle"
        return "object"


def _resolve_labels(cat_order: list[str], anchors: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    onto = json.loads((DATA_DIR / "audioset_ontology.json").read_text(encoding="utf-8"))
    by_id = {n["id"]: n for n in onto}
    by_name = {n["name"]: n for n in onto}
    parents: dict[str, list[str]] = {n["id"]: [] for n in onto}
    for n in onto:
        for c in n["child_ids"]:
            parents.setdefault(c, []).append(n["id"])

    missing = [a for a in anchors if a not in by_name]
    if missing:
        raise ValueError(f"Ontology anchors not found in AudioSet ontology: {missing}")
    anchor_ids = {by_name[a]["id"]: cat for a, cat in anchors.items()}
    order = {c: i for i, c in enumerate(cat_order)}

    with open(DATA_DIR / "yamnet_class_map.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    labels = [r["display_name"] for r in rows]
    mapping: dict[str, str] = {}
    for r in rows:
        start = r["mid"]
        best: tuple[int, int, str] | None = None
        seen = {start}
        q = deque([(start, 0)])
        while q:
            nid, dist = q.popleft()
            if nid in anchor_ids:
                cat = anchor_ids[nid]
                cand = (dist, order[cat], cat)
                if best is None or cand < best:
                    best = cand
                continue  # nearest anchor on this path found
            for p in parents.get(nid, []):
                if p not in seen:
                    seen.add(p)
                    q.append((p, dist + 1))
        if best is None:
            node = by_id.get(start)
            raise ValueError(f"No category for YAMNet class {r['display_name']} ({node})")
        mapping[r["display_name"]] = best[2]
    return mapping, labels


@lru_cache
def load_ontology() -> Ontology:
    spec = json.loads((DATA_DIR / "compatibility.json").read_text(encoding="utf-8"))
    cats: dict[str, Category] = {}
    anchors: dict[str, str] = {}
    for name, c in spec["categories"].items():
        cats[name] = Category(
            name=name, description=c["description"], kind=c["kind"],
            sources={k: float(v) for k, v in c["sources"].items()},
            offscreen_prior=float(c["offscreen_prior"]),
            context_boost={k: float(v) for k, v in c.get("context_boost", {}).items()},
        )
        for a in c["anchors"]:
            if a in anchors:
                raise ValueError(f"Anchor '{a}' assigned to two categories")
            anchors[a] = name
    mapping, labels = _resolve_labels(list(cats), anchors)
    return Ontology(
        categories=cats,
        label_to_category=mapping,
        street_context=set(spec["street_context_classes"]),
        outdoor_context=set(spec["outdoor_context_classes"]),
        media_devices={k: float(v) for k, v in spec["media_device_classes"].items()},
        yamnet_labels=labels,
    )
