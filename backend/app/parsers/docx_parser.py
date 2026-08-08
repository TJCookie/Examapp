"""DOCX 文档解析器。

使用 python-docx 提取段落文本和样式信息（加粗、字号），
通过 RuleEngine 按模板规则转为结构化题目数据。
"""

import json
from pathlib import Path
from typing import Any

from app.parsers.base import BaseParser, ParseResult, finalize_questions
from app.parsers.rule_engine import RuleEngine


class DocxParser(BaseParser):
    """DOCX 题库文件解析器。"""

    async def extract_text(self, file_path: str) -> str:
        paragraphs = await self.extract_structure(file_path)
        return "\n".join(p.get("text", "") for p in paragraphs)

    async def extract_structure(self, file_path: str) -> list[dict[str, Any]]:
        """提取 DOCX 段落文本 + 样式信息。"""
        # python-docx 是同步库，直接调用即可（文件解析本身不涉及 I/O 等待）
        from docx import Document

        doc = Document(file_path)
        paragraphs: list[dict[str, Any]] = []

        for para in doc.paragraphs:
            text = para.text.strip()
            info: dict[str, Any] = {
                "text": text,
                "bold": False,
                "font_size": None,
            }

            # 提取样式信息（取第一个 run 的样式作为段落样式参考）
            if para.runs:
                first_run = para.runs[0]
                info["bold"] = first_run.bold or False
                if first_run.font.size:
                    info["font_size"] = first_run.font.size.pt

            paragraphs.append(info)

        # ── 也提取表格中的文本 ──────────────────
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                # 表格行作为特殊段落标记
                paragraphs.append({
                    "text": "\t".join(cells),
                    "bold": False,
                    "font_size": None,
                    "is_table_row": True,
                })

        return paragraphs

    async def parse(self, file_path: str, template: dict[str, Any]) -> ParseResult:
        """执行完整解析流程。"""
        try:
            paragraphs = await self.extract_structure(file_path)
            engine = RuleEngine(template)
            result = engine.parse(paragraphs)
            finalize_questions(result["questions"], ocr_used=False)

            return ParseResult(
                success=len(result["errors"]) == 0,
                questions=result["questions"],
                errors=result["errors"],
                template_name=template.get("name", "unknown"),
            )
        except Exception as e:
            return ParseResult(
                success=False,
                questions=[],
                errors=[{"message": f"文档解析失败: {str(e)}"}],
                template_name=template.get("name", "unknown"),
            )
