"""GCC-PHAT delay error versus SNR (acceptance criterion 2). Writes docs/quality/gcc_phat_error_vs_snr.json.

SNR here is the BROADBAND signal/noise power ratio of independent white noise per channel (the source
occupies 60-600 Hz of a 2 kHz Nyquist band, so the in-band SNR is higher by about 5 dB)."""

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from subsurface.localization.gccphat import gcc_phat  # noqa: E402
from test_gccphat import BAND, FS, _pair  # noqa: E402

DELAYS = [0.00071, -0.00271, 0.00413, -0.0067]
SEEDS = 25


def curve() -> dict:
    out = {}
    for snr in (-10, -5, 0, 5, 10):
        errs = []
        for d in DELAYS:
            for seed in range(SEEDS):
                xi, xj = _pair(d, float(snr), seed)
                errs.append(abs(gcc_phat(xi, xj, FS, band_hz=BAND, max_tau_s=0.01).tau_s - d) * FS)
        e = np.array(errs)
        out[str(snr)] = {
            "median_err_samples": float(np.median(e)),
            "p90_err_samples": float(np.quantile(e, 0.9)),
            "frac_within_0.1_sample": float(np.mean(e < 0.1)),
            "n": len(e),
        }
    return out


if __name__ == "__main__":
    c = curve()
    Path("docs/quality/gcc_phat_error_vs_snr.json").write_text(
        json.dumps({"fs_hz": FS, "band_hz": BAND, "curve": c}, indent=1)
    )
    for k, v in c.items():
        print(k, v)
