"""错题本路由：查询当前用户的错题列表、更新错题备注。"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.database import get_db
from app.models.wrong_question import WrongQuestion
from app.models.question import Question
from app.models.question_bank import QuestionBank
from app.schemas.wrong_question import (
    WrongQuestionItem,
    WrongQuestionListResponse,
    NoteUpdateRequest,
    NoteUpdateResponse,
)
from app.middleware.auth import get_current_user_id

router = APIRouter(prefix="/api/wrong-questions", tags=["错题本"])


@router.get("", response_model=WrongQuestionListResponse)
async def list_wrong_questions(
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """当前用户的错题列表（仅 is_active=true）。

    返回包含题目详情与所属题库信息，前端按题库分组展示。
    排序：错误次数降序、最近错误时间降序，方便用户优先看到高频错题。
    """
    stmt = (
        select(WrongQuestion, Question, QuestionBank)
        .join(Question, WrongQuestion.question_id == Question.id)
        .join(QuestionBank, Question.bank_id == QuestionBank.id)
        .where(
            and_(
                WrongQuestion.user_id == user_id,
                WrongQuestion.is_active == True,  # noqa: E712
            )
        )
        .order_by(
            WrongQuestion.wrong_count.desc(),
            WrongQuestion.last_wrong_at.desc(),
        )
    )
    result = await db.execute(stmt)
    rows = result.all()
    return WrongQuestionListResponse(
        items=[_to_item(wr, q, bank) for wr, q, bank in rows]
    )


@router.post("/{wrong_id}/note", response_model=NoteUpdateResponse)
async def update_note(
    wrong_id: int,
    body: NoteUpdateRequest,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """更新某条错题的备注（传空字符串或 null 清除备注）。"""
    result = await db.execute(
        select(WrongQuestion).where(WrongQuestion.id == wrong_id)
    )
    wr = result.scalar_one_or_none()
    if wr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="错题记录不存在",
        )
    if wr.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问该错题",
        )

    wr.note = (body.note or "").strip() or None
    await db.flush()
    return NoteUpdateResponse(id=wr.id, note=wr.note)


def _to_item(
    wr: WrongQuestion,
    q: Question,
    bank: QuestionBank,
) -> WrongQuestionItem:
    """将 ORM 关联数据转为响应模型。"""
    qtype = q.type.value if hasattr(q.type, "value") else str(q.type)
    options = (
        [{"label": o["label"], "content": o["content"]} for o in q.options]
        if q.options
        else None
    )
    return WrongQuestionItem(
        id=wr.id,
        question_id=q.id,
        wrong_count=wr.wrong_count,
        last_wrong_at=wr.last_wrong_at,
        note=wr.note,
        stem=q.stem,
        type=qtype,
        options=options,
        answer=q.answer,
        explanation=q.explanation,
        sort_order=q.sort_order,
        bank_id=bank.id,
        bank_name=bank.name,
    )
