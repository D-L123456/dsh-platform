"""5C 专家团「聚焦具体岗位 + 模拟面试」真实链路回归探针。

覆盖：建面试会话 → 按目标岗位入场探查 → 组卷 → 逐题作答/评分 → 面试报告 → 刷新回放。
不 mock LLM / 联网；服务不可用时走降级分支并打印标注。

用法：
    D:/python/python.exe tools/swarm_interview_probe.py [course_id] [student_uid] [target]
"""

from __future__ import annotations

import sys
import time
from typing import Any, Dict, List

from swarm_probe import BASE, make_token, read_sse, summarize

import httpx  # noqa: E402

#: 模拟学生的逐题作答。注意：题目由模型按真实简报动态生成，与这些固定文本未必对得上，
#: 因此分数只用于验证「逐题评分链路可用、分数在 0-100 且能落库」，不代表真实学生的水平。
ANSWERS = [
    "我理解这个岗位日常主要负责数据表的结构设计、SQL 性能排查和日常备份恢复。"
    "最看重的两类能力我认为是扎实的关系模型基础和定位慢查询的经验，而不是只会写 CRUD。",
    "课程里我掌握得最扎实的是关系模式与范式，能说明白为什么要把一张宽表拆到第三范式。"
    "放到实际工作里，这对应设计表结构时判断冗余、避免更新异常；我在闯关里做过把学生选课表拆成三张表的练习，"
    "并用主外键约束验证过插入异常是否消失。",
    "如果是索引与查询优化这类我没做过的问题，我会先复现并看执行计划，确认是全表扫描还是回表代价高，"
    "再按最左前缀原则补联合索引，最后用同一组数据对比优化前后的耗时，而不是凭感觉改 SQL。",
    "我当前能力分里最低的一块是并发控制与事务隔离，大概 13 分左右。我不会说这块已经会了，"
    "更实际的说法是：我理解脏读和不可重复读的区别，但还没独立处理过死锁，接下来准备把课程里对应的关卡补完再复评。",
    "接下来三个月我按课程包的关卡顺序来：先补齐事务与并发那两关，再做综合查询优化的关卡，"
    "最后用本课程的 5C 岗位目标逐条对照能力分，看匹配度有没有提升，而不是泛泛地说「多练习」。",
]


def main() -> int:
    course_id = sys.argv[1] if len(sys.argv) > 1 else "database"
    uid = int(sys.argv[2]) if len(sys.argv) > 2 else None
    target = " ".join(sys.argv[3:]).strip() if len(sys.argv) > 3 else "数据库管理员"
    _, token = make_token(uid)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    category = "position"
    print(f"[setup] course={course_id} target={target} mode=interview")

    with httpx.Client(timeout=300.0, headers=headers) as c:
        # 0) 目标建议来自课程包，不写死
        r = c.get(f"{BASE}/swarm/targets", params={"course_id": course_id, "category": category})
        r.raise_for_status()
        print(f"[targets] {r.json()['targets'][:5]}")

        # 1) 建面试会话
        r = c.post(f"{BASE}/swarm/sessions", json={
            "course_id": course_id, "category": category,
            "target": target, "mode": "interview",
        })
        if r.status_code != 200:
            print(f"[create] FAIL {r.status_code} {r.text[:300]}")
            return 1
        sid = r.json()["sid"]
        print(f"[create] sid={sid} mode={r.json()['session']['mode']} target={r.json()['session']['target']}")

        # 2) 入场：检索式应带上具体目标
        t0 = time.time()
        with c.stream("POST", f"{BASE}/swarm/sessions/{sid}/boot", json={}) as resp:
            if resp.status_code != 200:
                print(f"[boot] FAIL {resp.status_code} {resp.read().decode()[:300]}")
                return 1
            boot = read_sse(resp)
        print(f"[boot] {time.time() - t0:.1f}s events={summarize(boot)}")
        focus = [e for e in boot if e.get("payload", {}).get("phase") == "focus"]
        queries = [e.get("payload", {}).get("query") for e in boot
                   if e.get("type") == "tool" and e.get("payload", {}).get("query")]
        print(f"[boot] focus_frames={len(focus)} queries={queries[:2]}")
        assert focus, "入场没有按目标岗位改写检索"
        assert any(target in (q or "") for q in queries), "检索式里没有出现目标岗位"
        assert not [e for e in boot if e.get("type") == "error"], "入场流出现 error 帧"

        # 3) 组卷
        t0 = time.time()
        with c.stream("POST", f"{BASE}/swarm/sessions/{sid}/interview/start", json={}) as resp:
            if resp.status_code != 200:
                print(f"[start] FAIL {resp.status_code} {resp.read().decode()[:300]}")
                return 1
            started = read_sse(resp)
        print(f"[start] {time.time() - t0:.1f}s events={summarize(started)}")
        first = next((e for e in started if e.get("type") == "interview_question"), None)
        if not first:
            print("[start] FAIL 没有 interview_question 帧")
            return 1
        print(f"[start] Q1 [{first['payload']['dimension']}] {first['payload']['question'][:110]}")
        assert not [e for e in started if e.get("type") == "error"], "组卷流出现 error 帧"
        d = c.get(f"{BASE}/swarm/sessions/{sid}").json()
        iv = d["session"]["interview"]
        total = len(iv["questions"])
        print(f"[start] questions={total} dims={[q['dimension'] for q in iv['questions']]}")
        assert total >= 3 and iv["state"] == "asking", "服务端未正确保存题库"
        assert d["session"]["mode"] == "interview" and d["session"]["target"] == target

        # 4) 逐题作答
        for i in range(total):
            t0 = time.time()
            answer = ANSWERS[i] if i < len(ANSWERS) else ANSWERS[-1]
            with c.stream("POST", f"{BASE}/swarm/sessions/{sid}/interview/answer",
                          json={"content": answer}) as resp:
                if resp.status_code != 200:
                    print(f"[answer {i + 1}] FAIL {resp.status_code} {resp.read().decode()[:300]}")
                    return 1
                evs = read_sse(resp)
            score = next((e for e in evs if e.get("type") == "interview_score"), None)
            if not score:
                print(f"[answer {i + 1}] FAIL 没有 interview_score 帧：{summarize(evs)}")
                return 1
            p = score.get("payload", {})
            print(f"[answer {i + 1}] {time.time() - t0:.1f}s score={p.get('score')} "
                  f"degraded={p.get('degraded')} comment={str(p.get('comment'))[:70]}")
            assert 0 <= int(p.get("score", -1)) <= 100, "逐题分越界"
            assert not [e for e in evs if e.get("type") == "error"], "答题流出现 error 帧"
        d = c.get(f"{BASE}/swarm/sessions/{sid}").json()
        iv = d["session"]["interview"]
        assert iv["state"] == "finished" and len(iv["transcript"]) == total, "逐题复盘未落库"
        print(f"[answers] state={iv['state']} transcript={len(iv['transcript'])} "
              f"avg={sum(int(t['score']) for t in iv['transcript']) / total:.1f}")

        # 面试模式不允许走普通自由问答
        r = c.post(f"{BASE}/swarm/sessions/{sid}/message", json={"content": "随便问一句"})
        print(f"[guard] chat_in_interview={r.status_code}")
        assert r.status_code == 409, "面试模式没有拦截普通提问"

        # 5) 面试评审报告
        t0 = time.time()
        with c.stream("POST", f"{BASE}/swarm/sessions/{sid}/report", json={}) as resp:
            if resp.status_code != 200:
                print(f"[report] FAIL {resp.status_code} {resp.read().decode()[:300]}")
                return 1
            rep_events = read_sse(resp)
        frame = next((e for e in rep_events if e.get("type") == "report"), None)
        if not frame:
            print(f"[report] FAIL 没有 report 帧：{summarize(rep_events)}")
            return 1
        rep = frame["payload"]["report"]
        print(f"[report] {time.time() - t0:.1f}s score={rep['score']} mode={rep.get('mode')} "
              f"rubric={[(x['key'], x['score']) for x in rep['rubric']]} "
              f"transcript={len(rep.get('transcript') or [])}")
        assert rep.get("mode") == "interview", "报告未切换到面试量规"
        assert len(rep.get("transcript") or []) == total, "报告缺少逐题复盘"
        assert rep["score"] == sum(x["score"] for x in rep["rubric"]), "总分与分项不一致"

        # 6) 刷新回放：meta / 事件 / 报告都要能恢复
        d = c.get(f"{BASE}/swarm/sessions/{sid}").json()
        kinds = {e["type"] for e in d["events"]}
        print(f"[replay] status={d['session']['status']} events={len(d['events'])} "
              f"mode={d['session']['mode']} iv_state={d['session']['interview']['state']} "
              f"report_score={d['report']['score'] if d['report'] else None} "
              f"transcript={len(d['report']['transcript']) if d['report'] else 0}")
        for need in ("interview_question", "interview_score", "interview_done", "message", "report"):
            assert need in kinds, f"回放缺少 {need} 事件"
        assert d["report"] and d["report"]["mode"] == "interview", "报告未正确落库"
        assert len(d["report"]["transcript"]) == total, "刷新后逐题复盘丢失"
        assert d["report"]["score"] == rep["score"], "报告分数不一致"

    print("SWARM_INTERVIEW_PROBE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
