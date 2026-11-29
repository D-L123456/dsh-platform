import os
import json
import time
import psycopg2
import requests
from parse_docx import parse_all_chapters
from config import (
    DATABASE_URL, CHAPTER_NODE_MAP, EMBEDDING_API_URL,
    EMBEDDING_API_KEY, EMBEDDING_MODEL, LLM_API_URL,
    LLM_API_KEY, LLM_MODEL, CHUNK_SIZE, CHUNK_OVERLAP,
    IMAGE_OUTPUT_DIR
)


def get_db_conn():
    return psycopg2.connect(DATABASE_URL)


def insert_chapters(conn, chapters):
    cur = conn.cursor()
    cur.execute("TRUNCATE textbook_images, document_chunks, textbook_chapters CASCADE")
    chapter_ids = {}

    for ch_num in sorted(chapters.keys()):
        data = chapters[ch_num]
        node_ids = CHAPTER_NODE_MAP.get(ch_num, [])
        cur.execute(
            "INSERT INTO textbook_chapters (chapter_number, title, content_md, node_ids, source_file) VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (ch_num, data["title"], data["content_md"], node_ids, data["source_file"])
        )
        ch_id = cur.fetchone()[0]
        chapter_ids[ch_num] = ch_id

        for img in data["images"]:
            cur.execute(
                "INSERT INTO textbook_images (chapter_id, image_key, caption, position_index) VALUES (%s, %s, %s, %s)",
                (ch_id, img["image_key"], img["caption"], img["position_index"])
            )

    conn.commit()
    cur.close()
    return chapter_ids


def chunk_text(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    paragraphs = text.split("\n\n")
    chunks = []
    current_chunk = ""

    for para in paragraphs:
        if len(current_chunk) + len(para) + 2 > chunk_size and current_chunk:
            chunks.append(current_chunk.strip())
            if overlap > 0 and len(current_chunk) > overlap:
                current_chunk = current_chunk[-overlap:] + "\n\n" + para
            else:
                current_chunk = para
        else:
            current_chunk = current_chunk + "\n\n" + para if current_chunk else para

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    return chunks


def get_embeddings_batch(texts):
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {EMBEDDING_API_KEY}"
    }
    payload = {
        "model": EMBEDDING_MODEL,
        "input": texts
    }
    resp = requests.post(EMBEDDING_API_URL, json=payload, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return [item["embedding"] for item in data["data"]]


def insert_chunks_with_embeddings(conn, chapters, chapter_ids):
    cur = conn.cursor()
    total_chunks = 0

    for ch_num in sorted(chapters.keys()):
        data = chapters[ch_num]
        ch_id = chapter_ids[ch_num]
        node_ids = CHAPTER_NODE_MAP.get(ch_num, [])
        primary_node = node_ids[0] if node_ids else None

        chunks = chunk_text(data["content_md"])
        print(f"  Ch{ch_num}: {len(chunks)} chunks")

        batch_size = 10
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            try:
                embeddings = get_embeddings_batch(batch)
            except Exception as e:
                print(f"    Embedding error at batch {i}: {e}")
                time.sleep(2)
                continue

            for j, (chunk_text_str, embedding) in enumerate(zip(batch, embeddings)):
                chunk_idx = i + j
                node_id = primary_node
                if node_ids and len(node_ids) > 1:
                    node_id = node_ids[chunk_idx % len(node_ids)]

                emb_str = "[" + ",".join(str(x) for x in embedding) + "]"
                cur.execute(
                    "INSERT INTO document_chunks (chapter_id, node_id, chunk_text, chunk_index, embedding) VALUES (%s, %s, %s, %s, %s)",
                    (ch_id, node_id, chunk_text_str, chunk_idx, emb_str)
                )

            total_chunks += len(batch)
            conn.commit()
            time.sleep(0.5)

    conn.commit()
    cur.close()
    return total_chunks


def enhance_node_with_llm(node_id, node_name, chapter_content):
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LLM_API_KEY}"
    }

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


def enhance_all_nodes(conn, chapters):
    cur = conn.cursor()

    all_nodes = {}
    for ch_num, node_ids in CHAPTER_NODE_MAP.items():
        ch_content = chapters.get(ch_num, {}).get("content_md", "")
        for nid in node_ids:
            if nid not in all_nodes:
                all_nodes[nid] = ch_content

    print(f"\n  Enhancing {len(all_nodes)} nodes with LLM...")

    for node_id, content in all_nodes.items():
        cur.execute("SELECT name FROM knowledge_nodes WHERE id = %s", (node_id,))
        row = cur.fetchone()
        node_name = row[0] if row else node_id

        print(f"    Node {node_id}: {node_name}")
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
            print(f"      -> Updated")
        else:
            print(f"      -> Skipped (LLM error)")

        time.sleep(1)

    cur.close()


def main():
    os.makedirs(IMAGE_OUTPUT_DIR, exist_ok=True)

    print("=== Step 1: Parsing DOCX files ===")
    chapters = parse_all_chapters()
    print(f"  Parsed {len(chapters)} chapters")

    print("\n=== Step 2: Inserting chapters into database ===")
    conn = get_db_conn()
    chapter_ids = insert_chapters(conn, chapters)
    print(f"  Inserted {len(chapter_ids)} chapters")

    print("\n=== Step 3: Chunking and embedding ===")
    total_chunks = insert_chunks_with_embeddings(conn, chapters, chapter_ids)
    print(f"  Total chunks embedded: {total_chunks}")

    print("\n=== Step 4: Enhancing nodes with LLM ===")
    enhance_all_nodes(conn, chapters)

    conn.close()
    print("\n=== Done! ===")


if __name__ == "__main__":
    main()