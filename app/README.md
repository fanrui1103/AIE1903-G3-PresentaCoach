# PresentaCoach 应用运行说明（`pre_coach/app/`）

这里已经是可运行的本地原型。**不配置云端 Key 也能直接打开网页试用**（本地声学停顿/音高为真实计算，大模型返回为离线演示样例）；配置好阿里云百炼 Key 后，即自动切换为真实云端 `Qwen3-ASR-Flash` + `Qwen3-Omni-Flash` + `TTS`。

## 1. 启动网页（立刻可试）

在 PowerShell 或终端里依次运行：

```powershell
cd "c:\Users\fr189\Desktop\CUHKSZ-学习助手\本学期\课程\AIE1903 人工智能探索（三）\presentation\pre_coach\app"
D:\Anaconda3\envs\speech_processing\python.exe server.py
```

然后用 Chrome / Edge 打开：

```text
http://127.0.0.1:8766/
```

点 **「载入内置英文样例」** 或用麦克风录音，即可完整体验「第 1 步声学体检与转写 → 第 2 步存疑确认 → 第 3 步报告与原声切片回放」。

## 2. 接入真实云端大模型 API

1. 把上一级目录的 `.env.example` 复制一份，改名为 `.env`（放在 `pre_coach/.env`）。
2. 把里面的 `your_aliyun_bailian_api_key_here` 换成你们在阿里云百炼申请的真实 `DASHSCOPE_API_KEY`。
3. 先跑一次命令行连通测试（确认账号有对应模型权限）：

```powershell
D:\Anaconda3\envs\speech_processing\python.exe test_api_ping.py
```

4. 重新启动 `server.py`，网页右上角会变成绿色的「云端 API 已就绪」。

## 3. 文件说明

- `config.py`：读取 `.env`、管理端口 `8766` 与模型名（默认 `qwen3-asr-flash` / `qwen3-omni-flash` / `qwen3-tts-flash`）
- `acoustic_metrics.py`：本地声学体检（VAD 静默停顿检测、YIN 基频 F0 起伏统计、任意时间段原声切片）
- `cloud_clients.py`：调用云端 ASR、Audio-LLM 和 TTS，并自动记录每次调用日志到 `cache/results/`
- `server.py`：本地 HTTP 服务端，串联两段接口与音频回放
- `static/index.html`：浏览器端交互页面（含录音、存疑确认、批注展示与原音/标准音对比）
- `test_api_ping.py`：配置 `.env` 后的一键云端连通测试脚本
