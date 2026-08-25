"""
Stage B — Preprocessing
Per-subject: bandpass -> notch -> resample -> z-score, saved to per-subject H5
(one file per subject, plus a randomized processed-window plot).

Assumes Stage A (QC) has been reviewed. This stage is config-driven — edit the
CONFIG block below to match the signal / dataset you are processing.
"""
import os
import random
import warnings

import numpy as np
import mne
import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore", category=RuntimeWarning)

# ============================== CONFIG ====================================
BASE = r"F:\EEG多模态数据收集\EEG\ds003887"

TASK = "movement"

# Per-signal parameters (see SKILL.md for the full parameter table)
PREPROC_CONFIG = {"l_freq": 0.3, "h_freq": 75, "notch_freq": 50, "target_sfreq": 200}

PLOTS_DIR = os.path.join(BASE, "plots")
PLOT_WINDOW_SEC = 10
SAMPLE_CHS = None  # None -> auto-sample up to 8 channels; or set explicit list
# ===========================================================================


def normalize(data):
    m = np.mean(data, axis=-1, keepdims=True)
    s = np.std(data, axis=-1, keepdims=True)
    s[s == 0] = 1
    return (data - m) / s


def plot_processed(data, ch_names, sfreq, sample_chs, label, out_dir):
    """One random 10 s window of the PROCESSED signal per subject."""
    dur = data.shape[1] / sfreq
    max_start = max(0, dur - PLOT_WINDOW_SEC)
    ws = random.uniform(0, max_start)
    start_s, end_s = int(ws * sfreq), int((ws + PLOT_WINDOW_SEC) * sfreq)
    ch_idx = [list(ch_names).index(c) for c in sample_chs if c in ch_names]
    if not ch_idx:
        return
    n = len(ch_idx)
    ds = data[ch_idx, start_s:end_s]
    times = np.arange(start_s, end_s) / sfreq

    fig, axes = plt.subplots(n, 1, figsize=(14, 1.6 * n), sharex=True)
    if n == 1:
        axes = [axes]
    for ai, (ax, idx, cn) in enumerate(zip(axes, ch_idx, [ch_names[i] for i in ch_idx])):
        cd = ds[ai]
        ax.plot(times, cd, linewidth=0.4, color="steelblue")
        mn, mx = np.min(cd), np.max(cd)
        m = (mx - mn) * 0.05 if mx != mn else 1
        ax.set_ylim(mn - m, mx + m)
        ax.set_ylabel(cn, fontsize=8)
        ax.tick_params(labelsize=7)
        if ai == 0:
            ax.set_title(f"{label} | Processed ({ws:.1f}s)", fontsize=10)
    axes[-1].set_xlabel("Time (s)", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, f"{label}_processed.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    os.makedirs(PLOTS_DIR, exist_ok=True)
    subjects = sorted(
        d for d in os.listdir(BASE)
        if os.path.isdir(os.path.join(BASE, d)) and d.startswith("sub-")
    )
    print(f"  {len(subjects)} subjects")

    # Pick sample channels from the first valid subject
    sample_chs = SAMPLE_CHS
    if sample_chs is None:
        for subject in subjects:
            vhdr0 = os.path.join(BASE, subject, "eeg", f"{subject}_task-{TASK}_eeg.vhdr")
            if os.path.exists(vhdr0):
                raw0 = mne.io.read_raw_brainvision(vhdr0, preload=False, verbose=False)
                sample_chs = random.Random(42).sample(raw0.ch_names, min(8, len(raw0.ch_names)))
                break

    print("=" * 70)
    print("STAGE B: PREPROCESSING")
    print(
        f"  HP={PREPROC_CONFIG['l_freq']}Hz LP={PREPROC_CONFIG['h_freq']}Hz "
        f"Notch={PREPROC_CONFIG['notch_freq']}Hz Resample={PREPROC_CONFIG['target_sfreq']}Hz"
    )
    print("=" * 70)

    segments = []
    for si, subject in enumerate(subjects):
        vhdr = os.path.join(BASE, subject, "eeg", f"{subject}_task-{TASK}_eeg.vhdr")
        if not os.path.exists(vhdr.replace(".vhdr", ".eeg")):
            print(f"\n[{si+1}/{len(subjects)}] {subject}: NO .eeg (skipped)")
            continue
        print(f"\n[{si+1}/{len(subjects)}] {subject}")

        try:
            # preload=False + resample first to save memory (e.g. 1000->200 = 5x reduction)
            raw = mne.io.read_raw_brainvision(vhdr, preload=False, verbose=False)
            raw.resample(PREPROC_CONFIG["target_sfreq"], verbose=False)
            raw.load_data()
            raw._data *= 1e6  # V -> uV

            raw.filter(
                l_freq=PREPROC_CONFIG["l_freq"],
                h_freq=PREPROC_CONFIG["h_freq"],
                verbose=False,
            )
            raw.notch_filter(PREPROC_CONFIG["notch_freq"], verbose=False)

            data_norm = normalize(raw.get_data())
            dur = data_norm.shape[1] / PREPROC_CONFIG["target_sfreq"]
            ch_names = raw.ch_names
            print(f"    ({len(ch_names)}, {data_norm.shape[1]}), {dur:.0f}s")
            segments.append((subject, ch_names, data_norm))
        except Exception as e:
            print(f"    [FAIL] {e}")

    # Save per-subject H5
    for subject, ch_names, data_norm in segments:
        output_h5 = os.path.join(BASE, f"{subject}_processed.h5")
        with h5py.File(output_h5, "w") as f:
            grp = f.create_group("EEG")
            grp.create_dataset("0", data=data_norm, chunks=(len(ch_names), 200))
            grp.attrs["channel_names"] = ",".join(ch_names)
        if sample_chs:
            plot_processed(
                data_norm, ch_names, PREPROC_CONFIG["target_sfreq"],
                sample_chs, subject, PLOTS_DIR,
            )

    print(f"\n{'=' * 70}")
    print(f"PREPROCESSING COMPLETE: {len(segments)}/{len(subjects)}")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
