"""
Stage C — Merge per-subject H5 files into one (or more) merged H5.

Datasets with inconsistent channel counts across subjects/sessions are split
into separate H5 files by channel count. For example ds005114 had 63 ch
(with T7/T8) vs 61 ch (without), producing ds005114_63ch.h5 + ds005114_61ch.h5.
"""
import os
import glob

import h5py

# ============================== CONFIG ====================================
BASE = r"F:\EEG多模态数据收集\EEG\ds003887"

# Output name pattern: {BASE}/{NAME_PREFIX}{n_ch}ch.h5
NAME_PREFIX = "ds003887"

# Optional: force a specific channel count per output file (if channels vary,
# set to None to auto-split by actual channel count).
FORCE_NCH = None  # e.g. {"127": 127}
# ===========================================================================


def merge_by_channel_count(base, prefix, force_nch=None):
    h5_files = sorted(glob.glob(os.path.join(base, "sub-*_processed.h5")))
    print(f"Found {len(h5_files)} processed H5 files")

    # Group by (subject, channel count)
    groups = {}
    for hf in h5_files:
        sub = os.path.basename(hf).replace("_processed.h5", "")
        with h5py.File(hf, "r") as inp:
            n_ch = inp["EEG/0"].shape[0]
        groups.setdefault(n_ch, []).append((sub, hf))

    for n_ch, items in sorted(groups.items()):
        tag = str(force_nch) if force_nch else str(n_ch)
        output = os.path.join(base, f"{prefix}_{tag}ch.h5")
        seg_idx = 0
        total_samples = 0
        ch_names_saved = None

        with h5py.File(output, "w") as out:
            grp = out.create_group("EEG")
            for sub, hf in items:
                with h5py.File(hf, "r") as inp:
                    if ch_names_saved is None and "channel_names" in inp["EEG"].attrs:
                        ch_names_saved = inp["EEG"].attrs["channel_names"]
                        grp.attrs["channel_names"] = ch_names_saved
                    data = inp["EEG/0"][()]
                    n_c, n_t = data.shape
                    dset = out.create_dataset(
                        f"EEG/{seg_idx}", data=data, chunks=(n_c, min(n_t, 200))
                    )
                    dset.attrs["subject"] = sub
                    seg_idx += 1
                    total_samples += n_t

        sz = os.path.getsize(output) / 1024**3
        total_h = total_samples / 200 / 3600
        print(f"{os.path.basename(output)}: {seg_idx} subjects, {sz:.2f} GB, {total_h:.2f} h")


if __name__ == "__main__":
    merge_by_channel_count(BASE, NAME_PREFIX, FORCE_NCH)
