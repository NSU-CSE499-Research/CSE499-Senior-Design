# BEAT-DF Label Schema (v1.0)

One JSON file per clip in `meta/clips/`. The JSON holds labels and file paths only; audio and video stay as WAV/MP4 outside Git.
`meta/index.csv` is generated automatically from the JSONs. Never edit it by hand.

## 1. Clip ID

```
{speaker}_{section}[-{platform}]_{lang}_{utt}_{version}
S012_C2-wa_bn_003_fake01
```

| Part | Values |
|---|---|
| speaker | `S001`–`S999` (anonymous ID, never a real name) |
| section | `C1`–`C6` (see below) |
| platform | only for C2, C3, C6: `sim`, `wa` (WhatsApp), `ms` (Messenger) |
| lang | `bn`, `en`, `mx` (code-mixed) |
| utt | 3-digit utterance number from the script, `000` for free speech |
| version | `real`, or `fake01`, `fake02`, … |

## 2. Sections

| Code | Meaning | Audio | Video |
|---|---|---|---|
| C1 | Audio recorded on a phone microphone | yes | null |
| C2 | Call audio recorded by call-recording software on the phone | yes | null |
| C3 | Call audio recorded from outside by a second phone | yes | null |
| C4 | Video only (made by muting a C5 clip) | null | yes |
| C5 | Video with audio | yes | yes |
| C6 | Video call (screen-recorded on the receiving phone) | yes | yes |

## 3. Fields

| Field | Type | Required | Allowed values / notes |
|---|---|---|---|
| `schema_version` | string | yes | `"1.0"` |
| `clip_id` | string | yes | Pattern in section 1; must equal the file name without `.json` |
| `parent_clip_id` | string or null | yes | Clip this one was made from; null for originals |
| `relation` | string | yes | `original`, `fake_of`, `channel_of`, `muted_of` |
| `speaker_id` | string | yes | Whose recording is the base |
| `impersonated_id` | string or null | yes | Identity the fake imitates: same as `speaker_id` for word edits in the speaker's own voice, another ID for face swap or voice cloning of someone else; null for real clips |
| `section` | string | yes | `C1`–`C6` |
| `language` | string | yes | `bn`, `en`, `mx` |
| `script_type` | string | yes | `read`, `free` |
| `environment` | string | yes | `quiet`, `noisy` |
| `media.audio` | path or null | yes | Model-ready WAV (16 kHz, mono, 16-bit) |
| `media.video` | path or null | yes | Model-ready MP4 (H.264, 25 fps) |
| `media.raw` | path | yes | Original file exactly as recorded (m4a, amr, opus, mp4…) |
| `format.orig_codec` | string | yes | Codec of the raw file |
| `format.orig_sample_rate` | int | yes | Sample rate of the raw audio (e.g. 8000, 16000, 48000) |
| `format.sample_rate` | int or null | yes | 16000 for model-ready audio |
| `format.fps` | number or null | yes | 25 for model-ready video |
| `format.duration_sec` | number | yes | Duration of the model-ready file |
| `channel.platform` | string | yes | `none`, `sim`, `whatsapp`, `messenger` |
| `channel.operator` | string or null | yes | `GP`, `Robi`, `Banglalink`, `Teletalk` |
| `channel.network` | string or null | yes | `2G`, `3G`, `4G`, `wifi` |
| `channel.recording` | string | yes | `direct`, `software`, `second_phone`, `screen_record` |
| `channel.playback` | string or null | yes | For C2/C3/C6: `injected` (sent straight into the call) or `speaker` (played aloud next to the phone) |
| `channel.device_tx` | string or null | yes | Sending device model |
| `channel.device_rx` | string or null | yes | Receiving/recording device model |
| `labels.audio` | string or null | yes | `real`, `fake`; null if no audio |
| `labels.video` | string or null | yes | `real`, `fake`; null if no video |
| `labels.overall` | string | yes | `real`, `partial_fake`, `full_fake`, `ai_generated` |
| `labels.fake_segments` | list | yes | Empty for real clips; see below |
| `generators` | object | yes | Tool name → version, e.g. `{"rvc": "v2"}`; empty for real |
| `transcript.orig` | string or null | yes | Original sentence |
| `transcript.edited` | string or null | yes | Sentence after word edits; null if not edited |
| `consent_id` | string | yes | Code that links to the consent form kept outside the repo |
| `qc.status` | string | yes | `unchecked`, `pass`, `fail` |
| `qc.checked_by` | string or null | yes | Team member |
| `qc.notes` | string | yes | Free text, may be empty |
| `created_by` | string | yes | Team member |
| `created_at` | string | yes | ISO date, `YYYY-MM-DD` |

### Fake segment

| Field | Values |
|---|---|
| `start`, `end` | Seconds in the model-ready file, `0 ≤ start < end ≤ duration_sec` |
| `modality` | `audio`, `video`, `both` |
| `method` | `rvc`, `xtts`, `vits`, `freevc`, `wav2lip`, `videoretalking`, `roop`, `inswapper`, `splice` |
| `edit` | `replace`, `insert`, `delete`, `full` |

## 4. Consistency rules (checked by the validator)

1. `clip_id` matches the file name and the pattern in section 1.
2. C1, C2, C3 → `media.video` and `labels.video` are null. C4 → `media.audio` and `labels.audio` are null.
3. `labels.overall = real` ⇔ `fake_segments` is empty and no modality label is `fake`.
4. A modality labelled `fake` has at least one segment covering that modality (`both` counts for audio and video).
5. Segments lie inside `[0, duration_sec]` and do not overlap within the same modality.
6. `full_fake` ⇔ one segment with `edit = full` covering the whole clip.
7. `relation = original` ⇔ `parent_clip_id` is null.
8. A channel or muted version keeps its parent's labels for the modalities it still has (a muted clip turns `both` segments into `video`; an audio-only call turns them into `audio`). Segment times in call recordings are re-aligned using the beep at the start of each call.
9. `speaker_id`, `impersonated_id` and `consent_id` exist in `speakers.csv`.

## 5. Where things live

| Item | Location |
|---|---|
| Clip JSONs, `index.csv`, `speakers.csv`, `splits/` | GitHub (this repo) |
| Raw and model-ready media | External HDD (master copy) + private Kaggle Datasets |
| Consent forms, real names, phone numbers | Outside the repo, in a protected folder |

## 6. Workflow

1. Fill one row per recorded file in `templates/recording_log.csv` during the session.
2. A script turns the log into JSONs for originals; generation scripts write JSONs for fakes, channel and muted versions.
3. Open a pull request; the validator checks every rule above.
4. After merge, the script rebuilds `index.csv`.
5. Speaker splits in `splits/` are fixed once and never changed.
