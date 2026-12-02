#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
纯文本脱敏清洗脚本（供 narrative-plot-audit Skill 预处理使用）
彻底删除所有 Markdown 语法、标题行、章节号、引用元数据、分隔线、加粗/斜体与异常缩进，
防止审计 Agent 借助排版/标题捷径作弊，确保评估严格基于正文情节安排本身。
"""

import argparse
import re
from pathlib import Path


def sanitize_text(raw: str) -> str:
    lines = raw.splitlines()
    out = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        # 剔除 Markdown 标题、元数据引用、分隔线、斜杠分节符
        if re.match(r"^#{1,6}\s+", s):
            continue
        if s.startswith(">") or re.match(r"^[-*_—=]{3,}$", s) or s == "/":
            continue
        # 剔除孤立章节序号行（如 "01" / "4." / "一" / "第一章"）
        if re.match(r"^(?:第[一二三四五六七八九十百千0-9]+[章节幕回]|\d{1,2}\.?|[一二三四五六七八九十]+)$", s):
            continue
        # 剥离行内 Markdown 语法
        s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
        s = re.sub(r"__(.+?)__", r"\1", s)
        s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"\1", s)
        s = re.sub(r"`([^`]+)`", r"\1", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        # 统一清理段首全角/半角缩进
        s = s.lstrip("\u3000 ")
        if s:
            out.append(s)
    return "\n\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description="剥离所有 Markdown 与标题特征，输出纯净 .txt 正文")
    parser.add_argument("input", help="输入文件或目录")
    parser.add_argument("--out-dir", required=True, help="输出纯文本目录")
    args = parser.parse_args()

    in_path = Path(args.input)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(in_path.iterdir()) if in_path.is_dir() else [in_path]
    count = 0
    for f in files:
        if f.is_file() and f.suffix.lower() in {".md", ".txt"}:
            cleaned = sanitize_text(f.read_text(encoding="utf-8"))
            target = out_dir / (f.stem + ".txt")
            target.write_text(cleaned, encoding="utf-8")
            count += 1
    print(f"Sanitized {count} files -> {out_dir}")


if __name__ == "__main__":
    main()
