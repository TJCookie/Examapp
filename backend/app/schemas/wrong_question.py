"""错题本相关 Pydantic 请求/响应模型。"""

from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.bank import OptionItem


class WrongQuestionItem(BaseModel):
    """错题本中的一条错题（含题目与所属题库信息）。"""

    id: int  # wrong_questions 记录 id
    question_id: int
    wrong_count: int
    last_wrong_at: datetime
    note: str | None = None  # 用户备注

    # 题目信息
    stem: str
    type: str
    options: list[OptionItem] | None = None
    answer: str
    explanation: str | None = None
    sort_order: int

    # 所属题库
    bank_id: int
    bank_name: str


class WrongQuestionListResponse(BaseModel):
    items: list[WrongQuestionItem] = []


class NoteUpdateRequest(BaseModel):
    note: str | None = Field(default=None, description="备注内容，空字符串/null 表示清除")


class NoteUpdateResponse(BaseModel):
    id: int
    note: str | None = None
