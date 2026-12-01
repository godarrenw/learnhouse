# 语音讲解助教：让嘴跟着声音动（调研 + 原型）

2026-09-21 · 对应需求：师弟提的"至少有一张脸、口型跟着说话在动"

## 结论

**推荐路线 1 的一个变体：用云端 TTS 音频的真实响度驱动嘴型，不走实时 AnalyserNode。** 原型已经做出来并在 Chromium 上跑通，改动只在现有单文件页面里。

它比现有版本进了一步。现在的嘴是按 105ms 随机节拍开合的，和声音没有关系：停顿时嘴照样在动，说话时也可能刚好闭着。原型让嘴按声音逐帧开合，停顿处闭嘴，口型也不止开/闭两档，而是连续变化。

选它有四个理由：

- **零后端，零新依赖。** 页面只多了约 9KB（43.8KB → 52.7KB），不用新素材，也不用新服务。
- **对 iPhone 风险最小。** 这是它和"教科书做法"最大的区别。TTS 音频本来就是 `fetch` 回来的 blob，原型把它离线 decode 一遍，每 10ms 算一个响度值；**播放仍然交给原来的 `<audio>`，音频不经过 WebAudio 图**。iOS 上已知的 WebAudio 静音 bug 发生在音频接进 `createMediaElementSource` 的时候（见下方路线 1 的出处），这里碰不到。万一 decode 失败，嘴型退回按字数估的节奏，声音不受影响。
- **降级有着落。** 本机 `speechSynthesis` 拿不到音频，就按"一个汉字≈一个音节、标点闭嘴"生成口型序列；浏览器给 `boundary` 事件时用它重新对齐。无声字幕模式用同一套。
- **上线路径短。** 把模板差异合进 `avatar.template.html` 再发布一次，已经发出去的链接会自动用上新版，讲稿不用重做。

原型做不到的：它**不是按音素对口型**，"啊"和"呜"的嘴形差别出不来。它只做到开合幅度跟着声音走，擦音（s/sh/x）时嘴角略横拉、开口变小。对外口径继续叫"语音讲解助教"，不要宣传成"AI 数字人"。

如果老师以后想要**老师本人的脸、真的在说话**，现实路线是路线 5（阿里百炼按秒计费的照片 + 音频生成视频），不是自己搭 GPU。前提是老师书面单独同意，视频上标"AI 生成"。详见下文。

---

## 原型

路径：`/Volumes/D/code/learnhouse/apps/avatar-page/prototypes/lipsync/`

| 文件 | 作用 |
| --- | --- |
| `avatar.lipsync.template.html` | 从正式模板复制后修改，改动都标了 `[lipsync]`。正式模板没动 |
| `build.py` | 复用正式 `build_avatar.py` 的图片内联，生成单文件 `avatar.lipsync.html` |
| `capture.py` | 无头 Chromium 真实播放云端 TTS，截帧、录屏、导出驱动曲线，并测坏 key 降级 |
| `mux.py` | 给无声录屏配音轨，画"包络 vs 嘴"对照图 |

### 本地打开

```bash
cd /Volumes/D/code/learnhouse
python3 apps/avatar-page/prototypes/lipsync/build.py
```

构建出来的页面需要讲稿 hash 才会显示内容。最省事的办法是用下面这条命令生成一条带示例讲稿的链接，再把它粘进 Chrome 或 Safari 的地址栏打开：

```bash
python3 -c "
import importlib.util,os
s=importlib.util.spec_from_file_location('a','apps/api/src/services/ext/content_tools/avatar.py');A=importlib.util.module_from_spec(s);s.loader.exec_module(A)
d={'title':'分数测试','lines':A.split_script('同学们好，今天我们来认识分数。\n\n把一个蛋糕平均分成四份，每一份就是四分之一。')}
print('file://'+os.path.abspath('apps/avatar-page/prototypes/lipsync/avatar.lipsync.html')+'#'+A.encode_payload(d))"
```

打开后点「开始讲解」。在控制台输入 `__avatar.lipsrc`，可以看到嘴当前由什么驱动：`audio` 是音频包络，`text` 是文字节奏，`random` 是包络还没算完的头几十毫秒。

重新取证：

```bash
CHROMIUM_PATH=~/Library/Caches/ms-playwright/chromium-1194/chrome-mac/Chromium.app/Contents/MacOS/Chromium \
  python3 apps/avatar-page/prototypes/lipsync/capture.py
python3 apps/avatar-page/prototypes/lipsync/mux.py
```

`CHROMIUM_PATH` 是因为本机 Python playwright 包要的浏览器版本（1223）和缓存里的（1194）对不上。重装浏览器就不用指定。

### 怎么实现的

1. **一张张嘴图变出连续口型。** 两帧图只有嘴不同（像素差集中在 512 图的 x226–286、y242–280）。原型从张嘴帧裁出嘴那一块做成贴片，边缘羽化后叠在闭嘴帧上。张嘴度小时贴片淡入并纵向压扁，看起来像双唇微启；张嘴度大时完整张开；擦音时略压扁、横拉。贴片直接复用张嘴帧的 data URI，页面不会因此变大。
2. **音频包络。** 流程是 `fetch` 拿到 blob → `OfflineAudioContext.decodeAudioData`（兼容老 Safari 的回调写法）→ 每 10ms 算一次响度（dB）和过零率。响度低于本句峰值 30dB 就算闭嘴。连续说话时响度一直不低，嘴会一直张着，所以再减去 250ms 的慢均值，把音节起伏放大出来。张嘴快、闭嘴慢。嘴形比声音提前 40ms。
3. **对齐。** 每一帧动画读 `audio.currentTime`，查包络表。暂停、跳句、换语速都自然跟上，不会漂。
4. **文字节奏兜底。** 按字切音节，每个字的开口度由字的编码哈希决定，所以同一个字每次口型一样。逗号短停，句号长停。

### 取证结果（Chromium 无头，真实云端 TTS，2026-09-21）

所有截图都在 `prototypes/lipsync/shots/` 下。

- **头像连续 12 帧：** `contact_sheet.png`。**嘴部放大：** `mouth_zoom.png`。能看到从闭合、微启到大开的多档口型，贴片边缘没有接缝。文件名和标签里的 mouth 值是截图前一刻读的，截图本身有几十毫秒延迟，所以数值和画面会差一点。
- **同一时钟下的驱动曲线：** `envelope_vs_mouth.png`。第一句"同学们好，今天我们来认识分数。"里，嘴随音频包络起伏，逗号停顿处（约 1.1–1.4 秒）完全闭合。这是嘴"跟着声音"最直接的证据。
- **录屏：** `run_with_audio.mp4`（20 秒，带声音）。Playwright 录不到声音，音轨是 `mux.py` 按记录的每句开播时刻拼上的，**音画对齐误差约 ±0.1–0.2 秒**，只供直观感受，不能当同步精度证据。无声原片是 `run.webm`。
- **量化结果（`trace.json`）：**
  - 云端模式下 853 个动画帧由音频驱动，张嘴度最大 0.95。
  - 其中 214 帧闭嘴，对应句内和句间停顿。
  - 坏 key 时降级到本机语音，嘴由文字节奏驱动，张嘴度在 0.01–0.84 之间变化。
- **回归检查：** 原有的 `check_page.py` 9 项检查对原型全部通过，连跑两次都通过。检查项包括播放、自动推进、暂停后不诈尸、整篇念完、坏 key 降级。
  - 第一次跑时有一项超时：「整篇念完」没等到。复现和重跑都正常，判断是 TTS 网络抖动。同一时间段正式版也全部通过。

### 已知不足

- **iPhone Safari 和微信没测过**。本机只有 Chromium，没有 WebKit。原理上避开了 iOS 的 WebAudio 坑，但 `decodeAudioData` 能不能解 Edge TTS 的 MP3，要真机确认。确认办法是在控制台看 `__avatar.lipsrc` 是不是 `audio`。
- 句子中段起伏偏平：一长串音节时，嘴在 0.4–0.6 之间小幅波动，不够"一字一开"。可以调慢均值窗口和放大系数。
- 嘴压扁时，下唇下方会隐约透出闭嘴帧的阴影线（`mouth_zoom.png` 第 2、6 帧）。在贴片底下垫一块肤色可以修掉。
- 头像换成别的图时，贴片坐标要重新量，和眼皮 `.lid` 一样。

---

## 五条路线对比

资料由调研子代理查证，出处附在各条后面。标"不确定"的是没查到权威来源的。

### 1. 纯前端，按音频振幅驱动（推荐，已做原型）

- **效果：** 开合幅度和停顿准确，没有音素口型。卡通头像上观感明显好于随机开合。
- **手机：**
  - 教科书做法是 `createMediaElementSource` 接 `AnalyserNode`，在 iOS 上有实锤的坑：跨域又没有 CORS 头的音频会被整段静音（https://github.com/turulsen/dg/issues/39 ）；iOS 17 有回归 bug（https://developer.apple.com/forums/thread/740276 ）；AudioContext 必须在点击里 resume。
  - 原型避开了这些：音频是同源 blob，只做离线 decode，播放不经过 WebAudio。
  - Safari 从 6 起就支持 decodeAudioData 的回调写法（MDN 兼容数据 https://github.com/mdn/browser-compat-data/blob/main/api/BaseAudioContext.json ）。Edge TTS 的 MP3 能否在 iOS 上解码成功：不确定，要真机测。
- **speechSynthesis 降级时拿不到音频。** 原型用文字节奏兜底。iOS 中文语音会不会触发 `onboundary`：不确定，MDN 标的是按桌面 Safari 推定（https://github.com/mdn/browser-compat-data/blob/main/api/SpeechSynthesisUtterance.json ）。微信 WKWebView 里 speechSynthesis 能不能出声：不确定。
- **工作量：** 原型已完成。合入加真机验证约半天。
- **成本：** 0。
- **风险：** 低。最坏情况是嘴型退回文字节奏，声音不受影响。

### 2. 纯前端，按文本或拼音生成口型序列（viseme）

- **效果：** 理论上能分出开口、圆唇、扁唇。但要和音频时间对齐，得有每个字的时间戳。
  - Edge TTS 协议能返回 WordBoundary（词级 offset 和时长），**不返回 viseme**（https://github.com/rany2/edge-tts/blob/master/src/edge_tts/communicate.py ）。我们的代理目前只回 MP3，要改代理才能把这些时间戳一起返回。
  - 真正带 viseme 的是 Azure 付费 Speech SDK。它支持 zh-CN 的 viseme ID 和 blend shapes（https://github.com/MicrosoftDocs/azure-ai-docs/blob/main/articles/ai-services/speech-service/includes/language-support/viseme.md ），但等于换一个付费 TTS 供应商。viseme 是否另计费：不确定。
- **拼音字典：** 页面里要内置汉字→拼音字典，体积会明显超过现在 400KB 的预算吗？不确定，没实测具体库的大小。
- **成熟项目：** 没找到成熟的中文拼音→viseme 的 JS 项目。
- **手机：** 纯计算，兼容性好。
- **工作量：** 2–4 天，另加改代理。
- **成本：** 用 Edge 是 0；用 Azure 按字符计费。
- **风险：** 中。只有两帧素材时，多出来的口型类别需要画更多嘴形，否则白算。**原型已经用了文字节奏作为 speechSynthesis 的兜底**，这条路线的一部分等于已经在里面。

### 3. 浏览器 3D / 2D 虚拟形象库

- **TalkingHead**（MIT，https://github.com/met4citizen/TalkingHead ）
  - 基于 three.js，需要带 ARKit 和 Oculus viseme blendshape 的 GLB 模型。
  - 主模块未压缩约 219KB，three.js 另算。
  - **内置口型只有 en/de/fr/fi/lt，没有中文**。中文要走 Azure viseme，或自己写语言模块。
  - 模型常用来源 Ready Player Me 已在 2026-01-31 关停 API（https://avatarsdk.com/blog/2026/01/15/switch-from-ready-player-me-to-avatar-sdk-fast-familiar-production-ready/ ）。
  - 手机上 WebGL 的性能：不确定。放在 iframe 里、学生用中低端安卓时，发热和卡顿是现实风险（推断）。
- **Live2D Cubism Web SDK**
  - 年销售额低于 1000 万日元的小规模主体免签发布许可（https://www.live2d.com/en/sdk/license/ ）。教育机构可申请免费使用编辑器（https://student.live2d.com/en/education-aid-program/ ）。
  - 常用的 `pixi-live2d-display` 最后更新在 2024-08。
  - **瓶颈是模型**：得有人按 Live2D 规范拆图、绑骨。外包价格：不确定。
- **wawa-lipsync / wLipSync**（MIT）：从音频频谱实时出 viseme，但依赖实时 WebAudio，又会碰上路线 1 说的 iOS 坑。
- **效果：** 最好，眨眼、转头、表情都有。
- **工作量：** 1–2 周起，加上模型制作。
- **风险：** 中高。包体积大，手机性能和中文口型都要自己补。

### 4. 离线 GPU：老师照片 + 配音 → 说话视频 → 传 B 站嵌入

候选模型（许可、显存、速度都摘自各项目 README，不是我们实测的）：

| 模型 | 许可 | 输入 | 显存 / 速度 |
| --- | --- | --- | --- |
| EchoMimic v2 / v3 | Apache-2.0 | 单张照片 + 音频，支持中文 | v2：A100 上 120 帧约 50 秒；v3 标称 12GB 可跑 |
| JoyVASA | 见仓库 | 单张照片 + 音频，用中文数据训练 | 8GB 笔记本卡测过 |
| FantasyTalking | Apache-2.0 | 单张照片 + 音频 | A100 上 512²、81 帧：40GB 时 15.5s/it，最低 5GB 时 42.6s/it |
| InfiniteTalk / MultiTalk | Apache-2.0 | 基于 Wan2.1-14B，长视频 | 有低显存模式 |
| SadTalker | Apache-2.0 | 单张照片 | 2023 年水平，已停更 |
| Sonic | **CC BY-NC-SA，非商用** | — | — |
| MuseTalk 1.5 / LatentSync | MIT / Apache-2.0 | **要输入视频**，只改嘴 | LatentSync 1.5 需 8GB，1.6 需 18GB |

出处：https://github.com/antgroup/echomimic_v3 、https://github.com/jdh-algo/JoyVASA 、https://github.com/Fantasy-AMAP/fantasy-talking 、https://github.com/MeiGen-AI/InfiniteTalk 、https://github.com/OpenTalker/SadTalker 、https://github.com/jixiaozhong/Sonic 、https://github.com/TMElyralab/MuseTalk 、https://github.com/bytedance/LatentSync

- **效果：** 真人脸，观感最好。上半身和手基本不动，长视频偶尔有面部抖动或失真（常见现象，没有针对我们场景实测）。
- **耗时：** 按 EchoMimic v2 的 README 数字粗推，约为视频时长的 10 倍。一章 10 分钟的讲解，大约需要 A100 跑 1–2 小时。**这是推算，不是实测。**
- **每章成本：** 实验室 GPU 空闲时电费级别。主要成本是人：配环境、逐段生成、挑废片、剪辑上传，估计每章半天。改一句讲稿就得重新生成那一段。
- **B 站嵌入：**
  - 未登录默认 360P。`high_quality=1` 参数有人说有效，也有人说 2022 年后失效，不确定。
  - iOS 和微信里 iframe 的自动播放、广告、登录弹窗：不确定。
  - 校园网访问 B 站一般没问题，但没核实学校网络策略。
- **与现有页面的关系：** 字幕高亮、逐句跳转这些现有交互会丢掉，变成普通视频。
- **肖像授权：** 同路线 5 的合规要求。
- **风险：** 中。实验室 GPU 不保证能用；这件事不能成为每章的常态流程。

### 5. 国内商用数字人 API

"照片 + 音频 → 视频"的按秒计费接口：

| 服务 | 价格 | 免费额度 | 10 分钟一章约 | 出处 |
| --- | --- | --- | --- | --- |
| 阿里百炼 灵动人像 liveportrait | 0.02 元/秒 | 1800 秒 | 12 元 | https://help.aliyun.com/zh/model-studio/model-pricing |
| 阿里百炼 悦动人像 emo-v1 | 1:1 画幅 0.08 元/秒 | 1800 秒 | 48 元 | 同上 |
| 阿里百炼 万相 wan2.2-s2v | 480P 0.5 元/秒 | 100 秒 | 300 元 | 同上 |
| 火山 OmniHuman 1.5 | 1 元/秒；单段音频须短于 60 秒 | 不确定 | 600 元，要切段 | https://www.volcengine.com/docs/85621/1834143 |
| 腾讯混元 人像驱动 | 720p 1 积分/秒，后付费 1.2 元/积分；单段 2–60 秒；默认自带"AI 生成"标识 | — | 约 720 元 | https://cloud.tencent.com/document/product/1616/118994 |
| 百度曦灵 照片数字人 | 45 元/10 分钟时长包 | — | 45 元 | https://xiling.cloud.baidu.com/doc/AI_DH/s/Vlysgbz88 |

- 阿里百炼的三个接口另收检测费 0.004 元/张，免费 200 张，免费额度在开通后 90 天内有效。
- 10 分钟一章的费用按上表单价 × 600 秒计算，没有实际下单。
- 讯飞按并发年费（1 路约 2.8 万元/年，出处是非官方站点）。硅基智能和商汤如影只查到 SaaS 会员价，API 价格不确定。这三家都不适合"偶尔生成几段"的用法。
- **合规（适用于路线 4 和 5）：**
  - 《互联网信息服务深度合成管理规定》第 14 条：编辑人脸或人声，要取得本人**单独同意**。第 17 条：须显著标识（https://www.cac.gov.cn/2022-12/11/c_1672221949354811.htm ）。
  - 《人工智能生成合成内容标识办法》（2025-09-01 施行）：视频**起始画面和播放区域周边**加显著标识，文件元数据加隐式标识（https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm ）。
  - 民法典第 1019 条：未经同意不得用信息技术伪造他人肖像。
  - 落到操作上：老师签一份书面同意，写明用途和范围；视频开头和播放器旁写"AI 生成"。课程网站作为发布方具体承担哪些义务：不确定，建议问学校。
- **工作量：** 调接口约 1 天，另要把生成视频接进页面或传 B 站。
- **风险：** 费用低，但要实名开通云账号，并处理合规。讲稿改动就要重新生成。

### 汇总

| | 效果 | 手机兼容 | 工作量 | 成本 | 风险 |
| --- | --- | --- | --- | --- | --- |
| 1 音频振幅（原型） | 开合对得上 | 好，待真机确认 | 已完成 | 0 | 低 |
| 2 文本 / 拼音 viseme | 理论更细，素材跟不上 | 好 | 2–4 天 + 改代理 | 0 / Azure 计费 | 中 |
| 3 3D / Live2D 库 | 最好（卡通） | 性能存疑 | 1–2 周 + 建模 | 建模费 | 中高 |
| 4 自建 GPU 生成视频 | 真人脸 | 取决于视频托管 | 每章约半天 | GPU 空闲时近 0 | 中 |
| 5 商用 API | 真人脸 | 取决于视频托管 | 1 天 + 每章操作 | 12–720 元/章 | 低（费用），中（合规） |

---

## 上线还差什么（路线 1）

1. **真机验证。** 用 iPhone Safari 和微信各打开一次原型，确认有声音、嘴在动，且 `__avatar.lipsrc === "audio"`。手机上看控制台不方便，可以临时把 `lipsrc` 显示在状态栏里。
2. **合入正式模板。** 把 `[lipsync]` 标注的改动搬进 `avatar.template.html`。
3. **加口型断言。** 在 `check_page.py` 里加一项：云端模式下口型来源是 `audio`，停顿时嘴闭合。
4. **两处小修。** 调节奏参数，让句中起伏更明显；在贴片底下垫肤色，去掉阴影残影。
5. **发布。** 跑 `publish.sh` 覆盖发布（这次没有运行），已发出的链接自动生效。
6. **换头像时注意。** 以后换成老师照片风格的头像，要重新量嘴部贴片坐标（CSS `.mouth`），和眼皮一样。用老师本人的形象，要先征得同意。
