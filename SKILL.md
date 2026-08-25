---
name: "eeg-multimodal-pipeline"
description: "EEG/ECG/EOG 多模态生理信号预处理 pipeline — 先QC再预处理、配置驱动、可复现QC、HDF5输出、多通道数分H5"
---

# EEG 多模态预处理 Pipeline Skill

## 适用场景

当用户需要处理 EEG / ECG / EOG 等生理信号数据时使用。本 skill 用于搭建可复用的多模态数据预处理 pipeline。

## 用户画像

- CS 背景，脑机接口（BCI）/ 生物医学信号处理方向
- 喜欢结构化、配置化的工具
- 对自己处理的数据有最终检查的意识和习惯
- 遵循「工具执行，自己负责审查和决策」的分工方式

## 核心理念：先 QC 再预处理

**不要拿到数据直接跑预处理。**

```
原始数据
  │
  ▼
[1. QC 质量检测] ── 统计评估 + 可复现随机段图像 + 跨被试汇总报告
  │
  ▼
[2. 用户决策] ──── 放弃数据集 / 排除被试 / 丢弃通道 / 调整参数
  │
  ▼
[3. 预处理] ────── 滤波 → 陷波 → 重采样 → z-score → HDF5
  │
  ▼
[4. Merge] ─────── 按通道数分 H5 合并
```

## 两阶段流程

### 阶段 A：QC 质量检测

对每个 subject 的原始数据做：
- 单位转换（V → µV）
- 逐通道统计：mean, std, min, max
- 通道分类：bad / noisy / normal
- NaN/Inf 检查
- 可复现随机 QC 图像（subject ID 做种子）
- 跨被试质量汇总 + 决策建议报告

阈值（用于驾驶/临床数据时需要调高）：
```
BAD_THRESHOLD   = 2 µV    (常规) / 1000 µV (TBI 临床)
NOISY_THRESHOLD = 150 µV  (常规) / 10000 µV (TBI 临床)
```

⚠️ **QC 只看原始数据，不滤波、不降采样、不归一化。**
⚠️ **原始 µV 数据含 DC 偏移会导致 std 偏高（2000~10000 µV 常见），0.3Hz 高通后即可改善。不要因 QC 的 std 高就放弃数据集——先跑预处理看看滤波后效果。**

### 阶段 B：预处理

通道选择 → 带通滤波 → 陷波 → 降采样 → z-score 归一化 → HDF5

```
/EEG/{idx}   EEG 数据  (n_ch, N_samples)     chunks=(n_ch, 200)
/EOG/{idx}   EOG 数据  (m_ch, N_samples)     (如果存在)
/ECG/{idx}   ECG 数据  (N_epochs, 1, 5000)   (如果存在，10s epoch)
```

## 标准参数

| 信号 | HP | LP | Notch | Target sfreq | 备注 |
|------|----|----|-------|-------------|------|
| EEG | 0.3 Hz | 75 Hz | 50/60 Hz | 200 Hz | |
| EOG | 0.1 Hz | 30 Hz | 50/60 Hz | 200 Hz | |
| ECG | 0.5 Hz | 50 Hz | 50/60 Hz | 500 Hz | 10s epoch: (N, 1, 5000) |
| EMG | — | — | — | — | 通常丢弃 |

Notch：欧洲/澳洲/中国 50 Hz，美国/墨西哥 60 Hz

## 单位转换规则（最关键也最易错的点）

不同类型的 .set 文件存储的单位不同：

| 格式 | 判断方法 | 处理 |
|------|---------|------|
| **BrainVision .vhdr** | 元数据标 V | **无条件 ×1e6** |
| **EEGLAB .set** (channels.tsv 写 uV) | `max(abs(data)) < 0.01` | ×1e6（存的是 V） |
| **EEGLAB .set** (channels.tsv 写 uV) | `max(abs(data)) > 1` | **不要 ×1e6**（已存 µV） |
| **EEGLAB .set** (无 channels.tsv) | 直接 `raw._data *= 1e6` 最保险，z-score 后无影响 | |

**推荐统一做法：`raw._data *= 1e6`，即使已经是 µV 量级，×1e6 后变成百万级但在 z-score 后无影响。**

## 参考电极处理速查表

| 数据集 | 参考 | 是记录通道？ | 处理 |
|--------|------|------------|------|
| Cognitive_Adulthood | LM/RM (linked mastoids) | ✅ | 丢弃 |
| ds005087 (视觉对象) | Cz | ❌（参考名，不在 63ch 中） | 不操作 |
| ds005089 (选择性注意) | FCz | ❌（参考名，不在 63ch 中） | 不操作 |
| ds005114 (TBI DPX) | CPz | ✅ | 丢弃 |
| ds004118 (驾驶) | Cz (E129) | ✅ (EGI 128ch 系统) | 丢弃 E129 |
| ds005273 (意识/无意识) | FCz | ❌（参考名） | 不操作 |
| ds005795 (MULTI-CLARID) | Cz | ✅ | 丢弃 |
| ds006018 (社会经济) | TP9/TP10 | ✅ | 丢弃 |
| ds006434 (听觉脑干) | TP9/TP10 | ✅ | 丢弃 |
| ds004995 (食物) | 未知 | — | 查 `_eeg.json` 的 EEGReference |
| ds006260 (Smartick) | 左耳垂 | ❌ | 不操作 |
| ds005089 (Proactive) | FCz | ❌（63ch 中无 FCz） | 不操作 |

**规则：** 查 `_eeg.json` 的 `EEGReference` → 确认该通道是否在 `raw.ch_names` 中 → 在就丢，不在就不操作。

## 通道分类方式

| 类型 | H5 Group | chunks | 示例通道名 |
|------|---------|--------|----------|
| EEG | `/EEG/{idx}` | (n_ch, 200) | Fp1, Fz, C3, O1… |
| EOG | `/EOG/{idx}` | (m_ch, 200) | EOG, EOG1, EOG2, HEO, VEO, LHEOG, RHEOG, UVEOG, LVEOG |
| ECG | `/ECG/{idx}` | (1, 1, 5000) | ECG |
| EMG | 丢弃 | — | EMG1, EMG2 |
| GSR | 丢弃 | — | GSR_MR_100 |
| CWL (脉冲校正) | 丢弃 | — | CWL1~CWL4 |

## ECG 存储格式（参考 demo.ipynb）

ECG 不做连续信号存储，而是切成 10s 的 epoch，500 Hz × 10s = 5000 samples：

```python
# 处理后 shape: (N_epochs, 1, 5000)
epoch_len = 5000
n_full = len(ecg_norm) // epoch_len
ecg_epochs = ecg_norm[:n_full * epoch_len].reshape(n_full, 1, epoch_len)
ecg_grp.create_dataset(str(seg_idx), data=ecg_epochs, chunks=(1, 1, 5000))
```

## 多通道数 H5 合并策略

当同一数据集中不同 subject/session 通道数不一致时：

```python
# 如 ds005114: 63ch (有 T7,T8) vs 61ch (无 T7,T8)
# → 分两个 H5 文件
ds005114_63ch.h5  →  EEG=211seg, EOG=211seg
ds005114_61ch.h5  →  EEG=6seg,   EOG=6seg

# 如 ds004118: 64ch (T1/T2) vs 256ch (T3)
# → 分两个 H5 文件
ds004118_64ch.h5  →  EEG=99seg,  EOG=99seg
ds004118_256ch.h5 →  EEG=57seg,  EOG=57seg
```

## 预处理脚本模板

```python
EEG_CONFIG = {'l_freq': 0.3, 'h_freq': 75,  'notch_freq': 50, 'target_sfreq': 200}
EOG_CONFIG = {'l_freq': 0.1, 'h_freq': 30,  'notch_freq': 50, 'target_sfreq': 200}
ECG_CONFIG = {'l_freq': 0.5, 'h_freq': 50,  'notch_freq': 50, 'target_sfreq': 500}

drop_chs = [...]  # EMG/GSR/CWL 等

def process_one(subject, task):
    raw = read_raw(vhdr_or_set)
    raw._data *= 1e6

    # drop non-EEG
    todrop = [ch for ch in drop_chs if ch in raw.ch_names]
    if todrop: raw.drop_channels(todrop)

    # drop reference
    if 'Cz' in raw.ch_names: raw.drop_channels(['Cz'])

    # separate EEG / EOG / ECG
    eeg_chs = [ch for ch in raw.ch_names if ch not in eog_list + ecg_list]
    eog_ch =  [...]
    ecg_ch =  'ECG' if 'ECG' in raw.ch_names else None

    # EEG pipeline
    raw_eeg = raw.copy().pick_channels(eeg_chs)
    raw_eeg.filter(...).notch_filter(...).resample(...)
    eeg_norm = normalize(raw_eeg.get_data())

    # Save
    f.create_dataset(f'EEG/{idx}', data=eeg_norm, chunks=(n_ch, 200))

    return eeg_norm, eog_norm, ecg_epochs
```

## 已处理数据集汇总

| 数据集 | 格式 | 被试 | 最终通道 | 特殊处理 | 总时长 |
|--------|------|------|---------|---------|--------|
| **ds004118** (BCIT驾驶) | .set | 99+57=156 | 64ch + 256ch | 站点分 H5, 4EOG, 丢弃 CWL/GSR | 42h |
| **ds004995** (食物表征) | .vhdr | 20 | 127ch | 50Hz, 高密度 EEG | 16h |
| **ds005087** (视觉对象) | .vhdr | 20 | 63ch (Cz参考不记录) | 50Hz, 3tasks | 14h |
| **ds005089** (选择性注意) | .set | 33/36 | 63ch (FCz参考不记录) | 50Hz, 跳过3个STUDY格式 | 63h |
| **ds005114** (TBI DPX) | .set | 91 | 63ch + 61ch | 60Hz, VEOG分离, T7/T8缺失分H5 | 124h |
| **ds005273** (意识/无意识) | .vhdr | 30/33 | 61EEG+2EOG | 50Hz, 3个缺.vmrk跳过 | 51h |
| **ds005795** (MULTI-CLARID) | .vhdr | 34 | 62ch (丢Cz) | 50Hz, 丢弃EMG/ECG/CWL/GSR | 8h |
| **ds006018** (社会经济) | .vhdr | 127+ | 61ch | 未开始 | — |
| **ds006260** (Smartick) | .set | 76 ❌ | 全弃 | 全部通道 std 几千µV | 0 |
| **ds006434** (听觉脑干) | .vhdr | 33 | 30ch + 28ch | diotic/dichotic 分 H5, 60Hz | 64h |

## QC 报告模板改进

```python
# 需在 qc_report.txt 中包含的内容：
# 1. 总体统计
Total subjects: 91
  OK:      12 (all channels normal)
  POOR:    79
  No data: 0

# 2. 排除建议
Recommended to exclude:
  sub-XXX: 24/62 bad channels (std < 2uV)
  sub-YYY: read error (ALLEEG format)

# 3. 通道问题
Channel issues across subjects:
  CPz: reference channel → will be dropped
  VEOG: flat in some sessions → will be checked

# 4. 整体评估
Normal channels ratio: 82.3%
Assessment: FAIR — some sessions may need exclusion.
```

## 可复现 QC 种子规则

```python
# 用 subject 的数字部分作为种子
sub_num = int(subject.split('-')[1])
rng = np.random.RandomState(sub_num)
# 对于 sub-S1 这类命名，用 hash
```

## 常见问题排查

| 问题 | 原因 | 解决 |
|------|------|------|
| QC 显示全部通道 BAD (std=0) | 数据是 Volts 但没 ×1e6 | `raw._data *= 1e6` |
| QC 显示全部通道 NOISY (std 几千 µV) | 正常，原始数据含 DC 偏移 | 0.3Hz 高通后改善 |
| filter/notch_filter 报 "picks yielded no channels" | EOG/ECG 被 MNE 归为 misc | 用 `picks='all'` 或先 `pick_channels` |
| .set 文件无法读取 | ALLEEG 格式 (EEGLAB STUDY) | 跳过（如 ds005089 sub-02） |
| .vmrk 文件缺失 | BrainVision 数据不完整 | 跳过（如 ds005273 sub-17） |
| ValueError: x and y must have same first dimension | 绘图时不同 session 通道数不一致 | 取所有 session 的共同通道画图 |
