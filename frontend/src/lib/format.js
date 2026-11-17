export function fmtTime(t) {
  if (t == null || Number.isNaN(t)) return '--:--'
  const m = Math.floor(t / 60)
  const s = t - m * 60
  return `${String(m).padStart(2, '0')}:${s.toFixed(1).padStart(4, '0')}`
}

export function fmtDate(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString()
}

export const pct = (v) => `${Math.round((v ?? 0) * 100)}%`

export const OUTCOMES = {
  consistent: {
    label: 'Consistent',
    short: 'Consistent',
    text: 'text-emerald-300', bg: 'bg-emerald-500', soft: 'bg-emerald-500/15 border-emerald-500/40',
    hex: '#10b981',
  },
  potential_mismatch: {
    label: 'Potential mismatch',
    short: 'Mismatch',
    text: 'text-rose-300', bg: 'bg-rose-500', soft: 'bg-rose-500/15 border-rose-500/40',
    hex: '#f43f5e',
  },
  insufficient_evidence: {
    label: 'Insufficient evidence / needs review',
    short: 'Needs review',
    text: 'text-amber-300', bg: 'bg-amber-500', soft: 'bg-amber-500/15 border-amber-500/40',
    hex: '#f59e0b',
  },
}

export const REASONS = {
  possible_off_screen_source: 'The sound may come from a source outside the frame',
  conflicting_evidence: 'Some sounds match the visuals and others do not',
  audio_not_visually_groundable: 'The visual model cannot detect this kind of sound source',
  no_visual_detections: 'No supported objects were detected',
  low_audio_confidence: 'No sound reached the detection threshold',
  only_ambient_or_unknown_audio: 'Only ambient noise or unknown sounds',
  silence: 'The audio is silent',
  weak_evidence: 'The evidence is too weak to decide',
  no_audio_stream: 'The video has no audio track',
  media_device_visible: 'A screen or phone is visible and could be playing the sound',
  low_light: 'The frames are dark',
  blurry_frames: 'The frames are blurry',
  low_audio_level: 'The audio is very quiet',
  audio_clipping: 'The audio is clipping (distorted)',
}

export const STAGES = [
  ['queued', 'Waiting in queue'],
  ['starting', 'Starting worker'],
  ['inspecting_media', 'Inspecting media'],
  ['extracting_audio', 'Extracting audio'],
  ['sampling_frames', 'Sampling frames'],
  ['audio_analysis', 'Classifying sounds (YAMNet)'],
  ['speech_to_text', 'Transcribing speech (Whisper)'],
  ['visual_analysis', 'Detecting objects (YOLO)'],
  ['quality_checks', 'Checking media quality'],
  ['alignment_and_fusion', 'Aligning events and fusing evidence'],
  ['rendering_evidence', 'Rendering evidence frames'],
  ['finalizing', 'Finalizing results'],
  ['building_report', 'Building PDF report'],
  ['completed', 'Completed'],
]
