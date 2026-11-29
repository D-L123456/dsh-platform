import os
import re
import hashlib
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from config import TEXTBOOK_DIR, IMAGE_OUTPUT_DIR


def parse_docx(filepath, chapter_number):
    doc = Document(filepath)
    md_lines = []
    image_info = []
    img_counter = 0

    rels = doc.part.rels
    image_rels = {}
    for rel_id, rel in rels.items():
        if "image" in rel.reltype:
            image_rels[rel_id] = rel

    for para in doc.paragraphs:
        style_name = (para.style.name or "").lower()
        text = para.text.strip()

        if not text and not para.runs:
            continue

        if "heading 1" in style_name or "heading1" in style_name:
            md_lines.append(f"\n# {text}\n")
        elif "heading 2" in style_name or "heading2" in style_name:
            md_lines.append(f"\n## {text}\n")
        elif "heading 3" in style_name or "heading3" in style_name:
            md_lines.append(f"\n### {text}\n")
        elif "heading 4" in style_name or "heading4" in style_name:
            md_lines.append(f"\n#### {text}\n")
        else:
            is_bold = any(run.bold for run in para.runs if run.text.strip())
            is_list = text.startswith(("•", "·", "-", "*", "●", "○"))
            is_numbered = bool(re.match(r'^\d+[\.、）)]', text))

            if is_list or is_numbered:
                if is_numbered:
                    text = re.sub(r'^(\d+)[\.、）)]', r'\1.', text)
                md_lines.append(f"{text}\n")
            elif is_bold and len(text) < 80:
                md_lines.append(f"\n**{text}**\n")
            else:
                md_lines.append(f"{text}\n")

        for run in para.runs:
            if run._element.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}drawing"):
                for drawing in run._element.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}drawing"):
                    blip = drawing.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}blip")
                    if blip is not None:
                        embed_id = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
                        if embed_id and embed_id in image_rels:
                            img_counter += 1
                            img_data = image_rels[embed_id].target_part.blob
                            img_ext = image_rels[embed_id].target_part.content_type.split("/")[-1]
                            if img_ext == "jpeg":
                                img_ext = "jpg"
                            img_hash = hashlib.md5(img_data).hexdigest()[:8]
                            img_filename = f"ch{chapter_number}_img{img_counter}_{img_hash}.{img_ext}"
                            img_path = os.path.join(IMAGE_OUTPUT_DIR, img_filename)
                            with open(img_path, "wb") as f:
                                f.write(img_data)
                            md_lines.append(f"\n![图片{img_counter}](/static/images/{img_filename})\n")
                            image_info.append({
                                "image_key": img_filename,
                                "caption": f"图{chapter_number}-{img_counter}",
                                "position_index": img_counter
                            })

    for table in doc.tables:
        md_lines.append("\n")
        for row_idx, row in enumerate(table.rows):
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            md_lines.append("| " + " | ".join(cells) + " |")
            if row_idx == 0:
                md_lines.append("| " + " | ".join(["---"] * len(cells)) + " |")
        md_lines.append("\n")

    content_md = "\n".join(md_lines)
    content_md = re.sub(r'\n{3,}', '\n\n', content_md)
    content_md = content_md.strip()

    return content_md, image_info


def parse_all_chapters():
    results = {}
    chapter_files = {
        1: "第1章 数据库概论.docx",
        2: "第2章 openGauss概述.docx",
        3: "第3章openGauss数据表管理.docx",
        4: "第4章 openGauss SQL语法.docx",
        5: "第5章 视图、索引和事务.docx",
        6: "第6章 存储过程、触发器和游标.docx",
        7: "第7章 openGauss数据库设计.docx",
        8: "第8章 openGauss数据库开发.docx",
        9: "第9章 openGauss迁移工具和性能调优.docx",
        10: "第10章 openGauss高阶特性.docx",
        11: "第11章 场景综合实验.docx",
    }
    for ch_num in sorted(chapter_files.keys()):
        filename = chapter_files[ch_num]
        filepath = os.path.join(TEXTBOOK_DIR, filename)
        if not os.path.exists(filepath):
            print(f"  SKIP: {filename} not found")
            continue
        print(f"  Parsing: {filename}")
        content_md, images = parse_docx(filepath, ch_num)
        results[ch_num] = {
            "chapter_number": ch_num,
            "title": filename.replace(".docx", ""),
            "content_md": content_md,
            "images": images,
            "source_file": filename,
        }
        print(f"    -> {len(content_md)} chars, {len(images)} images")
    return results


if __name__ == "__main__":
    os.makedirs(IMAGE_OUTPUT_DIR, exist_ok=True)
    results = parse_all_chapters()
    for ch, data in results.items():
        print(f"\n=== Chapter {ch}: {data['title']} ===")
        print(f"  Content length: {len(data['content_md'])} chars")
        print(f"  Images: {len(data['images'])}")
        print(f"  First 200 chars: {data['content_md'][:200]}")