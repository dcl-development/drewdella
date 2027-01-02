from worker.edl import EDLRow, auto_edl, pick_hook_window, validate_edl_rules


def _vision(labels):
    return {cid: {"label": lab, "hook_score": 0.8, "energy": 0.7} for cid, lab in labels.items()}


def test_no_three_same_label_rule():
    rows = [
        EDLRow(0.0, "a", 1.0, 0.5),
        EDLRow(2.0, "b", 1.0, 0.5),
        EDLRow(4.0, "c", 1.0, 0.5),
        EDLRow(6.0, "d", 1.0, 0.5),
    ]
    vision = _vision({"a": "performance", "b": "performance", "c": "performance", "d": "broll"})
    issues = validate_edl_rules(rows, vision)
    assert any("three_same_label:performance" in i for i in issues)


def test_fast_cut_rule():
    rows = [
        EDLRow(0.0, "a", 1.0, 0.5),
        EDLRow(0.5, "b", 1.0, 0.5),
    ]
    vision = _vision({"a": "broll", "b": "night"})
    issues = validate_edl_rules(rows, vision)
    assert any(i.startswith("cut_too_fast") for i in issues)


def test_auto_edl_produces_rows():
    song = {
        "duration_s": 30.0,
        "beats": [float(i) for i in range(0, 30)],
        "downbeats": [float(i) for i in range(0, 30, 4)],
        "segments": [0.0, 10.0, 20.0, 30.0],
    }
    sync = {"clipA": {"refined": -1.5, "syncable": True}}
    shots = {"clipA": {"usable": True, "blur_laplacian_mean": 120, "face_crop_x": 0.5}}
    vision = {"clipA": {"label": "performance", "hook_score": 0.9, "energy": 0.8}}
    rows = auto_edl(song, sync, shots, vision, ["clipA"])
    assert len(rows) >= 3
    assert rows[0].clip == "clipA"


def test_pick_hook_window():
    song = {"duration_s": 120.0, "downbeats": [0.0, 4.0, 80.0, 100.0]}
    vision = {"c1": {"hook_score": 0.9}}
    t0 = pick_hook_window(song, vision, window_s=30.0)
    assert 0.0 <= t0 <= 90.0