"""刷题相关 Pydantic 请求/响应模型。"""

from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.bank import QuestionItem


# ── 开始刷题 ─────────────────────────────


class StartPracticeResponse(BaseModel):
    """开始刷题的响应：返回试题列表和题库信息。"""
    bank_id: int
    bank_name: str
    total_count: int
    questions: list[QuestionItem]
    random_order: bool = False


# ── 提交答案 ─────────────────────────────


class SubmitAnswerRequest(BaseModel):
    """提交单个题目答案的请求。"""
    question_id: int = Field(ge=1)
    user_answer: str = ""


class SubmitAnswerResponse(BaseModel):
    """提交答案后的判分结果。"""
    question_id: int
    is_correct: bool
    correct_answer: str
    explanation: str | None = None
    # 累计进度
    answered_count: int
    total_count: int


# ── 刷题汇总 ─────────────────────────────


class PracticeSummaryResponse(BaseModel):
    """刷题结束后汇总统计。"""
    bank_id: int
    bank_name: str
    total_count: int
    correct_count: int
    wrong_count: int
    accuracy: float = 0.0  # 0.0 ~ 1.0
    # 错题列表（用于展示和错题重刷）
    wrong_questions: list[QuestionItem] = []
    started_at: datetime | None = None
    finished_at: datetime | None = None
