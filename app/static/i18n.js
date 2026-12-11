(() => {
  const english = {
    "声演教练": "Speaking coach",
    "工作台": "Workspace",
    "项目首页": "Home",
    "认识 PR3COACH": "Meet PR3COACH",
    "新建练习": "New practice",
    "示例报告": "Sample report",
    "练习记录": "Practice history",
    "演示模式 · 使用缓存结果": "Demo mode · cached results",
    "前端与交互": "Frontend & interaction",
    "SAI": "SAI",
    "语速按实测词/分；清晰度、语法、结构先按 0–3 级换算，普通合格是 82。接近满分必须音高起伏和时长也撑得住，避免「稿子好看就打满分」。":
      "Pace uses measured words per minute. Clarity, grammar and structure start from levels 0–3; ordinary passing work is 82. Near-perfect scores also need pitch variation and enough length, so a polished script cannot inflate the radar.",
    "语速是后台按词/分算的。另外三项先听模型提议，但音高起伏不够时，后台直接改回合格 82，不把模型的夸奖当依据。":
      "Pace is calculated from words per minute. The other scores start from the model's suggestion, but low pitch variation is reset to a passing 82. The model's praise is not used as the score basis.",
    "语速按整段词/分算。听得懂、句子通顺、稿子清楚，普通合格是 74，不是 82。音高只压清晰度，不改语法和稿子结构。没有核对过的项目留空，不补一个好看的分数。":
      "Pace uses the whole-take word rate. A clear, grammatical, followable script scores 74 for an ordinary pass, not 82. Pitch can lower clarity only. Missing evidence stays blank.",
    "语言和稿子结构共用一张表：2 级中位是 74，表示听得懂的合格，还不是良好。最高 97，不发 100。音高只压清晰度，而且只许降分。语法看原始转写。结构三项缺一就留空。3 级先不发，因为还没有重音对齐，也还不能自动区分句式。":
      "Language and script structure share one scale. Level 2 mid is 74, a solid pass, not yet good. The top is 97. Pitch can only lower clarity. Grammar uses the spoken transcript. A missing structure item stays blank. Level 3 is not awarded yet.",
    "语言和稿子结构共用一张表：2 级中位是 74，表示听得懂的合格。3 级是 86 / 92 / 97。语法和稿子结构可以拿到 3 级，但要有确认稿里的原句；语法还要看出两种不同句式。清晰度没有逐词重点对齐，最高停在 2 级。语法只看第一轮确认稿，已经改掉的口误不计。音高只压清晰度。结构三项缺一就留空。":
      "Language and script structure share one scale. Level 2 mid is 74, a solid pass. Level 3 is 86, 92, or 97. Grammar and structure can reach it when the confirmed script contains the quoted lines, and grammar also needs two different sentence shapes. Clarity stops at level 2 because word stress is not aligned. Grammar uses the confirmed script only. Pitch can only lower clarity. A missing structure item stays blank.",
    "语言和稿子结构共用一张表：2 级中位是 74，表示听得懂的合格。3 级是 86 / 92 / 97。语法和稿子结构可以拿到 3 级，但要有确认稿里的原句；语法还要看出两种不同句式。清晰度没有逐词重点对齐，最高停在 2 级。语法只看第一轮确认稿。确认稿里若还留着词形重复、主谓不一致、a/an 用错或 did 加过去式，语法最高记 1 级。音高只在中间 80% 窄于半个八度时压低清晰度，不改语法和结构。":
      "Language and script structure share one scale. Level 2 mid is 74, a solid pass. Level 3 is 86, 92, or 97. Grammar and structure can reach it when the confirmed script contains the quoted lines, and grammar also needs two different sentence shapes. Clarity stops at level 2 because word stress is not aligned. Grammar uses the confirmed script. A leftover inflection, agreement error, a/an mistake, or did plus past tense caps grammar at level 1. Pitch lowers clarity only when the middle 80% of the contour is narrower than half an octave.",
    "语言和稿子结构共用一张表：2 级中位是 74，表示听得懂的合格。3 级是 86 / 92 / 97。清晰度、语法、稿子结构都可以到 3 级，但摘录必须在确认稿里；语法还要看出两种不同句式。系统没有逐词重音对齐，不会因此封死清晰度的 3 级。a/an 用错只是不记语法 3 级。词形重复、主谓不一致、did 加过去式仍把语法压到 1 级。音高只在中间 80% 窄于半个八度时，把清晰度的「高」降成「中」。":
      "Language and script structure share one scale. Level 2 mid is 74, a solid pass. Level 3 is 86, 92, or 97. Clarity, grammar, and structure can all reach level 3 when the quotes are in the confirmed script, and grammar also needs two sentence shapes. Missing word-level stress alignment does not block clarity level 3. An a/an mistake only blocks grammar level 3. A repeated inflection, agreement error, or did plus past tense still caps grammar at level 1. Pitch lowers a high clarity mark to mid only when the middle 80% of the contour is narrower than half an octave.",
    "语法按确认稿评分。基础分达到 2 级及以上时，每处 a/an 错误扣 2 分，系统能确认的词形重复、主谓不一致或 did 用法错误每处扣 4 分，合计最多扣 12 分。基础分已是 0 或 1 级时，只提示这些错误。":
      "Grammar uses the confirmed transcript. With a baseline of level 2 or above, the app deducts 2 points per a/an error and 4 per detected inflection restart, agreement error, or misuse of did, up to 12 points total. At levels 0 and 1 these findings are shown as feedback only.",
    "基础分": "Base score",
    "自动扣分": "Automatic deduction",
    "少见词读音（was、usually 这类日常词不列）":
      "Pronunciations for uncommon words (everyday words such as was and usually are left out)",
    "音标是词典里的美式读法，不是系统听出来的对错。":
      "The phonetic spelling is a dictionary pronunciation, not a judgment that you said it wrong.",
    "词典里没有音标": "No phonetic spelling in this dictionary",
    "日常高频词以外。这是词典里的美式读法，不是系统听出来的对错。":
      "Outside everyday high-frequency words. This is a dictionary pronunciation, not a judgment that you said it wrong.",
    "语法按第一轮确认稿。已经改掉的口误不计。":
      "Grammar follows the confirmed script. A slip you already corrected is not scored.",
    "确认稿里这些语法问题已经改掉了，不计入语法分。":
      "Those grammar slips are already gone from the confirmed script, so they are not scored.",
    "只有语速是公式算的。其余分数先由模型提议等级，后台再用实测音高否决。音高起伏低于 32 Hz 时，不能给 93–100，一律按合格 82，页面上的依据也改成后台说明，不再展示模型的夸奖。":
      "Only pace is a formula. The other scores start as model levels and are overruled by measured pitch. Below 32 Hz of pitch variation, 93–100 is not allowed; those items stay at a passing 82, and the written basis is the measurement rather than the model's praise.",
    "练习工作台": "Practice workspace",
    "开始练习": "Start practice",
    "让每一次练习，": "Make every rehearsal ",
    "都有下一次改进的方向。": "a clear path to a stronger next take.",
    "上传一段试讲录音。PR3COACH 会听你的发音、停顿与表达，再结合讲稿结构给出可以马上照做的修改建议。":
      "Upload a rehearsal recording. PR3COACH listens to your pronunciation, pauses, and delivery, then gives practical feedback grounded in your speech structure.",
    "开始我的练习": "Start my practice",
    "看看它能做什么": "See what it can do",
    "真实音频分析": "Real audio analysis",
    "三语界面": "Three languages",
    "标准音示范": "Model pronunciation",
    "先确认，再评分": "Confirm first, score second",
    "把没听清的句子交还给你确认，避免 AI 猜错原意后继续分析。":
      "You confirm anything the system could not hear clearly, so the analysis does not run on a guessed meaning.",
    "声音与讲稿一起看": "Review sound and script together",
    "同时检查发音、语速、停顿、语法和 Presentation 结构。":
      "Check pronunciation, pace, pauses, grammar, and presentation structure in one pass.",
    "下一遍知道怎么改": "Know what to change next",
    "逐段改稿、原声回放和标准示范连成一条完整的练习闭环。":
      "Section-by-section rewrites, original clips, and model audio form one complete practice loop.",
    "← 返回首页": "← Back home",
    "演讲练习工作台": "Presentation practice workspace",
    "音频正在处理": "Processing your audio",
    "上传录音": "Uploading recording",
    "正在上传练习录音。": "Uploading the rehearsal recording.",
    "语音转写与声学分析": "Transcription and acoustic analysis",
    "整理转写结果": "Preparing the transcript",
    "Audio-LLM 直听分析": "Audio-LLM listening analysis",
    "生成诊断报告": "Generating the report",
    "处理完成": "Processing complete",
    "处理失败": "Processing failed",
    "正在处理录音，较长的录音可能需要多等一会儿。": "Processing the recording. Longer recordings may take more time.",
    "正在整理逐句转写与需要你确认的片段。": "Preparing the transcript and any passages that need confirmation.",
    "转写完成，可以核对逐字稿。": "Transcription complete. You can review the transcript.",
    "正在生成诊断报告，可收起窗口继续等待。": "Generating the report. You can dismiss this window while it runs.",
    "收起进度窗口": "Dismiss progress window",
    "正在整理评分、改稿、原声证据与标准示范。": "Preparing scores, rewrites, original clips, and model audio.",
    "网络连接失败，请检查服务是否仍在运行。": "The network connection failed. Check that the service is still running.",
    "服务器返回了无法解析的结果。": "The server returned an unreadable response.",
    "下一次 Pre，先从听清自己开始": "Before your next talk, start by hearing yourself",
    "把“练过了”": "Make “I practiced”",
    "变成“这次真的讲清楚了”。": "mean “I can explain it clearly.”",
    "上传一段练习录音，我们先帮你确认没有听清的句子，再从发音、语法、节奏和内容结构四个方面给出可以马上修改的建议。":
      "Upload a practice recording. We will first confirm anything we did not hear clearly, then give practical feedback on pronunciation, grammar, pacing, and structure.",
    "上传练习音频": "Upload practice audio",
    "看看一份完整报告": "View a sample report",
    "英语课程展示": "English class presentation",
    "语速稍快 · 2 处长停顿": "Slightly fast · 2 long pauses",
    "真正有用的反馈，不是告诉你“不够好”，而是让你知道下一遍具体改哪里。":
      "Useful feedback does not just say “not good enough.” It tells you what to change in the next take.",
    "PresentaCoach 的训练原则": "The PresentaCoach principle",
    "一份反馈，四种视角": "One practice, four perspectives",
    "形成性反馈，不做考试认证": "Formative feedback, not exam certification",
    "发音清晰度": "Pronunciation clarity",
    "找出真正影响理解的词与音，而不是用口音给人扣分。":
      "Find the words and sounds that affect understanding, without punishing an accent.",
    "开始检测": "Start check",
    "语法正确度": "Grammar",
    "保留你的原意，指出表达不自然和语义不完整的句子。":
      "Keep your meaning while flagging unnatural wording and incomplete ideas.",
    "查看示例": "View example",
    "流利度与表现": "Fluency & delivery",
    "结合停顿、重音、语速和填充词，看见听众实际听到的节奏。":
      "See the rhythm your audience actually hears through pauses, stress, pace, and filler words.",
    "内容与结构": "Content & structure",
    "稿子结构": "Script structure",
    "稿子结构分": "Script-structure score",
    "稿子结构明细": "Script-structure breakdown",
    "检查开头、重点、论据和结尾，找出真正需要重写的段落。":
      "Check the opening, key points, evidence, and ending to find paragraphs that need rewriting.",
    "最近练习": "Recent practices",
    "全部记录": "All history",
    "今天 10:42 · 1 分 12 秒": "Today 10:42 · 1 min 12 sec",
    "昨天 20:18 · 2 分 04 秒": "Yesterday 20:18 · 2 min 04 sec",
    "初稿": "First take",
    "表现最好": "Best take",
    "需要再练": "Needs work",
    "先让听众听懂，再追求“说得漂亮”。": "Help the audience understand you before polishing the delivery.",
    "本次练习建议重点观察关键词重音。先把核心观点读清楚，再处理语速和句子润色。":
      "Focus on stress in key words. Make the main point clear first, then refine pace and wording.",
    "开始 60 秒热身": "Start a 60-second warm-up",
    "← 返回工作台": "← Back to workspace",
    "先告诉我们，这次要讲什么？": "What are you preparing to say?",
    "资料越清楚，反馈就越具体。你也可以直接使用示例音频快速查看完整流程。":
      "The more context you provide, the more specific the feedback can be. You can also use a sample recording to preview the full flow.",
    "练习音频": "Practice audio",
    "支持 WAV、MP3、M4A，建议 30 秒至 10 分钟。": "WAV, MP3, or M4A. 30 seconds to 10 minutes is recommended.",
    "拖入录音，或点击选择文件": "Drop a recording here or choose a file",
    "还没有选择音频": "No audio selected",
    "使用示例音频": "Use sample audio",
    "现场录音": "Record now",
    "演讲信息": "Presentation details",
    "这些信息会帮助系统判断篇幅和表达是否合适。": "This helps the coach judge length and delivery in context.",
    "演讲主题": "Presentation topic",
    "目标听众": "Audience",
    "预计时长": "Planned length",
    "提纲或核心内容（可选）": "Outline or key points (optional)",
    "例如：问题背景 → 三个观察 → 案例 → 结论":
      "Example: background → three observations → case study → conclusion",
    "大学课堂": "University class",
    "比赛评委": "Competition judges",
    "项目投资人": "Project investors",
    "社团成员": "Club members",
    "3 分钟": "3 minutes",
    "5 分钟": "5 minutes",
    "8 分钟": "8 minutes",
    "10 分钟": "10 minutes",
    "音频仅用于本次练习分析": "Audio is used only for this practice analysis",
    "开始分析": "Start analysis",
    "系统会陪你走完这五步": "The coach guides you through five steps",
    "听清": "Hear",
    "转写音频并标出不确定片段": "Transcribe the audio and flag uncertain parts",
    "确认": "Confirm",
    "由你确认真正想表达的意思": "You confirm what you meant",
    "理解": "Understand",
    "Audio-LLM 分析语气、停顿和重点": "Audio-LLM analyzes tone, pauses, and emphasis",
    "修改": "Revise",
    "保留个人表达，整理讲稿逻辑": "Keep your voice while improving the structure",
    "复盘": "Review",
    "生成带证据的练习报告": "Create a report with linked evidence",
    "直接听取音频，而不是只读文字": "Listens to the audio instead of reading text alone",
    "正在分析": "Analyzing",
    "先听清你的表达。": "First, we listen carefully.",
    "大约需要几秒。系统会保留原始录音，不删除停顿和语气。":
      "This takes a few seconds. The original recording is preserved, including pauses and tone.",
    "音频解码": "Decoding audio",
    "语音转写": "Transcribing",
    "Audio-LLM 理解": "Audio-LLM analysis",
    "整理反馈": "Preparing feedback",
    "需要你确认": "Needs confirmation",
    "先确认一下，你刚才想说的是这个意思吗？": "First, is this what you meant?",
    "有两处内容与你的发音或连读有关。确认后我们才会继续改稿，不会替你猜。":
      "Two parts may involve pronunciation or connected speech. We will not rewrite them until you confirm.",
    "系统听到的内容": "What the system heard",
    "这里可能是连读，你更想表达的是：": "This may be connected speech. Which meaning did you intend?",
    "最后几个词没有被清楚识别：": "The last few words were not clear:",
    "确认内容，继续分析": "Confirm and continue",
    "重新录制这一段": "Record this section again",
    "修改稿已生成": "Draft ready",
    "你的表达已经更顺，但没有变成另一个人。": "Your draft is smoother without losing your voice.",
    "灰底是原文，蓝字是建议。可以逐条接受，也可以回到自己的说法。":
      "The gray background marks your original words; blue marks suggestions. Accept them one by one or keep your own phrasing.",
    "修改稿": "Revised",
    "原稿": "Original",
    "为什么这样改": "Why these changes",
    "把核心观点提早": "Move the main point earlier",
    "原稿前 42 秒都在介绍背景。听众需要先知道“为什么值得听”。":
      "The first 42 seconds only introduce background. The audience needs to know why the talk matters.",
    "查看原文": "View original",
    "减少一口气读完的长句": "Break up long sentences",
    "“Good design should not only...” 连续出现三个信息点，建议拆成两句。":
      "“Good design should not only...” packs three ideas into one sentence. Split it into two.",
    "播放对应片段": "Play the matching clip",
    "关键词需要更明确的停顿": "Add clearer pauses around key words",
    "在 “clear structure” 和 “calm speaking pace” 前各留约 0.4 秒。":
      "Leave about 0.4 seconds before “clear structure” and “calm speaking pace.”",
    "听标准示范": "Hear a model reading",
    "共修改 6 处 · 预计朗读 4 分 38 秒": "6 changes · estimated delivery 4 min 38 sec",
    "生成完整报告": "Generate full report",
    "练习报告 · 11 月 28 日": "Practice report · November 28",
    "这版已经能让听众跟上你的思路。": "This version is easy for the audience to follow.",
    "下一步最值得做的是放慢关键词前后的语速。内容和结构已经可以进入最后彩排。":
      "The next priority is slowing down around key words. The content and structure are ready for a final rehearsal.",
    "综合表现": "Overall",
    "2 个关键词需要重点练习": "2 key words need focused practice",
    "句式自然，长句已拆分": "Natural sentences; long lines were split",
    "语速偏快，出现 3 次长停顿": "A little fast, with 3 long pauses",
    "开头已缩短，例子更靠前": "Shorter opening; example moved earlier",
    "带批注讲稿": "Annotated script",
    "错音": "Sound",
    "断句": "Pause",
    "改写": "Rewrite",
    "Audio-LLM 观察": "Audio-LLM observation",
    "你在 “audience” 和 “explanation” 之间明显加快。建议在两句之间停顿 0.5 秒，并在关键词上轻微加重。":
      "Your pace noticeably increased between “audience” and “explanation.” Pause for 0.5 seconds and add slight stress to the key words.",
    "下一次只改这两件事": "Only change these two things next time",
    "放慢关键词": "Slow down key words",
    "accessible, audience, explanation。先单独读三遍，再放回句子。":
      "Practice accessible, audience, and explanation three times alone, then put them back into the sentence.",
    "在转折前停半秒": "Pause half a second before the turn",
    "“In my first draft” 前先吸气，让听众知道你要进入例子。":
      "Breathe before “In my first draft” so the audience knows an example is coming.",
    "值得保留": "Keep this",
    "开头的问题意识和最后的个人例子很自然，不需要写成更“正式”的模板。":
      "The opening question and final personal example feel natural. Do not force them into a more formal template.",
    "再练一遍": "Practice again",
    "回头看，进步会更具体。": "Look back and see your progress more clearly.",
    "比较两次录音的语速、停顿和可理解度，而不是只看一个总分。":
      "Compare pace, pauses, and clarity across takes instead of relying on one score.",
    "最近四次练习": "Last four practices",
    "本周练习": "This week",
    "整体 +11": "Overall +11",
    "今天 10:42": "Today 10:42",
    "昨天 20:18": "Yesterday 20:18",
    "英": "EN",
    "分析中": "Analyzing",
    "确认转写": "Confirm transcript",
    "修改讲稿": "Revise script",
    "练习报告": "Practice report",
    "正在连接 Audio-LLM": "Connecting to Audio-LLM",
    "Audio-LLM 已连接": "Audio-LLM connected",
    "连接失败 · 请检查后端": "Connection failed · Check the backend",
    "演示版保留原稿视图，正式版会在这里显示逐句对照。":
      "The demo keeps the original view. The production version will show a sentence-by-sentence comparison.",
    "已切换到修改稿。": "Switched to the revised draft.",
    "音频已就绪，可以开始分析。": "Audio is ready. You can start the analysis.",
    "已载入示例音频。": "Sample audio loaded.",
    "正式版将调用浏览器录音；当前前端演示使用示例音频。":
      "The production version will use browser recording. This frontend demo uses sample audio.",
    "请先选择一段练习音频。": "Choose a practice recording first.",
    "音频分析请求失败。": "The audio analysis request failed.",
    "讲稿分析请求失败。": "The script analysis request failed.",
    "Sample audio is unavailable.": "Sample audio is unavailable.",
    "Could not load the sample audio.": "Could not load the sample audio.",
    "开始练习": "Start practice",
    "开始检测": "Start check",
    "查看示例": "View example",
    "查看原文": "View original",
    "播放对应片段": "Play the matching clip",
    "听标准示范": "Hear a model reading",
    "修改稿": "Revised",
    "原稿": "Original",
    "初稿": "First take",
    "表现最好": "Best take",
    "需要再练": "Needs work",
    "今天 10:42 · 1 分 12 秒": "Today 10:42 · 1 min 12 sec",
    "昨天 20:18 · 2 分 04 秒": "Yesterday 20:18 · 2 min 04 sec",
    "2 个关键词需要重点练习": "2 key words need focused practice",
    "句式自然，长句已拆分": "Natural sentences; long lines were split",
    "语速偏快，出现 3 次长停顿": "A little fast, with 3 long pauses",
    "开头已缩短，例子更靠前": "Shorter opening; example moved earlier",
    "PresentaCoach · 声演教练": "PresentaCoach · Speaking Coach",
    "PR3COACH · 声演教练": "PR3COACH · Speaking Coach",
    "AIE1903 Group 3 · ASR + Audio-LLM 直听分析 + TTS 标准音闭环":
      "AIE1903 Group 3 · ASR + Audio-LLM listening analysis + TTS pronunciation loop",
    "正在检查服务状态…": "Checking service status…",
    "录音与目标": "Recording & goals",
    "确认转写": "Confirm transcript",
    "生成报告": "Generate report",
    "录音与演讲目标": "Recording & presentation goals",
    "确认真正想表达的意思": "Confirm what you meant",
    "改稿、发音与表现": "Script, pronunciation & delivery",
    "诊断报告": "Report",
    "核对转写": "Confirm transcript",
    "对比两次表现": "Compare two takes",
    "真实音频分析闭环": "End-to-end audio analysis",
    "第 1 步：设置本次目标与输入练习录音":
      "Step 1: Set your goals and add a practice recording",
    "目标时长（分钟 ·": "Target length (minutes ·",
    "必选": "Required",
    "1 分钟": "1 minute",
    "期望语速（可自由选择）": "Preferred speaking pace",
    "自然适中（130–160 词/分）": "Natural (130–160 wpm)",
    "偏慢清晰（110–130 词/分）": "Slower and clearer (110–130 wpm)",
    "紧凑高效（160+ 词/分）": "Compact and efficient (160+ wpm)",
    "不限制语速": "No speaking-speed restriction",
    "表达风格（可自由选择或自定义）": "Speaking style",
    "学术汇报：清晰、有逻辑、有重点":
      "Academic presentation: clear, logical, and focused",
    "比赛路演：简洁、有感染力、突出亮点":
      "Pitch competition: concise, engaging, and highlight-driven",
    "课堂展示：通俗自然、互动感强":
      "Class presentation: natural, approachable, and interactive",
    "自定义风格…": "Custom style…",
    "输入你想要的风格，例如：幽默生动、英文面试稳重":
      "Describe your preferred style, such as humorous or interview-ready",
    "演讲主题（可选，不填由 AI 自动总结）": "Presentation topic (optional)",
    "例如：AIE1903 Speech Coaching System": "Example: AIE1903 Speech Coaching System",
    "默认：Professor & classmates": "Default: professor and classmates",
    "例如：Audio-LLM, Qwen3-Omni, mean-pooling, latency":
      "Example: Audio-LLM, Qwen3-Omni, mean-pooling, latency",
    "上传 PPT（可选 `.pptx` · 自动提取页码与专业词汇，防听错并对比篇幅）":
      "Upload slides (optional .pptx; extracts page structure and terminology)",
    "拖拽 .pptx 文件到此处即可解析": "Drop a .pptx file here to parse it",
    "拖拽 .pptx 文件到此处，或点击选择": "Drop a .pptx file here or click to choose",
    "取消已上传 PPT": "Remove uploaded slides",
    "未上传 PPT（不上传也能直接练）。": "No slides uploaded. You can still practice.",
    "展开高级补充（听众 / 手动补充关键词或提纲 · 均为可选）":
      "Advanced details (audience, keywords, or outline; all optional)",
    "目标听众（可选）": "Audience (optional)",
    "手动补充关键词或参考提纲（可选）": "Keywords or outline (optional)",
    "方式 A：直接录音（浏览器麦克风）": "Record directly in the browser",
    "示范音色（男声 / 女声）": "Model voice",
    "女声（Cherry）": "Female (Cherry)",
    "男声（Ethan）": "Male (Ethan)",
    "录音中 ·": "Recording ·",
    "开始录音": "Start recording",
    "停止录音": "Stop recording",
    "载入内置 Pre 演示样例（2分20秒）":
      "Load the built-in 2 min 20 sec rehearsal sample",
    "方式 B：上传本地录音（支持 `.wav` / `.mp3` / `.m4a` / `.ogg`）":
      "Upload a local recording (.wav, .mp3, .m4a, or .ogg)",
    "方式 B：上传本地录音（点击选择，或直接把文件拖进来）":
      "Upload a local recording (choose a file or drag it here)",
    "拖拽音频文件到此处即可载入": "Drop an audio file here",
    "拖拽音频文件到此处，或点击选择": "Drop an audio file here or click to choose",
    "清除当前音频": "Clear current audio",
    "已清除音频，可重新选择或录音。":
      "Audio cleared. Choose another file or record again.",
    "尚未选择音频。": "No audio selected.",
    "开始第 1 步：转写与声学体检":
      "Start Step 1: Transcribe and analyze acoustics",
    "就绪。": "Ready.",
    "第 2 步：核对语音转写与语义存疑句子（防 AI 猜错原意）":
      "Step 2: Confirm the transcript and unclear phrases",
    "第 2 步：逐句核对转写（点句子就能改）":
      "Step 2: Check each sentence (click a line to edit)",
    "先确认黄色存疑句你想表达的意思（也可直接编辑全文），再让 Audio-LLM 听原音频做全面诊断。":
      "Confirm the meaning of each yellow phrase or edit the transcript directly. Then let Audio-LLM analyze the original audio.",
    "橙色是卡壳重复，黄色是可能听错。每句都可以直接改；改完会自动拼成确认稿，再生成诊断报告。":
      "Orange marks a repeated stumble; yellow marks a possible mishearing. Edit any sentence directly; the confirmed transcript updates automatically.",
    "橙色是卡壳重复，黄色是可能听错。点「建议修改」会直接改好这一句，页面不会跳走。":
      "Orange marks a repeated stumble; yellow marks a possible mishearing. Use Suggested fix to clean that sentence without jumping away.",
    "建议修改：": "Suggested fix: ",
    "展开全文确认稿（一般不用改这里）": "Show the full confirmed transcript (usually unnecessary)",
    "确认后的逐字稿：": "Confirmed transcript:",
    "确认后的逐字稿（可直接修改）：": "Confirmed transcript (editable):",
    "卡壳重复": "Repeated stumble",
    "可能听错": "Possible mishearing",
    "橙色标出卡壳或重复。黄色提示可能听错，请回听后选择采用候选、保留原转写或手动修改。":
      "Orange marks stumbles or repetitions. For yellow items, listen again, then accept the suggestion, keep the transcript, or edit the sentence.",
    "请回听核对": "Listen again to check",
    "候选用词": "Suggested wording",
    "采用候选": "Accept suggestion",
    "保留原转写": "Keep original transcript",
    "请先处理标为「可能听错」的片段，再生成报告。":
      "Review the passages marked as possible mishearings before generating the report.",
    "听这一句": "Play this sentence",
    "去掉重复：": "Remove the repeat: ",
    "校验断句回听（将候选录音片段发送至阿里云 DashScope 转写核对）":
      "Verify phrase playback with DashScope transcription",
    "确认无误，生成诊断报告与标准发音":
      "Confirm and generate the report with model pronunciation",
    "第 3 步：PresentaCoach 实战改稿与诊断报告":
      "Step 3: Presentation coaching report",
    "第 3 步：PR3COACH 实战改稿与诊断报告":
      "Step 3: PR3COACH coaching report",
    "报告示范音色（可随时切换）：": "Report model voice (change at any time):",
    "一、逐段对照改稿（可直接照着念上台）":
      "1. Section-by-section revised script",
    "标记说明：": "Legend:",
    "= 停顿半秒换气  |": "= half-second breath pause |",
    "高亮词": "highlighted word",
    "= 上台重读强调": "= stressed on stage",
    "二、你的原稿四色批注（点击任意彩色片段听原声对比标准音）":
      "2. Color-coded transcript (click a highlight to compare your voice with the model pronunciation)",
    "红色：听写被你改过的词（原声 vs 标准音）": "Red: words you changed after the transcript (your clip vs model audio)",
    "听写听成了别的词": "The transcript caught a different word",
    "模型另外标出，不是音素打分": "Also marked by the model. This is not a phoneme score.",
    "听写和你确认的稿子一致，所以没有标出发音替换。这不代表每个音都读对了。":
      "The transcript matches the script you confirmed, so no word was marked as a listener mismatch. That does not mean every sound was pronounced as intended.",
    "黄色：断句与停顿建议": "Yellow: phrasing and pause suggestion",
    "蓝色：Pre 逻辑与过渡建议": "Blue: logic or transition suggestion",
    "绿色：上台表达亮点": "Green: delivery strength",
    "三、发音与节奏专项打磨": "3. Pronunciation and pacing",
    "查看底层声学测量数据（停顿时间戳 / F0 音高）":
      "View acoustic measurements (pause timestamps and F0)",
    "四、PPT 结构衔接与语法替换": "4. Slide structure and grammar",
    "五、两次练习前后对比（历史记录）": "5. Compare practice attempts",
    "🎙️ 照着建议再练一遍（保留刚才设置）":
      "Practice again with the same settings",
    "选择用于对比的往期记录：": "Choose a previous take to compare:",
    "选择文件": "Choose file",
    "本地声学实测 + 离线演示模式（未配置 .env Key）":
      "Local acoustic analysis + offline demo mode (no .env key)",
    "已载入内置 Pre 演示样例（2分20秒英文拖延症主题试讲）。":
      "Loaded the built-in 2 min 20 sec procrastination rehearsal.",
    "第 1 步完成，请核对黄色存疑句后继续。":
      "Step 1 complete. Confirm the yellow phrases before continuing.",
    "第 1 步完成，请直接在句子上核对；橙色是卡壳重复。":
      "Step 1 complete. Edit the sentences directly; orange marks a repeated stumble.",
    "本地声学体检结果（真实计算）：": "Local acoustic measurements:",
    "诊断报告已生成！": "Coaching report ready.",
    "内容与 PPT 逻辑诊断：": "Content and slide logic:",
    "上台表现与节奏诊断：": "Delivery and pacing:",
    "1. 开场破题（Hook & Topic）": "1. Hook and topic",
    "2. 核心方案与演示（Method）": "2. Method and demonstration",
    "3. 对比验证与收尾（Takeaway）": "3. Evidence and takeaway",
    "🔊 听这一段示范": "Listen to this section",
    "你刚才说的原话：": "What you originally said:",
    "建议上台这样说（可照念）：": "Suggested delivery:",
    "改法原因：": "Why this change:",
    "实测节奏：": "Measured pacing:",
    "元音开口偏小且尾音模糊，容易被听成 mold / mode。":
      "The vowel opening is small and the ending unclear, making model sound like mold or mode.",
    "建议：重音放在第一音节 /ˈmɒd.əl/，结尾 /l/ 舌尖轻抵上齿龈。":
      "Stress the first syllable in /ˈmɒd.əl/ and finish /l/ with the tongue lightly against the ridge.",
    "🎙️ 听我原声": "Play my recording",
    "🔊 听标准发音": "Hear model pronunciation",
    "🔊 听示范断句": "Hear model phrasing",
    "🔊 听标准发音 (本地试听)": "Hear model pronunciation (local)",
    "连读较快导致第二音节吞音。": "Fast connected speech causes the second syllable to be swallowed.",
    "建议：放慢半拍读清 /ˈdem.ən.streɪt/，重音在开头。":
      "Slow down slightly and articulate /ˈdem.ən.streɪt/, with stress at the beginning.",
    "建议重音与断句：": "Suggested stress and phrasing:",
    "长句中间缺少换气停顿，听众来不及抓重点。":
      "The long sentence has no breath pause, so listeners cannot catch the main point.",
    "🎙️ 回听已核对原声": "Play verified original audio",
    "🎙️ 回听原声片段（参考）": "Play original clip (reference)",
    "🎙️ 听整段原录音": "Play the full original recording",
    "听整段原录音": "Play the full original recording",
    "从附近播放原录音": "Play the original recording from nearby",
    "目前只显示整段平均语速，句子起止时间尚未核对。": "Only the overall pace is shown until sentence boundaries are verified.",
    "原声片段（参考）": "Original clip (approximate)",
    "无法唯一定位存疑句，请在逐字稿中手动修改。": "Edit the transcript directly when the flagged sentence cannot be located uniquely.",
    "重新练这一句": "Rehearse this sentence",
    "🎤 重录这句再评": "🎤 Try this sentence again",
    "✕ 关闭": "✕ Close",
    "目标句：": "Target sentence:",
    "🔊 听示范": "🔊 Hear the example",
    "也可以上传录音（WAV / MP3 / M4A / OGG）": "Or upload a recording (WAV / MP3 / M4A / OGG)",
    "回听这次录音": "Play back this take",
    "请先停止工作台的录音。": "Stop the recording in the practice workspace first.",
    "正在等待麦克风授权…": "Waiting for microphone access…",
    "请念目标句，读完后点「停止录音」。": "Read the target sentence, then select Stop recording.",
    "录音完成，可以先回听再提交。": "Recording complete. Listen back before submitting.",
    "没有录到音频，请再录一次。": "No audio was captured. Try recording again.",
    "提交后将这段录音发送给阿里云 DashScope 转写，并比较用词。": "Submitting sends this clip to Alibaba Cloud DashScope for transcription and wording comparison.",
    "提交再评": "Compare wording",
    "正在评估…": "Comparing…",
    "正在转写并评价这一句…": "Transcribing this sentence and comparing wording…",
    "用词相似度": "Wording similarity",
    "用词接近目标句。": "The wording is close to the target sentence.",
    "用词和目标句有出入，建议对照示范再练一遍。": "Some words differ from the target. Listen to the example and try again.",
    "识别到的内容和目标句差别较大，建议先完整听示范再重录。": "Several words differ from the target. Listen to the full example before trying again.",
    "未能识别到目标句中的用词，请确认录入后再试。": "No words were recognized. Check the recording and try again.",
    "单句再评需要启用云端转写。": "Sentence practice requires cloud transcription.",
    "系统再评：": "Practice result:",
    "录音时长或有效内容不足，未生成的结构分数不会用推测值代替。": "More recording time or spoken content is required to score the full structure.",
    "离线演示估算": "Offline example estimate",
    "评分来源": "Score source",
    "离线演示样例": "Offline example",
    "未能定位这段原声": "Could not locate this part of the recording",
    "🔊 听示范断句 (本地)": "Hear model phrasing (local)",
    "本次录音实测": "Recording duration",
    "从“搭建服务”跳到“对比结果”缺少口语过渡，建议直接补一句：'To see if this actually helps, we ran a comparison...'。":
      "The jump from system design to results needs a spoken transition. Add: “To see if this actually helps, we ran a comparison…”",
    "结尾缺少总结收束（Takeaway），上台最后 15 秒务必点出核心结论。":
      "The ending lacks a takeaway. Use the final 15 seconds to state the main conclusion.",
    "原句": "Original",
    "修改建议": "Suggested revision",
    "理由": "Reason",
    "汇报已完成的系统实现时，建议统一使用一般过去时，动词用 integrated 比 use 更地道。":
      "Use the past tense consistently for completed work; “integrated” sounds more natural than “use.”",
    "这是第一条记录！再录一遍并生成报告，就能在这里看到前后对比进步幅度。":
      "This is your first recorded take. Practice again to see a side-by-side comparison.",
    "正在录音...": "Recording…",
    "录音完成，可开始分析。": "Recording complete. Ready to analyze.",
    "正在解析 PPT 幻灯片要点...": "Extracting slide content…",
    "（将在分析时自动对照页码）。": "(Slide references will be used during analysis.)",
    "已录好本地音频，点击下方开始第 1 步。":
      "Recording ready. Start Step 1 below.",
    "正在浏览器本地转换格式为 16 kHz WAV…":
      "Converting the audio to 16 kHz WAV in the browser…",
    "请换用 WAV / MP3 / M4A 或直接用网页录音。":
      "Use WAV, MP3, or M4A, or record directly in the browser.",
    "已保留你的时长、语速、风格和 PPT 设置，请直接开始新一轮录音！":
      "Your duration, pace, style, and slide settings are preserved. Start your next take.",
    "⏳ 生成示范音频中…": "Generating model audio…",
    "音频已载入。": "Audio loaded.",
    "格式转换完成，可以开始第 1 步。":
      "Audio conversion complete. Ready for Step 1.",
    "已载入 Pre 演示样例，可点击开始第 1 步。":
      "Rehearsal sample loaded. Ready for Step 1.",
    "正在进行本地声学体检 + ASR 转写，请稍候...":
      "Running local acoustic analysis and ASR. Please wait…",
    "正在调用 Audio-LLM 直听原音频并生成诊断报告...":
      "Audio-LLM is listening to the original recording and generating the report…",
    "准备就绪，可开始第 2 遍练习录音。":
      "Ready for your second take.",
    "把开场第一句改成“痛点反问 + 核心结论”，别用平铺直叙的 today I want to talk about。":
      "Replace the flat opening with a pain-point question and a clear takeaway.",
    "在核心过渡句（First / To prove it works）前后停顿半秒，并用重音突出关键词，避免一口气平着念完。":
      "Pause for half a second around “First” and “To prove it works,” then stress the key words.",
    "当前运行在本地离线演示模式：停顿、语速与音高为真实声学测量值；填入 DASHSCOPE_API_KEY 后将由 Qwen3-Omni-Flash 直接听音返回真实批注。":
      "Offline demo mode: pauses, pace, and pitch are measured locally. Add DASHSCOPE_API_KEY for live Qwen3-Omni-Flash coaching.",
    "用一句听众有共鸣的反问替代平淡的 today I want to talk about，前 5 秒就能抓住注意力。":
      "Replace the generic “today I want to talk about” opening with a question that grabs attention in the first five seconds.",
    "删掉口头禅 Uh，把书面长句拆成 3 个清晰意群，重读 local 和 Audio-LLM 突出技术差异。":
      "Remove “Uh,” split the long sentence into three clear thought groups, and stress local and Audio-LLM.",
    "补上一句 To prove it works 过渡，并在结尾给出明确的一句话核心结论（Takeaway）。":
      "Add “To prove it works” as a transition and finish with one clear takeaway.",
    "对比指标": "Metric",
    "变化幅度": "Change",
    "总时长": "Duration",
    "实测语速": "Measured pace",
    "有效发声占比": "Speech ratio",
    "长停顿（≥1.2s）": "Long pauses (≥1.2s)",
    "F0 音高起伏": "F0 variation",
    "发音清晰度分": "Pronunciation score",
    "查看评分依据": "View scoring evidence",
    "本次评分": "Scores for this rehearsal",
    "结构评分明细": "Structure breakdown",
    "内容与结构得分取这三项的平均值。": "The structure score is the average of these three criteria.",
    "稿子结构得分取这三项的平均值。它看的是确认稿好不好跟，不是声音把结构讲出来了。":
      "The script-structure score averages these three. It says whether the confirmed script can be followed, not whether the voice performed that structure.",
    "已按规则压低": "lowered by a scoring rule",
    "改过的稿不另算语法分，避免和雷达混在一起。":
      "The edited script is not given a second grammar score, so it does not mix with the radar.",
    "语速落在所选区间得 90；没有超过 1.2 秒的长停顿再记 100。每偏出 10 词/分扣 8 分。分数只解释整段平均，说话时的词/分和长停顿写在旁边。":
      "Pace inside the chosen band scores 90, or 100 if there is no pause longer than 1.2 seconds. Every 10 words per minute outside the band costs 8 points. The score uses the whole take; speaking rate and long pauses are shown beside it.",
    "证据不足时以「—」显示。语速至少需要 15 秒且 20 词。结构三项缺任何一项就留空，不补 0 分，也不补合格分。":
      "Missing evidence is shown as a dash. Pace needs at least 15 seconds and 20 words. If any structure item is missing, the structure score stays blank.",
    "紧凑高效（160–190 词/分）": "Compact (160–190 wpm)",
    "模型这次没把三项结构写完整，所以结构分是空的。不是录音太短。再生成一次即可。":
      "The model did not complete all three structure items, so the structure score is blank. The recording is not too short. Generate the report again.",
    "暂未评分的项目以「—」显示。": "A dash indicates that a score is unavailable.",
    "评分版本": "Rubric version",
    "已复用相同练习的评估": "Reused the assessment for the same take",
    "未设语速目标": "No pace target selected",
    "目标语速": "Target pace",
    "语速匹配": "Pace match",
    "语速匹配分": "Pace match score",
    "词/分": "wpm",
    "主观点": "Main point",
    "支持证据": "Supporting evidence",
    "结尾总结": "Takeaway",
    "重点清楚": "Clear focus",
    "思路连贯": "Logical flow",
    "关键内容讲透": "Depth of explanation",
    "同一档内，表现越稳定，分数越高。结构看听众能否抓住重点、跟上思路、听明白关键内容。故事、演示、讨论等形式都适用。":
      "Within each level, more consistent performance earns more points. Structure assesses whether the audience can identify the focus, follow the flow, and understand the key ideas. This applies to stories, demonstrations, and discussions.",
    "卡顿与口头禅": "Hesitations and fillers",
    "原话": "What you said",
    "约": "Around",
    "这样练": "Try saying",
    "🔊 听示范说法": "🔊 Hear the practice phrase",
    "没有听到明显打断表达的卡顿。": "No clear hesitation interrupted the delivery.",
    "没有额外的断句建议。": "No additional phrasing suggestions.",
    "0、1、2 档分别对应 60、80、100 分，结构取三项平均。语速在目标内得 100 分，每偏离 1 词/分扣 1 分。":
      "Levels 0, 1, and 2 map to 60, 80, and 100. Structure averages three criteria. Pace earns 100 within the target range and loses one point per wpm outside it.",
    "说得清楚、语法正确，各为 80 分。满分需要具体例子体现出色表现。结构看主观点、论据和结尾，三项取平均，完整练习缺一项，该项记 0 分。":
      "Clear pronunciation and correct grammar each earn 80 points. Full marks require specific examples of strong performance. Structure averages the main point, support, and takeaway. Any of these missing from a complete rehearsal earns zero.",
    "语速在目标内得 100 分，每偏离 1 词/分扣 1 分。":
      "Pace earns 100 within the target range and loses one point per wpm outside it.",
    "证据不足时以「—」显示。语速评分至少需要 15 秒且 20 词，完整结构至少需要 30 秒且 40 词。":
      "A dash means there is not enough evidence. Pace requires at least 15 seconds and 20 words. Full structure requires at least 30 seconds and 40 words.",
    "评分版本或语速目标不同，相关分数不计算差值。":
      "Score changes are omitted for different rubric versions or pace targets.",
    "语法正确度分": "Grammar score",
    "流利度与表现分": "Fluency score",
    "内容与结构分": "Structure score",
    "自动总结主题": "Auto-summarized topic",
    "无明显卡顿": "No significant long pauses",
    "总时长：": "Duration:",
    "| 实测语速：": "| Measured pace:",
    "（纯说话时 ": "(while speaking: ",
    " 词/分）": " wpm)",
    "F0 音高均值：": "Mean F0:",
    "起伏标准差：": "F0 standard deviation:",
    "「目标时长（分钟）」为必选项，请填写或点选一个大于 0 的时长！":
      "Choose a target length greater than zero.",
    "当前浏览器不支持离线语音合成，请配置云端 API Key。":
      "This browser does not support offline speech synthesis. Configure a cloud API key.",
    "通知": "Notifications",
    "已按实测封顶": "capped using measured acoustics",
    "普通合格是 2 级 = 82 分。3 级接近满分需要音高有起伏、时长也够；念稿偏平或内容明显短于目标时，系统会把 3 级压回 2 级，避免稿子好看就打满分。语速完全按实测词/分。":
      "Ordinary passing work is level 2 = 82. Near-perfect level 3 also needs pitch variation and enough length; a flat read or a take much shorter than the target is capped back to 2 so a polished script cannot inflate the radar. Pace uses measured words per minute only.",
  };

  const englishPatternRules = [
    [/^模型来源：(.+)$/, (m) => `Model: ${m[1]}`],
    [/^存疑原因：(.+)$/, (m) => `Why uncertain: ${m[1]}`],
    [/^采用：(.+)$/, (m) => `Use: ${m[1]}`],
    [/^建议修改：(.+)$/, (m) => `Suggested fix: ${m[1]}`],
    [/^本次最值得改的两件事（模型：(.+)）：$/, (m) => `Top two changes (model: ${m[1]}):`],
    [
      /^有效发声 ([\d.]+)s（占 ([\d.]+)%），长停顿（≥1\.2s）(\d+) 处$/,
      (m) => `Speech ${m[1]}s (${m[2]}%), ${m[3]} long pauses (≥1.2s)`,
    ],
    [/^([\d.]+) 词\/分$/, (m) => `${m[1]} wpm`],
    [/^检出停顿（≥0\.55s）：(.+)$/, (m) => `Detected pauses (≥0.55s): ${m[1] === "无" ? "none" : m[1]}`],
    [
      /^本次录音实测 ([\d.]+) 秒（目标 ([\d.]+) 分钟）。当前开场引入偏平淡，缺少让评委记住的一句话痛点。$/,
      (m) => `Recording length ${m[1]}s (target ${m[2]} min). The opening is flat and lacks a memorable hook.`,
    ],
    [/^云端 API 已就绪 \((.+)\)$/, (m) => `Cloud API ready (${m[1]})`],
    [/^无法打开麦克风：(.+)$/, (m) => `Could not open the microphone: ${m[1]}`],
    [/^无法保存录音：(.+)$/, (m) => `Could not save the recording: ${m[1]}`],
    [/^第 1 步出错：(.+)$/, (m) => `Step 1 error: ${m[1]}`],
    [/^生成报告出错：(.+)$/, (m) => `Report error: ${m[1]}`],
    [/^读取历史记录失败：(.+)$/, (m) => `Could not load history: ${m[1]}`],
    [/^正在解码 (.+) …$/, (m) => `Decoding ${m[1]}…`],
    [/^(.+) · 自动总结主题 \(([\d.]+)s\)$/, (m) => `${m[1]} · Auto-summarized topic (${m[2]}s)`],
    [/^往期记录 \((.+)\)$/, (m) => `Previous take (${m[1]})`],
    [/^本次练习 \((.+)\)$/, (m) => `This take (${m[1]})`],
    [
      /^持平 \((.+)\)$/,
      (m) =>
        `No change (${m[1]
          .replaceAll("词/分", "wpm")
          .replaceAll(" 处", " pauses")
          .replaceAll(" 分", " pts")})`,
    ],
    [/^([\d.]+) 处$/, (m) => `${m[1]} pauses`],
    [/^实测 ([\d.]+) 词\/分（符合偏慢清晰节奏）$/, (m) => `Measured ${m[1]} wpm (in the slower-and-clearer range).`],
    [/^实测 ([\d.]+) 词\/分（略快于偏慢目标，关键概念处可再放慢）$/, (m) => `Measured ${m[1]} wpm (a little faster than the slower target; slow down around key concepts).`],
    [/^实测 ([\d.]+) 词\/分（紧凑有冲劲）$/, (m) => `Measured ${m[1]} wpm (compact and energetic).`],
    [/^实测 ([\d.]+) 词\/分（偏慢，路演建议提速到 155–175 词\/分）$/, (m) => `Measured ${m[1]} wpm (slow; a pitch should aim for 155–175 wpm).`],
    [/^实测 ([\d.]+) 词\/分（整体偏慢，容易拖超时，建议略微加快）$/, (m) => `Measured ${m[1]} wpm (slow overall; speed up slightly to avoid overtime).`],
    [/^实测 ([\d.]+) 词\/分（语速偏快，听众可能跟不上重点，记得句间换气）$/, (m) => `Measured ${m[1]} wpm (fast; breathe between sentences so the audience can follow).`],
    [/^实测 ([\d.]+) 词\/分（处于上台自然舒适区间）$/, (m) => `Measured ${m[1]} wpm (a natural on-stage pace).`],
    [/^未检测到有效英文词数，无法评估语速。$/, () => "No usable English words were detected, so pace cannot be evaluated."],
    [/^已载入 WAV 文件：(.+)$/, (m) => `WAV loaded: ${m[1]}`],
    [/^已自动转为标准 WAV：(.+)$/, (m) => `Converted to standard WAV: ${m[1]}`],
    [/^该音频格式暂无法在浏览器解码：(.+)$/, (m) => `This audio format cannot be decoded in the browser: ${m[1]}`],
    [/^已成功提取 (\d+) 页 PPT 要点与专业词汇$/, (m) => `Extracted key points and terminology from ${m[1]} slides`],
    [/^PPT 解析失败：(.+)$/, (m) => `Slide parsing failed: ${m[1]}`],
  ];

  const phrasesHant = [
    ["工作台", "工作台"],
    ["新建练习", "新建練習"],
    ["练习记录", "練習紀錄"],
    ["练习报告", "練習報告"],
    ["练习音频", "練習音頻"],
    ["示例报告", "範例報告"],
    ["演示模式", "示範模式"],
    ["缓存结果", "快取結果"],
    ["前端与交互", "前端與互動"],
    ["下一次", "下一次"],
    ["练过", "練過"],
    ["这次", "這次"],
    ["讲清楚", "講清楚"],
    ["上传", "上傳"],
    ["录音", "錄音"],
    ["确认", "確認"],
    ["没有听清", "沒有聽清"],
    ["句子", "句子"],
    ["发音", "發音"],
    ["语法", "語法"],
    ["节奏", "節奏"],
    ["内容", "內容"],
    ["结构", "結構"],
    ["马上", "馬上"],
    ["修改", "修改"],
    ["建议", "建議"],
    ["完整报告", "完整報告"],
    ["真正", "真正"],
    ["告诉", "告訴"],
    ["不够好", "不夠好"],
    ["下一遍", "下一遍"],
    ["具体", "具體"],
    ["反馈", "回饋"],
    ["视角", "視角"],
    ["形成性", "形成性"],
    ["考试", "考試"],
    ["认证", "認證"],
    ["清晰度", "清晰度"],
    ["影响", "影響"],
    ["理解", "理解"],
    ["口音", "口音"],
    ["扣分", "扣分"],
    ["正确度", "正確度"],
    ["自然", "自然"],
    ["语义", "語義"],
    ["流利度", "流利度"],
    ["表现", "表現"],
    ["停顿", "停頓"],
    ["重音", "重音"],
    ["语速", "語速"],
    ["填充词", "填充詞"],
    ["听众", "聽眾"],
    ["重点", "重點"],
    ["论据", "論據"],
    ["结尾", "結尾"],
    ["段落", "段落"],
    ["最近", "最近"],
    ["全部记录", "全部紀錄"],
    ["今天", "今天"],
    ["昨天", "昨天"],
    ["表现最好", "表現最好"],
    ["需要再练", "需要再練"],
    ["热身", "熱身"],
    ["返回", "返回"],
    ["告诉我", "告訴我"],
    ["资料", "資料"],
    ["流程", "流程"],
    ["现场录音", "現場錄音"],
    ["演讲", "演講"],
    ["信息", "資訊"],
    ["篇幅", "篇幅"],
    ["合适", "合適"],
    ["主题", "主題"],
    ["目标", "目標"],
    ["预计时长", "預計時長"],
    ["提纲", "提綱"],
    ["核心内容", "核心內容"],
    ["仅供", "僅供"],
    ["本次", "本次"],
    ["分析", "分析"],
    ["听清", "聽清"],
    ["转写", "轉寫"],
    ["标出", "標出"],
    ["不确定", "不確定"],
    ["片段", "片段"],
    ["真正想表达", "真正想表達"],
    ["语气", "語氣"],
    ["保留", "保留"],
    ["个人表达", "個人表達"],
    ["讲稿逻辑", "講稿邏輯"],
    ["生成", "生成"],
    ["证据", "證據"],
    ["直接听取", "直接聽取"],
    ["文字", "文字"],
    ["正在分析", "正在分析"],
    ["系统", "系統"],
    ["原始", "原始"],
    ["删除", "刪除"],
    ["音频解码", "音頻解碼"],
    ["语音转写", "語音轉寫"],
    ["整理反馈", "整理回饋"],
    ["需要你确认", "需要你確認"],
    ["意思是", "意思是"],
    ["发音或连读", "發音或連讀"],
    ["继续改稿", "繼續改稿"],
    ["替你猜", "替你猜"],
    ["系统听到", "系統聽到"],
    ["连读", "連讀"],
    ["最后", "最後"],
    ["清楚识别", "清楚識別"],
    ["重新录制", "重新錄製"],
    ["修改稿已生成", "修改稿已生成"],
    ["变成另一个人", "變成另一個人"],
    ["灰底", "灰底"],
    ["原文", "原文"],
    ["蓝字", "藍字"],
    ["逐条接受", "逐條接受"],
    ["自己的说法", "自己的說法"],
    ["为什么这样改", "為什麼這樣改"],
    ["核心观点", "核心觀點"],
    ["背景", "背景"],
    ["为什么值得听", "為什麼值得聽"],
    ["一口气", "一口氣"],
    ["长句", "長句"],
    ["连续出现", "連續出現"],
    ["信息点", "資訊點"],
    ["拆成两句", "拆成兩句"],
    ["关键词", "關鍵詞"],
    ["停留", "停留"],
    ["标准示范", "標準示範"],
    ["共修改", "共修改"],
    ["预计朗读", "預計朗讀"],
    ["生成完整报告", "生成完整報告"],
    ["练习报告", "練習報告"],
    ["听众跟上", "聽眾跟上"],
    ["思路", "思路"],
    ["下一步", "下一步"],
    ["值得做", "值得做"],
    ["最后彩排", "最後彩排"],
    ["综合表现", "綜合表現"],
    ["需要重点练习", "需要重點練習"],
    ["句式", "句式"],
    ["长句已拆分", "長句已拆分"],
    ["出现", "出現"],
    ["开头", "開頭"],
    ["缩短", "縮短"],
    ["例子", "例子"],
    ["带批注讲稿", "帶批註講稿"],
    ["错音", "錯音"],
    ["断句", "斷句"],
    ["改写", "改寫"],
    ["观察", "觀察"],
    ["明显加快", "明顯加快"],
    ["两句之间", "兩句之間"],
    ["轻微加重", "輕微加重"],
    ["下一次", "下一次"],
    ["只改", "只改"],
    ["这两件事", "這兩件事"],
    ["放慢", "放慢"],
    ["单独读", "單獨讀"],
    ["再放回句子", "再放回句子"],
    ["转折前", "轉折前"],
    ["停半秒", "停半秒"],
    ["先吸气", "先吸氣"],
    ["进入例子", "進入例子"],
    ["值得保留", "值得保留"],
    ["问题意识", "問題意識"],
    ["最后", "最後"],
    ["个人例子", "個人例子"],
    ["正式", "正式"],
    ["模板", "模板"],
    ["再练一遍", "再練一遍"],
    ["回头看", "回頭看"],
    ["进步", "進步"],
    ["更具体", "更具體"],
    ["比较", "比較"],
    ["两次录音", "兩次錄音"],
    ["可理解度", "可理解度"],
    ["总分", "總分"],
    ["最近四次练习", "最近四次練習"],
    ["本周练习", "本週練習"],
    ["整体", "整體"],
  ];

  const charMap = {
    "练": "練", "习": "習", "报": "報", "记": "記", "录": "錄",
    "缓": "緩", "这": "這", "个": "個", "让": "讓", "听": "聽",
    "声": "聲", "语": "語", "发": "發", "现": "現", "实": "實",
    "后": "後", "讲": "講", "说": "說", "过": "過", "选": "選",
    "择": "擇", "长": "長", "与": "與", "为": "為", "将": "將",
    "还": "還", "没": "沒", "会": "會", "对": "對", "应": "應",
    "该": "該", "动": "動", "错": "錯", "读": "讀", "写": "寫",
    "头": "頭", "结": "結", "论": "論", "证": "證", "据": "據",
    "检": "檢", "测": "測", "调": "調", "试": "試", "频": "頻",
    "仅": "僅", "体": "體", "达": "達", "览": "覽", "页": "頁",
    "图": "圖", "标": "標", "预": "預", "键": "鍵", "词": "詞",
    "观": "觀", "众": "眾", "从": "從", "来": "來", "进": "進",
    "产": "產", "软": "軟", "关": "關", "于": "於", "里": "裡",
    "统": "統", "显": "顯", "状": "狀", "态": "態", "总": "總",
    "级": "級", "优": "優", "数": "數", "据": "據", "标": "標",
    "准": "準", "复": "複", "盘": "盤", "检": "檢", "验": "驗",
    "么": "麼", "们": "們", "击": "擊", "带": "帶", "帮": "幫",
    "并": "並", "断": "斷", "点": "點", "钟": "鐘",
    "评": "評", "暂": "暫", "细": "細", "项": "項", "内": "內",
    "连": "連", "贯": "貫", "顿": "頓", "约": "約", "稳": "穩", "讨": "討",
  };

  const languageNames = {
    "zh-Hans": "简体中文",
    "zh-Hant": "繁體中文",
    en: "English",
  };

  const localeKey = "presentacoach-locale";
  const originalText = new WeakMap();
  const originalAttributes = new WeakMap();
  const languageSelect = document.querySelector("#language-select");
  const languageLabel = languageSelect?.closest(".language-select");
  const originalTitle = document.title;
  let currentLocale = "zh-Hans";

  function toTraditional(text) {
    let result = text;
    for (const [source, target] of phrasesHant) {
      result = result.split(source).join(target);
    }
    return [...result].map((char) => charMap[char] || char).join("");
  }

  function translatePhrase(text) {
    if (!text) return text;
    if (currentLocale === "en") {
      const key = text.trim();
      if (english[key]) return english[key];
      for (const [pattern, replacer] of englishPatternRules) {
        if (pattern.test(key)) return key.replace(pattern, (...match) => replacer(match));
      }
      return text;
    }
    if (currentLocale === "zh-Hant") return toTraditional(text);
    return text;
  }

  function translatedNodeValue(node) {
    const source = originalText.get(node) || node.nodeValue;
    const leading = source.match(/^\s*/)?.[0] || "";
    const trailing = source.match(/\s*$/)?.[0] || "";
    const body = source.trim();
    if (!body || !/[\u3400-\u9fff]/.test(body)) return source;
    if (!originalText.has(node)) originalText.set(node, source);
    return `${leading}${translatePhrase(body)}${trailing}`;
  }

  function applyTextNodes(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const parent = node.parentElement;
        if (!parent) return NodeFilter.FILTER_REJECT;
        if (parent.closest("script, style, .language-select")) {
          return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach((node) => {
      node.nodeValue = translatedNodeValue(node);
    });
  }

  function applyAttributes(root) {
    root.querySelectorAll("[placeholder], [aria-label], [title]").forEach((element) => {
      if (element.closest(".language-select")) return;
      if (!originalAttributes.has(element)) {
        originalAttributes.set(element, {
          placeholder: element.getAttribute("placeholder"),
          ariaLabel: element.getAttribute("aria-label"),
          title: element.getAttribute("title"),
        });
      }
      const original = originalAttributes.get(element);
      for (const [attribute, key] of [
        ["placeholder", "placeholder"],
        ["aria-label", "ariaLabel"],
        ["title", "title"],
      ]) {
        if (original[key]) element.setAttribute(attribute, translatePhrase(original[key]));
      }
    });
  }

  function applyLocale(locale) {
    currentLocale = locale;
    document.documentElement.lang = locale;
    document.title =
      locale === "en"
        ? "PR3COACH Speaking Coach"
        : locale === "zh-Hant"
          ? "PR3COACH 聲演教練"
          : originalTitle;

    if (languageSelect) {
      languageSelect.value = locale;
      languageLabel?.setAttribute("data-label", languageNames[locale]);
    }

    applyTextNodes(document.body);
    applyAttributes(document.body);
    document.dispatchEvent(
      new CustomEvent("presentacoach:localechange", { detail: { locale } }),
    );
  }

  function setLocale(locale, persist = true) {
    if (!languageNames[locale]) return;
    if (persist) {
      try {
        localStorage.setItem(localeKey, locale);
      } catch {
        // Storage can be disabled in strict privacy modes.
      }
    }
    applyLocale(locale);
  }

  languageSelect?.addEventListener("change", () => {
    setLocale(languageSelect.value);
  });

  let initialLocale = "zh-Hans";
  try {
    initialLocale = localStorage.getItem(localeKey) || initialLocale;
  } catch {
    // Keep Simplified Chinese by default.
  }
  if (!languageNames[initialLocale]) initialLocale = "zh-Hans";

  window.PresentaCoachI18n = {
    get locale() {
      return currentLocale;
    },
    setLocale,
    t: translatePhrase,
    refresh: () => applyLocale(currentLocale),
  };

  applyLocale(initialLocale);

  const observer = new MutationObserver((records) => {
    for (const record of records) {
      for (const node of record.addedNodes) {
        if (node.nodeType === Node.TEXT_NODE) {
          const parent = node.parentElement;
          if (parent && !parent.closest("script, style, .language-select")) {
            node.nodeValue = translatedNodeValue(node);
          }
          continue;
        }
        if (node.nodeType === Node.ELEMENT_NODE) {
          applyTextNodes(node);
          applyAttributes(node);
        }
      }
    }
  });
  observer.observe(document.body, { childList: true, subtree: true });
})();
