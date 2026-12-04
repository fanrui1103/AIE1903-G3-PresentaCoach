# PR3COACH 应用运行说明（`app/`）

这里已经是可运行的本地原型。**不配置云端 Key 也能直接打开网页试用**（本地声学停顿/音高为真实计算，大模型返回为离线演示样例）；配置好阿里云百炼 Key 后，即自动切换为真实云端 `Qwen3-ASR-Flash` + `Qwen3-Omni-Flash` + `TTS`。

## 1. 启动网页（立刻可试）

在仓库根目录打开终端，使用 Python 3.10 或 3.12，执行以下命令。

```powershell
python -m pip install -r requirements.txt
cd app
python server.py
```

然后用 Chrome / Edge 打开：

```text
http://pr3coach.localhost:8766/
```

如果浏览器没有识别 `.localhost` 子域名，可以使用备用地址：

```text
http://127.0.0.1:8766/PR3COACH.com/
```

点 **「载入内置英文样例」** 或用麦克风录音，即可完整体验「第 1 步声学体检与转写 → 第 2 步存疑确认 → 第 3 步报告与原声切片回放」。

页面右上角可以在简体中文、繁体中文和英文之间切换，选择会保存在浏览器中。

当前前端包含项目首页、项目保存与恢复、目标时长滑块、0–100% 处理进度、
录音质量检查、完整转写与存疑句原声回放、词级时间轴、讲稿覆盖率、
四维渐变评分条、精确原声片段以及修改后单句重练。

## 前端结构

- `static/index.html`：完整交互与 API 调用。
- `static/theme.css`：工作台布局、卡片、响应式样式和移动端适配。
- `static/i18n.js`：三语界面、动态状态提示、表单占位文字和语言偏好保存。

当界面语言为英文时，请求会向 `/api/step1_transcribe` 和
`/api/step2_analyze` 发送 `locale=en`。云端 Audio-LLM 的解释字段会按该语言
输出；英文演讲稿本身始终保持英文。

## 2. 接入真实云端大模型 API

1. 把上一级目录的 `.env.example` 复制一份，改名为 `.env`（放在 `pre_coach/.env`）。
2. 把里面的 `your_aliyun_bailian_api_key_here` 换成你们在阿里云百炼申请的真实 `DASHSCOPE_API_KEY`。
3. 先跑一次命令行连通测试（确认账号有对应模型权限）：

```powershell
python test_api_ping.py
```

4. 重新启动 `server.py`，网页右上角会变成绿色的「云端 API 已就绪」。

## 3. 文件说明

- `config.py`：读取 `.env`、管理端口 `8766` 与模型名（默认 `qwen3-asr-flash` / `qwen3-omni-flash` / `qwen3-tts-flash`）
- `acoustic_metrics.py`：本地声学体检（VAD 静默停顿检测、YIN 基频 F0 起伏统计、任意时间段原声切片）
- `alignment.py`：词级时间轴、讲稿覆盖率与单句词匹配
- `cloud_clients.py`：调用云端 ASR、Audio-LLM 和 TTS，并自动记录每次调用日志到 `cache/results/`
- `server.py`：本地 HTTP 服务端，串联两段接口与音频回放
- `static/index.html`：浏览器端交互页面（含录音、存疑确认、批注展示与原音/标准音对比）
- `test_api_ping.py`：配置 `.env` 后的一键云端连通测试脚本
