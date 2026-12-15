# API 选型依据与对照实验报告（对应 Lecture 6 第 48、51、54 页）

> 本文档整理 PresentaCoach 在 **ASR / Audio-LLM / TTS** 三个任务上的选型理由，以及在本地实测得到的 **基线对照实验（Ablation Study）** 数据，可直接用于期末 PPT 第 4、8、9 页及 README 说明。

---

## 一、为什么选择当前这 3 个 API？（对照 Lecture 6 课件第 16–19 页）

| 任务模块 | 我们选用的模型 | 课件提到的常见替代品 | 我们为什么选它（基于延迟、准确率、成本与落地条件） |
|---|---|---|---|
| **1. 语音识别（ASR）** | `qwen3-asr-flash`（阿里云百炼） | **同类专业 ASR**：智谱 `glm-asr-2512`；同平台 `fun-asr-flash` / `qwen3-omni-flash` 顺便转写 | ① **课程实测准确率高**：Assignment 5 在 200 条英语测试集上 **WER = 1.240%，RTF = 0.156**；<br>② **能一次吃完整段试讲**：`qwen3-asr-flash` 官方上限 5 分钟，140.75s 试讲实测 **3.98s** 出结果；同类专业竞品 `glm-asr-2512` 对同一条 140s 录音直接返回 **HTTP 400「时长限制为 0–30 秒」**；<br>③ **短音频上并不“碾压”竞品**：28 秒切片上 `glm-asr-2512` 延迟常略快（约 0.4–1.2s vs 0.6–1.2s），但会把 `pauses` 听成 `poses`；旧版 `glm-asr` 还会把 `procrastination` 听成 `crust nation`。 |
| **2. 多模态听觉教练（Audio-LLM）** | `qwen3-omni-flash` + 本地 VAD/F0/WPM | **同类专业音频理解**：`qwen-audio-turbo` / `qwen2-audio-instruct`；海外 `gpt-audio` / `gemini` audio（账号受限） | ① **官方指定的生产替代**：阿里云文档写明 `qwen-audio-turbo` **仅免费体验、额度用尽不可付费**，生产级音频理解应迁到 Qwen-Omni。本机实测这 3 个专业音频理解模型全部 **403 Free allocated quota exceeded**；<br>② **智谱产品线没有「听完做结构化点评」的 Audio-LLM**：专业档只有 `glm-asr-2512`（只出字）和 `glm-tts`（只出声），`glm-4-voice` 是语音聊天模型，不能拿来当分析竞品；<br>③ **必须加本地 VAD/WPM**：裸 Omni 仍会幻觉时长/语速，见实验 2。 |
| **3. 语音合成（TTS）** | `qwen3-tts-flash` + 浏览器离线兜底 | 海外 `ElevenLabs`（`eleven_multilingual_v2`）/ `Azure Speech`（`en-US-JennyNeural`） | ① **单次延迟低 + 本地 MD5 缓存**：实测未命中缓存耗时 **1.21s**，命中缓存 **0ms**；<br>② **同平台单 Key 即可运行**，且支持女声（Cherry）与男声/清晰声线切换，不用让用户或助教额外配置第二套海外账号；断网时自动退回浏览器内置英文朗读。 |

> 说明：如果在后续对比中拿到 `gemini-3.8-flash` 或 `gpt-audio-1.5` 的测试 Key，也可在 `app/eval_ablation.py` 中接入同题盲测；谁对英语演讲重音/停顿诊断更准就换谁。

---

## 二、消融与基线对照实验（实测脚本：`app/eval_ablation.py`）

实验日期：`2026-12-04` | 测试集：**6 条本地真实录音**（`samples/ablation/01..04*.wav` 4 条组员可控缺陷试讲 + `rehearsal_demo_procrastination.wav` 140.75s 完整试讲 + `librispeech_eng_6930-75918-0000.wav` 3.5s 标准参考） | 原始结果已提交：`docs/ablation_report.json`。程序再跑仍写到 `app/cache/results/`，那个文件夹不上传

### 实验 1：为什么「专用 ASR (`qwen3-asr-flash`)」优于「Omni 直接转写」？

| 测试样本 | 真实时长 | `qwen3-asr-flash` 耗时（词数） | `qwen3-omni-flash` 直转耗时（词数） | 提速 / 差异 |
|---|---|---|---|---|
| `01_too_fast.wav` | 36.35s | **1,803 ms**（82 词） | 3,617 ms（82 词） | 快 **50.2%** |
| `02_pauses_fillers.wav` | 55.17s | **1,830 ms**（88 词） | 2,923 ms（87 词） | 快 **37.4%** |
| `03_mispronounced.wav` | 55.17s | **1,838 ms**（84 词） | 4,038 ms（83 词） | 快 **54.5%** |
| `04_chinglish_flat.wav` | 84.27s | **2,537 ms**（161 词） | 3,806 ms（155 词） | 快 **33.3%**（少漏 6 词） |
| `rehearsal_demo_procrastination.wav` | 140.75s | **3,982 ms**（258 词） | 4,815 ms（258 词） | 快 **17.3%** |
| `librispeech_eng_6930-75918-0000.wav` | 3.50s | **683 ms**（8 词） | 1,105 ms（8 词） | 快 **38.2%** |
| **6 条平均** | — | **2,112 ms** | 3,384 ms | **平均提速 37.6%** |

---

### 实验 2：6 条全量消融对比（纯文本 `qwen-plus` vs 裸 `qwen3-omni-flash` vs 完整 PresentaCoach）

| 测试样本 | 真实声学指标（本地 RMS VAD） | 纯文本 `qwen-plus`（只看字稿） | 裸 `qwen3-omni-flash`（无本地 VAD/WPM） | 完整 PresentaCoach（Audio-LLM + 本地 VAD/WPM） |
|---|---|---|---|---|
| `01_too_fast.wav`<br>*(紧促平直读稿)* | **36.35s** / **135.4 WPM** / **0** 长停顿 | 流利 **78** / 结构 **85**<br>*漏检：称无发音问题、只提微调停顿* | 猜成 **21.0s**（误差 -42%）/ 140 WPM / **错觉 3 处长停顿**；结构 **88** | **锚定 35.6s / 135.4 WPM**<br>流利 **75** / 结构 **70**（直指“像背说明书、重音全落在技术词”） |
| `02_pauses_fillers.wav`<br>*(卡壳 + uh/hmm)* | **55.17s** / **95.7 WPM** / **1** 长停顿 | 流利 **62** / 结构 **75**<br>*只从字面看到 uh/hmm，不知实际语速低至 95.7 WPM* | 猜成 **30.0s**（误差 -46%）/ **120 WPM** / **错觉 3 处停顿**；流利 **75** / 结构 **80** | **锚定 53.5s / 95.7 WPM**<br>流利 **65** / 结构 **60**（4 段口语改写 + 5 条停顿重音批注） |
| `03_mispronounced.wav`<br>*(故意读错多词)* | **55.17s** / **91.4 WPM** / **0** 长停顿 | 流利 **68** / 结构 **85**<br>*文字上看懂了就给高结构分，错把慢速说成“偏快”* | 猜成 **21.0s**（误差 -62%）/ **140 WPM**（误差 +53%）/ **错觉 2 处停顿** | **锚定 54.3s / 91.4 WPM**<br>流利 **70** / 结构 **65**（指出 91 WPM 远低于目标、5 段式钩子+Takeaway改写） |
| `04_chinglish_flat.wav`<br>*(Chinglish 平调)* | **84.27s** / **114.6 WPM** / **0** 长停顿 | 流利 **64** / 结构 **78**<br>*仅靠文字抓填充词，无法感知平调与舞台感缺失* | 猜成 **120.0s**（误差 +42%）/ 120 WPM / **错觉 5 处停顿**；结构 **80** | **锚定 83.5s / 114.6 WPM**<br>流利 **65** / 结构 **60**（直指 115 WPM 逐字朗读感、关键词未重音） |
| `rehearsal_demo_procrastination.wav`<br>*(写得好但念得慢平)* | **140.75s** / **110.0 WPM** / **2** 长停顿 | **严重虚高：流利 94 / 结构 96**<br>*`detected_acoustic_issues = []`，完全被流利文字稿骗过* | 猜成 **180.0s**（误差 +28%）/ **140 WPM** / 3 停顿；**流利 92 / 结构 97** | **锚定 140.75s / 110.0 WPM**<br>流利 **75** / 结构 **70**（直指 80s/94s 卡壳与像背稿，未给虚高分） |
| `librispeech_eng_6930-75918-0000.wav`<br>*(3.5s 参考短句)* | **3.50s** / **137.1 WPM** / **0** 长停顿 | 流利 **70** / 结构 **65**<br>*仅评文本缺乏上下文* | 猜成 **2.5s**（误差 -29%）/ 120 WPM；**流利 90 / 结构 85** | **锚定 3.5s / 137.1 WPM**<br>流利 **75** / 结构 **50**（明确指出 3.5s 片段缺少 Pre 语境） |

### 核心量化结论（可直接用于 PPT 第 8、9 页）
1. **消灭 Audio-LLM 声学幻觉**：在 6 条样本上，裸 `qwen3-omni-flash` 对音频时长的估算 **平均绝对百分比误差（MAPE）高达 41.4%**（单条最高偏差 61.9%），对语速（WPM）估算 MAPE **21.1%**，还对 0 处长停顿的音频平均臆造 **3.3 处**长停顿；加入本地 RMS VAD + WPM 后，Step 1 句段边界与真实音频 100% 对齐。
2. **戳破“好稿子掩盖差台风”的盲区**：在 `rehearsal_demo_procrastination.wav` 上，纯文本 `qwen-plus` 给出 94/96 高分且报出 0 条声学问题；PresentaCoach 结合真实 110 WPM 与 2 处长停顿把流利度/结构分校准为 75/70，并给出可直接上台的口语改写与 TTS 示范（`qwen3-tts-flash` 命中缓存 **0–2 ms**，未命中约 **1.2 s**）。
3. **诚实的局限与 Failure Analysis（Lecture 6 第 54 页要求）**：
   - 在 `03_mispronounced.wav` 中，由于部分故意读错的词在声学上与合法英文词接近（如被 ASR 转成 `clips`、`take`、`miss us`），`qwen3-omni-flash` 倾向于顺从转写文本将其放入 `grammar_notes`（用词修正），导致 `pronunciation_flags` 为空。
   - **工程应对**：这印证了本系统采用 **“Step 1 用户人工校对词卡 + Step 2 传 `user_corrections` 强提示”** 人机协同闭环的必要性——不能把所有发音细粒度诊断完全交给端到端 Audio-LLM。

---

### 实验 3：跨厂商「同类对同类」对照（2026-12-05 补测）

> **方法学更正**：此前用 `glm-4-voice` 去对比演讲诊断是不公平的——它是**语音聊天**模型（说完一句它也用语音聊回去），不是专业 ASR，也不是音频理解/分析模型。下面按任务对齐重测。

#### 3A. 专业 ASR vs 专业 ASR（`qwen3-asr-flash` vs 智谱 `glm-asr-2512`）

智谱对应的专业识别模型是 `glm-asr-2512`（接口 `/audio/transcriptions`，官方限制 **音频 ≤ 30 秒**）。为公平起见，超过 30 秒的样本先切成前 28 秒再比；同时把完整长音频再送一次，记录产品限制。

| 样本 | 原时长 | 28s 切片：`glm-asr-2512` | 28s 切片：`qwen3-asr-flash` | 完整文件：`glm-asr-2512` |
|---|---|---|---|---|
| `librispeech_eng_…0000.wav` | 3.50s | **427 ms**，转写正确 | 591 ms，转写正确 | 不需截断，正确 |
| `01_too_fast.wav` | 36.35s | 1,146 ms，把 **pauses 听成 poses** | 1,233 ms，pauses 正确 | **400：时长限制 0–30 秒** |
| `02_pauses_fillers.wav` | 55.17s | **876 ms**，保留 Uh，pauses 正确 | 1,181 ms，保留 Uh/hmm，pauses 正确 | **400：时长限制 0–30 秒** |
| `03_mispronounced.wav` | 55.17s | 1,126 ms，主干正确 | 1,141 ms，主干正确 | **400：时长限制 0–30 秒** |
| `04_chinglish_flat.wav` | 84.27s | 1,182 ms，主干正确 | 1,223 ms，主干正确 | **400：时长限制 0–30 秒** |
| `rehearsal_demo_procrastination.wav` | **140.75s** | 1,126 ms（仅前 28s），procrastination 正确 | 1,194 ms（前 28s）正确；**完整 140s 约 4.0s 出结果** | **400：时长限制 0–30 秒** |

同测旧版 `glm-asr`：延迟约 2 倍，且出现中英夹杂与严重听写错误（`procrastination` → `crust nation`，`pauses` → `pulses`）。

**结论（可上 PPT）**：短句上两家专业 ASR 都很能打，`glm-asr-2512` 有时还更快；我们仍选 `qwen3-asr-flash`，是因为期末 Demo 是 **2 分钟以上完整试讲**，智谱专业 ASR 会直接拒收。

#### 3B. 专业音频理解 vs 专业音频理解

应对齐的模型不是 `glm-4-voice`，而是：

| 模型 | 定位 | 本机实测 |
|---|---|---|
| `qwen-audio-turbo` / `qwen-audio-turbo-latest` / `qwen2-audio-instruct` | 阿里云**专业音频理解**（转写+情感+事件+问答） | 全部 **403 Free allocated quota exceeded**（免费额度用尽，官方写明不可付费） |
| `qwen3-omni-flash` | 官方推荐的生产级替代 | 200，能按教练指令输出 JSON（3.5s 样本约 1.1s） |
| `qwen3.5-omni-flash` / `qwen3.8-omni-flash` | 同系列更新 Omni | 也能分析，但 `qwen3.8-omni-flash` 在 3.5s 样本上就要 **16.7s**，不适合交互试讲 |
| 智谱 | **没有**「听完做结构化点评」的 Audio-LLM | 专业档只有 ASR（出字）和 TTS（出声）；`glm-4-voice` 是聊天 |

**结论**：在「能买到、能付费、能听原声做分析」这一档，校内可落地的专业模型就是 Qwen-Omni；它仍会幻觉语速/时长，所以必须叠加本地 VAD/WPM（见实验 2）。

#### 3C. 附录：为什么不能拿 `glm-4-voice` 当竞品（任务不匹配）

`glm-4-voice` 是 Speech-to-Speech 聊天模型，相当于语音版聊天机器人，不是识别引擎，也不是评教引擎。把它硬塞进「演讲诊断」任务，差是预期内的，**不能**写成“我们的识别/分析模型比智谱强”。它最多作为 related work 说明：端到端语音对话模型不适合做结构化教练（与 Lecture 6 *AHa-Bench* 的指令混淆现象同类，但不是本系统的主对照）。

---

## 三、如何复现本实验

```powershell
# 在 app/ 目录下运行（需 .env 中已配置 DASHSCOPE_API_KEY；可选 ZHIPU_API_KEY 复现专业 ASR glm-asr-2512 对照）
D:\Anaconda3\envs\speech_processing\python.exe eval_ablation.py
```

若要继续扩充 5–10 条组员录音样本，只需将 `.wav` 放入 `samples/ablation/` 目录并重新运行上述命令，结果会自动汇总进 `app/cache/results/ablation_report.json`。
