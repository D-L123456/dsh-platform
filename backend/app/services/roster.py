"""班级名单导入：解析（Excel / CSV / 纯文本）+ 批量建号入班。

为什么单独一层：
老师说"把花名册导进来就行"——背后其实是三步，散在接口里会各写一遍：
  1. **解析**：学生名单最常见的形式是教务导出的 .xlsx，其次是粘贴的文本。
     服务器上没有 openpyxl，也不想为一个导入功能增加部署依赖，
     所以 .xlsx 用标准库 `zipfile + xml` 直接读（名单只有字符串/数字，够用）。
  2. **建号**：账号 = 学号，密码随机生成（8 位，去掉 0/o/1/l/i 这类易混字符），
     只在导入响应里回一次明文，库里存 bcrypt。
  3. **入班**：走 `services/membership.join_class`，它同时写
     class_members / users.class_name / course_enrollments，
     所以学生一登录就自动是"这门课的学生 + 这个班的人"，不用再去选课中心点一次。

学号既可能是新账号，也可能早就存在（学生先自己注册过、或被别的班导入过）：
已有账号只补入班、不覆盖密码；老师显式勾选 `reset_passwords` 才重置。
"""
from __future__ import annotations

import asyncio
import csv
import io
import re
import secrets
import string
import zipfile
from typing import Dict, Iterable, List, Optional, Tuple
import xml.etree.ElementTree as ET

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password_async
from app.models.base import Class, ClassMember, User
from app.services.membership import join_class

#: 去掉 0/o/1/l/i：老师念给学生听、学生手输场景下这几个字符最容易出错
PWD_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
#: 一次最多导入多少行。bcrypt 每个号约 200ms，500 行要两分多钟，前端等不住
MAX_ROWS = 200
STUDENT_NO_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,50}$")

_FULLWIDTH = str.maketrans("０１２３４５６７８９　", "0123456789 ")


class RosterError(ValueError):
    """可直接展示给老师的中文错误。"""


def random_password(length: int = 8) -> str:
    return "".join(secrets.choice(PWD_ALPHABET) for _ in range(length))


# --------------------------------------------------------------------------
# 文本清洗
# --------------------------------------------------------------------------

def _clean(text: object) -> str:
    if text is None:
        return ""
    s = str(text).translate(_FULLWIDTH).replace("\u3000", " ")
    s = s.replace("\xa0", " ").strip()
    # Excel 里长学号常被存成数字，读出来带 .0
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    return s


def _maybe_scientific(s: str) -> str:
    """Excel 把长数字存成 2.02301E+09 时还原成整数串。"""
    if re.fullmatch(r"\d(\.\d+)?[eE]\+?\d+", s):
        try:
            return str(int(float(s)))
        except (ValueError, OverflowError):
            return s
    return s


# --------------------------------------------------------------------------
# .xlsx 解析（标准库，无第三方依赖）
# --------------------------------------------------------------------------

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _read_shared_strings(zf: zipfile.ZipFile) -> List[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    out: List[str] = []
    for si in root:
        if _local(si.tag) != "si":
            continue
        out.append("".join(n.text or "" for n in si.iter() if _local(n.tag) == "t"))
    return out


def _col_index(ref: str) -> int:
    """A1 -> 0, B1 -> 1, AA1 -> 26"""
    letters = re.match(r"([A-Za-z]+)", ref or "")
    if not letters:
        return 0
    idx = 0
    for ch in letters.group(1).upper():
        idx = idx * 26 + (ord(ch) - 64)
    return max(0, idx - 1)


def _first_sheet_path(zf: zipfile.ZipFile) -> Optional[str]:
    names = zf.namelist()
    if "xl/worksheets/sheet1.xml" in names:
        return "xl/worksheets/sheet1.xml"
    sheets = sorted(n for n in names if n.startswith("xl/worksheets/") and n.endswith(".xml"))
    return sheets[0] if sheets else None


def parse_xlsx(data: bytes) -> List[List[str]]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise RosterError("这个 Excel 文件打不开，可能已损坏；请在 Excel 里另存为 .xlsx 后重试")
    with zf:
        path = _first_sheet_path(zf)
        if not path:
            raise RosterError("Excel 里没有找到工作表")
        shared = _read_shared_strings(zf)
        root = ET.fromstring(zf.read(path))
        rows: List[List[str]] = []
        for row in root.iter():
            if _local(row.tag) != "row":
                continue
            cells: Dict[int, str] = {}
            for cell in row:
                if _local(cell.tag) != "c":
                    continue
                idx = _col_index(cell.get("r") or "")
                ctype = cell.get("t")
                raw = ""
                for child in cell:
                    tag = _local(child.tag)
                    if tag == "v":
                        raw = child.text or ""
                    elif tag == "is":
                        raw = "".join(n.text or "" for n in child.iter() if _local(n.tag) == "t")
                if ctype == "s" and raw.strip().isdigit():
                    try:
                        raw = shared[int(raw)]
                    except (IndexError, ValueError):
                        raw = ""
                cells[idx] = _maybe_scientific(_clean(raw))
            if not cells:
                continue
            width = max(cells) + 1
            rows.append([cells.get(i, "") for i in range(width)])
        return rows


def parse_delimited(text: str) -> List[List[str]]:
    """CSV / 制表符 / 逗号 / 中文逗号 / 分号 / 纯空格，都能认。"""
    rows: List[List[str]] = []
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # 有逗号时按 csv 规则拆（姓名里可能带引号）
    if "," in text:
        try:
            reader = csv.reader(io.StringIO(text))
            return [[_clean(c) for c in row] for row in reader if any(c.strip() for c in row)]
        except csv.Error:
            pass
    for line in text.split("\n"):
        if not line.strip():
            continue
        parts = re.split(r"[\t,，;；|]+", line)
        if len(parts) < 2:
            parts = line.split()  # 空格分隔：学号 姓名
        rows.append([_clean(p) for p in parts])
    return rows


# --------------------------------------------------------------------------
# 行 → (学号, 姓名)
# --------------------------------------------------------------------------

def _cell_is_header_word(cell: str) -> bool:
    """单个单元格是不是"表头词"。

    只看整格匹配、不看子串：名单里真出现过学号 `ID20230101`，
    用 `"id" in cell` 判断会把第一个学生当表头吃掉。
    """
    low = _clean(cell).lower().replace(" ", "")
    if not low:
        return False
    if low in ("学号", "学籍号", "工号", "编号", "账号", "序号", "姓名", "名字", "学生姓名", "学生",
               "no", "id", "no.", "studentno", "studentid", "name", "studentname"):
        return True
    # 中文只要出现「学号 / 姓名」就认（"学生学号"、"学生姓名" 这类组合）
    return any(w in low for w in ("学号", "学籍号", "姓名"))


def _looks_like_header(row: Iterable[str]) -> bool:
    return any(_cell_is_header_word(c) for c in row)


_HEADER_NO_EXACT = ("学号", "学籍号", "工号", "编号", "账号", "序号", "no", "id", "no.", "studentno", "studentid")
_HEADER_NAME_EXACT = ("姓名", "名字", "学生", "学生姓名", "name", "studentname")


def _header_columns(row: List[str]) -> Tuple[int, int]:
    """从表头行判断哪一列是学号、哪一列是姓名。"""
    no_col, name_col = 0, 1
    for i, cell in enumerate(row):
        low = _clean(cell).lower().replace(" ", "")
        if not low:
            continue
        if low in _HEADER_NO_EXACT or "学号" in low or "学籍" in low:
            no_col = i
        elif low in _HEADER_NAME_EXACT or "姓名" in low or "名字" in low:
            name_col = i
    return no_col, name_col


def extract_students(
    raw_rows: List[List[str]], detect_header: bool = True
) -> Tuple[List[dict], List[str]]:
    """把二维单元格转成 [{student_no, name}]，并给出可读的跳过原因。

    `detect_header=False` 用于「前端已经预览过、这里只做二次校验」的场景：
    学生确实可能姓「姓名」以外的任何字，不能第二次再把首行当表头吃掉。
    """
    issues: List[str] = []
    if not raw_rows:
        return [], ["没有读到任何数据行"]

    no_col, name_col = 0, 1
    start = 0
    if detect_header:
        for i in range(min(3, len(raw_rows))):
            if _looks_like_header(raw_rows[i]):
                no_col, name_col = _header_columns(raw_rows[i])
                start = i + 1
                break

    out: List[dict] = []
    seen: set = set()
    for lineno, row in enumerate(raw_rows[start:], start=start + 1):
        no = _clean(row[no_col]) if len(row) > no_col else ""
        name = _clean(row[name_col]) if len(row) > name_col else ""
        if not no and not name:
            continue
        # 单列里塞了「学号 姓名」
        if not name and no and " " in no:
            head, _, tail = no.partition(" ")
            if STUDENT_NO_RE.match(head):
                no, name = head, tail.strip()
        if not no:
            issues.append(f"第 {lineno} 行没有学号，已跳过（姓名：{name or '空'}）")
            continue
        if not STUDENT_NO_RE.match(no):
            issues.append(f"第 {lineno} 行学号「{no}」格式不合法（只允许字母/数字/_-.，3-50 位），已跳过")
            continue
        key = no.lower()
        if key in seen:
            issues.append(f"第 {lineno} 行学号「{no}」在名单里重复，已合并为一条")
            continue
        seen.add(key)
        out.append({"student_no": no, "name": name[:50]})
    return out, issues


def parse_upload(filename: str, data: bytes) -> Tuple[List[dict], List[str]]:
    """按扩展名选解析器。返回 (学生列表, 提示信息)。"""
    lower = (filename or "").lower()
    if lower.endswith(".xls"):
        return [], ["不支持 .xls 旧格式：请在 Excel 里「另存为」.xlsx 或 .csv 再导入"]
    if lower.endswith((".xlsx", ".xlsm")):
        return extract_students(parse_xlsx(data))
    if lower.endswith((".csv", ".txt", ".tsv")) or not lower:
        text = ""
        for enc in ("utf-8-sig", "gb18030", "utf-16"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if not text:
            return [], ["文件编码无法识别：请在 Excel 里另存为「CSV UTF-8」后重试"]
        return extract_students(parse_delimited(text))
    return [], ["只支持 .xlsx / .csv / .txt"]


# --------------------------------------------------------------------------
# 批量建号 + 入班
# --------------------------------------------------------------------------

async def import_students(
    db: AsyncSession,
    cls: Class,
    rows: List[dict],
    reset_passwords: bool = False,
) -> dict:
    """把名单变成账号并入班。调用方负责 commit。"""
    if not cls.course_id:
        raise RosterError("这个班还没绑定课程，导入后无法自动选课：先在「班级详情」里绑定课程再导入")

    students, issues = extract_students(
        [[r.get("student_no", ""), r.get("name", "")] for r in rows], detect_header=False
    )
    if not students:
        raise RosterError(issues[0] if issues else "没有可导入的有效学号")
    if len(students) > MAX_ROWS:
        raise RosterError(f"一次最多导入 {MAX_ROWS} 人，当前名单有 {len(students)} 人，请拆成多个班")

    keys = [s["student_no"].lower() for s in students]
    existing_rows = (
        await db.execute(select(User).where(func.lower(User.username).in_(keys)))
    ).scalars().all()
    users: Dict[str, User] = {u.username.lower(): u for u in existing_rows if u.username}

    to_create = [s for s in students if s["student_no"].lower() not in users]
    new_passwords = [random_password() for _ in to_create]
    # bcrypt 是 CPU 密集的同步实现：丢线程池并发算，50 个号从 10s 降到 2s 左右
    new_hashes = await asyncio.gather(*[hash_password_async(p) for p in new_passwords]) if to_create else []

    password_of: Dict[str, Optional[str]] = {}
    status_of: Dict[str, str] = {}
    reason_of: Dict[str, str] = {}
    #: 本班原有成员：老师「单独补录一个」时最常遇到"这人早就在班里了"，
    #: 必须明确说出来，否则会被误读成"又加了一遍"
    member_ids = {
        uid for (uid,) in (
            await db.execute(select(ClassMember.user_id).where(ClassMember.class_id == cls.id))
        ).all()
    }

    for item, pwd, hashed in zip(to_create, new_passwords, new_hashes):
        key = item["student_no"].lower()
        user = User(
            username=item["student_no"],
            name=item["name"] or item["student_no"],
            password_hash=hashed,
            role="student",
            direction="",
        )
        db.add(user)
        users[key] = user
        password_of[key] = pwd
        status_of[key] = "created"
        reason_of[key] = "新建账号"

    if to_create:
        await db.flush()  # 拿到自增 id，下面 join_class 要用

    # 已有账号：教师账号不抢；学生账号只补入班，除非老师明确要重置密码
    for item in students:
        key = item["student_no"].lower()
        if key in status_of:
            continue
        user = users.get(key)
        if user is None:
            status_of[key] = "skipped"
            reason_of[key] = "账号读取失败，未加入班级"
            continue
        if (user.role or "student") != "student":
            status_of[key] = "skipped"
            reason_of[key] = "该学号已是教师/管理员账号，未加入班级"
            continue
        already = user.id in member_ids
        if reset_passwords:
            pwd = random_password()
            user.password_hash = await hash_password_async(pwd)
            # 改密码必须让旧会话失效，否则学生机上那份旧 token 还能继续用
            user.token_version = (user.token_version or 0) + 1
            password_of[key] = pwd
            status_of[key] = "reset"
            reason_of[key] = "已在本班，密码已重置" if already else "已有账号，密码已重置"
        else:
            password_of[key] = None
            status_of[key] = "existing"
            reason_of[key] = "已在本班，无需重复添加" if already else "已有账号，密码沿用原密码"

    # 入班：新账号与已有学生账号都走同一条 membership 路径
    for item in students:
        key = item["student_no"].lower()
        if status_of.get(key) == "skipped":
            continue
        user = users.get(key)
        if user is None or user.id is None:
            continue
        await join_class(db, user, cls)

    accounts = []
    for item in students:
        key = item["student_no"].lower()
        user = users.get(key)
        accounts.append({
            "student_no": item["student_no"],
            "name": item["name"],
            "user_id": user.id if user is not None and user.id is not None else 0,
            "password": password_of.get(key),
            "status": status_of.get(key) or "existing",
            "reason": reason_of.get(key, ""),
            "in_class": (user.id in member_ids) if user is not None and user.id is not None else False,
        })
    counts = {
        "created": sum(1 for a in accounts if a["status"] == "created"),
        "reset": sum(1 for a in accounts if a["status"] == "reset"),
        "existing": sum(1 for a in accounts if a["status"] == "existing"),
        "skipped": sum(1 for a in accounts if a["status"] == "skipped"),
    }
    return {"accounts": accounts, "counts": counts, "issues": issues}
