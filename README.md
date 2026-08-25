# eeg-multimodal-pipeline

A config-driven preprocessing pipeline for **EEG / ECG / EOG** multimodal physiological signals, built around one core rule: **QC first, then preprocess.**

The pipeline was developed while processing large public EEG datasets (OpenNeuro) and turned into a reusable [Claude skill](SKILL.md) so the same decision rules and pitfalls apply every time — instead of being rediscovered per dataset.

## Why "QC first"

Raw data is almost never ready to preprocess. Before filtering/normalizing, every recording should pass a **quality check** that produces statistics and a decision, not just a dump of numbers.

```
raw data
   │
   ▼
[1. QC] ── per-subject statistics + reproducible random-window images + cross-subject report
   │
   ▼
[2. human decision] ── drop dataset / exclude subject / drop channel / tune params
   │
   ▼
[3. preprocess] ── filter → notch → resample → z-score → HDF5
   │
   ▼
[4. merge] ── split merged H5 by channel count if channels vary
```

## Pipeline stages

| Script | Stage | What it does |
|--------|-------|--------------|
| [`01_qc.py`](scripts/01_qc.py) | QC | Per-subject channel statistics (mean/std/min/max), bad/noisy/normal classification, reproducible 10 s random-window QC images (seeded by subject number), and a cross-subject `qc_report.txt` with exclusion suggestions |
| [`02_preprocess.py`](scripts/02_preprocess.py) | Preprocess | Bandpass → notch → resample → z-score, saved to per-subject HDF5 (`sub-XX_processed.h5`) with a processed-window plot |
| [`03_merge.py`](scripts/03_merge.py) | Merge | Combines per-subject H5 files into one merged H5; splits by channel count into separate H5 files when the dataset has inconsistent channel counts |

## Default parameters

| Signal | HP | LP | Notch | Target sfreq |
|--------|----|----|-------|-------------|
| EEG | 0.3 Hz | 75 Hz | 50/60 Hz | 200 Hz |
| EOG | 0.1 Hz | 30 Hz | 50/60 Hz | 200 Hz |
| ECG | 0.5 Hz | 50 Hz | 50/60 Hz | 500 Hz (10 s epochs → `(N, 1, 5000)`) |
| EMG | — | — | — | dropped |

Notch frequency: 50 Hz (Europe / Australia / China), 60 Hz (USA / Mexico).

Channel-classification thresholds: `BAD < 2 uV` (flat/dead) and `> NOISY 150 uV` — raise both for driving or clinical (TBI) data.

## Usage

```bash
pip install -r requirements.txt
```

Each script has a `CONFIG` block at the top — set `BASE` to your BIDS dataset root (the folder containing `sub-*` directories) and, if needed, the `TASK` tag used in filenames.

```bash
python scripts/01_qc.py          # Stage A: QC + report
python scripts/02_preprocess.py  # Stage B: preprocess (after reviewing QC!)
python scripts/03_merge.py       # Stage C: merge into H5
```

## The traps this pipeline encodes

The [SKILL.md](SKILL.md) is the long-form playbook. The most error-prone points, in short:

1. **Unit conversion (Volts → uV).** Some `.vhdr`/`.set` files store Volts, others store uV. The safest universal move is `raw._data *= 1e6` — even if data is already in uV, z-scoring makes the scale irrelevant. A QC that shows *every* channel as BAD (`std ≈ 0`) usually means data was in Volts and never converted.
2. **A high std in QC is not a reason to discard.** Raw uV data carries DC offset, so std of 2000–10000 uV is common. Run the preprocessing (0.3 Hz highpass fixes it) before judging the dataset.
3. **Reference electrodes.** Check the dataset's `_eeg.json` `EEGReference`, confirm whether the reference is a recorded channel, and drop it only if it is actually in `raw.ch_names`.
4. **Channel counts vary across subjects/sessions** (e.g. 63 ch vs 61 ch). Don't force a single H5 — split by channel count (see `03_merge.py`).

## Datasets this has been applied to

The pipeline has processed public datasets including ds004118 (driving, 64/256 ch), ds004995 (food, 127 ch), ds005087 (visual objects), ds005089 (selective attention), ds005114 (TBI DPX, 63/61 ch), ds005273 (consciousness), ds005795 (MULTI-CLARID), ds006018 (socioeconomic), ds006260, and ds006434 (auditory brainstem). Each dataset's specific handling (reference channel, channel layout, 50/60 Hz) is recorded in [SKILL.md](SKILL.md) and the reproducible QC plots.

## License

MIT
