"""Is a recitation clear enough to release, and which reciters have failed too often.

The test compares energy in frequency bands of the whole passage against the body of the
voice (250-3000 Hz).  It catches three faults: a harsh recording (3-4.5 kHz boosted), a muffled
one (almost nothing above 4.5 kHz) and a clipped one.  It cannot judge tajweed, echo or anything
only an ear can hear.

Calibrated on the 47 released reels of 21 Nov - 22 Dec 2026: the one reel judged unclear
(Maher, 16:125-128) measured harsh -4.3 dB; every other reel measured -6.7 dB or lower.

Rejections are kept in clarity.json.  A reciter rejected more than MAX_FAILS times within
365 days is left out of the rotation.

    python clarity.py record out/clarity_new.json     # add this run's rejections to clarity.json
"""
import datetime
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "clarity.json")
HARSH_DB = -5.5        # 3-4.5 kHz against 250-3000 Hz: higher than this is harsh
MUFFLED_DB = -34.0     # 4.5-10 kHz against 250-3000 Hz: lower than this is muffled
CLIP_SHARE = 0.001     # share of samples at full scale
MAX_FAILS = 10         # removed when rejected MORE than this many times in 365 days
SR = 48000


def _decode(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR),
                                   "-f", "f32le", "-"])
    return np.frombuffer(raw, dtype=np.float32)


def measure(paths):
    """(harsh_db, air_db, clipped_share) for the verse files taken together."""
    x = np.concatenate([_decode(p) for p in paths])
    n = len(x) // 4096
    power = (np.abs(np.fft.rfft(x[:n * 4096].reshape(-1, 4096) * np.hanning(4096), axis=1)) ** 2).sum(0)
    f = np.fft.rfftfreq(4096, 1 / SR)

    def band(lo, hi):
        return power[(f >= lo) & (f < hi)].sum() + 1e-20

    body = band(250, 3000)
    return (float(10 * np.log10(band(3000, 4500) / body)),
            float(10 * np.log10(band(4500, 10000) / body)),
            float((np.abs(x) >= 0.999).mean()))


def problem(paths):
    """Why the recitation is not clear, or None when it passes."""
    harsh, air, clipped = measure(paths)
    print(f"  clarity: harsh {harsh:.1f} dB, air {air:.1f} dB, clipped {clipped:.2%}")
    if harsh > HARSH_DB:
        return f"harsh ({harsh:.1f} dB, limit {HARSH_DB})"
    if air < MUFFLED_DB:
        return f"muffled ({air:.1f} dB, limit {MUFFLED_DB})"
    if clipped > CLIP_SHARE:
        return f"clipped ({clipped:.2%} of samples)"
    return None


def load(path=STORE):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def removed(entries, today):
    """Reciter keys rejected more than MAX_FAILS times in the 365 days up to today."""
    since = (today - datetime.timedelta(days=365)).isoformat()
    count = {}
    for e in entries:
        if since < e["date"] <= today.isoformat():
            count[e["reciter"]] = count.get(e["reciter"], 0) + 1
    return {r for r, n in count.items() if n > MAX_FAILS}


def merge(entries, new):
    """Add rejections, counting a reciter once per passage per day (re-runs do not add up)."""
    key = lambda e: (e["date"], e["reciter"], e["surah"], e["start"], e["end"])
    seen = {key(e) for e in entries}
    for e in new:
        if key(e) not in seen:
            entries.append(e)
            seen.add(key(e))
    return entries


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "record":
        new = load(sys.argv[2])
        if new:
            merged = merge(load(), new)
            with open(STORE, "w", encoding="utf-8") as f:
                json.dump(merged, f, ensure_ascii=False, indent=1)
    else:
        sys.exit(__doc__)
