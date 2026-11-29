"""深度完善《兽医寄生虫学》(c-xjp59n) 课程包。

与 enrich_parasite_course.py（建 80 题/35 目标）互补，本脚本补齐结构缺口并扩充内容：
  1. 补 5C 的 course（课程）类定义 —— 原有 7 条 course 目标却无类别元数据，前端成孤儿；
  2. 知识图谱加前置/关联边 —— 原 168 节点 0 边，前置驱动闯关无从生效；
  3. 按教材节数细化各能力下章节权重 —— 不再均分，重点章（线虫/吸虫/球虫）权重更高；
  4. 扩充 22 道错题变式题（variant + from:<id>）+ 10 道新题。

只改 packs/c-xjp59n.yaml；不碰教材资产 / 知识库 / OCR 成果。保存前重新校验整包。
用法：D:/python/python.exe tools/complete_parasite_course.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.pack import (  # noqa: E402
    CategoryMeta, KnowledgeEdge, Provenance, QuestionItem, SubjectPack,
    normalize_sibling_weights,
)
from app.services.packs import get_store  # noqa: E402

CID = "c-xjp59n"
store = get_store()
pack = store.load(CID)
nodes = pack.knowledge.nodes
by_id = {n.id: n for n in nodes}

# ---------------------------------------------------------------------------
# 1) 5C 五类齐全：补 course，并按 课/赛/证/研/岗 规范顺序重排
# ---------------------------------------------------------------------------
cat_meta = {
    "course": CategoryMeta(label="课程", icon="📚",
                           desc="先修与后续课程衔接：达成对应能力门槛后可进入相关课程学习",
                           researchable=False),
    "competition": CategoryMeta(label="竞赛", icon="🏆", researchable=True),
    "certificate": CategoryMeta(label="证书", icon="🎖️", researchable=True),
    "research": CategoryMeta(label="科研", icon="🔬", researchable=True),
    "position": CategoryMeta(label="岗位", icon="💼", researchable=True),
}
# 保留原有非空 desc/icon/color（若有），仅补 course 与顺序
old = pack.categories or {}
pack.categories = {}
for k, meta in cat_meta.items():
    if k in old:
        cur = old[k]
        meta.icon = cur.icon or meta.icon
        meta.color = cur.color
        meta.desc = cur.desc or meta.desc
        meta.researchable = cur.researchable
    pack.categories[k] = meta

# ---------------------------------------------------------------------------
# 2) 按教材节数细化章节权重（能力直属的章；节内部仍均分由 normalize 处理）
# ---------------------------------------------------------------------------
struct = json.loads((ROOT / "backend/data/materials" / CID / "ocr/structure.json")
                    .read_text(encoding="utf-8"))
sec_count = {i + 1: len(c.get("sections") or [])
             for i, c in enumerate(struct.get("chapters") or [])}
ability_ids = {n.id for n in nodes if not n.parent}
weighted = 0
for n in nodes:
    if n.parent in ability_ids and n.id.startswith("ch-"):
        num = int(n.id.split("-")[1])
        # 1 + 节数：0 节的章也有基础权重，重点章（节多）权重更高
        n.weight = float(1 + sec_count.get(num, 0))
        weighted += 1
normalize_sibling_weights(nodes)

# ---------------------------------------------------------------------------
# 3) 知识图谱前置/关联边（依据教材章节先后与知识依赖）
# ---------------------------------------------------------------------------
prov = Provenance(agent="course-authoring", researched_at="2026-11-08",
                  evidence="依据《兽医寄生虫学（第4版）》章节先后与知识依赖关系编排",
                  confidence="high")
PREREQ = [
    ("ch-1", "ch-2"),                                   # 绪论 → 寄生虫与宿主
    ("ch-2", "ch-3"), ("ch-2", "ch-4"), ("ch-2", "ch-9"),  # 宿主/生活史 → 流行/免疫/原虫概论
    ("ch-8", "ch-9"),                                   # 分类命名 → 原虫概论
    ("ch-8", "ch-19"), ("ch-8", "ch-20"),
    ("ch-8", "ch-21"), ("ch-8", "ch-22"),               # 分类命名 → 蠕虫各章
    ("ch-3", "ch-5"), ("ch-3", "ch-6"),                 # 流行 → 诊断防控/人兽共患
    ("ch-4", "ch-5"),                                   # 免疫 → 诊断防控
    ("ch-5", "ch-25"), ("ch-5", "ch-26"),               # 诊断防控 → 螨/昆虫防治
    ("ch-23", "ch-24"), ("ch-23", "ch-25"),
    ("ch-23", "ch-26"), ("ch-23", "ch-27"),             # 节肢概论 → 蜱/螨/昆虫/舌形虫
]
# 原虫概论 → 各原虫章
PREREQ += [("ch-9", f"ch-{i}") for i in range(10, 19)]
RELATED = [
    ("ch-3", "ch-4"), ("ch-6", "ch-7"), ("ch-12", "ch-13"),
    ("ch-15", "ch-16"), ("ch-19", "ch-20"), ("ch-24", "ch-25"),
]
existing_edges = {(e.source, e.target, e.rel) for e in pack.knowledge.edges}
added_edges = 0
for src, tgt in PREREQ:
    if src in by_id and tgt in by_id and (src, tgt, "prerequisite") not in existing_edges:
        pack.knowledge.edges.append(KnowledgeEdge(source=src, target=tgt,
                                                  rel="prerequisite", provenance=prov))
        added_edges += 1
for src, tgt in RELATED:
    if src in by_id and tgt in by_id and (src, tgt, "related") not in existing_edges:
        pack.knowledge.edges.append(KnowledgeEdge(source=src, target=tgt, rel="related"))
        added_edges += 1

# ---------------------------------------------------------------------------
# 4) 错题变式题（同考点换情境；tags=variant+from:<id>，不进正常闯关序列）
# ---------------------------------------------------------------------------
VARIANTS = [
    ("1.1-0-1", "choice", {"stem": "犬是犬弓首蛔虫的终末宿主，因为蛔虫在犬体内发育为成虫并产卵。据此，判定终末宿主的依据是：", "options": ["寄生虫在其中发育为成虫或进行有性生殖", "寄生虫在其中仅以幼虫存在", "该宿主一定是人", "该宿主一定是草食动物"], "answer": 0, "explain": "终末宿主以成虫/有性生殖阶段寄生为判据，与宿主种类无关。"}),
    ("1.1-0-2", "judge", {"stem": "专性寄生虫必须依赖宿主才能完成生活史，不能长期营自由生活。", "answer": True, "explain": "专性寄生虫（obligate parasite）离不开宿主，与兼性寄生虫相对。"}),
    ("1.2-0-1", "choice", {"stem": "下列哪种蠕虫属于土源性蠕虫（生活史不需要中间宿主）？", "options": ["犬弓首蛔虫", "肝片形吸虫", "猪带绦虫", "细粒棘球绦虫"], "answer": 0, "explain": "蛔虫卵在外界直接发育为感染性虫卵，无需中间宿主；其余均需中间宿主。"}),
    ("1.2-0-2", "judge", {"stem": "土源性蠕虫的虫卵或幼虫需在外界土壤等环境中发育到感染阶段后才具感染力。", "answer": True, "explain": "土源性蠕虫在外界完成感染阶段发育，故环境温度湿度影响其流行。"}),
    ("2.1-0-1", "choice", {"stem": "下列措施中，属于控制传染源而非切断传播途径的是：", "options": ["治疗患病动物", "粪便无害化处理", "消灭中间宿主", "环境消毒"], "answer": 0, "explain": "治疗患畜是控制传染源；粪便处理、灭螺、消毒属切断传播途径。"}),
    ("2.1-0-2", "judge", {"stem": "自然疫源性寄生虫病的防控只需管理家畜，无需考虑野生动物宿主。", "answer": False, "explain": "自然疫源地依赖野生动物群落循环，防控必须兼顾野生动物宿主与媒介。"}),
    ("2.1-1-1", "multi_choice", {"stem": "调查鸡球虫病暴发时，属于切断传播途径的措施有哪些？", "options": ["清除粪便并堆肥发酵", "保持垫料干燥", "定期更换并消毒垫料", "给健康鸡紧急投喂抗菌维生素"], "answers": [0, 1, 2], "partial_credit": True, "explain": "卵囊经粪便污染环境传播，清粪、干燥、消毒垫料切断传播；维生素非传播途径措施。"}),
    ("2.2-0-1", "choice", {"stem": "带虫免疫（非消除性免疫）的典型特征是：", "options": ["体内虫体存在时对再感染有抵抗力，虫体清除后免疫力随之消失", "一旦感染即终身免疫", "只产生体液免疫", "对所有寄生虫均有交叉免疫"], "answer": 0, "explain": "带虫免疫依赖体内残存虫体持续刺激，虫体清除后免疫力消退。"}),
    ("2.2-0-3", "fill_blank", {"stem": "检查粪便中比重较大的吸虫卵常用{{1}}法；分离粪中肺线虫幼虫常用{{2}}法。", "blanks": [{"accept": ["沉淀", "自然沉淀"]}, {"accept": ["贝尔曼", "Baermann"]}], "explain": "沉淀法富集比重大的吸虫卵；贝尔曼法利用幼虫游走性分离肺线虫幼虫。"}),
    ("3.1-0-1", "choice", {"stem": "弓形虫的终末宿主是：", "options": ["猫科动物", "犬", "人", "猪"], "answer": 0, "explain": "弓形虫仅在猫科动物肠上皮完成有性生殖并排出卵囊，猫科为终末宿主。"}),
    ("3.1-0-2", "judge", {"stem": "细粒棘球绦虫的终末宿主是犬科动物，人和羊是其幼虫（棘球蚴）的中间宿主。", "answer": True, "explain": "犬科小肠寄生成虫，人/羊等组织寄生棘球蚴致包虫病。"}),
    ("3.2-0-1", "choice", {"stem": "牛巴贝斯虫（焦虫）病的传播媒介属于：", "options": ["硬蜱", "蚊", "蝇", "蚤"], "answer": 0, "explain": "巴贝斯虫经硬蜱叮咬传播，蜱是其生物性传播媒介。"}),
    ("3.2-0-3", "fill_blank", {"stem": "病原在媒介体内经历发育或增殖后才具感染力的传播称为{{1}}传播；病原仅附着媒介体表被携带的传播称为{{2}}传播。", "blanks": [{"accept": ["生物性"]}, {"accept": ["机械性"]}], "explain": "生物性传播需病原在媒介体内发育；机械性传播仅为体表携带。"}),
    ("4.1-0-1", "choice", {"stem": "鸡柔嫩艾美耳球虫病最典型的病变部位是：", "options": ["盲肠（出血性肠炎）", "肝脏", "肺脏", "脑"], "answer": 0, "explain": "柔嫩艾美耳球虫寄生盲肠，引起急性出血性盲肠炎。"}),
    ("4.1-0-2", "judge", {"stem": "隐孢子虫卵囊较小，常用改良抗酸染色法染色后镜检进行粪便学诊断。", "answer": True, "explain": "改良抗酸染色卵囊呈红色，是隐孢子虫病常用粪检方法。"}),
    ("4.2-0-1", "choice", {"stem": "肝片形吸虫生活史中，毛蚴侵入并在其中发育为尾蚴的第一中间宿主是：", "options": ["椎实螺（淡水螺）", "湖北钉螺", "蚯蚓", "蚤"], "answer": 0, "explain": "肝片形吸虫第一中间宿主为椎实螺；钉螺是日本血吸虫的中间宿主。"}),
    ("4.2-0-2", "judge", {"stem": "日本分体吸虫（血吸虫）的唯一中间宿主是湖北钉螺。", "answer": True, "explain": "日本血吸虫毛蚴必须侵入湖北钉螺才能发育为尾蚴。"}),
    ("5.1-0-1", "choice", {"stem": "硬蜱吸血习性的特点是：", "options": ["吸血时间长（数天），一生通常吸血一次", "吸血时间短（数分钟），一生多次吸血", "完全不吸血", "只在夜间吸血"], "answer": 0, "explain": "硬蜱吸血缓慢持续数天，软蜱吸血快速且多次。"}),
    ("5.1-0-2", "judge", {"stem": "犬疥螨病常引起剧烈瘙痒，病变多始于耳缘、肘部等少毛处。", "answer": True, "explain": "疥螨挖掘表皮隧道致剧痒，好发少毛部位；蠕形螨寄生毛囊皮脂腺。"}),
    ("5.1-1-1", "multi_choice", {"stem": "伊维菌素（大环内酯类）对下列哪些寄生虫有效？", "options": ["消化道线虫", "疥螨、蜱等节肢动物", "吸虫", "绦虫"], "answers": [0, 1], "partial_credit": True, "explain": "伊维菌素对线虫和节肢动物有效，对吸虫、绦虫通常无效。"}),
    ("5.2-0-1", "choice", {"stem": "「成熟前驱虫」在寄生虫发育为成虫、大量产卵之前给药，其主要意义是：", "options": ["减少虫卵对外界环境的污染", "彻底清除所有幼虫", "替代粪便管理", "提高动物采食量"], "answer": 0, "explain": "成熟前驱虫阻断虫卵排出，降低环境再感染压力。"}),
    ("5.2-0-2", "judge", {"stem": "为延缓抗药性，应轮换使用不同作用机理的驱虫药，避免长期单一用药。", "answer": True, "explain": "轮换/穿梭用药是抗药性管理核心策略。"}),
]

# ---------------------------------------------------------------------------
# 5) 新题（每任务 1 道单选，加深覆盖；进正常闯关序列）
# ---------------------------------------------------------------------------
NEW_ITEMS = [
    ("1.1", {"stem": "寄生虫按寄生时间长短分类，整个生活史几乎终生不离宿主的称为：", "options": ["永久性寄生虫", "暂时性寄生虫", "兼性寄生虫", "偶然寄生虫"], "answer": 0, "explain": "永久性寄生虫终生依赖宿主；暂时性如蚊蝇仅吸血时接触。"}),
    ("1.2", {"stem": "生物源性蠕虫与土源性蠕虫的根本区别在于：", "options": ["生活史是否需要中间宿主", "虫体大小", "寄生部位", "是否产生虫卵"], "answer": 0, "explain": "生物源性需中间宿主，土源性在外界直接发育，这是两类蠕虫的本质差异。"}),
    ("2.1", {"stem": "群体寄生虫感染率（阳性率）的计算方式是：", "options": ["阳性个体数 / 检查总数 × 100%", "虫卵总数 / 检查总数", "死亡数 / 阳性数", "治愈数 / 感染数"], "answer": 0, "explain": "感染率是阳性个体占检查总数比例；平均感染强度另计。"}),
    ("2.2", {"stem": "饱和盐水漂浮法最适合检查：", "options": ["比重较小的线虫卵和球虫卵囊", "比重大的吸虫卵", "肺线虫幼虫", "血液原虫"], "answer": 0, "explain": "漂浮法利用比重差富集轻的线虫卵/卵囊；吸虫卵用沉淀法。"}),
    ("3.1", {"stem": "预防人体包虫病的关键措施是：", "options": ["防止犬粪污染饲料饮水并定期给犬驱虫", "多吃生肉", "接触犬后不洗手", "给羊接种"], "answer": 0, "explain": "阻断犬（终末宿主）→人/羊（中间宿主）传播链是包虫病防控核心。"}),
    ("3.2", {"stem": "下列属于生物性传播（病原需在媒介体内发育）的是：", "options": ["蚊传播犬心丝虫", "蝇机械携带虫卵", "蜱体表机械携带病原", "尘埃传播卵囊"], "answer": 0, "explain": "犬心丝虫微丝蚴需在蚊体内发育为感染性幼虫，属生物性传播。"}),
    ("4.1", {"stem": "艾美耳球虫卵囊在外界适宜条件下完成什么过程后才具感染力？", "options": ["孢子化（形成孢子囊与子孢子）", "孵化出幼虫", "二分裂增殖", "形成组织包囊"], "answer": 0, "explain": "卵囊需在外界孢子化后才具感染力，这是球虫病环境传播的关键。"}),
    ("4.2", {"stem": "猪带绦虫的感染阶段「囊尾蚴」主要寄生于猪的：", "options": ["横纹肌（肌肉）", "肝脏", "脑", "血液"], "answer": 0, "explain": "囊尾蚴寄生于猪横纹肌，即「米猪肉」；人食入可感染成虫。"}),
    ("5.1", {"stem": "伊维菌素类驱虫药对下列哪类寄生虫通常无效？", "options": ["吸虫和绦虫", "线虫", "疥螨", "蜱"], "answer": 0, "explain": "大环内酯类对线虫与节肢动物有效，对吸虫绦虫无效。"}),
    ("5.2", {"stem": "粪卵减少试验（FECRT）主要用于：", "options": ["评估驱虫药疗效并监测抗药性", "诊断弓形虫病", "计数血液原虫", "检测血清抗体"], "answer": 0, "explain": "FECRT 比较驱虫前后粪卵数，评价疗效与抗药性。"}),
]

# ---- 落地变式题与新题 ----
all_item_ids = {it.id for sts in pack.stages.values() for st in sts for it in st.items}
stage_of_item = {}
for tid, sts in pack.stages.items():
    for st in sts:
        for it in st.items:
            stage_of_item[it.id] = (tid, st)

added_var = 0
for orig_id, typ, payload in VARIANTS:
    vid = f"v-{orig_id}"
    if vid in all_item_ids or orig_id not in stage_of_item:
        continue
    tid, st = stage_of_item[orig_id]
    st.items.append(QuestionItem(id=vid, type=typ, payload=payload,
                                 tags=["variant", f"from:{orig_id}"],
                                 generated_by="course-authoring"))
    all_item_ids.add(vid)
    added_var += 1

added_new = 0
for tid, payload in NEW_ITEMS:
    nid = f"{tid}-0-5"
    sts = pack.stages.get(tid)
    if not sts or nid in all_item_ids:
        continue
    sts[0].items.append(QuestionItem(id=nid, type="choice", payload=payload,
                                     generated_by="course-authoring"))
    all_item_ids.add(nid)
    added_new += 1

# ---------------------------------------------------------------------------
# 校验并保存
# ---------------------------------------------------------------------------
validated = SubjectPack.model_validate(pack.model_dump(mode="json"))
store.save(validated, course_id=CID)
print(f"course 类别: {'course' in validated.categories} | 5C 类数={len(validated.categories)}")
print(f"权重细化章数={weighted} | 新增边={added_edges}（总边={len(validated.knowledge.edges)}）")
print(f"变式题={added_var} | 新题={added_new}")
print("stats:", json.dumps(validated.stats(), ensure_ascii=False))
print("已保存 packs/c-xjp59n.yaml")