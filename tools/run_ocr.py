# -*- coding: utf-8 -*-
"""跑一次教材 OCR 作业并轮流询进度。

用法：
    python tools/run_ocr.py c-xjp59n            # 整本
    python tools/run_ocr.py c-xjp59n 1-45       # 只跑 1~45 页
"""
import sys
import time

import httpx

from _auth_token import teacher_token

API = "http://127.0.0.1:8000/api/v1"
COURSE = sys.argv[1] if len(sys.argv) > 1 else "c-xjp59n"
PAGES = sys.argv[2] if len(sys.argv) > 2 else ""


def main():
    t = teacher_token(24)
    h = {"Authorization": "Bearer " + t}
    c = httpx.Client(timeout=60, trust_env=False)

    params = {"pages": PAGES} if PAGES else {}
    r = c.post(f"{API}/material/{COURSE}/ocr/start", params=params, headers=h)
    print("start", r.status_code, r.json().get("msg") or r.text[:200])
    if r.status_code != 200:
        return

    t0 = time.time()
    last = ""
    while True:
        time.sleep(5)
        st = c.get(f"{API}/material/{COURSE}/ocr/status", headers=h).json()
        msg = f'{st.get("percent")}%  {st.get("msg")}'
        if msg != last:
            print(f'  [{int(time.time() - t0)}s] {msg}')
            last = msg
        if st.get("status") in ("done", "error", "cancelled", "interrupted"):
            print("final:", st.get("status"), "|", st.get("msg"))
            break
        if time.time() - t0 > 3600:
            print("超时退出")
            break

    s = c.get(f"{API}/material/{COURSE}/structure", headers=h).json()
    print(f'\n章节 {s["count"]} 个，小节 {s["sections"]} 个，目录条目 {len(s["toc"])} 条')
    for ch in s["chapters"][:30]:
        print(f'  p{ch["page"]:<4} {ch["title"]}  (节 {len(ch.get("sections") or [])})')
        for sec in (ch.get("sections") or [])[:6]:
            print(f'         p{sec["page"]:<4} {sec["title"]}')


if __name__ == "__main__":
    main()
