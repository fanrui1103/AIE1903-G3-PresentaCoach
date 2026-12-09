# PR3COACH · 演讲练习语音教练

AIE1903 Group 3 期末项目。这是一个跑在你自己电脑上的网页：你对着麦克风练英文 presentation，它先把话听成字，让你改听错的地方，再听原声给出停顿、语调和结构建议，最后读出标准音，方便和自己的声音对比。

期中做的是语种识别（判断这段话是哪种语言）。这个项目不再用那个模型给单词打分。这里做的是三件不同的事：语音转文字、听原声写点评、把改过的句子读出来。

## 启动

需要 Python 3.10 或 3.12。在本仓库根目录打开终端：

```powershell
python -m pip install -r requirements.txt
cd app
python server.py
```

浏览器打开：

```text
http://127.0.0.1:8766/PR3COACH.com/
```

备用地址：`http://pr3coach.localhost:8766/`

没有钥匙也能打开网页。这时停顿和音高是本地算的，大模型部分是写好的演示稿。配好钥匙并重启 `server.py` 后，页面会显示云端接口已就绪。

## 配置钥匙

1. 把 `.env.example` 复制成 `.env`，放在仓库根目录（和本文件同一层）。
2. 把 `DASHSCOPE_API_KEY` 换成阿里云百炼的钥匙。
3. 在 `app` 目录运行 `python test_api_ping.py`，确认三个模型都能打通。

`.env` 已被 `.gitignore` 忽略。不要把钥匙写进代码、README 或提交记录。录音在 `app/recordings/`，调用缓存在 `app/cache/`，这两处也不要提交。

可选环境变量（不写就用默认值）：

| 变量 | 默认 |
|---|---|
| `PRESENTACOACH_ASR_MODEL` | `qwen3-asr-flash` |
| `PRESENTACOACH_OMNI_MODEL` | `qwen3-omni-flash` |
| `PRESENTACOACH_TTS_MODEL` | `qwen3-tts-flash` |
| `DASHSCOPE_BASE_URL` | `https://dashscope.aliyuncs.com/compatible-mode/v1` |

## 一次练习怎么走

1. 录音或上传音频。可以填目标时长、语速、听众，也可以上传 `.pptx`。程序只抽出每页文字，帮后面的模型少听错专有名词。
2. **第一步。** 本地先量时长、停顿和音高。`qwen3-asr-flash` 只负责听写。`qwen3-omni-flash` 再听一遍原声，最多标出大约 3 句可能听错的话。口吃和 `uh` 会留下来。你确认或改正之后才进入下一步。
3. **第二步。** 同一个能听声音的模型再听原声，对照你确认过的稿子写改稿和四色批注。秒数、语速、停顿位置用本地算好的数字，不让模型猜。
4. 红词和黄句可以点开：一边是你的原声切片，一边是 `qwen3-tts-flash` 读的标准音。同一句会缓存在本机，下次不用再请求。

四色：红是听写被你改过的词；黄是断句和停顿；蓝是逻辑或过渡；绿是讲得有效的地方。

## 为什么用这三个接口

都走阿里云百炼，一把钥匙就能串起来。选型实验写在 `docs/API选型与对照实验.md`。

| 任务 | 模型 | 为什么是它 |
|---|---|---|
| 听写 | `qwen3-asr-flash` | 作业 5 的英语词错误率是 1.240%。整段两分钟以上的试讲也能一次听完。智谱同类听写超过约 30 秒会直接拒绝。 |
| 听原声并写点评 | `qwen3-omni-flash` | 更早的 `qwen-audio` 免费额度用完后不能付费。智谱没有「听完按表格写点评」的模型。它自己猜时长会明显偏，所以时长和语速由本地测量后写进提示词。 |
| 朗读 | `qwen3-tts-flash` | 同平台、女声 Cherry / 男声 Ethan。第一次大约 1 秒，缓存后再点是本地文件。失败时网页改用浏览器自己的英文朗读。 |

本地测量用的是课上的方法：16 kHz 单声道、按能量找停顿、用 YIN 估音高。这些数字描述录音，不直接等于「这个音读对了」。

## 红标是什么，不是什么

红标**不是**音素打分，系统听不出「这个音读错了」。听写的工作是把声音收成一个合法英文词。读歪了但仍然像另一个英文词时，听写算成功，模型也常常把它当成用词问题，红标会空。

所以红标由程序锁定，不交给模型决定：

- 第一步里，听写听到 A，你改成另一个词 B：B 强制标红。说明写明听到的是 A、你想说的是 B。模型可以再加红词，但不能删掉这些。
- 只删掉重复（`compare compare`）或 `uh`：不标红。
- 只改词形（`improve` → `improves`）：不标红。
- 一次改掉超过 3 个词的整段重写：不标红。
- 你一个词都没改，页面会写：「听写和你确认的稿子一致，所以没有标出发音替换。这不代表每个音都读对了。」

## 测试

在 `app` 目录：

```powershell
python -m unittest test_correction_flags.py -v
```

## 目录

```text
README.md                 本文件
.env.example              钥匙模板，复制成 .env 后填写
app/server.py             本地网页和两步接口
app/cloud_clients.py      三个云端接口，以及红标锁定
app/acoustic_metrics.py   本地停顿、语速、音高
app/static/               网页
docs/API选型与对照实验.md  为什么用这三个模型
samples/                  试讲样例
```

更细的接口约定和实验数字分别在 `app/README.md` 和 `docs/`。
