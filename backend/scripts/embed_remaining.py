import os
import time
import psycopg2
import requests
from parse_docx import parse_all_chapters
from config import (
    DATABASE_URL, CHAPTER_NODE_MAP, EMBEDDING_API_URL,
    EMBEDDING_API_KEY, EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP
)


def get_db_conn():
    return psycopg2.connect(DATABASE_URL)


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
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {EMBEDDING_API_KEY}"}
    payload = {"model": EMBEDDING_MODEL, "input": texts}
    resp = requests.post(EMBEDDING_API_URL, json=payload, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return [item["embedding"] for item in data["data"]]


def main():
    conn = get_db_conn()
    cur = conn.cursor()

    cur.execute("SELECT id, chapter_number FROM textbook_chapters ORDER BY chapter_number")
    chapters_db = {row[1]: row[0] for row in cur.fetchall()}

    cur.execute("SELECT DISTINCT chapter_id FROM document_chunks")
    done_chapters = set(row[0] for row in cur.fetchall())

    chapters = parse_all_chapters()

    for ch_num in [9, 10, 11]:
        ch_id = chapters_db[ch_num]
        if ch_id in done_chapters:
            print(f"  Ch{ch_num} already done, skip")
            continue

        data = chapters[ch_num]
        node_ids = CHAPTER_NODE_MAP.get(ch_num, [])
        primary_node = node_ids[0] if node_ids else None
        chunks = chunk_text(data["content_md"])
        print(f"  Ch{ch_num}: {len(chunks)} chunks")

        batch_size = 8
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            try:
                embeddings = get_embeddings_batch(batch)
            except Exception as e:
                print(f"    Embedding error at batch {i}: {e}")
                time.sleep(3)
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

            conn.commit()
            time.sleep(1)

    cur.close()
    conn.close()
    print("Done!")


if __name__ == "__main__":
    main()