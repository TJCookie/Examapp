"""PDF 文档解析器。

优先使用 PyMuPDF (fitz) 提取文本；若提取结果含过多乱码（如中文映射失败），
采用混合提取：结构（题号/选项/√/[end]）来自文本层，乱码内容做逐行局部 OCR。
仅当文本层完全为空（扫描件）时才整页 OCR。
"""

import io
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from PIL import Image, ImageDraw, ImageOps
import pytesseract

from app.parsers.base import BaseParser, ParseResult, finalize_questions
from app.parsers.rule_engine import RuleEngine, detect_question_type

logger = logging.getLogger(__name__)


# 乱码检测：如果文本中可打印 ASCII 占比过高（正常中文文本应 ≤30%），
# 说明中文字符映射失败，需要回退到 OCR。
_GARBAGE_THRESHOLD = 0.55  # ASCII 占比超过 55% 视为乱码


class PdfParser(BaseParser):
    """PDF 题库文件解析器。

    支持两种提取模式：
        1. 文本提取（快速）：使用 PyMuPDF 提取文本
        2. 混合提取：结构用文本层，乱码内容逐行局部 OCR
        3. OCR（慢速）：整页 tesseract 识别（仅扫描件回退）
    """

    def __init__(self) -> None:
        self.ocr_used = False
        self.hybrid_mode = False
        self.ocr_low_conf_lines = 0

    # ── 公开接口 ──────────────────────────────

    async def extract_text(self, file_path: str) -> str:
        """提取 PDF 全部纯文本（自动选择最佳方式）。"""
        text = self._extract_text_fitz(file_path)
        if self._is_garbled(text):
            logger.info("PDF 文本提取疑似乱码，回退到 OCR 模式")
            text = self._ocr_text(file_path)
        return text

    async def extract_structure(self, file_path: str) -> list[dict[str, Any]]:
        """提取 PDF 文本行及位置/字体信息（自动选择最佳方式）。"""
        blocks = self._extract_blocks_fitz(file_path)
        if not blocks:
            # 无文本层：扫描件，整页 OCR
            self.ocr_used = True
            self.hybrid_mode = False
            return self._ocr_structure(file_path)

        # 提取纯文本检测乱码
        sample_text = "".join(
            b.get("text", "") for b in blocks[:50]
        )
        if self._is_garbled(sample_text):
            logger.info("PDF 文本层中文乱码，进入混合提取模式（结构用文本层，内容做局部 OCR）")
            self.ocr_used = True
            self.hybrid_mode = True
            paragraphs, structure_count = self._extract_structure_hybrid(file_path)
            if structure_count == 0:
                logger.warning("混合提取未发现可用结构，回退到整页 OCR")
                self.hybrid_mode = False
                return self._ocr_structure(file_path)
            return paragraphs

        self.ocr_used = False
        self.hybrid_mode = False
        return blocks

    async def parse(self, file_path: str, template: dict[str, Any]) -> ParseResult:
        """执行完整解析流程。"""
        try:
            self.ocr_used = False
            self.hybrid_mode = False
            self.ocr_low_conf_lines = 0

            paragraphs = await self.extract_structure(file_path)
            self.ocr_low_conf_lines = sum(
                1 for p in paragraphs if p.get("ocr_low_conf")
            )

            # 使用 PyMuPDF 检测 [end] 标记位置（即使文本乱码，[end] 也能识别）
            end_marker_page_map = self._detect_end_markers_fitz(file_path)

            # PDF 特有预处理：按 [end] 标记切题、跨页合并
            # （hybrid 模式跳过 OCR 噪声清洗，答案已由文本层 √ 推导）
            paragraphs = self._preprocess_pdf_text(
                paragraphs, end_marker_page_map, hybrid_mode=self.hybrid_mode
            )

            engine = RuleEngine(template)
            result = engine.parse(paragraphs)
            finalize_questions(result["questions"], ocr_used=self.ocr_used)

            return ParseResult(
                success=len(result["errors"]) == 0,
                questions=result["questions"],
                errors=result["errors"],
                template_name=template.get("name", "unknown"),
                ocr_used=self.ocr_used,
            )
        except Exception as e:
            logger.exception("PDF 解析失败")
            return ParseResult(
                success=False,
                questions=[],
                errors=[{"message": f"PDF 解析失败: {str(e)}"}],
                template_name=template.get("name", "unknown"),
            )

    # ── 混合提取：文本层结构 + 局部 OCR 内容 ──────────

    _STRUCT_LABEL_RE = re.compile(r'^[A-D]\s*[.、．)）]?$')
    _STRUCT_QNUM_RE = re.compile(r'^[\d\s]{1,8}[.、．)）]?$')
    _STRUCT_SQRT_RE = re.compile(r'^[√✓✔×X]$')
    _STRUCT_END_RE = re.compile(r'^\[end\]$', re.IGNORECASE)
    _STRUCT_BRACKET_RE = re.compile(r'^[（(]\s*[）)]$')
    _STRUCT_UNDERSCORE_RE = re.compile(r'^_+$')
    _STRUCT_COMBO_RE = re.compile(r'^[√✓✔×X\s]*[A-D]?\s*[.、．)）]?\s*$')

    # 拉丁字体（结构/英文）与 CJK 字体（乱码中文通常在此）的粗略区分
    _LATIN_FONT_HINTS = (
        "times", "helvetica", "courier", "calibri", "cambria", "georgia",
        "verdana", "tahoma", "garamond", "palatino", "serif", "myriad",
    )
    _CJK_FONT_HINTS = (
        "unicode", "cjk", "simsun", "simhei", "song", "hei", "kai", "ming",
        "gothic", "msung", "noto", "han", "pingfang", "yahei", "arial",
        "宋体", "黑体", "微软雅黑",
    )

    @classmethod
    def _classify_span(
        cls, text: str, font: str = "", is_line_start: bool = False
    ) -> str:
        """判断单个 span 的类型：structure / garbled / clean / skip。

        - structure：题号、选项标签、√、[end]、空括号、下划线等可读结构
        - garbled：中文编码损坏产生的乱码内容（需要 OCR）
        - clean：真实中文或英文单词（无需 OCR）
        """
        t = text.strip('\n').strip()
        if not t:
            return "skip"
        if re.search(r'[\u4e00-\u9fff]', t):
            return "clean"
        if re.fullmatch(r'[A-Za-z]{3,}', t):
            # 英文单词（如 Python）在拉丁字体中才可信；
            # CJK 字体（如 ArialUnicodeMS）中的字母串多为乱码中文（如 FVWXYIJKFZXXY）
            font_lower = (font or "").lower()
            is_latin = any(h in font_lower for h in cls._LATIN_FONT_HINTS)
            is_cjk_font = any(h in font_lower for h in cls._CJK_FONT_HINTS)
            has_lower = any(ch.islower() for ch in t)
            if is_latin and (has_lower or len(t) <= 4):
                return "clean"
            if is_cjk_font:
                return "garbled"
            return "clean" if has_lower else "garbled"
        if re.fullmatch(r'[\d\s]{1,8}[.、．)）]?', t):
            # 纯数字：行首短数字视为题号（结构），其余按乱码内容处理
            return "structure" if is_line_start else "garbled"
        if (
            cls._STRUCT_LABEL_RE.match(t)
            or cls._STRUCT_SQRT_RE.match(t)
            or cls._STRUCT_END_RE.match(t)
            or cls._STRUCT_BRACKET_RE.match(t)
            or cls._STRUCT_UNDERSCORE_RE.match(t)
            or cls._STRUCT_COMBO_RE.match(t)
        ):
            return "structure"
        return "garbled"

    @staticmethod
    def _append_answer(answers: dict[int, str], qno: int, opt: str) -> None:
        """向某题的答案集合追加选项字母（去重、保持顺序）。"""
        cur = answers.get(qno, "")
        if opt not in cur:
            answers[qno] = cur + opt

    @classmethod
    def _scan_structure_spans(
        cls,
        spans: list[dict[str, Any]],
        classes: list[str],
        state: dict[str, Any],
        answers: dict[int, str],
    ) -> None:
        """扫描文本层结构 span，跟踪当前题号/选项，并收集 √ 答案。

        兼容两种形态：
            - 早期页："1."、"A."、独立 "√"
            - 后期页："30"、"A"（无点号）以及 "√  B." 组合 span
        """
        # 只有当行内包含内容（乱码/中文）时，行首数字才是题号；
        # 否则像 "8√" 这样的选项续行会被误判为新题。
        has_trailing_content = any(c in ("garbled", "clean") for c in classes[1:])
        for i, s in enumerate(spans):
            t = s.get("text", "").strip("\n").strip()
            if not t:
                continue
            m = re.fullmatch(r"(\d[\d\s]*)[.、．)）]?", t)
            if m and i == 0 and has_trailing_content:
                state["q"] = int("".join(m.group(1).split()))
                state["opt"] = None
                continue
            if cls._STRUCT_END_RE.match(t):
                continue
            # 选项标签：可能在 √+标签 组合 span 中（如 "√  B."）
            m = re.search(r"([A-D])\s*[.、．)）]?\s*$", t)
            if m:
                if any(ch in "√✓✔" for ch in t) and state.get("q") and state.get("opt"):
                    cls._append_answer(answers, state["q"], state["opt"])
                state["opt"] = m.group(1)
                continue
            # 单独 √
            if re.fullmatch(r"[√✓✔]", t):
                if state.get("q") and state.get("opt"):
                    cls._append_answer(answers, state["q"], state["opt"])

    @staticmethod
    def _split_ocr_by_glyphs(
        ocr_text: str, glyph_counts: list[int]
    ) -> list[str]:
        """把一行 OCR 文本按乱码 span 的字形数比例切成若干内容块。

        乱码 span 的字符数与原文汉字数一一对应（每个错映射字符 = 一个字形），
        因此按比例切分可近似还原每个内容块。
        """
        clean = re.sub(r'["“”‘’\'" \t]', "", ocr_text)
        n = len(glyph_counts)
        if n == 0:
            return []
        if n == 1:
            return [clean]
        total = sum(glyph_counts)
        if total <= 0 or not clean:
            return [""] * n
        chunks: list[str] = []
        pos = 0
        for i, g in enumerate(glyph_counts):
            if i == n - 1:
                chunks.append(clean[pos:])
            else:
                take = max(1, round(len(clean) * g / total))
                chunks.append(clean[pos:pos + take])
                pos += take
        return chunks

    @classmethod
    def _rebuild_line(
        cls,
        spans: list[dict[str, Any]],
        classes: list[str],
        ocr_text: str,
    ) -> tuple[str, bool]:
        """用结构 span + OCR 内容块重建一行文本。

        Returns:
            (重建后的行文本, 是否低置信度)
        """
        garbled_idx = [i for i, c in enumerate(classes) if c == "garbled"]
        if not garbled_idx:
            return "".join(s.get("text", "") for s in spans).strip(), False

        # 从 OCR 文本中剔除 clean 英文内容（如 Python），避免干扰比例切分
        rest = ocr_text
        for s, c in zip(spans, classes):
            if c == "clean":
                t = s.get("text", "").strip("\n").strip()
                if t and t in rest:
                    rest = rest.replace(t, "", 1)

        glyph_counts = [
            len(s.get("text", "").strip("\n").strip())
            for i, s in enumerate(spans)
            if i in garbled_idx
        ]
        chunks = cls._split_ocr_by_glyphs(rest, glyph_counts)

        parts: list[str] = []
        low_conf = False
        ci = 0
        for s, c in zip(spans, classes):
            t = s.get("text", "").strip("\n")
            if c == "structure" or c == "clean":
                # 裸选项标签（"A"）补点，便于 RuleEngine 识别选项行
                if c == "structure" and re.fullmatch(r"[A-D]", t):
                    t = t + ". "
                parts.append(t)
            elif c == "garbled":
                chunk = chunks[ci] if ci < len(chunks) else ""
                ci += 1
                if not chunk:
                    low_conf = True
                parts.append(chunk)
        result = "".join(parts).strip()
        # 裸数字题号补点（"30" → "30."），保证 RuleEngine 能按题号切分
        if classes and classes[0] == "structure":
            first_text = spans[0].get("text", "").strip("\n").strip()
            if re.fullmatch(r"\d[\d\s]*", first_text):
                result = re.sub(
                    r"^(\d[\d\s]*)(?=[^\d\s])",
                    lambda m: "".join(m.group(1).split()) + ".",
                    result,
                )
        return result, low_conf

    @staticmethod
    def _ocr_line_crop(
        spans: list[dict[str, Any]],
        classes: list[str],
        page_img: Image.Image,
        scale: float,
    ) -> str:
        """对一行做局部 OCR：结构区域涂白后识别内容。

        - 涂白仅 1px 边距，避免擦掉内容字形边缘
        - 裁剪留 20px 空白，稳定行基线
        - 窄行放大 2 倍（小字识别更稳）
        """
        bbox = [
            min(s["bbox"][0] for s in spans),
            min(s["bbox"][1] for s in spans),
            max(s["bbox"][2] for s in spans),
            max(s["bbox"][3] for s in spans),
        ]
        pad = 20
        x0 = max(0, int(bbox[0] * scale) - pad)
        y0 = max(0, int(bbox[1] * scale) - pad)
        x1 = min(page_img.width, int(bbox[2] * scale) + pad)
        y1 = min(page_img.height, int(bbox[3] * scale) + pad)
        crop = page_img.crop((x0, y0, x1, y1)).copy()

        draw = ImageDraw.Draw(crop)
        for i, s in enumerate(spans):
            if classes[i] in ("structure", "clean"):
                bx0 = max(0, int(s["bbox"][0] * scale) - x0 - 1)
                by0 = max(0, int(s["bbox"][1] * scale) - y0 - 1)
                bx1 = min(crop.width, int(s["bbox"][2] * scale) - x0 + 1)
                by1 = min(crop.height, int(s["bbox"][3] * scale) - y0 + 1)
                draw.rectangle([bx0, by0, bx1, by1], fill=255)

        ocr_img = crop
        if crop.width < 2500:
            ocr_img = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
        text = pytesseract.image_to_string(
            ocr_img, lang="chi_sim+eng", config="--psm 7"
        )
        return text.strip()

    @classmethod
    def _extract_structure_hybrid(
        cls, file_path: str
    ) -> tuple[list[dict[str, Any]], int]:
        """混合提取主流程。

        Returns:
            (段落列表, 结构 span 数量)
        """
        import fitz

        doc = fitz.open(file_path)
        scale = 600 / 72
        mat = fitz.Matrix(scale, scale)
        paragraphs: list[dict[str, Any]] = []
        answers: dict[int, str] = {}
        state: dict[str, Any] = {"q": None, "opt": None}
        structure_count = 0

        try:
            for page_idx, page in enumerate(doc):
                pix = page.get_pixmap(matrix=mat)
                page_img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L")
                page_img = ImageOps.autocontrast(page_img, cutoff=5)

                d = page.get_text("dict")
                lines_info: list[dict[str, Any]] = []
                for block in d.get("blocks", []):
                    if block.get("type") != 0:
                        continue
                    for line in block.get("lines", []):
                        spans = sorted(
                            line.get("spans", []), key=lambda s: s["bbox"][0]
                        )
                        line_text = "".join(
                            s.get("text", "") for s in spans
                        ).strip()
                        if not line_text:
                            continue
                        raw_classes = [
                            cls._classify_span(
                                s.get("text", ""),
                                font=s.get("font", ""),
                                is_line_start=False,
                            )
                            for i, s in enumerate(spans)
                        ]
                        # 行首纯数字：行内后面有内容 → 题号（结构）；
                        # 否则是乱码内容（如跨行选项续行 "8√" 中的 "8"）
                        if raw_classes and re.fullmatch(
                            r"[\d\s]{1,8}[.、．)）]?",
                            spans[0].get("text", "").strip(),
                        ):
                            if any(
                                c in ("garbled", "clean") for c in raw_classes[1:]
                            ):
                                raw_classes[0] = "structure"
                            else:
                                raw_classes[0] = "garbled"
                        classes = raw_classes
                        lines_info.append({
                            "spans": spans,
                            "classes": classes,
                            "text": line_text,
                        })

                # 并行 OCR：仅处理含乱码内容的行
                jobs = [li for li in lines_info if "garbled" in li["classes"]]
                if jobs:
                    with ThreadPoolExecutor(max_workers=6) as ex:
                        results = list(ex.map(
                            lambda li: cls._ocr_line_crop(
                                li["spans"], li["classes"], page_img, scale
                            ),
                            jobs,
                        ))
                    for li, ocr_text in zip(jobs, results):
                        li["ocr_text"] = ocr_text

                for li in lines_info:
                    cls._scan_structure_spans(
                        li["spans"], li["classes"], state, answers
                    )
                    structure_count += sum(
                        1 for c in li["classes"] if c == "structure"
                    )
                    if "garbled" not in li["classes"]:
                        paragraphs.append({
                            "text": li["text"],
                            "bold": False,
                            "font_size": None,
                            "is_table_row": False,
                            "ocr_used": False,
                            "ocr_low_conf": False,
                        })
                        continue
                    rebuilt, low_conf = cls._rebuild_line(
                        li["spans"], li["classes"], li.get("ocr_text", "")
                    )
                    # 纯内容行 OCR 全空 → 丢弃（如花式标题）
                    if not rebuilt and not any(
                        c == "structure" for c in li["classes"]
                    ):
                        continue
                    paragraphs.append({
                        "text": rebuilt,
                        "bold": False,
                        "font_size": None,
                        "is_table_row": False,
                        "ocr_used": True,
                        "ocr_low_conf": low_conf,
                    })

                if page_idx < len(doc) - 1:
                    paragraphs.append({
                        "text": "__PAGE_BREAK__",
                        "bold": False,
                        "font_size": None,
                        "is_table_row": False,
                        "ocr_used": False,
                        "ocr_low_conf": False,
                    })
        finally:
            doc.close()

        # 把 √ 推导的答案注入题干空括号（或追加到题干末尾）
        for p in paragraphs:
            m = re.match(r"^(\d[\d\s]*)[.、．)）]?\s*", p["text"])
            if not m:
                continue
            rest = p["text"][m.end():].strip()
            if not rest or re.fullmatch(r"[√✓✔]+", rest):
                continue  # 选项续行（如 "8√"），不是题干
            qno = int("".join(m.group(1).split()))
            ans = answers.get(qno)
            if not ans:
                continue
            if re.search(r"[（(]\s*[）)]", p["text"]):
                p["text"] = re.sub(
                    r"[（(]\s*[）)]", f"（ {ans} ）", p["text"], count=1
                )
            else:
                p["text"] = p["text"].rstrip() + f"（ {ans} ）"

        # 自动判断题型（多选占比 > 30% → 多选题）
        if answers:
            multi = sum(1 for a in answers.values() if len(a) >= 2)
            header = "一、多选题" if multi > len(answers) * 0.3 else "一、单选题"
            paragraphs.insert(0, {
                "text": header,
                "bold": True,
                "font_size": None,
                "is_table_row": False,
                "ocr_used": False,
                "ocr_low_conf": False,
            })

        return paragraphs, structure_count

    # ── PDF 文本预处理 ─────────────────────────

    @staticmethod
    def _detect_end_markers_fitz(file_path: str) -> dict[int, int]:
        """使用 PyMuPDF 检测每页的 [end] 标记数量。

        即使中文文本完全乱码，[end] 标记使用 TimesNewRomanPSMT 字体，
        可以被 PyMuPDF 正确读取。返回 {page_index: end_marker_count}。
        """
        import fitz
        doc = fitz.open(file_path)
        page_counts: dict[int, int] = {}
        for i, page in enumerate(doc):
            text = page.get_text("text")
            # 统计 [end] 出现次数（不区分大小写）
            count = len(re.findall(r'\[end[|\]]*\]?', text, re.IGNORECASE))
            if count > 0:
                page_counts[i] = count
        doc.close()
        return page_counts

    @staticmethod
    def _preprocess_pdf_text(
        paragraphs: list[dict[str, Any]],
        end_marker_page_map: dict[int, int] | None = None,
        hybrid_mode: bool = False,
    ) -> list[dict[str, Any]]:
        """预处理 OCR 提取的 PDF 文本。

        1. 按页处理，利用 PyMuPDF 检测的 [end] 数量确保正确切分
        2. 修复常见 OCR 错误（S.→5., 数字错乱等）
        3. 将 [end] 标记前后的文本正确分组
        4. 从选项的 √ 标记中提取答案并写入题干括号内
        5. 自动检测题型并在开头插入类型标记

        Args:
            paragraphs: OCR 提取的结构化段落
            end_marker_page_map: PyMuPDF 检测的 {page_index: end_marker_count}
            hybrid_mode: 混合提取模式（内容已干净、答案已注入，跳过噪声清洗与 √ 提取）
        """
        if not paragraphs:
            return paragraphs

        def _prepare_block_lines(lines: list[str]) -> list[str]:
            """清理一个题块的行。hybrid 模式内容已干净，仅去空行。"""
            if hybrid_mode:
                cleaned = [l.strip() for l in lines if l.strip()]
                # 归一化 √ 与选项标签之间的空格（"√ C." → "√  C."），
                # 便于 RuleEngine 拆分单行多选项
                return [
                    re.sub(r'([√✓✔])\s*([A-D][.、．)）])', r'\1  \2', l)
                    for l in cleaned
                ]
            cleaned = PdfParser._clean_ocr_noise(lines)
            return cleaned

        # ── 分页（处理跨页题目）─────────────────
        all_lines = [p.get("text", "") for p in paragraphs]
        page_texts: list[str] = []
        current_page_lines: list[str] = []
        pending_cross_page: str = ""  # 上一页末尾的未完成题目内容

        for line in all_lines:
            if line == "__PAGE_BREAK__":
                page_text = "\n".join(current_page_lines)
                page_texts.append(page_text)
                current_page_lines = []
            else:
                current_page_lines.append(line)
        if current_page_lines:
            page_texts.append("\n".join(current_page_lines))

        expected_total = sum(end_marker_page_map.values()) if end_marker_page_map else 0
        if expected_total > 0:
            logger.info(f"PyMuPDF 检测到 {expected_total} 个 [end] 标记，预期 {expected_total} 道题")

        # ── 逐页处理 ──────────────────────────
        all_cleaned_lines: list[str] = []
        has_options_count = 0
        multi_ans_count = 0

        for page_idx, page_text in enumerate(page_texts):
            if not page_text.strip():
                continue

            # 如果上一页有未完成的题目，拼接到本页开头
            if pending_cross_page:
                page_text = pending_cross_page + "\n" + page_text
                pending_cross_page = ""

            # 替换 [end] 变体
            page_text = re.sub(
                r'\[end[|\]]*\]?', '[END]', page_text, flags=re.IGNORECASE
            )
            page_text = re.sub(
                r'\[\s*e\s*n\s*d\s*[|\]]*\]?', '[END]', page_text, flags=re.IGNORECASE
            )
            page_text = re.sub(
                r'\[en\s*d\s*[|\]]*\]?', '[END]', page_text, flags=re.IGNORECASE
            )
            page_text = re.sub(
                r'\n\s*end\s*[|\]]*\s*\n', '\n[END]\n', page_text, flags=re.IGNORECASE
            )

            blocks = page_text.split('[END]')

            # ── 检测跨页题目：最后一个 block 是否不完整 ──
            # 判断标准：最后 block 的末尾是选项行（无后续 [END]），
            # 说明题目未完，跨到下一页
            if len(blocks) > 1 and page_idx < len(page_texts) - 1:
                last_block = blocks[-1].strip()
                if last_block:
                    last_lines = [l.strip() for l in last_block.split("\n") if l.strip()]
                    if last_lines:
                        # 最后几行都是选项 → 题目跨越到下一页
                        last_3 = last_lines[-3:]
                        option_count = sum(
                            1 for l in last_3
                            if re.match(r'^[A-D][.、．)）]?\s', l)
                        )
                        # 如果最后有 ≥1 个选项行，且 block 总行数不算多
                        # （< 8 行说明还在同一题内），则视为跨页
                        if option_count >= 1 and len(last_lines) <= 7:
                            pending_cross_page = last_block
                            blocks = blocks[:-1]

            # 如果该页的 OCR [end] 数量少于预期，对 oversized blocks 执行强制切分
            expected_page_ends = end_marker_page_map.get(page_idx, 0) if end_marker_page_map else 0
            ocr_end_count = len(blocks) - 1

            if expected_page_ends > 0 and ocr_end_count < expected_page_ends:
                logger.debug(
                    f"Page {page_idx+1}: OCR 找到 {ocr_end_count} 个 [end], "
                    f"预期 {expected_page_ends}，执行强制切分"
                )
                force_split: list[str] = []
                for block in blocks:
                    block = block.strip()
                    if not block:
                        continue
                    force_split.extend(
                        PdfParser._split_oversized_block(block, aggressive=True)
                    )
                blocks = force_split

            # ── 逐题清理 ──────────────────────
            for block in blocks:
                block = block.strip()
                if not block:
                    continue

                lines = block.split("\n")
                cleaned_lines = _prepare_block_lines(lines)

                if not hybrid_mode:
                    cleaned_lines, ans_count = (
                        PdfParser._extract_answers_from_checkmarks(cleaned_lines)
                    )
                    if ans_count > 0:
                        has_options_count += 1
                        if ans_count > 1:
                            multi_ans_count += 1
                    elif PdfParser._has_option_lines(cleaned_lines):
                        has_options_count += 1

                all_cleaned_lines.extend(cleaned_lines)
                all_cleaned_lines.append("")  # 题间分隔符

        # 处理最后一页可能残留的 pending 内容
        if pending_cross_page:
            lines = pending_cross_page.split("\n")
            cleaned = _prepare_block_lines(lines)
            if not hybrid_mode:
                cleaned, ans_count = PdfParser._extract_answers_from_checkmarks(cleaned)
            all_cleaned_lines.extend(cleaned)
            all_cleaned_lines.append("")

        # ── 全局二次切分（处理跨页合并的情况）───
        if expected_total > 0:
            block_count = sum(1 for l in all_cleaned_lines if l == "")
            if block_count < expected_total * 0.7:
                logger.info(
                    f"题目数 {block_count} 远小于预期 {expected_total}，执行全局切分"
                )
                full = "\n".join(all_cleaned_lines)
                all_cleaned_lines = []
                force_blocks = PdfParser._split_oversized_block(full, aggressive=True)
                for block in force_blocks:
                    block = block.strip()
                    if not block:
                        continue
                    lines = block.split("\n")
                    cleaned = _prepare_block_lines(lines)
                    if not hybrid_mode:
                        cleaned, ans_cnt = PdfParser._extract_answers_from_checkmarks(cleaned)
                    all_cleaned_lines.extend(cleaned)
                    all_cleaned_lines.append("")

        # ── 检测题型并插入类型标题 ──────────
        result: list[dict[str, Any]] = []
        if has_options_count > 0 and not hybrid_mode:
            is_multi = multi_ans_count > has_options_count * 0.3
            type_header = "一、多选题" if is_multi else "一、单选题"
            result.append({
                "text": type_header,
                "bold": True,
                "font_size": None,
                "is_table_row": False,
            })

        for i, l in enumerate(all_cleaned_lines):
            # hybrid 模式：保留解析阶段插入的题型标题的加粗标记（RuleEngine 靠它切分题型）
            bold = bool(hybrid_mode and i == 0 and detect_question_type(l))
            result.append({
                "text": l, "bold": bold, "font_size": None, "is_table_row": False,
            })

        return result

    @staticmethod
    def _split_oversized_block(block: str, aggressive: bool = False) -> list[str]:
        """对可能合并了多道题的 oversized block 进行二次切分。

        检测信号：
        1. 题号模式在 block 中多次出现（如 "5." "6." "7."）
        2. 注入的答案标注 "（ ABC ）" 后紧跟新内容
        3. aggressive 模式下，也检测 OCR 乱码的题号（如 $8、$数字）

        Args:
            block: 待切分的文本块
            aggressive: True 时使用更宽松的切分策略
        """
        lines = block.split("\n")
        if len(lines) < 4:
            return [block]

        # ── 统计题号出现次数 ──────────────────
        # 标准题号：数字 + 分隔符
        qnum_pattern = re.compile(r'(?:^|\n)\s*(\d+)[.、．)）]')
        qnum_matches = list(qnum_pattern.finditer(block))

        # Aggressive 模式：也匹配 OCR 乱码的题号
        if aggressive and len(qnum_matches) <= 1:
            # $数字 → OCR 把 5/8 读成 $
            qnum_pattern = re.compile(
                r'(?:^|\n)\s*(\$?\d+|\d+\$?)[.、．)）]'
            )
            qnum_matches = list(qnum_pattern.finditer(block))

        if len(qnum_matches) <= 1:
            # 也尝试通过注入的答案标注切分
            # "xxx（ ABC ）xxx" → 可能是题边界
            if aggressive:
                injected_answers = list(re.finditer(
                    r'[（(]\s*[A-D]+\s*[）)]', block
                ))
                if len(injected_answers) >= 2:
                    # 按注入的答案标注切分
                    return PdfParser._split_by_injected_answers(
                        block, injected_answers
                    )
            return [block]

        # ── 按题号切分 ────────────────────────
        sub_blocks: list[str] = []
        for i, m in enumerate(qnum_matches):
            start = m.start()
            if i + 1 < len(qnum_matches):
                end = qnum_matches[i + 1].start()
            else:
                end = len(block)
            sub_text = block[start:end].strip()
            if sub_text:
                sub_blocks.append(sub_text)

        if len(sub_blocks) >= 2:
            return sub_blocks
        return [block]

    @staticmethod
    def _split_by_injected_answers(
        block: str, answer_markers: list[re.Match],
    ) -> list[str]:
        """按注入的答案标注（如 （ ABC ））切分合并的题目。"""
        sub_blocks: list[str] = []
        for i, m in enumerate(answer_markers):
            # 从答案标注之前开始（找上一个换行符或开头）
            start = 0 if i == 0 else answer_markers[i - 1].end()
            if i + 1 < len(answer_markers):
                end = answer_markers[i + 1].start()
            else:
                end = len(block)
            sub_text = block[start:end].strip()
            if sub_text:
                sub_blocks.append(sub_text)
        if len(sub_blocks) >= 2:
            return sub_blocks
        return [block]

    @staticmethod
    def _clean_ocr_noise(lines: list[str]) -> list[str]:
        """修复常见 OCR 错误并过滤噪声行。

        主要处理：
        1. 过滤纯噪声行（但绝不滤除疑似题号或选项的行）
        2. 修复题号（S.→5.、1$→15. 等）
        3. 拆分单行多选项（A.xxx  B.xxx  C.xxx  D.xxx）
        4. 修复粘连的选项前缀
        """
        cleaned: list[str] = []
        for line in lines:
            line = line.strip()
            if not line:
                continue

            # ── 快速保护检查：疑似题号或选项行，绝不滤除 ──
            is_protected = False
            if re.match(r'^\d+[.、．)）]', line) or re.match(r'^[A-D][.、．)）]?\s', line):
                is_protected = True

            if not is_protected:
                # ── 过滤明显的 OCR 噪声行 ──────────
                if len(line) <= 1:
                    continue
                # 纯符号/数字行
                if re.match(r'^[\d\s\|\-\—\.\#\_\+]+$', line):
                    continue
                # 1-2个大写字母（如 "AV", "ee", "a"）
                if re.match(r'^[A-Za-z]{1,2}$', line):
                    continue
                # 看起来完全是乱码的行（无中文且 ASCII 占比很高）
                # 但不滤除短行（可能是英文缩写）或以大写字母序列开头的行
                if len(line) > 8 and not re.search(r'[一-鿿]', line):
                    ascii_ratio = sum(1 for c in line if ord(c) < 128) / len(line)
                    if ascii_ratio > 0.9 and len(line) < 40:
                        # 保留：纯大写开头（可能是英文术语/缩写）
                        if re.match(r'^[A-Z]{2,}\s', line):
                            pass  # 保留
                        else:
                            continue

            # ── 修复题号 OCR 错误 ──────────────
            line = re.sub(r'^S\.', '5.', line)
            line = re.sub(r'^s\.', '5.', line)
            # 修复 "1 3 ." → "13."
            line = re.sub(r'^(\d)\s+(\d)\s*\.', r'\1\2.', line)
            # "1$" → "15." (OCR: 5 → $)
            line = re.sub(r'^1\$\.?\s*', '15.', line)
            # "IZ" → "12." (OCR: 12. → IZ)
            line = re.sub(r'^IZ\s', '12.', line)
            # "IS" → "15." (OCR: 15. → IS)
            line = re.sub(r'^IS\s', '15.', line)
            # "5S" → "5." (OCR: 5. → 5S)
            line = re.sub(r'^5S\s', '5.', line)

            # ── 拆分单行多选项 ────────────────
            # "A.xxx  B.xxx  C.xxx  D.xxx" → 4 行
            split_lines = PdfParser._split_single_line_options(line)
            if len(split_lines) > 1:
                cleaned.extend(split_lines)
                continue

            # ── 修复粘连的选项 ────────────────
            # "AB GEN" → "A. B. GEN" (OCR把 "A.海量" 误识别为 "AB GEN")
            if re.match(r'^[A-D]{2,}\s', line):
                letters_match = re.match(r'^([A-D]{2,})', line)
                if letters_match:
                    letters = letters_match.group(1)
                    parts = []
                    rest = line[len(letters):]
                    for j, letter in enumerate(letters):
                        if j == 0:
                            parts.append(f"{letter}.")
                        else:
                            parts.append(f" {letter}.")
                    line = "".join(parts) + rest

            # 修复 "A.xxxB.yyy" 选项粘连（中文后紧跟下一个选项）
            line = re.sub(r'([一-鿿\w])([A-D]\.[^\s])', r'\1 \2', line)
            # 修复 √ 标记后粘连
            line = re.sub(r'([√\\YV4+/])([A-D][.、])', r'\1 \2', line)

            cleaned.append(line)
        return cleaned

    @staticmethod
    def _split_single_line_options(line: str) -> list[str]:
        """将单行多选项拆分为多个独立行。

        示例: "A.海量数据\\ B.数据多样性V C.价值密度低\\ D.实时性"
        → ["A.海量数据\\", "B.数据多样性V", "C.价值密度低\\", "D.实时性"]

        检测是否所有 A-D 选项出现在同一行中。
        """
        # 查找所有选项起始位置: "A.", "B、", "C)", "D．" 等
        option_markers = list(re.finditer(
            r'(?:^|\s{2,}|\t)([A-D])[.、．)）]\s*',
            line
        ))
        # 也查找空格分隔的选项: "A  xxx    B  yyy"
        if len(option_markers) < 2:
            option_markers = list(re.finditer(
                r'(?:^|\s{2,}|\t)([A-D])\s{2,}',
                line
            ))

        if len(option_markers) < 2:
            return [line]

        result: list[str] = []
        for i, m in enumerate(option_markers):
            start = m.start()
            if i + 1 < len(option_markers):
                end = option_markers[i + 1].start()
            else:
                end = len(line)
            opt_text = line[start:end].strip()
            if opt_text:
                result.append(opt_text)

        # 验证拆分结果：至少 2 个以 A-D 开头的行
        valid = sum(1 for r in result if re.match(r'^[A-D][.、．)）]?\s', r))
        if valid < 2:
            return [line]

        return result

    @staticmethod
    def _extract_answers_from_checkmarks(
        lines: list[str],
    ) -> tuple[list[str], int]:
        """从选项的 √ 标记（OCR 可能识别为 Y, \\, V, 4, + 等）中提取答案。

        将检测到的答案写入题干末尾的括号中，如 "( ABC )"。
        同时清理选项中的 √ 标记。

        支持两种格式：
        1. 每行一个选项，checkmark 在行尾: "A.内容Y"
        2. 单行多选项，checkmark 紧跟选项内容: "A.内容\\V B.内容V C.内容\\"

        Returns:
            (cleaned_lines, answer_count): 处理后的行列表和正确答案数
        """
        import re as re_module

        # OCR 常见的 √ 变体（按置信度排序）
        # Y: √ 被 OCR 读成 Y
        # \\: √ 被 OCR 读成反斜杠（需要转义）
        # V: √ 被 OCR 读成 V
        # 4: √ 被 OCR 读成数字 4
        # +: √ 被 OCR 读成加号
        # /: √ 被 OCR 读成斜杠
        CHECK_MARK = r'[√\\YV4+/]'

        answer_letters: list[str] = []
        seen_letters: set[str] = set()  # 防止重复检测同一选项
        result_lines: list[str] = []

        for line in lines:
            # ── 方法 1：行尾标记 ──────────────
            # A.xxxY 或 A.xxx\  或 A.xxx4
            opt_match = re_module.match(
                r'^([A-D])[.、．)）]?\s*(.+?)\s*(' + CHECK_MARK + r')\s*$',
                line,
            )
            if opt_match:
                letter = opt_match.group(1)
                content = opt_match.group(2).strip()
                if letter not in seen_letters:
                    answer_letters.append(letter)
                    seen_letters.add(letter)
                result_lines.append(f"{letter}. {content}")
                continue

            # ── 方法 2：标记在行中（紧跟选项内容，后面是下一个选项）──
            # "A.内容\ B.内容V C.内容\"
            opt_segments = list(re_module.finditer(
                r'([A-D])[.、．)）]?\s*(.+?)(?=\s+(?:[A-D][.、．)）]|\s*$))',
                line,
            ))
            if len(opt_segments) >= 2:
                has_marks = False
                cleaned_segments: list[str] = []
                for seg in opt_segments:
                    letter = seg.group(1)
                    content = seg.group(2).strip()
                    mark_match = re_module.search(
                        r'\s*(' + CHECK_MARK + r'+)\s*$', content
                    )
                    if mark_match:
                        content = content[:mark_match.start()].strip()
                        if letter not in seen_letters:
                            answer_letters.append(letter)
                            seen_letters.add(letter)
                        has_marks = True
                    cleaned_segments.append(f"{letter}. {content}")
                if has_marks:
                    result_lines.extend(cleaned_segments)
                    continue

            # ── 方法 3：回退 — 保持原行 ──────────
            result_lines.append(line)

        # 如果有答案，找到题干行并在括号中写入答案
        if answer_letters:
            answer_str = "".join(answer_letters)
            for i, line in enumerate(result_lines):
                # 尝试1：空括号 (  ) 或 （  ）
                if re_module.search(r'[（(]\s*[）)]', line):
                    result_lines[i] = re_module.sub(
                        r'[（(]\s*[）)]',
                        f'（ {answer_str} ）',
                        line,
                        count=1,
                    )
                    break
                # 尝试2：只有右括号没有左括号（OCR 丢失了左括号）
                # "SERA: )" → 括号前插入答案
                if re_module.search(r'[）)]', line):
                    result_lines[i] = re_module.sub(
                        r'([）)])',
                        f'（ {answer_str} ）\\1',
                        line,
                        count=1,
                    )
                    break
            else:
                # 尝试3：题干末尾追加答案标注
                for i, line in enumerate(result_lines):
                    if re_module.match(r'^\d+[.、．)）]', line) or not re_module.match(
                        r'^[A-D][.、．)）]?\s', line
                    ):
                        # 这是题干行（非选项行），在末尾追加答案
                        result_lines[i] = line.rstrip() + f'（ {answer_str} ）'
                        break

        return result_lines, len(answer_letters)

    @staticmethod
    def _has_option_lines(lines: list[str]) -> bool:
        """检查行列表中是否包含选项行（A-D 开头）。"""
        import re as re_module
        option_count = sum(
            1 for line in lines
            if re_module.match(r'^[A-D][.、．)）]?\s', line.strip())
        )
        return option_count >= 2

    @staticmethod
    def _detect_question_type(questions: list[dict[str, Any]]) -> str:
        """根据题目特征自动检测题型。

        - 有选项 + 多数有多个 √ → multi_choice
        - 有选项 + 多数只有一个 √ → single_choice
        - 无选项 → fill_blank 或 short_answer
        """
        has_options_count = 0
        multi_answer_count = 0

        for q in questions:
            opts = q.get("options")
            if opts and len(opts) >= 2:
                has_options_count += 1
                ans = q.get("answer", "")
                if ans and len(ans) >= 2:
                    multi_answer_count += 1

        if has_options_count == 0:
            # 检查是否有明显的填空特征
            return "fill_blank"

        # 如果多项选择题占多数
        if multi_answer_count > has_options_count * 0.3:
            return "multi_choice"
        else:
            return "single_choice"

    # ── 乱码检测 ──────────────────────────────

    @staticmethod
    def _is_garbled(text: str) -> bool:
        """检测文本是否包含大量乱码（中文字符映射失败）。

        正常中文文本：汉字占比高，ASCII 占比低。
        乱码文本：ASCII 占主导（映射失败的中文字符变成 &'()*+ 等）。
        """
        if not text or len(text) < 50:
            return False
        ascii_chars = sum(1 for c in text if ord(c) < 128)
        total = len(text)
        ratio = ascii_chars / total if total > 0 else 0
        return ratio > _GARBAGE_THRESHOLD

    # ── PyMuPDF 文本提取 ──────────────────────

    @staticmethod
    def _extract_text_fitz(file_path: str) -> str:
        """使用 PyMuPDF 提取纯文本。"""
        import fitz
        doc = fitz.open(file_path)
        text_parts: list[str] = []
        for page in doc:
            text_parts.append(page.get_text("text"))
        doc.close()
        return "\n".join(text_parts)

    @staticmethod
    def _extract_blocks_fitz(file_path: str) -> list[dict[str, Any]]:
        """使用 PyMuPDF 提取结构化文本块。"""
        import fitz
        doc = fitz.open(file_path)
        paragraphs: list[dict[str, Any]] = []

        for page in doc:
            blocks = page.get_text("dict")["blocks"]
            for block in blocks:
                if block.get("type") != 0:  # 非文本块跳过
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    if not spans:
                        continue
                    line_text = "".join(s.get("text", "") for s in spans)
                    first_span = spans[0]
                    paragraphs.append({
                        "text": line_text,
                        "bold": "Bold" in first_span.get("font", ""),
                        "font_size": first_span.get("size"),
                        "is_table_row": False,
                    })

        doc.close()
        return paragraphs

    # ── OCR 文本提取 ──────────────────────────

    @staticmethod
    def _ocr_text(file_path: str) -> str:
        """使用 tesseract OCR 识别 PDF 全文。"""
        try:
            paragraphs = PdfParser._ocr_structure(file_path)
            return "\n".join(p.get("text", "") for p in paragraphs)
        except Exception as e:
            logger.exception("OCR 文本提取失败")
            return f"[OCR 失败: {e}]"

    @staticmethod
    def _ocr_structure(file_path: str) -> list[dict[str, Any]]:
        """使用 tesseract OCR 识别 PDF 并返回结构化段落。

        流程：
            1. 将每页渲染为高分辨率图片（600 DPI）
            2. 自动对比度增强 + 灰度化
            3. 使用 tesseract (chi_sim+eng) 识别文字
            4. 按行拆分，每行作为一个段落
            5. 在页之间插入 PAGE_BREAK 标记
        """
        import fitz
        import pytesseract
        from PIL import Image, ImageOps
        import io

        doc = fitz.open(file_path)
        all_paragraphs: list[dict[str, Any]] = []
        mat = fitz.Matrix(600 / 72, 600 / 72)  # 600 DPI for better Chinese OCR

        for page_idx, page in enumerate(doc):
            pix = page.get_pixmap(matrix=mat)
            img_data = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_data))

            # 灰度化 + 自动对比度增强（提高 OCR 精度）
            img_gray = img.convert("L")
            img_enhanced = ImageOps.autocontrast(img_gray, cutoff=5)

            # OCR 识别 - PSM 4: 假设单列文本
            text = pytesseract.image_to_string(
                img_enhanced, lang="chi_sim+eng", config="--psm 4"
            )

            # 按行拆分
            for line in text.split("\n"):
                stripped = line.strip()
                if not stripped:
                    continue
                all_paragraphs.append({
                    "text": stripped,
                    "bold": False,
                    "font_size": None,
                    "is_table_row": False,
                })

            # 页间插入 PAGE_BREAK 标记（用于 page-aware 预处理）
            if page_idx < len(doc) - 1:
                all_paragraphs.append({
                    "text": "__PAGE_BREAK__",
                    "bold": False,
                    "font_size": None,
                    "is_table_row": False,
                })

        doc.close()
        return all_paragraphs
