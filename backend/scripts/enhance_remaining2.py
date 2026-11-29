import json, time, psycopg2, requests
from config import DATABASE_URL, CHAPTER_NODE_MAP, LLM_API_URL, LLM_API_KEY, LLM_MODEL

conn = psycopg2.connect(DATABASE_URL)
cur = conn.cursor()

cur.execute("SELECT chapter_number, content_md FROM textbook_chapters ORDER BY chapter_number")
chapter_contents = {row[0]: row[1] for row in cur.fetchall()}

cur.execute("SELECT id, name FROM knowledge_nodes WHERE length(COALESCE(description,'')) < 50 AND id LIKE '%.%' ORDER BY id")
pending = cur.fetchall()
print(f"Pending nodes: {len(pending)}")

for node_id, node_name in pending:
    ch_num = None
    for cn, nids in CHAPTER_NODE_MAP.items():
        if node_id in nids:
            ch_num = cn
            break
    if not ch_num:
        continue
    content = chapter_contents.get(ch_num, "")
    print(f"  {node_id}: {node_name}")

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {LLM_API_KEY}"}
    prompt = f'你是一个数据库教学专家。请根据以下教材内容，为知识点"{node_name}"（编号{node_id}）生成结构化的学习信息。\n\n要求：\n1. 节点描述：50-100字，概述该知识点要学什么\n2. 学习内容：列出3-5个关键学习要点，用顿号分隔\n3. 学习目标：50-80字，学完能达到什么能力\n\n请严格按以下JSON格式输出，不要输出其他内容：\n{{"desc": "节点描述", "content": "学习内容", "goal": "学习目标"}}\n\n教材内容（截取）：\n{content[:3000]}'
    payload = {"model": LLM_MODEL, "messages": [{"role": "user", "content": prompt}], "max_tokens": 500, "temperature": 0.3}

    success = False
    for attempt in range(3):
        try:
            resp = requests.post(LLM_API_URL, json=payload, headers=headers, timeout=90)
            resp.raise_for_status()
            result = resp.json()
            ct = result["choices"][0]["message"]["content"]
            jm = ct
            if "```json" in ct:
                jm = ct.split("```json")[1].split("```")[0]
            elif "```" in ct:
                jm = ct.split("```")[1].split("```")[0]
            parsed = json.loads(jm.strip())
            desc = parsed.get("desc", "")
            lc = parsed.get("content", "")
            goal = parsed.get("goal", "")
            cur.execute("UPDATE knowledge_nodes SET description=%s, content=%s, goal=%s WHERE id=%s", (desc, lc, goal, node_id))
            conn.commit()
            print(f"    OK: {desc[:40]}...")
            success = True
            break
        except Exception as e:
            print(f"    Attempt {attempt+1} ERR: {e}")
            time.sleep(5)

    if not success:
        print(f"    FAILED after 3 attempts")

    time.sleep(2)

cur.close()
conn.close()
print("Done!")