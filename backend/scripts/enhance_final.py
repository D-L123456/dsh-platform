import json, time, psycopg2, requests
from config import DATABASE_URL, CHAPTER_NODE_MAP, LLM_API_URL, LLM_API_KEY, LLM_MODEL

conn = psycopg2.connect(DATABASE_URL)
cur = conn.cursor()

cur.execute("SELECT chapter_number, content_md FROM textbook_chapters ORDER BY chapter_number")
chapter_contents = {row[0]: row[1] for row in cur.fetchall()}

cur.execute("SELECT id, name FROM knowledge_nodes WHERE length(COALESCE(description,'')) < 50 AND id LIKE '%.%' ORDER BY id")
pending = cur.fetchall()
print(f"Pending: {len(pending)}")

for node_id, node_name in pending:
    ch_num = None
    for cn, nids in CHAPTER_NODE_MAP.items():
        if node_id in nids:
            ch_num = cn
            break
    if not ch_num:
        for cn, nids in CHAPTER_NODE_MAP.items():
            for nid in nids:
                if node_id.startswith(nid.split(".")[0]):
                    ch_num = cn
                    break
        if not ch_num:
            ch_num = int(node_id.split(".")[0])
    content = chapter_contents.get(ch_num, "")
    print(f"  {node_id}: {node_name}")

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {LLM_API_KEY}"}
    prompt = f'你是一个数据库教学专家。请根据以下教材内容，为知识点"{node_name}"（编号{node_id}）生成结构化的学习信息。\n\n要求：\n1. 节点描述：50-100字\n2. 学习内容：3-5个要点，顿号分隔\n3. 学习目标：50-80字\n\n严格JSON格式：\n{{"desc": "描述", "content": "内容", "goal": "目标"}}\n\n教材：\n{content[:3000]}'
    payload = {"model": LLM_MODEL, "messages": [{"role": "user", "content": prompt}], "max_tokens": 500, "temperature": 0.3}

    for attempt in range(3):
        try:
            resp = requests.post(LLM_API_URL, json=payload, headers=headers, timeout=90)
            resp.raise_for_status()
            ct = resp.json()["choices"][0]["message"]["content"]
            jm = ct
            if "```json" in ct: jm = ct.split("```json")[1].split("```")[0]
            elif "```" in ct: jm = ct.split("```")[1].split("```")[0]
            parsed = json.loads(jm.strip())
            cur.execute("UPDATE knowledge_nodes SET description=%s, content=%s, goal=%s WHERE id=%s",
                       (parsed.get("desc",""), parsed.get("content",""), parsed.get("goal",""), node_id))
            conn.commit()
            print(f"    OK: {parsed.get('desc','')[:40]}...")
            break
        except Exception as e:
            print(f"    Retry {attempt+1}: {e}")
            time.sleep(5)
    time.sleep(2)

cur.close()
conn.close()
print("Done!")