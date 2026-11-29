"""知识点资源文件上传（POST /admin/{course}/knowledge/upload-resource）测试。

用法：
    python tests/test_resource_upload.py http://127.0.0.1:8000

覆盖：类型推断 / 中文文件名 / 文件落地可访问 / 保存进学科包 / 格式白名单 / 课程 404 / 清理。
"""
from __future__ import annotations

import asyncio
import shutil
import sys
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent.parent
API = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/") + "/api/v1"

PASS = 0
FAIL = 0


def check(name: str, ok: bool, detail: str = ""):
    global PASS, FAIL
    tag = "PASS" if ok else "FAIL"
    print(f"  [{tag}] {name}" + (f" {detail}" if detail and not ok else ""))
    PASS += ok
    FAIL += not ok


async def main():
    async with httpx.AsyncClient(timeout=60) as c:
        uname = "ru_" + uuid.uuid4().hex[:8]
        await c.post(API + "/auth/register", json={"username": uname, "password": "ru_123456",
                                                   "name": "资源上传测试", "role": "teacher"})
        r = await c.post(API + "/auth/login", json={"username": uname, "password": "ru_123456"})
        H = {"Authorization": "Bearer " + r.json()["token"]} if r.status_code == 200 else {}

        TEST_ID = "zz-ru-" + uuid.uuid4().hex[:6]
        r = await c.post(API + "/courses/biology-g1/duplicate", params={"new_id": TEST_ID}, headers=H)
        check("复制 biology-g1 → " + TEST_ID, r.status_code == 200, "status=" + str(r.status_code))

        print("\n== 1) 上传：类型推断 / 中文文件名 / 落地可访问 ==")
        payload = b"%PDF-1.4\n%\xe4\xb8\xad\xe6\x96\x87\xe5\x86\x85\xe5\xae\xb9" + b"x" * 2048
        r = await c.post(
            f"{API}/admin/{TEST_ID}/knowledge/upload-resource",
            headers=H, files={"file": ("第1章 细胞讲义.pdf", payload, "application/pdf")},
        )
        check("上传 PDF status=200", r.status_code == 200, r.text[:200])
        body = r.json() if r.status_code == 200 else {}
        check("type 按扩展名推断为 pdf", body.get("type") == "pdf", str(body))
        check("title 默认文件名去扩展名（保留中文）", body.get("title") == "第1章 细胞讲义", str(body))
        url = body.get("url", "")
        check("url 是 /static/uploads/<课程>/ 相对路径",
              url.startswith(f"/static/uploads/{TEST_ID}/"), url)
        check("文件名带 uuid 前缀防冲突", url.count("_") >= 1 and ".pdf" in url, url)

        r2 = await c.get("http://127.0.0.1:8000" + url)
        check("GET 上传的 url → 200", r2.status_code == 200, "status=" + str(r2.status_code))
        check("内容与上传一致", r2.content == payload, f"len={len(r2.content)}")

        print("\n== 2) 各种格式的类型推断 ==")
        for fname, want in [("细胞结构.pptx", "ppt"), ("录课.mp4", "video"), ("图.png", "image"),
                            ("讲义.docx", "doc"), ("音频.mp3", "audio")]:
            rr = await c.post(
                f"{API}/admin/{TEST_ID}/knowledge/upload-resource",
                headers=H, files={"file": (fname, b"d" * 32, "application/octet-stream")},
            )
            got = rr.json().get("type")
            check(f"{fname} → {want}", rr.status_code == 200 and got == want,
                  f"status={rr.status_code} body={rr.text[:120]}")

        print("\n== 3) 拒绝路径 ==")
        r = await c.post(
            f"{API}/admin/{TEST_ID}/knowledge/upload-resource",
            headers=H, files={"file": ("病毒.exe", b"MZ", "application/octet-stream")},
        )
        check("不支持的扩展名 → 422", r.status_code == 422, f"status={r.status_code}")
        r = await c.post(
            f"{API}/admin/zz-ru-none/knowledge/upload-resource",
            headers=H, files={"file": ("x.pdf", b"%PDF", "application/pdf")},
        )
        check("课程不存在 → 404", r.status_code == 404, f"status={r.status_code}")
        r = await c.post(f"{API}/admin/{TEST_ID}/knowledge/upload-resource",
                         headers={"Authorization": "Bearer bad"})
        check("坏 token → 401/403", r.status_code in (401, 403), f"status={r.status_code}")

        print("\n== 4) 保存进学科包（老师实际工作流） ==")
        r = await c.put(f"{API}/admin/{TEST_ID}/knowledge/1.1/resources", headers=H, json=[
            {"type": body.get("type"), "title": body.get("title"), "url": url, "description": "上传测试"},
        ])
        check("PUT resources 挂上上传文件 status=200", r.status_code == 200, r.text[:200])
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        node = next((n for n in r.json()["knowledge"]["nodes"] if n["id"] == "1.1"), None)
        check("GET pack 后资源落盘（type/title/url 完整）",
              node and node["resources"] and node["resources"][-1]["url"] == url
              and node["resources"][-1]["type"] == "pdf",
              str(node and node["resources"][-1:]))

        print("\n== 5) 清理 ==")
        r = await c.delete(API + "/courses/" + TEST_ID, headers=H)
        check("删除测试课程", r.status_code in (200, 204), "status=" + str(r.status_code))
        updir = ROOT / "backend" / "static" / "uploads" / TEST_ID
        if updir.is_dir():
            shutil.rmtree(updir)
        check("物理上传目录已清", not updir.exists())

    print(f"\n===== 通过 {PASS} 项，失败 {FAIL} 项 =====")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    asyncio.run(main())