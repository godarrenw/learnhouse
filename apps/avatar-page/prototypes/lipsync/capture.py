# -*- coding: utf-8 -*-
"""口型原型的取证脚本：无头 Chromium 真实播放云端 TTS，截帧、录屏、导出驱动曲线。

    python3 apps/avatar-page/prototypes/lipsync/build.py
    python3 apps/avatar-page/prototypes/lipsync/capture.py

产物都在 shots/ 下：
  frames/*.png        讲解中连续截的头像帧（文件名带当时的张嘴度）
  contact_sheet.png   上面那些帧拼成一张
  trace.json          每个动画帧的驱动记录 + 第一句的音频包络 + 各句开始播放的时刻
  run.webm            录屏（Playwright 录不到声音，声音由 mux.py 另外拼）
需要本机能连上 TTS 代理；只测 Chromium（本机没装 WebKit，iOS 行为要真机验证）。
"""
import importlib.util
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
AVATAR_PY = os.path.join(ROOT, "..", "api", "src", "services", "ext", "content_tools", "avatar.py")
PAGE = os.path.join(HERE, "avatar.lipsync.html")
SHOTS = os.path.join(HERE, "shots")

spec = importlib.util.spec_from_file_location("avatar", AVATAR_PY)
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

MD = ("同学们好，今天我们来认识分数。\n\n"
      "把一个蛋糕平均分成四份，每一份就是四分之一。\n\n"
      "下课前我们做一个小练习。")

# 记录每句真正开始出声的时刻（墙钟毫秒），给 mux.py 对齐音轨用
HOOK = """
(function(){
  // 页面的 <audio> 没挂进 DOM，事件冒泡不到 document，所以直接在 play() 上挂监听
  window.__plays = [];
  var orig = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function(){
    var a = this;
    if (!a.__hooked){
      a.__hooked = true;
      a.addEventListener('playing', function(){
        if (!a.src || a.src.indexOf('blob:') !== 0) return;
        if (a.duration && a.duration < 0.2) return;   // 解锁用的静音 wav
        window.__plays.push({wall: Date.now(), line: window.__avatar ? window.__avatar.index : -1});
      });
    }
    return orig.apply(this, arguments);
  };
})();
"""


def url(tts=None):
    data = {"title": "分数测试", "lines": A.split_script(MD)}
    if tts:
        data["tts"] = tts
    return "file://" + PAGE + "#" + A.encode_payload(data)


def main():
    if not os.path.exists(PAGE):
        print("先跑 build.py")
        return 2
    shutil.rmtree(SHOTS, ignore_errors=True)
    os.makedirs(os.path.join(SHOTS, "frames"))
    from playwright.sync_api import sync_playwright
    result = {}
    with sync_playwright() as pw:
        exe = os.environ.get("CHROMIUM_PATH")   # 本机 playwright 包和缓存的浏览器版本不一致时手动指定
        kw = {"executable_path": exe} if exe else {}
        browser = pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"], **kw)
        ctx = browser.new_context(viewport={"width": 390, "height": 760}, device_scale_factor=2,
                                  record_video_dir=os.path.join(SHOTS, "_video"),
                                  record_video_size={"width": 390, "height": 760})
        ctx.add_init_script(HOOK)
        video_t0 = time.time() * 1000
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url())
        page.wait_for_selector("#main:not([hidden])")
        time.sleep(0.8)
        page.click("#play")
        page.wait_for_function("window.__avatar.audioPlaying && window.__avatar.hasEnv", timeout=20000)
        time.sleep(0.25)
        face = page.locator("#face")
        frames = []
        for i in range(12):
            m = page.evaluate("window.__avatar.mouth")
            p = os.path.join(SHOTS, "frames", "f%02d_mouth%.2f.png" % (i, m))
            face.screenshot(path=p)
            frames.append((p, m))
            time.sleep(0.07)
        env0 = page.evaluate("window.__avatar.envelope()")
        page.wait_for_function("window.__avatar.state === 'done'", timeout=60000)
        time.sleep(0.8)
        trace = page.evaluate("window.__avatar.trace()")
        plays = page.evaluate("window.__plays")
        lines = page.evaluate("window.__avatar.lines")
        srcs = sorted(set(t["src"] for t in trace))
        audio_frames = [t for t in trace if t["src"] == "audio"]
        result["remote"] = {
            "lipsrc_seen": srcs,
            "audio_driven_frames": len(audio_frames),
            "mouth_max": max(t["mouth"] for t in audio_frames) if audio_frames else None,
            "mouth_closed_frames_while_speaking": sum(1 for t in audio_frames if t["mouth"] < 0.05),
            "errors": errors[:3],
        }
        ctx.close()   # 关掉才会把录屏写完
        vids = [f for f in os.listdir(os.path.join(SHOTS, "_video")) if f.endswith(".webm")]
        if vids:
            shutil.move(os.path.join(SHOTS, "_video", vids[0]), os.path.join(SHOTS, "run.webm"))
        shutil.rmtree(os.path.join(SHOTS, "_video"), ignore_errors=True)

        # 降级：坏 key -> 云端失败 -> 本机语音或无声模式，口型改由文字节奏驱动
        ctx2 = browser.new_context(viewport={"width": 390, "height": 760})
        page2 = ctx2.new_page()
        page2.goto(url({"key": "wrong-key"}))
        page2.wait_for_selector("#main:not([hidden])")
        page2.click("#play")
        page2.wait_for_function("window.__avatar.engine !== 'remote'", timeout=15000)
        time.sleep(0.6)
        ms = []
        for _ in range(20):
            ms.append(page2.evaluate("[window.__avatar.mouth, window.__avatar.lipsrc]"))
            time.sleep(0.05)
        result["fallback"] = {
            "engine": page2.evaluate("window.__avatar.engine"),
            "lipsrc": sorted(set(s for _, s in ms)),
            "mouth_min": min(m for m, _ in ms), "mouth_max": max(m for m, _ in ms),
        }
        page2.screenshot(path=os.path.join(SHOTS, "fallback_page.png"))
        ctx2.close()
        browser.close()

    json.dump({"video_t0_wall": video_t0, "plays": plays, "lines": lines,
               "envelope_line0": env0, "trace": trace, "result": result},
              open(os.path.join(SHOTS, "trace.json"), "w"), ensure_ascii=False)

    from PIL import Image, ImageDraw
    ims = [Image.open(p).convert("RGB") for p, _ in frames]
    w, h = ims[0].size
    cols = 6
    sheet = Image.new("RGB", (cols * w, 2 * (h + 28)), "white")
    d = ImageDraw.Draw(sheet)
    for i, (im, (_, m)) in enumerate(zip(ims, frames)):
        x, y = (i % cols) * w, (i // cols) * (h + 28)
        sheet.paste(im, (x, y))
        d.text((x + 8, y + h + 6), "#%d  mouth=%.2f" % (i, m), fill="black")
    sheet.save(os.path.join(SHOTS, "contact_sheet.png"))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
