"""
Stage A — QC (Quality Check)
Per-subject raw data statistics + reproducible random-segment QC images
+ a cross-subject summary report.

Core principle: QC inspects RAW data only — no filtering, no resampling,
no normalization. Never preprocess before checking data quality.
"""
import os
import glob
import random
import warnings

import numpy as np
import mne
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore", category=RuntimeWarning)

# ============================== CONFIG ====================================
# Point BASE at a BIDS dataset root (folder containing sub-*/). Example:
#   BASE = r"F:\EEG多模态数据收集\EEG\ds003887"
BASE = r"F:\EEG多模态数据收集\EEG\ds003887"

# Task tag used to locate the .vhdr file: {subject}_task-{TASK}_eeg.vhdr
TASK = "movement"

# Unit: raw data stored in Volts is converted to uV here (V * 1e6).
# Thresholds for channel classification. Raise for driving / clinical data.
BAD_THRESHOLD = 2.0      # std < this  -> bad (flat / dead channel)
NOISY_THRESHOLD = 150.0  # std > this  -> noisy

# Crop to first N seconds for memory (some recordings are 70 min long).
CROP_TMAX = 180

QC_DIR = os.path.join(BASE, "qc_output")
PLOT_WINDOW_SEC = 10
# ===========================================================================


def classify_channels(ch_names, stds):
    bad = [c for c, s in zip(ch_names, stds) if s < BAD_THRESHOLD]
    noisy = [c for c, s in zip(ch_names, stds) if s > NOISY_THRESHOLD]
    normal = [c for c, s in zip(ch_names, stds) if BAD_THRESHOLD <= s <= NOISY_THRESHOLD]
    return normal, bad, noisy


def plot_qc_window(subject, data, ch_names, sfreq, rng, out_dir):
    """One reproducible random 10 s window per subject (seed = subject number)."""
    dur = data.shape[1] / sfreq
    sample_chs = rng.choice(ch_names, size=min(10, len(ch_names)), replace=False).tolist()
    ch_idx = [ch_names.index(c) for c in sample_chs]
    ws = rng.uniform(0, max(1, dur - PLOT_WINDOW_SEC))
    start_s, end_s = int(ws * sfreq), int((ws + PLOT_WINDOW_SEC) * sfreq)

    fig, axes = plt.subplots(len(ch_idx), 1, figsize=(15, 1.8 * len(ch_idx)), sharex=True)
    if len(ch_idx) == 1:
        axes = [axes]
    for ax, idx, cn in zip(axes, ch_idx, sample_chs):
        cd = data[idx, start_s:end_s]
        ax.plot(np.arange(start_s, end_s) / sfreq, cd, linewidth=0.3, color="black")
        ax.set_ylabel(cn, fontsize=8)
        ax.tick_params(labelsize=7)
        if cn == sample_chs[0]:
            ax.set_title(f"{subject} | Raw ({ws:.1f}s)", fontsize=10)
    axes[-1].set_xlabel("Time (s)", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, f"{subject}_qc.png"), dpi=120, bbox_inches="tight")
    plt.close(fig)


def main():
    os.makedirs(QC_DIR, exist_ok=True)
    subjects = sorted(
        d for d in os.listdir(BASE)
        if os.path.isdir(os.path.join(BASE, d)) and d.startswith("sub-")
    )

    print("=" * 70)
    print("STAGE A: QC")
    print(f"  bad threshold = {BAD_THRESHOLD} uV, noisy threshold = {NOISY_THRESHOLD} uV")
    print("=" * 70)

    results = []
    for si, subject in enumerate(subjects):
        sub_num = int(subject.split("-")[1])  # seed for reproducibility
        rng = np.random.RandomState(sub_num)

        vhdr = os.path.join(BASE, subject, "eeg", f"{subject}_task-{TASK}_eeg.vhdr")
        if not os.path.exists(vhdr):
            print(f"[{si+1}/{len(subjects)}] {subject}: NO VHDR")
            continue
        eeg_data_file = vhdr.replace(".vhdr", ".eeg")
        if not os.path.exists(eeg_data_file):
            print(f"[{si+1}/{len(subjects)}] {subject}: NO .eeg DATA FILE (skipped)")
            continue

        try:
            raw = mne.io.read_raw_brainvision(vhdr, preload=False, verbose=False)
            if CROP_TMAX:
                raw.crop(tmax=CROP_TMAX)
            raw.load_data()
            raw._data *= 1e6  # V -> uV
            data = raw.get_data()
            sfreq = raw.info["sfreq"]
            dur = data.shape[1] / sfreq
            ch_names = raw.ch_names

            stds = np.std(data, axis=1)
            normal, bad, noisy = classify_channels(ch_names, stds)
            results.append(
                {
                    "subject": subject,
                    "n_normal": len(normal),
                    "n_bad": len(bad),
                    "n_noisy": len(noisy),
                    "std_mean": float(np.mean(stds)),
                    "bad_chs": bad,
                    "noisy_chs": noisy,
                }
            )
            print(
                f"[{si+1}/{len(subjects)}] {subject}: {len(ch_names)}ch, {dur:.0f}s, "
                f"normal={len(normal)}, bad={len(bad)}, noisy={len(noisy)}, "
                f"std_avg={np.mean(stds):.0f}uV"
            )
            plot_qc_window(subject, data, ch_names, sfreq, rng, QC_DIR)
        except Exception as e:
            print(f"[{si+1}/{len(subjects)}] {subject}: FAIL - {e}")

    # Cross-subject summary report
    total_n = sum(r["n_normal"] for r in results)
    total_c = sum(r["n_normal"] + r["n_bad"] + r["n_noisy"] for r in results)
    ratio = total_n / total_c * 100 if total_c > 0 else 0

    with open(os.path.join(QC_DIR, "qc_report.txt"), "w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write("QC Quality Report\n")
        f.write("=" * 60 + "\n\n")
        f.write(f"Subjects: {len(results)}/{len(subjects)}\n")
        f.write(f"Normal ratio: {ratio:.1f}%\n\n")
        f.write(f"{'Subj':<8} {'Normal':<8} {'Bad':<6} {'Noisy':<6} {'Std':<8}\n")
        f.write("-" * 36 + "\n")
        for r in results:
            f.write(
                f"{r['subject']:<8} {r['n_normal']:<8} {r['n_bad']:<6} "
                f"{r['n_noisy']:<6} {r['std_mean']:<8.0f}\n"
            )

    print(f"\nQC COMPLETE: {len(results)} subjects, normal ratio {ratio:.1f}%")


if __name__ == "__main__":
    main()
