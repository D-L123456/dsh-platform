"""把 c-xjp59n（兽医寄生虫学）知识图谱里的「第X章 / 第X节 / 一、」前缀去掉，
改成简洁的可读名字。

只改 pack.knowledge.nodes[*].name，不动 id / parent / 权重 / 资源，
因此任务挂接、学情、判分全部不受影响（它们都按 id 认节点）。

用法：python tools/shorten_kn_names.py [--apply]
不加 --apply 只打印改名对照表。
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

import yaml

PACK = Path(__file__).resolve().parent.parent / "packs" / "c-xjp59n.yaml"

# 章节点：原名太长（「第十八章 新发和再现原虫和原虫样微生物及其导致的疾病」）
# 在画布里被压成两行还溢出，统一给 2-6 字的名字。
CHAPTER = {
    "ch-1": "绪论",
    "ch-2": "寄生虫与宿主",
    "ch-3": "流行病学",
    "ch-4": "感染免疫",
    "ch-5": "诊断与防控",
    "ch-6": "人兽共患",
    "ch-7": "虫媒性疫病",
    "ch-8": "分类与命名",
    "ch-9": "原虫概论",
    "ch-10": "阿米巴",
    "ch-11": "鞭毛虫",
    "ch-12": "梨形虫",
    "ch-13": "血孢子虫",
    "ch-14": "隐孢子虫",
    "ch-15": "球虫",
    "ch-16": "肉孢子虫",
    "ch-17": "纤毛虫",
    "ch-18": "新发原虫",
    "ch-19": "吸虫",
    "ch-20": "绦虫",
    "ch-21": "线虫",
    "ch-22": "棘头虫",
    "ch-23": "节肢动物概论",
    "ch-24": "蜱",
    "ch-25": "螨",
    "ch-26": "昆虫",
    "ch-27": "舌形虫",
}

# 讲义树（lec-*）的章名：「第1章 总论：寄生虫与宿主」→「总论」
LECTURE_CH = {
    "lec-c-xjp59n-ch-1": "总论",
    "lec-c-xjp59n-ch-2": "分类与生活史",
    "lec-c-xjp59n-ch-3": "流行病学",
    "lec-c-xjp59n-ch-4": "免疫",
    "lec-c-xjp59n-ch-5": "诊断",
    "lec-c-xjp59n-ch-6": "吸虫病",
    "lec-c-xjp59n-ch-7": "绦虫病",
    "lec-c-xjp59n-ch-8": "线虫病",
    "lec-c-xjp59n-ch-9": "原虫病",
    "lec-c-xjp59n-ch-10": "节肢动物",
    "lec-root-c-xjp59n": "课程讲义",
}

# 小节：默认去掉「第X节 / 一、」后仍然偏长或语义重复的，手工收一遍
SECTION = {
    "ch-1-1": "发展简史",
    "ch-2-3": "概念与类型",
    "ch-2-2": "起源与演化",
    "ch-2-4": "生活史",
    "ch-2-5": "基因组",
    "ch-3-1": "流行三环节",
    "ch-3-3": "流行特点",
    "ch-3-2": "流行影响因素",
    "ch-3-4": "研究内容",
    "ch-3-5": "研究方法",
    "ch-3-6": "危害",
    "ch-4-1": "免疫特点",
    "ch-4-2": "免疫应答",
    "ch-4-3": "免疫逃避",
    "ch-4-4": "变态反应",
    "ch-4-5": "免疫预防与疫苗",
    "ch-5-1": "传统诊断",
    "ch-5-2": "免疫学诊断",
    "ch-5-3": "分子诊断",
    "ch-5-4": "治疗与防控",
    "ch-6-2": "流行因素",
    "ch-6-3": "健康危害",
    "ch-6-4": "防控措施",
    "ch-7-1": "虫媒病毒病",
    "ch-8-1": "分类",
    "ch-8-2": "命名",
    "ch-9-1": "形态结构",
    "ch-9-2": "生物学特性",
    "ch-9-3": "分类",
    "ch-11-2": "利什曼病",
    "ch-12-1": "梨形虫概论",
    "ch-13-1": "住白细胞虫病",
    "ch-17-1": "小袋纤毛虫病",
    "ch-19-1": "吸虫概论",
    "ch-20-1": "形态与结构",
    "ch-20-2": "带科绦虫",
    "ch-22-1": "形态与结构",
    "ch-23-1": "消化系统",
    "ch-23-3": "分类及危害",
    "ch-24-1": "硬蜱",
    "ch-24-2": "生物学特征",
    "ch-26-1": "胃蝇蛆病",  # 原文 OCR 成「1.0 mm」，正文讲的是马胃蝇幼虫
    "ch-26-2": "虱",
    "ch-26-3": "蚤",
    "ch-26-4": "蚤",
    "ch-26-5": "石蛾",
    "ch-26-6": "锥猎蝽与臭虫",
    "ch-27-1": "英汉索引",
}

PREFIX_CH = re.compile(r"^第[一二三四五六七八九十百零〇0-9]+[章节][\s、.．:：]*")
PREFIX_CN = re.compile(r"^[一二三四五六七八九十]+、\s*")
PREFIX_ARABIC = re.compile(r"^\d+(\.\d+)?[.、]?\s*")


def short_name(node: dict) -> str:
    nid = node["id"]
    if nid in CHAPTER:
        return CHAPTER[nid]
    if nid in LECTURE_CH:
        return LECTURE_CH[nid]
    if nid in SECTION:
        return SECTION[nid]
    if nid.startswith("k-lec-"):  # 讲义知识点本来就是人写的短名，不动
        return node["name"]
    name = node["name"].strip()
    name = PREFIX_CH.sub("", name)
    name = PREFIX_CN.sub("", name)
    name = PREFIX_ARABIC.sub("", name)
    return name.strip() or node["name"]


def main() -> None:
    apply = "--apply" in sys.argv
    raw = PACK.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    nodes = data["knowledge"]["nodes"]

    mapping: dict[str, str] = {}
    for n in nodes:
        new = short_name(n)
        if new != n["name"]:
            mapping[n["id"]] = new

    # 行级改写：只替换 - id 之后紧跟的 name 行，保留原文件缩进/注释/顺序
    out: list[str] = []
    cur = ""
    changed = 0
    for line in raw.splitlines(keepends=True):
        stripped = line.rstrip("\n")
        m = re.match(r"^  - id: (\S+)\s*$", stripped)
        if m:
            cur = m.group(1)
        elif cur in mapping and re.match(r"^    name: .*$", stripped):
            indent = line[: len(line) - len(line.lstrip())]
            ending = "\n" if line.endswith("\n") else ""
            line = f"{indent}name: {mapping[cur]}{ending}"
            changed += 1
            cur = ""
        out.append(line)

    print(f"待改名 {len(mapping)} 个节点，实际写入 {changed} 行")
    for nid, new in list(mapping.items()):
        old = next(n["name"] for n in nodes if n["id"] == nid)
        print(f"  {nid:<18} {old}  ->  {new}")

    if not apply:
        print("\n（预览模式，未写入；加 --apply 生效）")
        return

    backup = PACK.with_suffix(".yaml.bak.20261123")
    if not backup.exists():
        shutil.copy2(PACK, backup)
    PACK.write_text("".join(out), encoding="utf-8")

    again = yaml.safe_load(PACK.read_text(encoding="utf-8"))
    assert len(again["knowledge"]["nodes"]) == len(nodes), "节点数变了，回滚"
    print(f"\n已写入 {PACK}（备份 {backup.name}）")


if __name__ == "__main__":
    main()
