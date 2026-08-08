"""解析器抽象基类。

所有文档解析器（DOCX / PDF）必须继承此基类并实现抽象方法。
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParseResult:
    """解析结果数据类。"""

    success: bool = True
    questions: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    template_name: str = ""
    ocr_used: bool = False  # 是否使用了 OCR 增强识别（PDF 文本层乱码时）


class BaseParser(ABC):
    """文档解析器抽象基类。

    子类需实现：
        - extract_text()：提取纯文本
        - extract_structure()：提取带样式信息的结构化内容
    """

    @abstractmethod
    async def extract_text(self, file_path: str) -> str:
        """从文件中提取纯文本内容。

        Args:
            file_path: 上传文件的绝对路径

        Returns:
            提取到的全部文本内容
        """
        ...

    @abstractmethod
    async def extract_structure(self, file_path: str) -> list[dict[str, Any]]:
        """从文件中提取带样式信息的结构化段落。

        Args:
            file_path: 上传文件的绝对路径

        Returns:
            段落列表，每个元素包含 {text, style, ...}
        """
        ...

    async def parse(self, file_path: str, template: dict[str, Any]) -> ParseResult:
        """执行完整的解析流程：提取 → 预处理 → 规则匹配 → 组装结果。

        Args:
            file_path: 上传文件的绝对路径
            template: 解析模板配置字典

        Returns:
            结构化的解析结果
        """
        # 1. 提取结构化内容
        paragraphs = await self.extract_structure(file_path)

        # 2. 预处理
        paragraphs = self._preprocess(paragraphs)

        # 3. 按题型区域切分
        sections = self._split_by_type(paragraphs, template)

        # 4. 逐题解析
        questions = []
        errors = []
        for section in sections:
            try:
                parsed = self._parse_questions_in_section(section, template)
                questions.extend(parsed)
            except Exception as e:
                errors.append({
                    "section_type": section.get("type", "unknown"),
                    "message": str(e),
                    "raw_text": section.get("raw_text", "")[:200],
                })

        return ParseResult(
            success=len(errors) == 0,
            questions=questions,
            errors=errors,
            template_name=template.get("name", "unknown"),
        )

    def _preprocess(self, paragraphs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """文本预处理：合并断行、统一标点。子类可覆写。"""
        return paragraphs

    def _split_by_type(
        self, paragraphs: list[dict[str, Any]], template: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """按大标题（一、单选题 / 二、多选题）切分题型区域。子类必须实现。"""
        raise NotImplementedError

    def _parse_questions_in_section(
        self, section: dict[str, Any], template: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """在单个题型区域内逐题解析。子类必须实现。"""
        raise NotImplementedError


# ── 解析结果校验与置信度标注 ────────────────────

def validate_question(q: dict[str, Any]) -> list[str]:
    """对单道题目做一致性校验，返回问题列表（空列表表示无问题）。

    校验规则（与 AGENTS.md 判分规则对齐）：
        - 题干/答案不能为空
        - 单选/多选：答案字母必须落在选项标签集合内
        - 判断题：答案必须是 正确/错误
        - 填空题：题干中的空位数量必须与答案数量一致
    """
    issues: list[str] = []
    qtype = q.get("type", "")
    stem = (q.get("stem") or "").strip()
    answer = (q.get("answer") or "").strip()
    options = q.get("options") or []

    if not stem:
        issues.append("题干为空")
    if not answer:
        issues.append("未提取到答案")

    if qtype in ("single_choice", "multi_choice"):
        labels = {str(o.get("label", "")).strip() for o in options if isinstance(o, dict)}
        if not options:
            issues.append("缺少选项")
        for o in options:
            if isinstance(o, dict) and not str(o.get("content", "")).strip():
                issues.append(f"选项 {o.get('label', '?')} 内容为空")
        letters = set(re.findall(r"[A-D]", answer.upper()))
        if letters and labels and not letters.issubset(labels):
            missing = ",".join(sorted(letters - labels))
            issues.append(f"答案 {missing} 不在选项范围内")
    elif qtype == "true_false":
        if answer and answer not in ("正确", "错误", "对", "错"):
            issues.append(f"判断题答案异常：{answer}")
    elif qtype == "fill_blank":
        blanks = stem.count("_____")
        ans_count = len([a for a in answer.split("|") if a.strip()]) if answer else 0
        if blanks and ans_count and blanks != ans_count:
            issues.append(f"题干有 {blanks} 个空，答案只有 {ans_count} 个")

    return issues


def finalize_questions(
    questions: list[dict[str, Any]],
    ocr_used: bool = False,
) -> list[dict[str, Any]]:
    """为解析出的题目附加一致性校验结果与置信度。

    - issues: validate_question 的问题列表
    - confidence: 0~1 数值。OCR 增强模式基础 0.85，纯文本模式 1.0，
      每个校验问题再扣 0.15（最低 0.05）。
    """
    for q in questions:
        issues = validate_question(q)
        q["issues"] = issues
        base = 0.85 if ocr_used else 1.0
        confidence = round(max(0.05, base - 0.15 * len(issues)), 2)
        q["confidence"] = confidence
    return questions
