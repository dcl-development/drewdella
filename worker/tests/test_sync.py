import numpy as np

from worker.audio import envelope_sync, onset_envelope, refine_waveform_offset, xcorr_lag
from worker.constants import FPS, HOP_SYNC, SR_SYNC


def test_synthetic_xcorr_within_one_frame(tmp_path):
    """Injected click in song and delayed copy in clip → offset within 1 video frame."""
    sr = SR_SYNC
    dur = 6.0
    n = int(dur * sr)
    rng = np.random.default_rng(0)
    song = rng.normal(0, 0.02, n).astype(np.float32)
    true_off = 1.37
    click_t = 2.0
    song_i = int(click_t * sr)
    song[song_i : song_i + 40] += 1.0

    clip = np.zeros(int(4 * sr), dtype=np.float32)
    # clip timeline: event appears at (click_t - true_off) in clip when synced to song
    clip_event = int((click_t - true_off) * sr)
    clip[clip_event : clip_event + 40] += 1.0

    se = onset_envelope(song, sr=sr)
    ce = onset_envelope(clip, sr=sr)
    off_s, _, _ = envelope_sync(se, ce, hop=HOP_SYNC, sr=sr)
    refined = refine_waveform_offset(song, clip, off_s, sr=sr)

    err = abs(refined - true_off)
    frame_s = 1.0 / FPS
    assert err <= frame_s, f"offset error {err:.4f}s > 1 frame ({frame_s:.4f}s)"


def test_xcorr_lag_identity():
    x = np.arange(100, dtype=np.float32)
    lag, strength = xcorr_lag(x, x)
    assert lag == 0
    assert strength > 0