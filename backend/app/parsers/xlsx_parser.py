"""XLSX 电子表格解析器。

使用 openpyxl 逐行读取 XLSX 文件，按模板 C 的列映射规则
将每行数据转换为结构化题目。
"""

import re
import logging
from typing import Any

from openpyxl import load_workbook

from app.parsers.base import BaseParser, ParseResult, finalize_questions

logger = logging.getLogger(__name__)

# ── 选项标签提取正则 ──────────────────────
# 匹配列头中的选项标签，如 "选项A" → A, "B.选项B" → B, "C" → C
_OPTION_LABEL_RE = re.compile(r"^([A-Z])[.、)）]")  # "B.选项B" → B
_OPTION_SUFFIX_RE = re.compile(r"选项\s*([A-Z])")    # "选项A" → A
_SINGLE_LETTER_RE = re.compile(r"^([A-Z])$")          # "A" → A


class XlsxParser(BaseParser):
    """XLSX 题库文件解析器。

    按模板 C 的 column_mapping 配置识别列头并逐行解析题目。
    不依赖 RuleEngine，直接根据列映射输出结构化数据。
    """

    async def extract_text(self, file_path: str) -> str:
        """提取所有单元格文本（用制表符分隔）。"""
        wb = load_workbook(file_path, read_only=True, data_only=True)
        lines: list[str] = []
        try:
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    cells = [str(c) if c is not None else "" for c in row]
                    lines.append("\t".join(cells))
        finally:
            wb.close()
        return "\n".join(lines)

    async def extract_structure(self, file_path: str) -> list[dict[str, Any]]:
        """逐行读取，返回行字典列表。"""
        wb = load_workbook(file_path, read_only=True, data_only=True)
        rows: list[dict[str, Any]] = []
        try:
            ws = wb.active
            for row in ws.iter_rows(values_only=True):
                cells = [str(c).strip() if c is not None else "" for c in row]
                rows.append({"cells": cells, "raw": row})
        finally:
            wb.close()
        return rows

    async def parse(self, file_path: str, template: dict[str, Any]) -> ParseResult:
        """执行 XLSX 列映射解析。"""
        try:
            mapping = template.get("column_mapping", {})
            header_row = template.get("header_row", 1)  # 1-indexed
            skip_empty = template.get("skip_empty_rows", True)
            type_inference = template.get("type_inference", {})

            wb = load_workbook(file_path, read_only=True, data_only=True)
            ws = wb.active

            # ── 1. 读取标题行，构建列映射 ──────────
            all_rows = list(ws.iter_rows(values_only=True))
            wb.close()

            if not all_rows:
                return ParseResult(
                    success=False,
                    questions=[],
                    errors=[{"message": "XLSX 文件为空"}],
                    template_name=template.get("name", "unknown"),
                )

            header_idx = header_row - 1  # 0-indexed
            if header_idx >= len(all_rows):
                header_idx = 0

            headers = [str(c).strip() if c is not None else "" for c in all_rows[header_idx]]
            col_map = self._build_column_map(headers, mapping, all_rows, header_idx)

            if not col_map.get("stem") and not col_map.get("options"):
                return ParseResult(
                    success=False,
                    questions=[],
                    errors=[{"message": "未能识别到题干列或选项列，请检查 XLSX 标题行格式"}],
                    template_name=template.get("name", "unknown"),
                )

            # ── 2. 逐行解析题目 ────────────────────
            questions: list[dict[str, Any]] = []
            errors: list[dict[str, Any]] = []
            order = 0

            for row_idx, row in enumerate(all_rows):
                if row_idx == header_idx:
                    continue  # 跳过标题行

                cells = [str(c).strip() if c is not None else "" for c in row]

                # 跳过全空行
                if skip_empty and all(not c for c in cells):
                    continue

                try:
                    q = self._parse_row(cells, col_map, type_inference)
                    if q and q.get("stem"):
                        order += 1
                        q["sort_order"] = order
                        questions.append(q)
                except Exception as e:
                    errors.append({
                        "line_index": row_idx + 1,  # 1-indexed for display
                        "message": str(e),
                        "raw_text": " | ".join(cells[:8])[:300],
                    })

            finalize_questions(questions, ocr_used=False)
            return ParseResult(
                success=len(errors) == 0,
                questions=questions,
                errors=errors,
                template_name=template.get("name", "unknown"),
            )

        except Exception as e:
            logger.exception("XLSX 解析失败")
            return ParseResult(
                success=False,
                questions=[],
                errors=[{"message": f"XLSX 解析失败: {str(e)}"}],
                template_name=template.get("name", "unknown"),
            )

    # ── 列映射构建 ──────────────────────────────

    def _build_column_map(
        self,
        headers: list[str],
        mapping: dict[str, Any],
        all_rows: list[tuple] | None = None,
        header_idx: int = 0,
    ) -> dict[str, Any]:
        """根据标题行和模板映射配置，构建列索引映射。

        Args:
            headers: 标题行单元格列表
            mapping: 模板 column_mapping 配置
            all_rows: 所有数据行（用于推断无标题选项列）
            header_idx: 标题行索引

        Returns:
            {
                "type": int | None,          # 题型列索引
                "stem": int | None,          # 题干列索引
                "answer": int | None,        # 答案列索引
                "options": [(int, str), ...], # 选项列索引 + 标签列表
                "explanation": int | None,   # 解析列索引
            }
        """
        col_map: dict[str, Any] = {
            "type": None,
            "stem": None,
            "answer": None,
            "options": [],    # [(col_idx, label), ...]
            "explanation": None,
        }

        # 已分配的列索引（防止一列匹配多个字段）
        assigned: set[int] = set()
        # 已使用的选项标签
        used_labels: set[str] = set()

        # ── 选项列关键词集合 ──────────────────
        option_keywords: list[str] = mapping.get("options", [])

        for col_idx, header in enumerate(headers):
            header_str = (header or "").strip()
            if not header_str:
                continue

            # 尝试提取选项标签
            opt_label = self._extract_option_label(header_str, option_keywords)
            if opt_label is not None and col_idx not in assigned:
                col_map["options"].append((col_idx, opt_label))
                used_labels.add(opt_label)
                assigned.add(col_idx)
                continue

            header_lower = header_str.lower()

            # 检查是否为题型列
            if col_map["type"] is None and col_idx not in assigned:
                for kw in mapping.get("type", []):
                    if kw.lower() in header_lower or header_lower == kw.lower():
                        col_map["type"] = col_idx
                        assigned.add(col_idx)
                        break

            # 检查是否为题干列
            if col_map["stem"] is None and col_idx not in assigned:
                for kw in mapping.get("stem", []):
                    if kw.lower() in header_lower or header_lower == kw.lower():
                        col_map["stem"] = col_idx
                        assigned.add(col_idx)
                        break

            # 检查是否为答案列
            if col_map["answer"] is None and col_idx not in assigned:
                for kw in mapping.get("answer", []):
                    if kw.lower() in header_lower or header_lower == kw.lower():
                        col_map["answer"] = col_idx
                        assigned.add(col_idx)
                        break

            # 检查是否为解析列
            if col_map["explanation"] is None and col_idx not in assigned:
                for kw in mapping.get("explanation", []):
                    if kw.lower() in header_lower or header_lower == kw.lower():
                        col_map["explanation"] = col_idx
                        assigned.add(col_idx)
                        break

        # ── 第二遍：数据驱动推断无标题选项列 ──
        # 有些 XLSX 文件的选项列标题为空，但数据行中包含选项内容
        # 如列头: [选项A, B.选项B, 空, 空, 选项E]，中间空列实际是 C、D 选项
        if all_rows and len(all_rows) > header_idx + 1:
            max_col = len(headers)
            # 取前 5 行数据作为推断样本
            sample_rows = all_rows[header_idx + 1 : header_idx + 6]

            for col_idx in range(max_col):
                if col_idx in assigned:
                    continue

                # 从样本行中收集该列的单元格值
                samples: list[str] = []
                for row in sample_rows:
                    if col_idx < len(row):
                        val = str(row[col_idx]).strip() if row[col_idx] is not None else ""
                        if val:
                            samples.append(val)

                if not samples:
                    continue

                # 检查是否像选项内容（以字母标签开头，如 "C.xxx" 或 "C、xxx"）
                opt_label = self._infer_option_label_from_data(samples)
                if opt_label and opt_label not in used_labels:
                    col_map["options"].append((col_idx, opt_label))
                    used_labels.add(opt_label)
                    assigned.add(col_idx)

        # 选项按标签字母排序（A, B, C, D, E...）
        col_map["options"].sort(key=lambda x: x[1])

        return col_map

    @staticmethod
    def _extract_option_label(header: str, option_keywords: list[str]) -> str | None:
        """从列头文本中提取选项标签。

        Examples:
            "选项A" → "A"
            "B.选项B" → "B"
            "A" → "A"
            "题干" → None
        """
        # 1. 单字母列头：如 "A", "B", "C"
        if _SINGLE_LETTER_RE.match(header) and header in option_keywords:
            return header

        # 2. 前缀标签：如 "B.选项B", "B.xxxx"
        m = _OPTION_LABEL_RE.match(header)
        if m:
            return m.group(1)

        # 3. 后缀标签：如 "选项A", "选项 B"
        m = _OPTION_SUFFIX_RE.search(header)
        if m:
            return m.group(1)

        return None

    @staticmethod
    def _infer_option_label_from_data(samples: list[str]) -> str | None:
        """从数据样本中推断选项标签。

        检查样本数据是否以字母标签开头（如 "C.定期对栏杆..."），
        并提取该标签字母。

        Args:
            samples: 该列的前几行非空数据

        Returns:
            选项标签字母（如 "C"）或 None
        """
        if not samples:
            return None

        # 统计每行开头字母
        label_counts: dict[str, int] = {}
        for s in samples:
            m = _OPTION_LABEL_RE.match(s)
            if m:
                label = m.group(1)
                label_counts[label] = label_counts.get(label, 0) + 1

        # 如果超过一半的样本有相同的开头字母，认为是选项列
        if label_counts:
            best_label = max(label_counts, key=label_counts.get)
            if label_counts[best_label] >= len(samples) * 0.5:
                return best_label

        return None

    # ── 单行解析 ────────────────────────────────

    def _parse_row(
        self,
        cells: list[str],
        col_map: dict[str, Any],
        type_inference: dict[str, str],
    ) -> dict[str, Any] | None:
        """将一行单元格数据解析为单个题目。

        Returns:
            题目 dict 或 None（行为空时）
        """
        # ── 提取题干 ──────────────────────────
        stem = ""
        if col_map["stem"] is not None:
            stem = self._cell(cells, col_map["stem"])

        # ── 提取题型 ──────────────────────────
        qtype = "single_choice"
        if col_map["type"] is not None:
            raw_type = self._cell(cells, col_map["type"]).strip()
            qtype = type_inference.get(raw_type, "single_choice")

        # ── 提取答案 ──────────────────────────
        answer = ""
        if col_map["answer"] is not None:
            answer = self._cell(cells, col_map["answer"]).strip()

        # ── 提取选项 ──────────────────────────
        options: list[dict[str, str]] = []
        if col_map["options"]:
            for opt_idx, label in col_map["options"]:
                content = self._cell(cells, opt_idx)
                if content:
                    # 去掉选项内容中可能自带的标签前缀（如 "A.翻轨器" → "翻轨器"）
                    content = re.sub(rf"^{re.escape(label)}[.、)）]\s*", "", content)
                    options.append({"label": label, "content": content})

        # ── 提取解析 ──────────────────────────
        explanation = ""
        if col_map["explanation"] is not None:
            explanation = self._cell(cells, col_map["explanation"]).strip()

        # ── 判断题特殊处理 ────────────────────
        if qtype == "true_false" and not options:
            options = [
                {"label": "正确", "content": "正确"},
                {"label": "错误", "content": "错误"},
            ]
        # 如果判断题的选项就是"正确"/"错误"，保留原样即可
        if qtype == "true_false" and options:
            # 确保选项使用"正确"/"错误"作为 label
            normalized = []
            for i, opt in enumerate(options):
                content = opt["content"]
                if content in ("正确", "错误", "对", "错"):
                    normalized.append({"label": content, "content": content})
                else:
                    normalized.append(opt)
            if normalized:
                options = normalized

        return {
            "type": qtype,
            "stem": stem,
            "options": options if options else None,
            "answer": answer,
            "explanation": explanation or None,
            "sort_order": 0,  # 外部统一编号
        }

    @staticmethod
    def _cell(cells: list[str], index: int) -> str:
        """安全获取单元格值。"""
        if 0 <= index < len(cells):
            return cells[index]
        return ""
