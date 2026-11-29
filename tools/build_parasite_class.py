"""给《兽医寄生虫学》（c-xjp59n）建班 + 造 50 个学生入班。

幂等可重跑：班级按名字查找，学生按用户名注册（已存在就直接登录）。

用法：D:/python/python.exe tools/build_parasite_class.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from _auth_token import teacher_token  # noqa: E402

B = "http://127.0.0.1:8000/api/v1"
CID = "c-xjp59n"
CLASS_NAME = "动物医学2401班"
N = 50
PWD = "paras1234"

TH = {"Authorization": f"Bearer {teacher_token()}"}


def main() -> None:
    # ---- ① 建班（或查已有） --------------------------------------------
    classes = requests.get(f"{B}/classes/", headers=TH, timeout=10).json()
    lst = classes if isinstance(classes, list) else classes.get("classes") or classes.get("items") or []
    cls = next((c for c in lst if c.get("name") == CLASS_NAME and c.get("course_id") == CID), None)
    if not cls:
        r = requests.post(f"{B}/classes/", headers=TH, json={"name": CLASS_NAME, "course_id": CID}, timeout=10)
        r.raise_for_status()
        cls = r.json()
    print(f"班级: {cls['name']} · code={cls['code']} · id={cls['id']}")

    # ---- ② 注册 50 个学生并入班 ----------------------------------------
    ok, joined = 0, 0
    for i in range(1, N + 1):
        uname = f"s25{i:02d}"
        name = f"学生{i:02d}"
        s = requests.Session()
        r = s.post(f"{B}/auth/register", json={"username": uname, "password": PWD, "name": name}, timeout=10)
        if r.status_code == 400 and "已" in r.json().get("detail", ""):
            r = s.post(f"{B}/auth/login", json={"username": uname, "password": PWD}, timeout=10)
        r.raise_for_status()
        tok = r.json().get("token") or r.json().get("access_token")
        r2 = s.post(f"{B}/classes/join", headers={"Authorization": f"Bearer {tok}"},
                    json={"code": cls["code"]}, timeout=10)
        if r2.status_code == 200:
            joined += 1
        elif "已加入" in r2.json().get("detail", ""):
            joined += 1
        else:
            print(f"  {uname} 加班失败:", r2.status_code, r2.text[:120])
        ok += 1
    print(f"学生: 注册/登录 {ok}/{N} · 加班 {joined}/{N}")

    # ---- ③ 核对成员数 ---------------------------------------------------
    r = requests.get(f"{B}/classes/{cls['id']}/members", headers=TH, timeout=10)
    members = r.json()
    lst = members if isinstance(members, list) else members.get("members") or members.get("items") or []
    print(f"班级成员数: {len(lst)}")


if __name__ == "__main__":
    main()
