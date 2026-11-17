from app.pipeline.ontology import load_ontology
from app.schemas import Event, Modality


def audio(label: str, conf: float, start: float = 0.0, end: float = 1.0, mean=None, i=0) -> Event:
    onto = load_ontology()
    return Event(id=f"a{i}", modality=Modality.audio, label=label,
                 category=onto.category_of(label).name, start_time=start, end_time=end,
                 confidence=conf, mean_confidence=conf if mean is None else mean, source="test")


def visual(label: str, conf: float, start: float = 0.0, end: float = 1.0, i=0) -> Event:
    onto = load_ontology()
    return Event(id=f"v{i}", modality=Modality.visual, label=label,
                 category=onto.visual_category(label), start_time=start, end_time=end,
                 confidence=conf, mean_confidence=conf, source="test")
