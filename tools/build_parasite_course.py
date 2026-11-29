"""从零构建《兽医寄生虫学》课程（c-xjp59n）。

前提（都在仓库里，已就绪）：
- 教材 assets：backend/data/materials/c-xjp59n/{source.pdf, ocr/*.md, chunks.json, kb_vectors.json}
  —— 584 页已 PaddleOCR 识别，知识库向量是好的，**本脚本绝不碰 materials/**，
  否则重跑导入会把 AI 知识库从 OCR 质量降级成文本层质量。
- ocr/structure.json：27 章目录（模型校正过）。

构建内容：
1. 知识图谱：5 个能力根 → 27 章节点 → ~130 小节知识点（带「来自教材」标记）；
2. 教材资产 packs/_textbook/c-xjp59n.json：按小节标题从 chunks.json 回填正文
   （覆盖 2026-11 之前残留的「线性表」污染）；
3. 能力图谱：5 个能力维度（替换 blankPack 的三个通用维度），章挂能力（三层树）；
4. 关卡任务：5 关 × 1 任务 × 1 阶段 × 5 道单选题（挂章节点，能力权重由
   effective_task_ability 沿 parent 自动推导，不手填 task_ability）；
5. 5C 条目：课/赛/证/研/岗共 7 条，requirements 挂能力门槛。

用法：D:/python/python.exe tools/build_parasite_course.py
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import yaml

from app.schemas.pack import (
    AbilityDim,
    KnowledgeNode,
    OutcomeItem,
    PackLevel,
    PackTask,
    QuestionItem,
    StageDef,
    SubjectPack,
    TaskReward,
)
from app.schemas.pack import normalize_sibling_weights
from app.services.packs import get_store

CID = "c-xjp59n"
B = ROOT / "backend" / "data" / "materials" / CID

# --------------------------------------------------------------------------
# 能力体系：5 维（id 必须 ascii；description 不带「来自教材」前缀 = 老师手编，清理不碰）
# --------------------------------------------------------------------------
DIMS = [
    {"id": "basis", "name": "寄生学基础", "short": "基础", "desc": "能阐明寄生关系、宿主类型、寄生虫分类与命名规则"},
    {"id": "epidemic", "name": "流行与免疫", "short": "流行", "desc": "能分析寄生虫病流行三环节、免疫机制，并选择诊断与防控策略"},
    {"id": "zoonosis", "name": "人兽共患防控", "short": "共患", "desc": "能评估人兽共患与虫媒性疫病的公共卫生风险并提出建议"},
    {"id": "pathogen", "name": "病原鉴定", "short": "病原", "desc": "能依形态与生活史鉴定原虫、蠕虫等病原并说明致病机理"},
    {"id": "control", "name": "综合防治", "short": "防治", "desc": "能针对蜱、螨、昆虫等节肢动物制定防治与综合防控方案"},
]

# 章 → 能力（章序号 = structure.json 顺序，1-based）
CHAPTER_DIM = {}
for ch in (1, 2, 8):
    CHAPTER_DIM[ch] = "basis"
for ch in (3, 4, 5):
    CHAPTER_DIM[ch] = "epidemic"
for ch in (6, 7):
    CHAPTER_DIM[ch] = "zoonosis"
for ch in range(9, 23):
    CHAPTER_DIM[ch] = "pathogen"
for ch in (23, 24, 25, 26, 27):
    CHAPTER_DIM[ch] = "control"

# --------------------------------------------------------------------------
# 关卡任务：5 关，任务挂章节点（ch-N），题目手写单选题
# --------------------------------------------------------------------------
def q(n: int, stem: str, options: list, answer: int, explain: str) -> dict:
    return {
        "id": n,
        "type": "choice",
        "title": "单选题",
        "points": 100,
        "payload": {"stem": stem, "options": options, "answer": answer, "explain": explain},
        "tags": [],
        "draft": False,
        "deleted": False,
    }


import random as _random

def shuffle_options_item(item: QuestionItem, rng: _random.Random) -> None:
    """洗选项：正确项不能总在 A 位。answer 索引跟随移动。"""
    p = item.payload
    idx = list(range(len(p.get("options") or [])))
    rng.shuffle(idx)
    p["options"] = [p["options"][i] for i in idx]
    p["answer"] = idx.index(p["answer"])


LEVELS = [
    {
        "lv": 1,
        "title": "寄生学基础",
        "goal": "厘清寄生关系、宿主类型与分类命名",
        "tasks": [{
            "id": "1.1", "name": "寄生关系与宿主",
            "description": "寄生/共栖/互利共生、终末与中间宿主、保虫宿主与专性寄生",
            "knowledge_nodes": ["ch-2", "ch-8"],
            "stage": {"title": "基础概念闯关", "desc": "5 道概念题", "questions": [
                q(1, "寄生虫的成虫阶段或有性生殖阶段所寄生的宿主，称为：",
                  ["终末宿主", "中间宿主", "保虫宿主", "传播媒介"], 0,
                  "终末宿主（definitive host）指成虫或有性生殖阶段寄生的宿主；中间宿主寄生的则是幼虫或无性生殖阶段。"),
                q(2, "猪是猪带绦虫幼虫（囊尾蚴）的寄生宿主，人在其生活史中是终末宿主，则猪属于：",
                  ["中间宿主", "终末宿主", "保虫宿主", "贮藏宿主"], 0,
                  "幼虫期寄生的宿主为中间宿主；人是猪带绦虫成虫的终末宿主。"),
                q(3, "弓形虫在猫科动物体内完成有性生殖，在猪、鼠、人等体内仅进行无性增殖，猫是弓形虫的：",
                  ["终末宿主", "中间宿主", "保虫宿主", "媒介"], 0,
                  "弓形虫只在猫科动物小肠上皮内完成有性生殖（卵囊），故猫为终末宿主，其他温血动物为中间宿主。"),
                q(4, "在人兽共患寄生虫病流行中，除人以外还可携带病原并成为传染源的脊椎动物宿主，称为：",
                  ["保虫宿主（储存宿主）", "转续宿主", "中间宿主", "补充宿主"], 0,
                  "保虫宿主/储存宿主是人和家畜之外维持寄生虫种群并作为传染源的野生动物或家养动物，如犬是华支睾吸虫的保虫宿主。"),
                q(5, "生活史中至少有一个阶段必须营寄生生活、离开宿主不能完成发育的寄生虫，属于：",
                  ["专性寄生虫", "兼性寄生虫", "暂时性寄生虫", "机会性寄生虫"], 0,
                  "专性寄生虫必然营寄生生活（如蛔虫）；兼性寄生虫可自由生活也可寄生（如蝇蛆）。"),
            ]},
        }],
    },
    {
        "lv": 2,
        "title": "流行与诊断",
        "goal": "掌握流行三环节、带虫免疫与常用诊断方法",
        "tasks": [{
            "id": "2.1", "name": "流行病学与免疫诊断",
            "description": "流行三环节、土源性/生物源性蠕虫、带虫免疫与自愈现象、免疫诊断",
            "knowledge_nodes": ["ch-3", "ch-4", "ch-5"],
            "stage": {"title": "流行与免疫闯关", "desc": "5 道分析题", "questions": [
                q(1, "寄生虫病在一个地区流行必须同时具备的三个基本环节是：",
                  ["传染源、传播途径、易感动物", "病原、媒介、温度", "宿主、中间宿主、保虫宿主", "虫体、宿主、环境"], 0,
                  "与传染病一样，寄生虫病流行需要传染源、传播途径和易感动物三环节同时存在并相互连接。"),
                q(2, "蛔虫的虫卵随宿主粪便排出后在外界直接发育为感染性虫卵，生活史不需要中间宿主，这类蠕虫称为：",
                  ["土源性蠕虫", "生物源性蠕虫", "兼性寄生虫", "体外寄生虫"], 0,
                  "土源性蠕虫（直接发育型）无需中间宿主，如线虫多数；生物源性蠕虫必须经过中间宿主，如吸虫、绦虫。"),
                q(3, "动物感染巴贝斯虫后，体内保留少量虫体与抗体共存，再感染时不发病且抵抗力增强，这种免疫状态称为：",
                  ["带虫免疫", "自愈现象", "先天免疫", "免疫缺陷"], 0,
                  "带虫免疫（premunition）指宿主体内保持低密度虫体时对重复感染具有抵抗力，虫体清除后免疫力随之消失，是巴贝斯虫病的典型免疫特征。"),
                q(4, "反刍兽感染捻转血矛线虫后，因再次感染引发超敏反应使胃内原有成虫被大量排出的现象称为：",
                  ["自愈现象", "带虫免疫", "免疫耐受", "继发感染"], 0,
                  "自愈现象是再次感染的幼虫引发局部超敏反应（IgE 参与），把胃内已有成虫一并排出的免疫现象。"),
                q(5, "粪便检查中常用饱和盐水漂浮法，其原理是：",
                  ["虫卵比重小于饱和盐水而上浮", "虫卵比重大而下沉", "虫卵被盐水溶解", "虫卵遇盐变色"], 0,
                  "饱和平水比重约 1.18~1.20，多数线虫卵、绦虫卵比重小于它而漂浮于液面，便于捞取镜检。"),
            ]},
        }],
    },
    {
        "lv": 3,
        "title": "原虫病原",
        "goal": "识别球虫、梨形虫、弓形虫等原虫并说明致病与防治",
        "tasks": [{
            "id": "3.1", "name": "原虫与原虫病",
            "description": "艾美耳球虫、巴贝斯虫、弓形虫、隐孢子虫的媒介、致病与诊断",
            "knowledge_nodes": ["ch-15", "ch-11", "ch-12"],
            "stage": {"title": "原虫识别闯关", "desc": "5 道病原题", "questions": [
                q(1, "柔嫩艾美耳球虫感染鸡后主要引起：",
                  ["盲肠球虫病（急性出血性肠炎）", "小肠球虫病", "肝脏球虫病", "肾脏球虫病"], 0,
                  "柔嫩艾美耳球虫寄生于盲肠，是雏鸡急性盲肠球虫病（血便、高死亡率）的主要病原。"),
                q(2, "牛巴贝斯虫（焦虫）病的传播媒介是：",
                  ["硬蜱", "蚊", "虻", "螨"], 0,
                  "梨形虫（巴贝斯虫、泰勒虫）经硬蜱叮咬传播，蜱是其唯一生物学媒介，防蜱是防控关键。"),
                q(3, "猫是下列哪种人兽共患原虫的终末宿主，孕妇应避免接触猫粪：",
                  ["刚地弓形虫", "隐孢子虫", "贾第虫", "球虫"], 0,
                  "弓形虫只在猫科动物完成有性生殖并随粪便排出卵囊，孕妇接触可致胎儿感染，属重要人兽共患原虫。"),
                q(4, "诊断隐孢子虫病常用的粪便染色方法是：",
                  ["改良抗酸染色", "革兰染色", "瑞氏染色", "吉姆萨染色"], 0,
                  "隐孢子虫卵囊用改良抗酸染色镜检呈红色，是该病粪便学诊断的常用方法，也可用 ELISA 检测抗原。"),
                q(5, "下列属于离子载体类抗球虫药的是：",
                  ["莫能菌素", "磺胺喹噁啉", "地克珠利", "氨丙啉"], 0,
                  "莫能菌素、盐霉素等聚醚类离子载体是传统抗球虫药；磺胺喹噁啉为磺胺类，地克珠利为三嗪类，氨丙啉为硫胺类拮抗剂。"),
            ]},
        }],
    },
    {
        "lv": 4,
        "title": "蠕虫病原",
        "goal": "掌握主要吸虫、绦虫、线虫的中间宿主与人兽共患风险",
        "tasks": [{
            "id": "4.1", "name": "吸虫、绦虫与线虫",
            "description": "肝片吸虫、日本分体吸虫、猪带绦虫、棘球绦虫、蛔虫的关键环节",
            "knowledge_nodes": ["ch-19", "ch-20", "ch-21"],
            "stage": {"title": "蠕虫识别闯关", "desc": "5 道病原题", "questions": [
                q(1, "肝片形吸虫的中间宿主是：",
                  ["淡水螺（椎实螺类）", "淡水鱼", "钉螺", "蚂蚁"], 0,
                  "肝片形吸虫虫卵经毛蚴、胞蚴、雷蚴在淡水螺（小土蜗等椎实螺类）体内发育为尾蚴，无第二中间宿主。"),
                q(2, "日本分体吸虫（日本血吸虫）的中间宿主是：",
                  ["湖北钉螺", "椎实螺", "扁卷螺", "石蟹"], 0,
                  "日本分体吸虫尾蚴在湖北钉螺体内发育逸出，经皮肤感染人畜，钉螺分布区即血吸虫病疫区。"),
                q(3, "猪体内寄生的“米猪肉”病原是：",
                  ["猪带绦虫的幼虫（猪囊尾蚴）", "旋毛虫幼虫包囊", "棘球蚴", "裂头蚴"], 0,
                  "猪囊尾蚴是猪带绦虫（有钩绦虫）的幼虫期，寄生猪肌肉形成米猪肉；人食入未煮熟病肉可感染成虫。"),
                q(4, "包虫病（棘球蚴病）的终末宿主是：",
                  ["犬", "羊", "牛", "人"], 0,
                  "细粒棘球绦虫成虫寄生于犬科动物小肠；羊、牛、人误食虫卵后幼虫（棘球蚴）寄生于肝肺等脏器发病，人仅为中间宿主。"),
                q(5, "诊断肺线虫病（如原圆线虫）时，从粪便中检查幼虫应采用：",
                  ["贝尔曼法（幼虫分离法）", "饱和盐水漂浮法", "沉淀法", "涂片法"], 0,
                  "贝尔曼法利用幼虫的向温向湿性使其从粪便中游出集中于水底尖端，专用于粪便幼虫检查。"),
            ]},
        }],
    },
    {
        "lv": 5,
        "title": "节肢动物与综合防控",
        "goal": "识别蜱螨昆虫危害，制定驱虫与人兽共患防控方案",
        "tasks": [{
            "id": "5.1", "name": "蜱螨昆虫与人兽共患",
            "description": "硬蜱软蜱、疥螨痒螨蠕形螨、媒介昆虫与伊维菌素的适应范围",
            "knowledge_nodes": ["ch-24", "ch-25", "ch-26", "ch-6"],
            "stage": {"title": "防控综合闯关", "desc": "5 道应用题", "questions": [
                q(1, "硬蜱与软蜱吸血习性的主要区别是：",
                  ["硬蜱一次性长时间吸血，软蜱多次短时吸血", "硬蜱只吸人血，软蜱只吸畜血", "硬蜱白天吸血，软蜱夜间吸血", "两者吸血习性相同"], 0,
                  "硬蜱各活跃期一次长时间吸血（数天），一生产卵一次；软蜱分批多次短时吸血，一生多次产卵。"),
                q(2, "犬疥螨的寄生部位是：",
                  ["皮肤表皮内（挖掘隧道）", "毛囊与皮脂腺内", "体表被毛间", "耳道内"], 0,
                  "疥螨在表皮内挖凿隧道寄生引发剧痒与结痂；蠕形螨寄生于毛囊皮脂腺；痒螨寄生于体表。"),
                q(3, "犬蠕形螨病的病原寄生于：",
                  ["毛囊和皮脂腺", "表皮隧道内", "皮下组织", "血液"], 0,
                  "蠕形螨（毛囊虫）寄生于毛囊与皮脂腺内，常在幼犬面部局部脱毛，免疫低下时全身化。"),
                q(4, "犬心丝虫（犬恶丝虫）的传播媒介是：",
                  ["蚊", "蜱", "螨", "蚤"], 0,
                  "犬心丝虫微丝蚴被蚊吸入后在其体内发育为感染性幼虫，再经叮咬传给犬，蚊是其生物性媒介。"),
                q(5, "伊维菌素可有效防治的寄生虫类群是：",
                  ["线虫和节肢动物", "吸虫和绦虫", "球虫", "所有蠕虫"], 0,
                  "伊维菌素对线虫与节肢动物（蜱螨昆虫）高效，但对吸虫、绦虫无效，也不抗球虫，选用时须注意范围。"),
            ]},
        }],
    },
]

# --------------------------------------------------------------------------
# 5C 条目
# --------------------------------------------------------------------------
OUTCOMES = [
    {"id": "oc-course-1", "category": "course", "title": "掌握兽医寄生虫学基础理论",
     "desc": "能说明寄生关系、宿主类型、流行环节与免疫机制", "meta": "本课程核心目标",
     "requirements": {"basis": 60, "epidemic": 50}, "weights": {"basis": 1.2}},
    {"id": "oc-course-2", "category": "course", "title": "能开展常见寄生虫病的实验室诊断",
     "desc": "会用漂浮法、贝尔曼法等粪检技术并正确判读结果", "meta": "实验课配套",
     "requirements": {"epidemic": 60, "pathogen": 55}, "weights": {"epidemic": 1.2, "pathogen": 1.0}},
    {"id": "oc-comp-1", "category": "competition", "title": "动物医学专业技能大赛（寄生虫学检验模块）",
     "desc": "能在限时内完成病原形态识别与粪检操作", "meta": "全国大学生动物医学专业技能大赛",
     "requirements": {"pathogen": 70, "epidemic": 60}, "weights": {"pathogen": 1.5}},
    {"id": "oc-cert-1", "category": "certificate", "title": "执业兽医师资格考试（寄生虫学部分）",
     "desc": "寄生虫学考点（病原、诊断、药物）得分率达到通过线", "meta": "执业兽医师全国统一考试",
     "requirements": {"basis": 60, "pathogen": 65, "control": 60}, "weights": {"pathogen": 1.4, "control": 1.0}},
    {"id": "oc-res-1", "category": "research", "title": "寄生虫病流行病学调查与耐药性研究",
     "desc": "能设计牧场寄生虫感染状况调查并分析驱动因素", "meta": "大学生创新创业训练方向",
     "requirements": {"epidemic": 70, "zoonosis": 60}, "weights": {"epidemic": 1.5}},
    {"id": "oc-pos-1", "category": "position", "title": "规模化牧场驻场兽医（驱虫方案设计）",
     "desc": "能制定牛羊场的季节性驱虫与轮牧方案", "meta": "规模化牛羊场 / 集团养殖企业",
     "requirements": {"control": 65, "pathogen": 60}, "weights": {"control": 1.5}},
    {"id": "oc-pos-2", "category": "position", "title": "第三方兽医检测实验室技术员",
     "desc": "能独立完成寄生虫学常规检测项目并出具报告", "meta": "兽医诊断实验室 / 动物疫控机构",
     "requirements": {"epidemic": 65, "pathogen": 65}, "weights": {"pathogen": 1.3, "epidemic": 1.2}},
]


def norm_title(s: str) -> str:
    return re.sub(r"[\s\u3000]+", "", s or "")


def main() -> None:
    raw = yaml.safe_load((ROOT / "packs" / f"{CID}.yaml").read_text(encoding="utf-8"))
    pack = SubjectPack.model_validate(raw)

    struct = json.loads((B / "ocr" / "structure.json").read_text(encoding="utf-8"))
    chunks = json.loads((B / "chunks.json").read_text(encoding="utf-8"))

    # ---- ① 知识图谱：能力根 → 章 → 节 ------------------------------------
    nodes = []
    for d in DIMS:
        nodes.append(KnowledgeNode(
            id=d["id"], name=d["name"], short=d["short"],
            description="能力维度：" + d["desc"], parent=None,
        ))

    # chunk 索引：标题（去空白）→ [(page, text)]；另有按页索引供邻页补全
    by_title: dict[str, list[tuple[int, str]]] = {}
    by_page: dict[int, list[str]] = {}
    for c in chunks:
        pg = int(c.get("page") or 0)
        by_page.setdefault(pg, []).append(c.get("text") or "")
        t = norm_title(c.get("title") or "")
        if t:
            by_title.setdefault(t, []).append((pg, c.get("text") or ""))

    def section_content(title: str, page: int = 0) -> str:
        """① 标题精确命中；② 命中但太薄（只有标题行）→ 拼命中页及其后一页；
        ③ 完全没命中但有页码 → 该页及其后一页。"""
        hits = by_title.get(norm_title(title)) or []
        content = "".join(t for _, t in hits)
        p0 = hits[0][0] if hits else page
        if p0 and (not hits or len(content.strip()) < 80):
            content = "".join(t for pg in (p0, p0 + 1) for t in sorted(by_page.get(pg, [])))
        return content

    asset_sections = []
    sec_total, sec_hit = 0, 0
    for i, ch in enumerate(struct["chapters"], start=1):
        dim = CHAPTER_DIM[i]
        ch_id = f"ch-{i}"
        nodes.append(KnowledgeNode(
            id=ch_id, name=ch["title"], chapter=i, parent=dim,
            description="来自教材章节「" + ch["title"] + "」",
        ))
        for j, sec in enumerate(ch.get("sections", []), start=1):
            sec_total += 1
            sid = f"ch-{i}-{j}"
            content = section_content(sec["title"], int(sec.get("page") or 0) or int(ch.get("page") or 0))
            if content:
                sec_hit += 1
            nodes.append(KnowledgeNode(
                id=sid, name=sec["title"], chapter=i, parent=ch_id,
                description="来自教材小节「" + sec["title"] + "」",
            ))
            asset_sections.append({
                "id": sid,
                "title": sec["title"],
                "chapter": ch["title"],
                "node_ids": [sid],
                "content": content or (ch["title"] + " · " + sec["title"]),
                "page": int(sec.get("page") or 0) or int(ch.get("page") or 0),
            })

    normalize_sibling_weights(nodes)
    pack.knowledge.nodes = nodes
    pack.knowledge.edges = []
    pack.knowledge.task_node_map = {}

    # ---- ② 教材资产重建（清掉线性表污染） --------------------------------
    asset = {
        "course_id": CID,
        "source": "source.pdf",
        "created_at": "2026-11-07T00:00:00+00:00",
        "count": len(asset_sections),
        "sections": asset_sections,
    }
    (ROOT / "packs" / "_textbook" / f"{CID}.json").write_text(
        json.dumps(asset, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- ③ 知识点挂教材资源（阅读器 / 知识点详情可跳原文） ----------------
    from app.services.textbook import build_resource, TextbookSection
    by_id = {n.id: n for n in nodes}
    for s in asset_sections:
        if s["content"]:
            sec = TextbookSection(id=s["id"], title=s["title"], content=s["content"], chapter=s["chapter"])
            for nid in s["node_ids"]:
                by_id[nid].resources.append(build_resource(CID, sec))

    # ---- ④ 能力维度 ------------------------------------------------------
    pack.ability_dims = [AbilityDim(**d) for d in DIMS]
    pack.task_ability = {}  # 交给 effective_task_ability 沿知识点自动推导

    # ---- ⑤ 关卡任务 ------------------------------------------------------
    levels, stages = [], {}
    for lv in LEVELS:
        tasks = []
        for t in lv["tasks"]:
            st = t.pop("stage")
            items = []
            for k, it in enumerate(st["questions"], start=1):
                it["id"] = f"{t['id']}-0-{k}"
                items.append(it)
            stages[t["id"]] = [StageDef(
                stage=0, title=st["title"], description=st["desc"],
                items=[QuestionItem(**it) for it in items],
            )]
            # 洗选项（固定 seed：可重现，正确项不全在 A 位）
            rng = _random.Random(f"{CID}-{t['id']}")
            for it in stages[t["id"]][0].items:
                shuffle_options_item(it, rng)
            tasks.append(PackTask(
                id=t["id"], name=t["name"], description=t["description"],
                reward=TaskReward(base=100), estimate_minutes=15,
                knowledge_nodes=t["knowledge_nodes"],
            ))
        levels.append(PackLevel(lv=lv["lv"], title=lv["title"], stars=1, goal=lv["goal"], tasks=tasks))
    pack.levels = levels
    pack.stages = stages

    # ---- ⑥ 5C 条目 -------------------------------------------------------
    pack.outcomes = [OutcomeItem(**o) for o in OUTCOMES]

    # ---- ⑦ 课程元信息 ----------------------------------------------------
    pack.course.name = "兽医寄生虫学"
    pack.course.direction = "动物医学（兽医方向）"
    pack.course.description = "基于《兽医寄生虫学（第4版）》建设的课程：寄生学基础、流行与免疫、原虫与蠕虫病原、节肢动物与综合防控。"
    pack.course.tags = ["兽医", "寄生虫", "动物医学"]

    # ---- ⑧ 校验 + 落盘 ---------------------------------------------------
    pack = SubjectPack.model_validate(pack.model_dump())
    path = get_store().save(pack, course_id=CID)
    print("saved to:", path)
    print(f"小节正文回填率：{sec_hit}/{sec_total}")


if __name__ == "__main__":
    main()
