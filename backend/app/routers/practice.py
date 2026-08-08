"""刷题路由：开始刷题、获取题目、提交答案、统计汇总。"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.database import get_db
from app.models.question_bank import QuestionBank
from app.models.question import Question
from app.models.practice_record import PracticeRecord
from app.models.wrong_question import WrongQuestion
from app.schemas.practice import (
    StartPracticeResponse,
    SubmitAnswerRequest,
    SubmitAnswerResponse,
    PracticeSummaryResponse,
)
from app.schemas.bank import QuestionItem
from app.middleware.auth import get_current_user_id
from app.utils.answer_matcher import check_answer

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/practice", tags=["刷题"])


# ── API 端点 ────────────────────────────────


@router.get("/start", response_model=StartPracticeResponse)
async def start_practice(
    bank_id: int = Query(ge=1),
    random: bool = Query(default=False),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """开始刷题：返回指定题库的全部题目。

    Args:
        bank_id: 题库 ID
        random: 是否随机打乱题目顺序
    """
    # 1. 校验题库存在且属于当前用户
    bank_result = await db.execute(
        select(QuestionBank).where(QuestionBank.id == bank_id)
    )
    bank = bank_result.scalar_one_or_none()
    if bank is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="题库不存在",
        )
    if bank.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问该题库",
        )

    # 2. 查询题目
    stmt = (
        select(Question)
        .where(Question.bank_id == bank_id)
        .order_by(Question.sort_order)
    )
    result = await db.execute(stmt)
    questions = result.scalars().all()

    if not questions:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="该题库没有题目",
        )

    question_items = [_to_question_item(q) for q in questions]

    # 3. 随机打乱（如果需要）
    if random:
        import random as _random
        _random.shuffle(question_items)

    return StartPracticeResponse(
        bank_id=bank.id,
        bank_name=bank.name,
        total_count=len(question_items),
        questions=question_items,
        random_order=random,
    )


@router.get("/questions/{question_id}", response_model=QuestionItem)
async def get_question(
    question_id: int,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """获取单题详情（含所属题库权限校验）。"""
    stmt = (
        select(Question, QuestionBank.user_id)
        .join(QuestionBank, Question.bank_id == QuestionBank.id)
        .where(Question.id == question_id)
    )
    result = await db.execute(stmt)
    row = result.one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="题目不存在",
        )
    question, owner_id = row
    if owner_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问该题目",
        )

    return _to_question_item(question)


@router.post("/submit", response_model=SubmitAnswerResponse)
async def submit_answer(
    body: SubmitAnswerRequest,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """提交单题答案并获取判分结果。

    后端执行判分，写入答题记录和错题本。
    """
    # 1. 查询题目
    result = await db.execute(
        select(Question).where(Question.id == body.question_id)
    )
    question = result.scalar_one_or_none()
    if question is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="题目不存在",
        )

    # 2. 校验题库所有权
    bank_result = await db.execute(
        select(QuestionBank).where(QuestionBank.id == question.bank_id)
    )
    bank = bank_result.scalar_one_or_none()
    if bank is None or bank.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权操作该题目",
        )

    # 3. 判分
    correct_answer = question.answer or ""
    question_type_str = question.type.value if hasattr(question.type, "value") else str(question.type)
    is_correct = check_answer(
        question_type=question_type_str,
        user_answer=body.user_answer,
        correct_answer=correct_answer,
    )

    # 4. 写入答题记录
    record = PracticeRecord(
        user_id=user_id,
        question_id=question.id,
        user_answer=body.user_answer,
        is_correct=is_correct,
    )
    db.add(record)

    # 5. 错题本处理
    if not is_correct:
        # 查询是否已有错题记录
        wr_result = await db.execute(
            select(WrongQuestion).where(
                and_(
                    WrongQuestion.user_id == user_id,
                    WrongQuestion.question_id == question.id,
                )
            )
        )
        wr = wr_result.scalar_one_or_none()
        if wr:
            # 更新已有记录
            wr.wrong_count += 1
            wr.is_active = True
            from datetime import datetime
            wr.last_wrong_at = datetime.utcnow()
        else:
            # 新增错题记录
            wr = WrongQuestion(
                user_id=user_id,
                question_id=question.id,
                wrong_count=1,
                is_active=True,
            )
            db.add(wr)
    else:
        # 答对：若该题曾在错题本中，软移除（is_active=False，保留历史）
        wr_result = await db.execute(
            select(WrongQuestion).where(
                and_(
                    WrongQuestion.user_id == user_id,
                    WrongQuestion.question_id == question.id,
                )
            )
        )
        wr = wr_result.scalar_one_or_none()
        if wr and wr.is_active:
            wr.is_active = False

    await db.flush()

    # 6. 统计已答题数
    answered_result = await db.execute(
        select(func.count()).select_from(PracticeRecord).where(
            and_(
                PracticeRecord.user_id == user_id,
                PracticeRecord.question_id.in_(
                    select(Question.id).where(Question.bank_id == question.bank_id)
                ),
            )
        )
    )
    answered_count = answered_result.scalar() or 0

    # 获取题库总题数
    total_result = await db.execute(
        select(QuestionBank.question_count).where(QuestionBank.id == question.bank_id)
    )
    total_count = total_result.scalar() or 0

    return SubmitAnswerResponse(
        question_id=question.id,
        is_correct=is_correct,
        correct_answer=correct_answer,
        explanation=question.explanation,
        answered_count=answered_count,
        total_count=total_count,
    )


@router.get("/summary", response_model=PracticeSummaryResponse)
async def practice_summary(
    bank_id: int = Query(ge=1),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """刷题汇总统计：正确率 + 错题列表。

    统计该题库下当前用户的所有答题记录。
    """
    # 1. 校验题库所有权
    bank_result = await db.execute(
        select(QuestionBank).where(QuestionBank.id == bank_id)
    )
    bank = bank_result.scalar_one_or_none()
    if bank is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题库不存在")
    if bank.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问该题库")

    # 2. 统计正确/错误数量
    correct_result = await db.execute(
        select(func.count()).select_from(PracticeRecord).where(
            and_(
                PracticeRecord.user_id == user_id,
                PracticeRecord.question_id.in_(
                    select(Question.id).where(Question.bank_id == bank_id)
                ),
                PracticeRecord.is_correct == True,
            )
        )
    )
    correct_count = correct_result.scalar() or 0

    wrong_result = await db.execute(
        select(func.count()).select_from(PracticeRecord).where(
            and_(
                PracticeRecord.user_id == user_id,
                PracticeRecord.question_id.in_(
                    select(Question.id).where(Question.bank_id == bank_id)
                ),
                PracticeRecord.is_correct == False,
            )
        )
    )
    wrong_count = wrong_result.scalar() or 0

    total_count = correct_count + wrong_count

    # 准确率
    accuracy = (correct_count / total_count) if total_count > 0 else 0.0

    # 3. 获取错题列表
    wr_stmt = (
        select(WrongQuestion)
        .where(
            and_(
                WrongQuestion.user_id == user_id,
                WrongQuestion.is_active == True,
                WrongQuestion.question_id.in_(
                    select(Question.id).where(Question.bank_id == bank_id)
                ),
            )
        )
    )
    wr_result = await db.execute(wr_stmt)
    wrong_questions_raw = wr_result.scalars().all()

    # 查询错题对应的题目详情
    wrong_question_items: list[QuestionItem] = []
    for wr in wrong_questions_raw:
        q_result = await db.execute(
            select(Question).where(Question.id == wr.question_id)
        )
        q = q_result.scalar_one_or_none()
        if q:
            wrong_question_items.append(_to_question_item(q))

    # 4. 时间统计
    time_result = await db.execute(
        select(
            func.min(PracticeRecord.practiced_at),
            func.max(PracticeRecord.practiced_at),
        ).where(
            and_(
                PracticeRecord.user_id == user_id,
                PracticeRecord.question_id.in_(
                    select(Question.id).where(Question.bank_id == bank_id)
                ),
            )
        )
    )
    times = time_result.one_or_none()
    started_at, finished_at = (times[0], times[1]) if times else (None, None)

    return PracticeSummaryResponse(
        bank_id=bank_id,
        bank_name=bank.name,
        total_count=total_count,
        correct_count=correct_count,
        wrong_count=wrong_count,
        accuracy=accuracy,
        wrong_questions=wrong_question_items,
        started_at=started_at,
        finished_at=finished_at,
    )


# ── 内部工具函数 ────────────────────────────


def _to_question_item(q: Question) -> QuestionItem:
    """将 ORM 模型转为 Pydantic 响应模型。"""
    from app.models.question import QuestionType as QT
    return QuestionItem(
        id=q.id,
        bank_id=q.bank_id,
        stem=q.stem,
        type=q.type.value if isinstance(q.type, QT) else q.type,
        options=[{"label": o["label"], "content": o["content"]} for o in q.options]
        if q.options
        else None,
        answer=q.answer,
        explanation=q.explanation,
        sort_order=q.sort_order,
    )
