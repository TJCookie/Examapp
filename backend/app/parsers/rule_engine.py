"""规则匹配引擎。

将文档解析器提取的结构化段落列表，按模板规则转换为题目数据。
支持标准中文考试题型：填空题、判断题、单选题、多选题、简答题。

核心解析逻辑：
- 填空题：答案夹在连续空格之间（如 "必须  纳入天窗   不得" → 答案 "纳入天窗"）
- 判断题：答案在文末括号内（如 "（ A  ）" → A=正确, B=错误）
- 单选题：答案在题干括号内（如 "（ D  ）"），选项在后续行
- 多选题：答案在题干括号内（如 "（ A、B  ）" 或 "（ ABC  ）"），选项在后续行
- 简答题：答案以 "答：" 开头的内容
"""

import re
import logging
from typing import Any

logger = logging.getLogger(__name__)


# ── 题型检测关键词 ──────────────────────────
TYPE_KEYWORDS = [
    ("填空", "fill_blank"),
    ("判断", "true_false"),
    ("单选", "single_choice"),
    ("多选", "multi_choice"),
    ("简答", "short_answer"),
    ("问答", "short_answer"),
    ("绘图", "short_answer"),  # 绘图题暂当简答处理
    ("论述", "short_answer"),
]


def detect_question_type(line: str) -> str | None:
    """从标题行检测题型。返回类型标识符或 None。"""
    for keyword, qtype in TYPE_KEYWORDS:
        if keyword in line:
            return qtype
    return None


# ── 题干中的答案提取正则 ────────────────────

# 判断题：提取末尾括号中的 A 或 B
TF_ANSWER_RE = re.compile(r'[（(]\s*([AB])\s*[）)]\s*$')

# 选择题（单选/多选）：提取题干中的答案，如 ( D ), （ A、B ）, ( ABC ), （C,D）
# 支持各种括号和分隔符组合
CHOICE_ANSWER_RE = re.compile(
    r'[（(]\s*([A-D\s、，,]+?)\s*[）)]'
)

# 去除题干中的答案标注（括号及内容）
CLEAN_ANSWER_BRACKET_RE = re.compile(r'\s*[（(]\s*[A-D\s、，,]*\s*[）)]')


class RuleEngine:
    """基于模板规则的题目解析引擎。

    工作流程：
        1. 将结构化段落预处理为文本行（保留空行作为分隔）
        2. 按题型大标题切分 section（支持加粗检测）
        3. 按题号正则切分单道题目
        4. 逐题提取题干、选项、答案、解析
    """

    def __init__(self, template: dict[str, Any]):
        self.template = template
        self.question_patterns = template.get("question_patterns", {})

    # ── 公开接口 ──────────────────────────────

    def parse(self, paragraphs: list[dict[str, Any]]) -> dict[str, Any]:
        """主入口：段落列表 → 题目列表 + 错误列表。

        Returns:
            {"questions": [...], "errors": [...]}
        """
        # 1. 用结构化信息切分 section（利用加粗检测标题）
        sections = self._split_by_type_structured(paragraphs)

        if not sections:
            # 回退：用纯文本行切分
            lines = self._to_text_lines(paragraphs)
            sections = self._split_by_type(lines)
            if not sections:
                sections = [{"type": "unknown", "lines": lines}]

        # 2. 逐 section 解析题目
        all_questions: list[dict[str, Any]] = []
        all_errors: list[dict[str, Any]] = []

        for section in sections:
            result = self._parse_section(section)
            all_questions.extend(result["questions"])
            all_errors.extend(result["errors"])

        # 3. 重新编排 sort_order
        for i, q in enumerate(all_questions):
            q["sort_order"] = i + 1

        return {"questions": all_questions, "errors": all_errors}

    # ── 预处理 ────────────────────────────────

    @staticmethod
    def _to_text_lines(paragraphs: list[dict[str, Any]]) -> list[str]:
        """将结构化段落转为纯文本行列表。"""
        lines: list[str] = []
        for p in paragraphs:
            text = p.get("text", "").strip()
            if not text:
                lines.append("")
                continue
            lines.append(text)
        return lines

    # ── 结构化题型切分（利用加粗信息）─────────

    def _split_by_type_structured(
        self, paragraphs: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """利用段落的 bold 属性检测题型标题，切分 section。"""
        sections: list[dict[str, Any]] = []
        current_lines: list[str] = []
        current_type = "unknown"
        current_bold = False

        for p in paragraphs:
            text = p.get("text", "").strip()
            bold = p.get("bold", False) or False

            # 检查是否为加粗的题型标题
            if bold and text:
                qtype = detect_question_type(text)
                if qtype:
                    # 保存上一个 section
                    if current_lines:
                        sections.append({
                            "type": current_type,
                            "lines": current_lines,
                        })
                    current_lines = []
                    current_type = qtype
                    current_bold = True
                    continue

            current_bold = bold
            if text:
                current_lines.append(text)
            else:
                current_lines.append("")

        # 最后一个 section
        if current_lines:
            sections.append({
                "type": current_type,
                "lines": current_lines,
            })

        return sections

    # ── 纯文本题型切分（回退方案）─────────────

    def _split_by_type(self, lines: list[str]) -> list[dict[str, Any]]:
        """按大标题（一、单选题 / 二、多选题等）切分题型区域。"""
        type_markers: list[str] = self.question_patterns.get("type_markers", [])
        if not type_markers:
            return []

        sections: list[dict[str, Any]] = []
        current_section_lines: list[str] = []
        current_type = "unknown"

        for line in lines:
            matched = None
            for marker in type_markers:
                if marker in line:
                    matched = marker
                    break

            if matched:
                if current_section_lines:
                    sections.append({
                        "type": current_type,
                        "lines": current_section_lines,
                    })
                current_section_lines = []
                current_type = self._infer_type(matched)
            else:
                current_section_lines.append(line)

        if current_section_lines:
            sections.append({
                "type": current_type,
                "lines": current_section_lines,
            })

        return sections

    @staticmethod
    def _infer_type(marker: str) -> str:
        """从题型标题推断题型标识。"""
        qtype = detect_question_type(marker)
        return qtype or "single_choice"

    # ── Section 内解析 ────────────────────────

    def _parse_section(self, section: dict[str, Any]) -> dict[str, Any]:
        """解析单个题型区域内的所有题目。"""
        lines = section["lines"]
        qtype = section["type"]

        # 跳过未知类型的前言（如文档标题）
        if qtype == "unknown":
            # 检查是否包含有效的题目编号
            qnum_regex_str = self.question_patterns.get(
                "question_number_regex", r"^\d+[.、．)）]"
            )
            qnum_re = re.compile(qnum_regex_str)
            has_questions = any(qnum_re.match(l.strip()) for l in lines if l.strip())
            if not has_questions:
                return {"questions": [], "errors": []}

        # 按题号切分题目块
        blocks = self._split_into_question_blocks(lines)

        questions: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        for idx, block in enumerate(blocks):
            try:
                q = self._extract_question(block, qtype)
                if q:
                    q["type"] = qtype
                    questions.append(q)
            except Exception as e:
                errors.append({
                    "line_index": idx,
                    "message": str(e),
                    "raw_text": "\n".join(block[:5])[:300],
                })

        return {"questions": questions, "errors": errors}

    def _split_into_question_blocks(self, lines: list[str]) -> list[list[str]]:
        """按题号正则将文本行切分为题目块。

        题号格式：1、  1.  1．  1)  1）
        """
        qnum_regex_str = self.question_patterns.get(
            "question_number_regex", r"^\d+[.、．)）]"
        )
        qnum_re = re.compile(qnum_regex_str)

        blocks: list[list[str]] = []
        current_block: list[str] = []

        for line in lines:
            stripped = line.strip()
            if qnum_re.match(stripped):
                if current_block:
                    blocks.append(current_block)
                current_block = [line]
            else:
                if current_block or stripped:
                    current_block.append(line)

        if current_block:
            blocks.append(current_block)

        return blocks

    # ── 单题提取（核心逻辑）───────────────────

    def _extract_question(
        self, block: list[str], qtype: str
    ) -> dict[str, Any] | None:
        """从单个题目文本块中提取：题干、选项、答案、解析。

        根据题型使用不同的提取策略：
        - fill_blank: 答案在连续空格之间
        - true_false: 答案在文末括号 (A/B)
        - single_choice / multi_choice: 答案在题干括号，选项在后续行
        - short_answer: 答案以 "答：" 开头
        """
        if not block:
            return None

        # 去除题号前缀，得到题干首行
        qnum_regex_str = self.question_patterns.get(
            "question_number_regex", r"^\d+[.、．)）]"
        )
        first_line = block[0].strip()
        stem_first = re.sub(rf"^{qnum_regex_str}\s*", "", first_line)

        # 收集所有行
        remaining_lines = [l.strip() for l in block[1:] if l.strip()]
        all_text = "\n".join([stem_first] + remaining_lines)

        if qtype == "fill_blank":
            return self._extract_fill_blank(stem_first, remaining_lines)
        elif qtype == "true_false":
            return self._extract_true_false(stem_first, remaining_lines)
        elif qtype in ("single_choice", "multi_choice"):
            return self._extract_choice(stem_first, remaining_lines, qtype, all_text)
        elif qtype == "short_answer":
            return self._extract_short_answer(stem_first, remaining_lines)
        else:
            # 通用回退：使用传统答案/解析关键词提取
            return self._extract_generic(stem_first, remaining_lines, all_text)

    # ── 填空题解析 ────────────────────────────

    def _extract_fill_blank(
        self, stem_first: str, remaining_lines: list[str]
    ) -> dict[str, Any]:
        """解析填空题。

        答案被连续空格（2个及以上）夹在中间。
        示例："都必须  纳入天窗   不得利用列车间隔进行"
        提取 "纳入天窗" 作为答案，题干替换为 "都必须 _____ 不得利用列车间隔进行"。

        多个空：答案用 | 分隔。
        """
        # 合并题干行（填空题通常只有一行，但以防万一）
        extra = " ".join(remaining_lines) if remaining_lines else ""
        full_text = (stem_first + " " + extra).strip() if extra else stem_first

        # 提取答案：被 ≥2 个空格包围的文本
        answers = self._find_blank_answers(full_text)

        if not answers:
            # 没有检测到空格包围的答案 → 整行作为题干，答案为空
            return {
                "stem": full_text,
                "options": None,
                "answer": "",
                "explanation": None,
                "sort_order": 0,
            }

        # 构建干净的题干（用 _____ 替换答案）
        stem = full_text
        for ans in answers:
            escaped = re.escape(ans)
            # 尝试1：答案前有 ≥2 空格（空格在左）
            # 尝试2：答案后有 ≥2 空格（空格在右）
            new_stem = re.sub(
                r'\s{2,}' + escaped + r'\s+',
                ' _____ ',
                stem,
                count=1,
            )
            if new_stem == stem:
                # 尝试反向：答案后有 ≥2 空格
                new_stem = re.sub(
                    escaped + r'\s{2,}',
                    ' _____ ',
                    stem,
                    count=1,
                )
            stem = new_stem
        # 清理多余空格
        stem = re.sub(r'\s{2,}', ' ', stem).strip()
        stem = re.sub(r'\s*_____\s*', ' _____ ', stem).strip()
        # 合并连续的 _____
        stem = re.sub(r'_____\s*_____', '_____', stem)

        answer = "|".join(answers)

        return {
            "stem": stem,
            "options": None,
            "answer": answer,
            "explanation": None,
            "sort_order": 0,
        }

    @staticmethod
    def _find_blank_answers(text: str) -> list[str]:
        """从文本中提取被连续空格包围的答案文本。

        策略：找出所有 ≥2 空格的位置，相邻空格区间之间的非标点文本即为答案。
        只保留包含中文/字母/数字且不是纯标点的片段。
        对于只有单个 ≥2 空格区间的文本，检查空格前后的词是否为答案。
        """
        # 找出所有 ≥2 空格的位置
        space_runs = list(re.finditer(r'\s{2,}', text))

        if not space_runs:
            return []

        answers: list[str] = []

        # ── 1. 提取相邻空格区间之间的文本（多空情况）──
        for i in range(len(space_runs) - 1):
            between_start = space_runs[i].end()
            between_end = space_runs[i + 1].start()
            between = text[between_start:between_end].strip()
            if between and re.search(r'[一-鿿\w]', between):
                # 过滤纯标点连接符和单字连词（如 "、"  "，"  "."  "及"  "和"）
                stripped = between.strip()
                if re.match(r'^[\s，。；、,\.;：:！!？?]+$', stripped):
                    continue
                if stripped in ('及', '和', '与', '或', '且', '并'):
                    continue
                if stripped not in answers:
                    answers.append(stripped)

        # ── 2. 单个空格区间：提取两侧的"词" ──────
        if not answers and len(space_runs) == 1:
            m = space_runs[0]
            # 左侧：找到最近的一个空格（单空格）或标点
            before = text[:m.start()]
            last_boundary = -1
            for ch_idx in range(len(before) - 1, -1, -1):
                if before[ch_idx] in (' ', '，', '。', '；', '、', '：', ':', '（', '('):
                    last_boundary = ch_idx
                    break
            if last_boundary >= 0:
                candidate = before[last_boundary + 1:].strip()
                if candidate and 2 <= len(candidate) <= 20 and re.search(r'[一-鿿\w]', candidate):
                    answers.append(candidate)
            if not answers:
                # 右侧：找到下一个空格或标点
                after = text[m.end():]
                match = re.match(r'([^\s，。；、,\.;]+)', after)
                if match:
                    candidate = match.group(1)
                    if candidate and 2 <= len(candidate) <= 15 and re.search(r'[一-鿿\w]', candidate):
                        answers.append(candidate)

        return answers

    # ── 判断题解析 ────────────────────────────

    def _extract_true_false(
        self, stem_first: str, remaining_lines: list[str]
    ) -> dict[str, Any]:
        """解析判断题。

        答案在文末括号中：A 表示正确，B 表示错误。
        示例：1．铁路信号分为昼间、夜间及昼夜通用信号。（ A  ）
        """
        # 合并文本
        full_text = stem_first
        if remaining_lines:
            full_text = stem_first + " " + " ".join(remaining_lines)

        # 提取答案
        answer = ""
        m = TF_ANSWER_RE.search(full_text)
        if m:
            letter = m.group(1).strip()
            answer = "正确" if letter == "A" else "错误"
            # 从题干中移除答案标注
            stem = TF_ANSWER_RE.sub("", full_text).strip()
            # 清理尾部标点
            stem = re.sub(r'[（(]\s*[）)]\s*$', '', stem).strip()
        else:
            # 尝试匹配 "正确" 或 "错误" 文本
            if re.search(r'[（(]\s*正确\s*[）)]', full_text):
                answer = "正确"
                stem = re.sub(r'\s*[（(]\s*正确\s*[）)]', '', full_text).strip()
            elif re.search(r'[（(]\s*错误\s*[）)]', full_text):
                answer = "错误"
                stem = re.sub(r'\s*[（(]\s*错误\s*[）)]', '', full_text).strip()
            else:
                stem = full_text

        options = [
            {"label": "正确", "content": "正确"},
            {"label": "错误", "content": "错误"},
        ]

        return {
            "stem": stem,
            "options": options,
            "answer": answer,
            "explanation": None,
            "sort_order": 0,
        }

    # ── 选择题解析（单选/多选）───────────────

    def _extract_choice(
        self,
        stem_first: str,
        remaining_lines: list[str],
        qtype: str,
        all_text: str,
    ) -> dict[str, Any]:
        """解析单选题/多选题。

        答案在题干括号中：( D ), （ A、B ）, ( ABC ), （B,C）
        选项在后续行，每行以字母开头，或用 tab 分隔多个选项。
        支持 stem 中内嵌选项（tab 分隔）的格式。
        """
        # ── 1. 区分题干行和选项行 ──────────────
        option_regex_str = self.question_patterns.get(
            "option_regex", r"^[A-Z][.、．)）]"
        )
        option_re = re.compile(option_regex_str)

        stem_lines: list[str] = []
        option_lines: list[str] = []

        # 检查 stem_first 是否内嵌 tab/多空格分隔的选项
        inline_opts = self._parse_tab_separated_options(stem_first)
        if inline_opts and len(inline_opts) >= 2:
            # 找到选项中第一个的位置，切掉选项部分
            first_label = inline_opts[0]["label"]
            first_content = re.escape(inline_opts[0]["content"][:8])
            m = re.search(
                r'(?:\s{2,}|\t)' + re.escape(first_label) + r'\s+' + first_content,
                stem_first,
            )
            if m:
                option_text = stem_first[m.start():]
                stem_first = stem_first[:m.start()].strip()
                option_lines.append(option_text)

        stem_lines.append(stem_first)

        for line in remaining_lines:
            if option_re.match(line):
                option_lines.append(line)
            else:
                # 非选项行也可能是 tab 分隔多选项（如 "A  xxx    B  yyy"）
                if not option_lines:
                    tabs = self._parse_tab_separated_options(line)
                    if tabs and len(tabs) >= 2:
                        option_lines.append(line)
                        continue
                if option_lines and not re.match(
                    r'^(答案|参考答案|解析|详解)[：:]', line.strip()
                ):
                    # 选项内容续行（如跨行选项 "强√"）追加到上一个选项
                    option_lines[-1] = f"{option_lines[-1]} {line}".strip()
                    continue
                stem_lines.append(line)

        stem = " ".join(stem_lines).strip()

        # ── 2. 从题干中提取答案 ──────────────
        answer = ""
        m = CHOICE_ANSWER_RE.search(stem)
        if m:
            raw = m.group(1).strip()
            letters = re.findall(r'[A-D]', raw)
            answer = "".join(letters)

            # 从题干中移除答案标注
            stem = CHOICE_ANSWER_RE.sub("", stem, count=1).strip()
            stem = re.sub(r'\s*[（(]\s*[）)]\s*', '', stem).strip()

        # ── 3. 解析选项 ─────────────────────
        options = self._parse_options(option_lines)

        # 回退：从 all_text 解析
        if not options:
            options = self._parse_tab_separated_options(all_text)

        # 如果解析出选项，清理 stem 尾部的选项文本
        if options and option_lines:
            # stem 应该不包含选项文本（选项已在 option_lines 中）
            pass

        return {
            "stem": stem,
            "options": options if options else None,
            "answer": answer,
            "explanation": None,
            "sort_order": 0,
        }

    @staticmethod
    def _parse_options(
        option_lines: list[str], stem_line: str = ""
    ) -> list[dict[str, str]]:
        """从选项行列表中解析选项。

        支持两种格式：
        1. 每行一个选项：A  内容 / A、内容 / A.内容
        2. 一行多个选项（tab/空格分隔）：A  内容1    B  内容2    C  内容3    D  内容4
        """
        if not option_lines:
            return []

        # ── 先尝试作为 tab/多空格分隔的多选项行 ──
        # 合并多行（用 tab 保留原有分隔）
        combined = "\t".join(option_lines)
        tabbed = RuleEngine._parse_tab_separated_options(combined)
        if tabbed and len(tabbed) >= 2:
            return tabbed

        # ── 回退：每行一个选项 ──────────────────
        options: list[dict[str, str]] = []
        for line in option_lines:
            m = re.match(r'^([A-D])\s*[.、．)）]?\s*(.+)', line)
            if m:
                label = m.group(1)
                content = RuleEngine._clean_option_content(m.group(2))
                if label not in [o['label'] for o in options]:
                    options.append({"label": label, "content": content})

        return options

    @staticmethod
    def _clean_option_content(content: str) -> str:
        """清理选项内容：去除行尾的答案标记（√ 等）。"""
        return re.sub(r'[√✓✔]\s*$', '', content).strip()

    @staticmethod
    def _parse_tab_separated_options(text: str) -> list[dict[str, str]]:
        """从 tab 或大量空格分隔的文本中解析选项。

        示例："A  8          B  12          C  18           D  24"
        示例："stem\tA  安全第一\tB  质量第一\tC  标准第一\tD  质量为先"

        策略：
        1. 按 tab 分割（选项之间常用 tab）
        2. 如果 tab 分割后只有一段，尝试用 2+ 空格分割
        3. 每段解析 "A  content" 或 "A.content" 格式
        """
        options: list[dict[str, str]] = []

        # 通用的选项段检测：A-D 后跟分隔符或空格或直接中文
        def _is_option_start(part: str) -> bool:
            return bool(re.match(r'^[A-D](?:[.、．)）]|\s|[一-鿿])', part))

        # ── 策略1：按 tab 分割 ──────────────────
        tab_parts = text.split('\t')
        if len(tab_parts) >= 2:
            option_parts = [p.strip() for p in tab_parts if _is_option_start(p.strip())]
            if len(option_parts) >= 2:
                for part in option_parts:
                    m = re.match(r'^([A-D])\s*[.、．)）]?\s*(.+)', part)
                    if m:
                        label = m.group(1)
                        content = RuleEngine._clean_option_content(m.group(2))
                        if label not in [o['label'] for o in options]:
                            options.append({"label": label, "content": content})
                if options:
                    return options

        # ── 策略2：按 2+ 空格分割 ────────────────
        space_parts = re.split(r'\s{2,}', text)
        for part in space_parts:
            part = part.strip()
            if not part:
                continue
            m = re.match(r'^([A-D])\s*[.、．)）]?\s*(.+)', part)
            if m:
                label = m.group(1)
                content = RuleEngine._clean_option_content(m.group(2))
                # 清理 content 中可能残留的其他选项
                content = re.sub(
                    r'\s{2,}[A-D]\s*[.、．)）]?\s*.+$', '', content
                ).strip()
                if label not in [o['label'] for o in options]:
                    options.append({"label": label, "content": content})

        # ── 策略3：用正则直接搜索 A-D 标记 ──────
        if not options:
            found = re.findall(
                r'(?<!\w)([A-D])\s*[.、．)）]?\s*(.+?)(?=\s{2,}[A-D]\s|\s*$)',
                text,
                re.DOTALL,
            )
            for label, content in found:
                content = RuleEngine._clean_option_content(content)
                if label not in [o['label'] for o in options]:
                    options.append({"label": label, "content": content})

        return options

    # ── 简答题解析 ────────────────────────────

    def _extract_short_answer(
        self, stem_first: str, remaining_lines: list[str]
    ) -> dict[str, Any]:
        """解析简答题。

        答案以 "答：" 或 "答:" 开头的内容。
        """
        answer = ""
        stem = stem_first
        answer_lines: list[str] = []

        for i, line in enumerate(remaining_lines):
            if re.match(r'^答[：:]', line):
                # 这一行及之后都是答案
                answer_lines.append(re.sub(r'^答[：:]\s*', '', line))
                if i + 1 < len(remaining_lines):
                    answer_lines.extend(remaining_lines[i + 1:])
                break
            elif i == 0 and not answer_lines:
                # 第一行不是"答："，可能是纯问题
                stem = stem_first
            else:
                stem += " " + line

        if answer_lines:
            answer = "\n".join(answer_lines).strip()

        return {
            "stem": stem,
            "options": None,
            "answer": answer,
            "explanation": None,
            "sort_order": 0,
        }

    # ── 通用回退解析 ──────────────────────────

    def _extract_generic(
        self, stem_first: str, remaining_lines: list[str], all_text: str
    ) -> dict[str, Any]:
        """通用解析：使用模板中的答案/解析关键词。"""
        # ── 提取答案 ──────────────────────────
        answer_keywords: list[str] = self.question_patterns.get(
            "answer_keywords", ["答案:", "答案："]
        )
        answer_pattern = "|".join(re.escape(kw) for kw in answer_keywords)
        answer = ""
        answer_match = re.search(rf"(?:{answer_pattern})\s*(.+)", all_text)
        if answer_match:
            answer = answer_match.group(1).strip()
            all_text = re.sub(rf"\s*(?:{answer_pattern}).*", "", all_text)

        # ── 提取解析 ──────────────────────────
        explanation_keywords: list[str] = self.question_patterns.get(
            "explanation_keywords", ["解析:", "解析："]
        )
        expl_pattern = "|".join(re.escape(kw) for kw in explanation_keywords)
        explanation = ""
        expl_match = re.search(rf"(?:{expl_pattern})\s*([\s\S]+?)$", all_text)
        if expl_match:
            explanation = expl_match.group(1).strip()
            all_text = re.sub(rf"\s*(?:{expl_pattern})[\s\S]*$", "", all_text)

        # ── 提取选项 ──────────────────────────
        options: list[dict[str, str]] = []
        stem_lines: list[str] = []

        option_regex_str = self.question_patterns.get(
            "option_regex", r"^[A-Z][.、)）]"
        )
        option_re = re.compile(option_regex_str)

        for line in all_text.split("\n"):
            line = line.strip()
            if not line:
                continue
            opt_match = option_re.match(line)
            if opt_match:
                label = line[0]
                content = re.sub(rf"^{option_regex_str}\s*", "", line)
                options.append({"label": label, "content": content})
            else:
                stem_lines.append(line)

        stem = "\n".join(stem_lines).strip()

        return {
            "stem": stem,
            "options": options if options else None,
            "answer": answer,
            "explanation": explanation or None,
            "sort_order": 0,
        }
