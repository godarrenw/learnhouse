# -*- coding: utf-8 -*-
"""给 capture.py 的无声录屏配上声音，并画一张"音频包络 vs 嘴"的对照图。

    python3 apps/avatar-page/prototypes/lipsync/mux.py

做法：按 trace.json 里的句子重新向 TTS 要同样的音频（同音色、同语速、同文本），
按每句开始出声的墙钟时刻放进音轨，再和 run.webm 合成 run_with_audio.mp4。
对齐误差来自"录屏起点"只能在 Python 侧近似记录，大约在 ±0.1~0.2 秒内，
所以这个视频只用来直观感受；严格的同步证据看 envelope_vs_mouth.png（同一时钟下采的）。
"""
import json
import os
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "shots")
TTS = {"url": "https://my-edge-tts-proxy.zhuyizhang0.workers.dev", "key": "samipaadmin",
       "voice": "zh-CN-XiaoshuangNeural"}


def fetch(text, path):
    req = urllib.request.Request(
        TTS["url"] + "/v1/audio/speech", method="POST",
        data=json.dumps({"input": text, "voice": TTS["voice"], "speed": 1}).encode(),
        headers={"Authorization": "Bearer " + TTS["key"], "Content-Type": "application/json",
                 "User-Agent": "Mozilla/5.0"})  # Cloudflare 会拦 Python 默认 UA（403）
    with urllib.request.urlopen(req, timeout=30) as r, open(path, "wb") as f:
        f.write(r.read())


def plot(d):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    env = d["envelope_line0"]
    tr = [t for t in d["trace"] if t["src"] == "audio" and t["line"] == 0 and t["at"] >= 0]
    fig, ax = plt.subplots(figsize=(7, 2.6), dpi=150)
    ts = [i / env["fps"] for i in range(len(env["open"]))]
    ax.fill_between(ts, env["open"], color="#9cc9ad", alpha=.6, label="audio envelope (offline, per 10 ms)")
    ax.plot([t["at"] for t in tr], [t["mouth"] for t in tr], color="#007A3D", lw=1.4,
            label="mouth opening actually rendered (per rAF)")
    ax.set_xlabel("audio time of sentence 1 (s)")
    ax.set_ylabel("openness 0-1")
    ax.set_ylim(0, 1.05)
    ax.legend(loc="upper right", fontsize=7, frameon=False)
    ax.set_title("Sentence 1: mouth follows audio envelope; closes at the comma pause", fontsize=9)
    fig.tight_layout()
    out = os.path.join(SHOTS, "envelope_vs_mouth.png")
    fig.savefig(out)
    print("  写出", out)


def main():
    d = json.load(open(os.path.join(SHOTS, "trace.json"), encoding="utf-8"))
    plot(d)
    t0 = d["video_t0_wall"]
    # 每句只取第一次 playing（暂停恢复会重复触发）
    starts = {}
    for p in d["plays"]:
        starts.setdefault(p["line"], p["wall"])
    inputs, filters = [], []
    for k, (line, wall) in enumerate(sorted(starts.items())):
        clip = os.path.join(SHOTS, "_clip%d.mp3" % line)
        fetch(d["lines"][line], clip)
        inputs += ["-i", clip]
        delay = max(0, int(wall - t0))
        filters.append("[%d:a]adelay=%d|%d[a%d]" % (k + 1, delay, delay, k))
    mix = "".join("[a%d]" % k for k in range(len(filters)))
    fc = ";".join(filters) + ";%samix=inputs=%d:normalize=0[aout]" % (mix, len(filters))
    out = os.path.join(SHOTS, "run_with_audio.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(SHOTS, "run.webm")] + inputs + [
        "-filter_complex", fc, "-map", "0:v", "-map", "[aout]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out]
    subprocess.run(cmd, check=True)
    for f in os.listdir(SHOTS):
        if f.startswith("_clip"):
            os.remove(os.path.join(SHOTS, f))
    print("  写出", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
