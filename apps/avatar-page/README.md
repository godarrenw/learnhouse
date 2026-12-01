# 数字人页面（虚拟助教）

课程内容页里嵌的那个会说话的卡通助教，就是这个目录构建出来的**单文件静态页**。
后台「内容工具 → 虚拟助教」可先试听再追加。组织未填写 `avatar_page_url` 时，
该面板默认使用站内 `/api/v1/ext/avatar/player`，手填的外部地址仍可使用。

## 它怎么工作

```
老师在「内容工具 → 虚拟助教」写讲稿
  → 后端 apps/api/src/services/ext/content_tools/avatar.py 断句、压缩进链接的 # 后面
  → 链接作为 iframe 追加到内容页
  → 学生打开：本页面读 #，逐句请求云端 TTS 朗读，同时驱动口型和字幕
```

- **口型**：播放器从云端音频提取响度和擦音信息，按实际播放进度调节嘴部开合。无法分析音频时，按讲稿节奏驱动口型。
- **声音**：Edge TTS 代理（`POST {url}/v1/audio/speech`，`Authorization: Bearer <key>`），
  默认音色 `zh-CN-YunxiNeural`（云希·成人男声）。地址、key、音色在模板里的 `TTS_DEFAULTS`。
  讲稿 payload 带 `tts` 字段时逐项覆盖。站内播放器的 CSP 只允许连接默认 Edge TTS 代理，改代理时需要同步更新 CSP。
- **兜底**：云端失败 → 浏览器自带 `speechSynthesis` → 无声字幕模式。
- **key 是公开的**：它在页面源码里，谁都看得到，只能放临时 key。

## 文件

| 文件 | 作用 |
| --- | --- |
| `avatar.template.html` | 页面源码，**改功能改这里**。图片位置是 `__IMG_CLOSED__` / `__IMG_OPEN__` 占位符 |
| `avatar_closed.png` / `avatar_open.png` | 闭嘴、张嘴两帧头像，必须是同一张底图只改嘴 |
| `build_avatar.py` | 把图片缩小、转 WebP、内联进模板，生成随源码提交的 `avatar.html` |
| `check_page.py` | 无头浏览器本地走一遍播放、暂停、降级 |
| `publish.sh` | 构建并覆盖发布到博客 |

## 改完之后

```bash
python3 apps/avatar-page/build_avatar.py      # 生成 avatar.html
python3 apps/avatar-page/check_page.py        # 本地检查，需要 playwright
```

站内更新随 API 部署。旧课程内容保留原有的播放器地址，组织仍使用外部托管时，
用 `publish.sh` 更新对应的博客副本。`#j=` 和 `#s=` 讲稿格式继续兼容。

## 集成站内托管

1. 在 API 的 `v1_router` 上以 `/ext` 为前缀单独挂载 `avatar_host.router`。
   学生 iframe 用 `GET /api/v1/ext/avatar/player` 访问，浏览器导航不会附带前端 API
   调用设置的 Bearer token。该 GET 可匿名访问，`POST /api/v1/ext/avatar/preview` 自带教师权限检查。
   现有 `SUBMODULES` 共用登录依赖，播放器需要从这组依赖之外挂载。
2. 让课程页面所在的域名转发此 GET 到 API，教师预览和学生页面都要与播放器同源。
   经过 Next.js 或其他代理时，需要让此精确路径透传播放器自己的 CSP 和
   `X-Frame-Options: SAMEORIGIN`，避开全局 `frame-ancestors 'none'` 和 `DENY`。
   本地前后端分端口时同样通过 Web 端口代理。
3. 本地 API 会从仓库的 `apps/avatar-page/avatar.html` 读取。API Docker 构建上下文
   若只有 `apps/api`，需要在镜像构建或部署时额外把产物放到
   `/app/avatar-page/avatar.html`。缺少产物时播放器接口返回 503。

## 注意

- Safari 要求播放发生在点击里：`start()` 里同步播一段静音 wav 解锁 `<audio>`，别在它前面加 `await`。
- iPhone Safari 和微信没有自动化测试，改了播放逻辑要真机听一遍。
- 换了头像要重新对准眼皮位置（CSS 里的 `.lid` / `.lidL` / `.lidR`，都是百分比）。
