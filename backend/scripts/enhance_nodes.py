import json
import time
import psycopg2
import requests
from config import (
    DATABASE_URL, CHAPTER_NODE_MAP, LLM_API_URL, LLM_API_KEY, LLM_MODEL
)


def get_db_conn():
    return psycopg2.connect(DATABASE_URL)


def enhance_node_with_llm(node_id, node_name, chapter_content):
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {LLM_API_KEY}"}
    prompt = f"""你是一个数据库教学专家。请根据以下教材内容，为知识点"{node_name}"（编号{node_id}）生成结构化的学习信息。

要求：
1. 节点描述：50-100字，概述该知识点要学什么
2. 学习内容：列出3-5个关键学习要点，用顿号分隔
3. 学习目标：50-80字，学完能达到什么能力

请严格按以下JSON格式输出，不要输出其他内容：
{{"desc": "节点描述", "content": "学习内容", "goal": "学习目标"}}

教材内容（截取）：
{chapter_content[:3000]}"""

    payload = {
        "model": LLM_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 500,
        "temperature": 0.3
    }

    try:
        resp = requests.post(LLM_API_URL, json=payload, headers=headers, timeout=60)
        resp.raise_for_status()
        result = resp.json()
        content = result["choices"][0]["message"]["content"]

        json_match = content
        if "```json" in content:
            json_match = content.split("```json")[1].split("```")[0]
        elif "```" in content:
            json_match = content.split("```")[1].split("```")[0]

        parsed = json.loads(json_match.strip())
        return parsed
    except Exception as e:
        print(f"    LLM error for {node_id}: {e}")
        return None


def main():
    conn = get_db_conn()
    cur = conn.cursor()

    cur.execute("SELECT chapter_number, content_md FROM textbook_chapters ORDER BY chapter_number")
    chapter_contents = {row[0]: row[1] for row in cur.fetchall()}

    all_nodes = {}
    for ch_num, node_ids in CHAPTER_NODE_MAP.items():
        ch_content = chapter_contents.get(ch_num, "")
        for nid in node_ids:
            if nid not in all_nodes:
                all_nodes[nid] = ch_content

    print(f"Enhancing {len(all_nodes)} nodes with LLM...")

    for node_id, content in all_nodes.items():
        cur.execute("SELECT name FROM knowledge_nodes WHERE id = %s", (node_id,))
        row = cur.fetchone()
        node_name = row[0] if row else node_id

        print(f"  Node {node_id}: {node_name}")
        result = enhance_node_with_llm(node_id, node_name, content)

        if result:
            desc = result.get("desc", "")
            learning_content = result.get("content", "")
            goal = result.get("goal", "")
            cur.execute(
                "UPDATE knowledge_nodes SET description = %s, content = %s, goal = %s WHERE id = %s",
                (desc, learning_content, goal, node_id)
            )
            conn.commit()
            print(f"    -> desc: {desc[:50]}...")
            print(f"    -> content: {learning_content[:50]}...")
            print(f"    -> goal: {goal[:50]}...")
        else:
            print(f"    -> Skipped (LLM error)")

        time.sleep(1)

    cur.close()
    conn.close()
    print("\nDone!")


if __name__ == "__main__":
    main()