# -*- coding: utf-8 -*-
"""构建口型原型页：和正式页同一套图片内联规则，只是模板换成本目录的。

    python3 apps/avatar-page/prototypes/lipsync/build.py

输出 `avatar.lipsync.html`（单文件，不入库）。不会碰正式模板，也不会发布任何东西。
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
spec = importlib.util.spec_from_file_location("build_avatar", os.path.join(ROOT, "build_avatar.py"))
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

TEMPLATE = os.path.join(HERE, "avatar.lipsync.template.html")
OUT = os.path.join(HERE, "avatar.lipsync.html")


def main():
    html = open(TEMPLATE, encoding="utf-8").read()
    for key, name in (("__IMG_CLOSED__", "avatar_closed.png"), ("__IMG_OPEN__", "avatar_open.png")):
        uri, n, fmt = B.encode(os.path.join(ROOT, name))
        html = html.replace(key, uri)
        print(f"  {name} -> {fmt} {n} 字节")
    if "__IMG_" in html:
        raise RuntimeError("模板里还有没替换掉的图片占位符")
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"  写出 {OUT}  {os.path.getsize(OUT)} 字节")
    return 0


if __name__ == "__main__":
    sys.exit(main())
