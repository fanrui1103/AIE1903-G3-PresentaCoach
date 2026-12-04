# API 选型依据与对照实验报告（对应 Lecture 6 第 48、51、54 页）

> 本文档整理 PresentaCoach 在 **ASR / Audio-LLM / TTS** 三个任务上的选型理由，以及在本地实测得到的 **基线对照实验（Ablation Study）** 数据，可直接用于期末 PPT 第 4、8、9 页及 README 说明。

---

## 一、为什么选择当前这 3 个 API？（对照 Lecture 6 课件第 16–19 页）

| 任务模块 | 我们选用的模型 | 课件提到的常见替代品 | 我们为什么选它（基于延迟、准确率、成本与落地条件） |
|---|---|---|---|
| **1. 语音识别（ASR）** | `qwen3-asr-flash`（阿里云百炼） | `qwen3-omni-flash` 顺便转写；海外 `gpt-transcribe` / `chirp_3` / `nova-3` / `scribe_v3` | ① **课程实测准确率与速度极高**：Assignment 5 在 200 条英语测试集上实测 **WER = 1.240%，RTF = 0.156（比实时快 6.4 倍，失败 0 条）**；<br>② **比直接用 Omni 转写更快**：在 140.75s 试讲音频上实测，`qwen3-asr-flash` 耗时 **4.09s**，比 `qwen3-omni-flash` 直接转写（**4.74s**）更快更稳，且返回 `audio_info` 语种/情绪元数据。 |
| **2. 多模态听觉教练（Audio-LLM）** | `qwen3-omni-flash` + 本地 VAD/F0/WPM | 纯文本 LLM（`qwen-plus` 基线）；海外 `gpt-audio-1.5` / `gemini-3.8-flash` / `voxtral-small-2507` | ① **可直听原声 + 控制幻觉**：能直接听出停顿、语调与连读吞音，同时与同平台 Key 复用；<br>② **与海外模型对比**：`gpt-audio-1.5` / `gemini-3.8-flash` 需海外账单/跨境代理且不便走校内 RMB 发票报销（Lecture 6 第 59 页每人 200 元报销需合规发票）；国内节点百炼可直连、开具国内正规发票；<br>③ **注意已发现的局限**：同平台探测 `qwen-omni-turbo` / `qwen-audio-turbo` 在 OpenAI 兼容接口均返回 404 不支持；且纯 Audio-LLM 容易产生时间戳与语速幻觉，因此**必须与本地 RMS VAD/F0 联合使用**。 |
| **3. 语音合成（TTS）** | `qwen3-tts-flash` + 浏览器离线兜底 | 海外 `ElevenLabs`（`eleven_multilingual_v2`）/ `Azure Speech`（`en-US-JennyNeural`） | ① **单次延迟低 + 本地 MD5 缓存**：实测未命中缓存耗时 **1.21s**，命中缓存 **0ms**；<br>② **同平台单 Key 即可运行**，且支持女声（Cherry）与男声/清晰声线切换，不用让用户或助教额外配置第二套海外账号；断网时自动退回浏览器内置英文朗读。 |

> 说明：如果在后续对比中拿到 `gemini-3.8-flash` 或 `gpt-audio-1.5` 的测试 Key，也可在 `app/eval_ablation.py` 中接入同题盲测；谁对英语演讲重音/停顿诊断更准就换谁。

---

## 二、消融与基线对照实验（实测脚本：`app/eval_ablation.py`）

实验日期：`2026-12-04` | 结果原始日志：`app/cache/results/ablation_report.json`

### 实验 1：为什么不能只用「ASR → 纯文本 LLM（`qwen-plus`）」？
测试样本：`samples/rehearsal_demo_procrastination.wav`（真实长度 **140.75s**，有效发声 **70.6%**，真实语速 **110.0 词/分** [偏慢]，明显长停顿 **2 处**，音高起伏 `F0 std = 23.5 Hz`）

| 对比组 | 是否听原音频 | 是否提供本地声学指标 | 估测时长 / 语速 / 停顿 | 给出的流利度 & 结构分 | 实际诊断表现（What worked / Failure） |
|---|---|---|---|---|---|
| **基线 1：纯文本 `qwen-plus`**（ASR → Text-LLM → TTS） | 否（只看文字） | 否 | 无法测量（`detected_acoustic_issues = []`） | **流利度 94 / 结构 96** | **严重误判**：被写得通顺的文字稿骗过，直接夸“*口语表达自然流畅、节奏适中*”，**完全漏掉**语速偏慢（110 WPM）和背稿平淡的问题。 |
| **基线 2：裸 `qwen3-omni-flash`**（不喂本地 VAD/WPM） | 是 | 否 | 错估 **180.0s / 135 WPM / 3 处停顿** | **流利度 88 / 结构 94** | **发生时间与语速幻觉**（呼应 Lecture 6 第 23–25 页）：把 140.75s 错听成 180s（+28% 误差），把偏慢的 110 WPM 错当成“语速适中 135 WPM”。 |
| **完整 PresentaCoach**（`qwen3-omni-flash` + 本地 VAD/F0/WPM + 防口音偏见） | 是 | 是 | **140.75s / 110.0 WPM / 2 处停顿**（100% 真实对齐） | **流利度 75 / 结构 70** | **精准抓出真实短板**：直指“*语速偏慢（110 WPM）、停顿不规律像背稿，关键转折词 But/First/Second 未重读*”，并给出分段口语改稿。 |

### 实验 2：短音频对照（`librispeech_eng_6930-75918-0000.wav`，3.5s，137.1 WPM，F0 std = 73.7 Hz）
- **ASR 速度**：`qwen3-asr-flash` **727 ms** vs `qwen3-omni-flash` 直接转写 **980 ms**（专用 ASR 快约 26%）。
- **时间幻觉对比**：裸 `qwen3-omni-flash` 把 3.5s 错估为 **2.5s**、流利度虚高打到 **90 分**；加入本地声学测量后，不仅锚定真实 3.5s 与 137.1 WPM，还指出关键词未重读的不足（流利度 **75 分**）。

---

## 三、如何复现本实验

```powershell
# 在 app/ 目录下运行（需 .env 中已配置 DASHSCOPE_API_KEY）
D:\Anaconda3\envs\speech_processing\python.exe eval_ablation.py
```

若要继续扩充 5–10 条组员录音样本，只需将 `.wav` 放入 `samples/ablation/` 目录并重新运行上述命令，结果会自动汇总进 `app/cache/results/ablation_report.json`。
