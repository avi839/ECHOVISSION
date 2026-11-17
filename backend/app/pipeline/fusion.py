"""EchoVision multimodal fusion engine.

Works on aligned *event records*, not raw model outputs. For every analysis
window it scores each salient sound category against the visible objects:

  salience  s_c   = max over labels in category c of 0.5*(max + mean) score
  support   u_c   = max over visible objects v of compat(c, v) * conf(v)
  off-screen p_c  = base prior(c) + scene-context boost (street, media device)
  ground.   g_c   = 1 informative & groundable | 0.5 context & groundable | 0
  contradiction  k_c = s_c * (1 - u_c) * (1 - p_c) * g_c * V
      where V = visual evidence strength (noisy-OR of object confidences)

  per family F (correlated categories, e.g. Bird + Animal):
                  K_F = max k_c,  U_F = max s_c*u_c
  mismatch score  M = 1 - prod_F(1 - K_F)          (noisy-OR across families)
  support score   S = 1 - prod_F(1 - U_F)
  quality factor  q = 0.85 ** (#media quality issues); M and S are scaled by q

Decision (thresholds are configurable hypotheses, tune on validation data):
  * no audio / nothing salient / no detections      -> insufficient_evidence
  * M >= T_m and S <  T_s                            -> potential_mismatch
  * M >= T_m and S >= T_s                            -> insufficient (conflicting)
  * S >= T_s                                         -> consistent
  * otherwise                                        -> insufficient_evidence

Sounds whose source class YOLO cannot detect (e.g. gunshots, doors) can never
create a contradiction; they are reported as not visually groundable. Visible
objects that make no sound are never treated as contradictions either (dogs
and cars are often silent).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from app.config import AnalysisOptions
from app.pipeline.alignment import AlignedWindow
from app.pipeline.ontology import Ontology, family_of
from app.schemas import (AudioAssessment, EvidenceItem, Outcome, QualityFlags,
                         Segment)

GENERIC_PARENT_LABELS = {
    "Animal", "Domestic animals, pets", "Livestock, farm animals, working animals",
    "Wild animals", "Vehicle", "Motor vehicle (road)", "Engine", "Human sounds",
}
QUALITY_PENALTY = 0.85
MAX_OFFSCREEN = 0.95
STREET_MIN_CONF = 0.4


@dataclass
class WindowDecision:
    window: AlignedWindow
    outcome: Outcome
    mismatch: float
    support: float
    evidence: float
    assessments: list[AudioAssessment]
    reasons: list[str]
    explanation: str
    quality: QualityFlags


def _noisy_or(values: list[float]) -> float:
    p = 1.0
    for v in values:
        p *= 1.0 - max(0.0, min(1.0, v))
    return 1.0 - p


def _ev(e) -> EvidenceItem:
    return EvidenceItem(event_id=e.id, modality=e.modality, label=e.label,
                        category=e.category, confidence=e.confidence,
                        start_time=e.start_time, end_time=e.end_time)


def _fmt_objs(visible: dict[str, float], n: int = 4) -> str:
    items = sorted(visible.items(), key=lambda kv: -kv[1])[:n]
    return ", ".join(f"{k} ({v:.2f})" for k, v in items)


def decide_window(w: AlignedWindow, onto: Ontology, opts: AnalysisOptions,
                  quality: QualityFlags, has_audio: bool) -> WindowDecision:
    reasons: list[str] = []

    # ---- visual evidence ------------------------------------------------
    visible: dict[str, float] = {}
    for v in w.visual:
        visible[v.label] = max(visible.get(v.label, 0.0), v.confidence)
    visual_strength = _noisy_or(list(visible.values()))
    street = max((c for k, c in visible.items() if k in onto.street_context), default=0.0)
    media = max((c * wgt for k, c in visible.items()
                 for d, wgt in onto.media_devices.items() if k == d), default=0.0)

    # ---- audio evidence grouped by category -----------------------------
    by_cat: dict[str, list] = defaultdict(list)
    for a in w.audio:
        by_cat[a.category].append(a)

    q = QUALITY_PENALTY ** len(quality.issues)
    if quality.issues:
        reasons.extend(quality.issues)

    if not has_audio:
        return WindowDecision(w, Outcome.insufficient_evidence, 0.0, 0.0, 0.0, [],
                              ["no_audio_stream"],
                              "The video has no audio stream, so audio-visual consistency "
                              "cannot be assessed.", quality)

    assessments: list[AudioAssessment] = []
    contradictions: dict[str, float] = {}
    supports: dict[str, float] = {}
    non_groundable_salient: list[str] = []
    offscreen_explained: list[str] = []
    # Best event + salience per category (skip non-informative / weak ones).
    salient: dict[str, tuple] = {}
    for cat_name, events in by_cat.items():
        if onto.categories[cat_name].kind == "non_informative":
            continue
        best = max(events, key=lambda e: 0.5 * (e.confidence + e.mean_confidence))
        s = 0.5 * (best.confidence + best.mean_confidence)
        if s >= opts.min_audio_salience:
            salient[cat_name] = (best, s)
    # Generic parent labels ('Animal', 'Vehicle', ...) fire alongside their
    # specific child ('Bird', 'Car'). When a specific sibling in the same family
    # is salient, the generic label is explained by it and adds no evidence.
    specific_fams = {family_of(c) for c, (b, _) in salient.items()
                     if b.label not in GENERIC_PARENT_LABELS}
    for cat_name, (best, s) in salient.items():
        if best.label in GENERIC_PARENT_LABELS and family_of(cat_name) in specific_fams:
            continue
        cat = onto.categories[cat_name]
        u, supported_by = 0.0, []
        for vlabel, vconf in visible.items():
            c = onto.compatibility(cat_name, vlabel) * vconf
            if c > 0:
                supported_by.append(vlabel)
            u = max(u, c)
        p = cat.offscreen_prior
        if street >= STREET_MIN_CONF:
            p += cat.context_boost.get("street", 0.0)
        if media > 0 and cat_name not in ("speech", "music", "singing", "media_playback"):
            p += 0.5 * media  # a visible screen/phone can play arbitrary sounds
        p = min(MAX_OFFSCREEN, p)
        if not cat.groundable:
            g = 0.0
        elif cat.kind == "informative":
            g = 1.0
        else:
            g = 0.5
        k = s * (1.0 - u) * (1.0 - p) * g * visual_strength
        if not cat.groundable:
            non_groundable_salient.append(best.label)
            note = "source not detectable by the visual model"
        elif u >= 0.3:
            note = f"compatible with visible {', '.join(supported_by)}"
        elif p >= 0.6:
            note = "no visible source; commonly produced off-screen"
            offscreen_explained.append(best.label)
        else:
            note = "no compatible visible source"
        assessments.append(AudioAssessment(
            event_id=best.id, label=best.label, category=cat_name,
            salience=round(s, 4), support=round(u, 4), supported_by=supported_by,
            offscreen_prior=round(p, 3), groundable=cat.groundable,
            contradiction=round(k, 4), note=note))
        fam = family_of(cat_name)
        contradictions[fam] = max(contradictions.get(fam, 0.0), k)
        supports[fam] = max(supports.get(fam, 0.0), s * u)

    M = _noisy_or(list(contradictions.values())) * q
    S = _noisy_or(list(supports.values())) * q
    evidence = max((a.salience for a in assessments), default=0.0) * max(visual_strength, 0.0)

    top_audio = sorted(assessments, key=lambda a: -a.salience)
    audio_txt = ", ".join(f"'{a.label}' ({a.salience:.2f})" for a in top_audio[:3])

    # ---- decision -------------------------------------------------------
    if not assessments:
        only = {a.category for a in w.audio}
        if not w.audio:
            reasons.append("low_audio_confidence")
            expl = "No sound event reached the detection threshold in this interval."
        elif only <= {"silence"}:
            reasons.append("silence")
            expl = "The audio is silent in this interval."
        else:
            reasons.append("only_ambient_or_unknown_audio")
            expl = ("Only ambient noise, room tone or weak/unknown sounds were detected; "
                    "there is nothing specific to compare with the visuals.")
        outcome = Outcome.insufficient_evidence
    elif not visible:
        reasons.append("no_visual_detections")
        outcome = Outcome.insufficient_evidence
        expl = (f"Heard {audio_txt}, but the visual model detected no supported objects, "
                "so the sound cannot be confirmed or contradicted.")
    elif M >= opts.mismatch_threshold and S < opts.consistent_support_threshold:
        outcome = Outcome.potential_mismatch
        worst = max(assessments, key=lambda a: a.contradiction)
        expl = (f"'{worst.label}' ({worst.category}, score {worst.salience:.2f}) has no "
                f"compatible visible source. Visible: {_fmt_objs(visible)}. The estimated "
                f"chance of an off-screen source for this sound here is {worst.offscreen_prior:.2f}. "
                "This may be an audio-visual mismatch; human review is recommended.")
        if worst.offscreen_prior >= 0.4:
            reasons.append("possible_off_screen_source")
    elif M >= opts.mismatch_threshold and S >= opts.consistent_support_threshold:
        outcome = Outcome.insufficient_evidence
        reasons.append("conflicting_evidence")
        sup = max(assessments, key=lambda a: a.salience * a.support)
        worst = max(assessments, key=lambda a: a.contradiction)
        expl = (f"Mixed evidence: '{sup.label}' is compatible with visible "
                f"{', '.join(sup.supported_by) or 'objects'}, but '{worst.label}' has no "
                "visible source. It may come from off-screen; review the interval.")
    elif S >= opts.consistent_support_threshold:
        outcome = Outcome.consistent
        sup = max(assessments, key=lambda a: a.salience * a.support)
        objs = ", ".join(f"{v} ({visible[v]:.2f})" for v in sup.supported_by)
        expl = (f"'{sup.label}' ({sup.salience:.2f}) is compatible with visible {objs}. "
                "The evidence appears consistent; this does not prove authenticity.")
    else:
        outcome = Outcome.insufficient_evidence
        if non_groundable_salient:
            reasons.append("audio_not_visually_groundable")
        if offscreen_explained:
            reasons.append("possible_off_screen_source")
        if not non_groundable_salient and not offscreen_explained:
            reasons.append("weak_evidence")
        expl = (f"Heard {audio_txt}; visible {_fmt_objs(visible)}. The evidence is too weak or "
                "too ambiguous for a conclusion")
        if non_groundable_salient:
            expl += f" ({', '.join(non_groundable_salient[:2])} cannot be checked visually)"
        expl += "."

    if media > 0.15:
        reasons.append("media_device_visible")
    return WindowDecision(w, outcome, round(M, 4), round(S, 4), round(evidence, 4),
                          assessments, sorted(set(reasons)), expl, quality)


def merge_segments(decisions: list[WindowDecision]
                   ) -> tuple[list[Segment], list[AlignedWindow]]:
    """Merge consecutive windows with the same outcome into segments.

    Returns the segments plus, per segment, the most representative window
    (used to choose the keyframe).
    """
    segments: list[Segment] = []
    group: list[WindowDecision] = []

    def flush() -> None:
        if not group:
            return
        key = max(group, key=lambda d: d.mismatch if d.outcome == Outcome.potential_mismatch
                  else d.support if d.outcome == Outcome.consistent else d.evidence)
        audio, visual = {}, {}
        for d in group:
            for a in d.window.audio:
                audio.setdefault(a.id, _ev(a))
            for v in d.window.visual:
                visual.setdefault(v.id, _ev(v))
        # A media-quality issue is reported for the segment only if it affects at
        # least half of its windows; one quiet tail window should not label a
        # whole 8 s speech segment as "very quiet". Per-window issues stay in
        # result.windows for anyone who needs the detail.
        q_count: dict[str, int] = {}
        for d in group:
            for i in d.quality.issues:
                q_count[i] = q_count.get(i, 0) + 1
        issues = sorted(i for i, n in q_count.items() if n * 2 >= len(group))
        dropped = set(q_count) - set(issues)
        segments.append(Segment(
            index=len(segments),
            start_time=group[0].window.start, end_time=group[-1].window.end,
            outcome=group[0].outcome,
            mismatch_score=round(max(d.mismatch for d in group), 4),
            support_score=round(sum(d.support for d in group) / len(group), 4),
            evidence_strength=round(max(d.evidence for d in group), 4),
            visual_events=sorted(visual.values(), key=lambda e: -e.confidence),
            audio_events=sorted(audio.values(), key=lambda e: -e.confidence),
            assessments=key.assessments,
            explanation=key.explanation,
            uncertainty_reasons=sorted({r for d in group for r in d.reasons} - dropped),
            quality=QualityFlags(
                audio_rms_db=key.quality.audio_rms_db,
                audio_clipping_ratio=key.quality.audio_clipping_ratio,
                mean_brightness=key.quality.mean_brightness,
                sharpness=key.quality.sharpness, issues=issues),
        ))
        key_windows.append(key.window)

    key_windows: list[AlignedWindow] = []
    for d in decisions:
        if group and d.outcome != group[-1].outcome:
            flush()
            group = []
        group.append(d)
    flush()
    return segments, key_windows


def overall_outcome(decisions: list[WindowDecision]) -> tuple[Outcome, str]:
    n = len(decisions)
    if n == 0:
        return Outcome.insufficient_evidence, "Nothing could be analysed."
    if all("no_audio_stream" in d.reasons for d in decisions):
        return (Outcome.insufficient_evidence,
                "The video has no audio stream, so audio-visual consistency cannot be assessed.")
    mism = sum(d.outcome == Outcome.potential_mismatch for d in decisions)
    cons = sum(d.outcome == Outcome.consistent for d in decisions)
    if mism:
        return (Outcome.potential_mismatch,
                f"{mism} of {n} analysed windows show a potential audio-visual mismatch. "
                "Review the flagged intervals; this is an indicator, not proof of manipulation.")
    if cons and cons / n >= 0.3:
        return (Outcome.consistent,
                f"{cons} of {n} windows show compatible audio and visual evidence and none "
                "were flagged. This does not prove the video is authentic.")
    return (Outcome.insufficient_evidence,
            f"Only {cons} of {n} windows had enough compatible evidence and none were "
            "flagged; the system cannot reach a reliable conclusion for this video.")


def top_label_baseline(audio_events, visual_events, onto: Ontology) -> Outcome:
    """Simple baseline for evaluation: whole-clip top sound vs top object lookup."""
    informative = [a for a in audio_events
                   if onto.categories[a.category].kind != "non_informative"]
    if not informative or not visual_events:
        return Outcome.insufficient_evidence
    top_a = max(informative, key=lambda a: a.confidence)
    top_v = max(visual_events, key=lambda v: v.confidence)
    if onto.compatibility(top_a.category, top_v.label) > 0:
        return Outcome.consistent
    return Outcome.potential_mismatch
