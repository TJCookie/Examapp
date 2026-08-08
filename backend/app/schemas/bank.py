"""题库相关 Pydantic 请求/响应模型。"""

from datetime import datetime
from pydantic import BaseModel, Field


# ── 题目结构 ──────────────────────────────


class OptionItem(BaseModel):
    label: str
    content: str


class QuestionItem(BaseModel):
    """解析结果中的单道题目。"""
    id: int | None = None  # 数据库主键，预览阶段为 None
    bank_id: int | None = None
    stem: str
    type: str = "single_choice"  # single_choice / multi_choice / true_false / fill_blank / short_answer
    options: list[OptionItem] | None = None
    answer: str = ""
    explanation: str | None = None
    sort_order: int = 0
    confidence: float | None = None  # 解析置信度 0~1（越高越可信）
    issues: list[str] = Field(default_factory=list)  # 一致性校验发现的问题


# ── 上传/预览 ─────────────────────────────


class ParseError(BaseModel):
    message: str = ""
    raw_text: str | None = None


class UploadResponse(BaseModel):
    bank_id: int | None = None  # 确认前为 None，确认后赋值
    bank_name: str
    questions: list[QuestionItem] = []
    errors: list[ParseError] = []
    template_name: str = ""
    ocr_used: bool = False  # 是否使用了 OCR 增强识别


class ConfirmRequest(BaseModel):
    questions: list[QuestionItem] = Field(min_length=1)


class ConfirmResponse(BaseModel):
    bank_id: int
    question_count: int


# ── 题库列表 ─────────────────────────────


class BankListItem(BaseModel):
    id: int
    name: str
    question_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


class BankListResponse(BaseModel):
    banks: list[BankListItem]
