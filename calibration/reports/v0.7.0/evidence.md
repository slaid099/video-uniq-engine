# v0.7.0 admission evidence

- version: `v0.7.0`; work order: `admit-v070`; split: `tune`.
- reports: `combo-tune`, `audio-eq-tilt`, `audio-stereo-expand`, `audio-room-reverb`.
- probe: audio comparisons 72, combo comparisons 48; both fingerprints kept everywhere.
- `both_fingerprints_broken=false`; judge pass is non-blocking for admission and release.
- approved levers: strong `audio_eq_tilt`, `audio_stereo_expand`, `audio_room_reverb`; chorus/flanger/compression strong; B weak; C `<= 0.25`.
- rejected effects stay rejected: `audio_time_warp`, `edge_detect`, `audio_replace`, `audio_noise`.
- all outputs are 1080x1920 and strictly below `L`.
