"""题库路由：上传、预览、确认导入、列表、删除。"""

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, Body
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.config import settings
from app.models.question_bank import QuestionBank
from app.models.question import Question, QuestionType
from app.models.practice_record import PracticeRecord
from app.models.wrong_question import WrongQuestion
from app.schemas.bank import (
    UploadResponse,
    ConfirmRequest,
    ConfirmResponse,
    BankListItem,
    BankListResponse,
    QuestionItem,
    ParseError,
)
from app.middleware.auth import get_current_user_id
from app.utils.file_handler import validate_and_save, remove_file
from app.parsers.docx_parser import DocxParser
from app.parsers.pdf_parser import PdfParser
from app.parsers.xlsx_parser import XlsxParser
from app.parsers.base import ParseResult

router = APIRouter(prefix="/api/banks", tags=["题库"])

# ── 模板缓存 ───────────────────────────────
_TEMPLATES: dict[str, dict] = {}


def _load_template(name: str) -> dict:
    """加载解析模板（带缓存）。"""
    if name not in _TEMPLATES:
        tmpl_path = Path(__file__).resolve().parent.parent / "parsers" / "templates" / f"{name}.json"
        if not tmpl_path.exists():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"解析模板 '{name}' 不存在",
            )
        _TEMPLATES[name] = json.loads(tmpl_path.read_text(encoding="utf-8"))
    return _TEMPLATES[name]


def _get_parser(file_ext: str):
    """根据文件扩展名获取对应的解析器实例。"""
    ext = file_ext.lower()
    if ext == ".docx":
        return DocxParser()
    if ext == ".pdf":
        return PdfParser()
    if ext == ".xlsx":
        return XlsxParser()
    raise HTTPException(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail=f"不支持的文件类型 '{ext}'",
    )


# ── API 端点 ────────────────────────────────


@router.post("/upload", response_model=UploadResponse)
async def upload_bank(
    file: UploadFile = File(...),
    template: str = Form(default="template_a"),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """上传题库文件并执行解析预览。

    返回解析后的题目列表供用户预览确认，暂不写入数据库。
    题目通过 POST /api/banks/{id}/confirm 确认后写入。
    """
    # 1. 保存文件
    saved_path, original_name = await validate_and_save(file)

    # 2. 加载模板
    tmpl = _load_template(template)

    # 3. 选择解析器并解析
    ext = Path(original_name).suffix
    parser = _get_parser(ext)
    result: ParseResult = await parser.parse(saved_path, tmpl)

    # 4. 暂存解析结果（创建临时题库记录，带 preview 标记）
    bank = QuestionBank(
        name=Path(original_name).stem,
        original_file=saved_path,
        question_count=len(result.questions),
        user_id=user_id,
    )
    db.add(bank)
    await db.flush()

    # 5. 题目暂存到数据库（用于预览确认阶段的编辑）
    saved_questions: list[Question] = []
    for q in result.questions:
        question = Question(
            bank_id=bank.id,
            type=QuestionType(q.get("type", "single_choice")),
            stem=q.get("stem", ""),
            options=q.get("options"),
            answer=q.get("answer", ""),
            explanation=q.get("explanation"),
            sort_order=q.get("sort_order", 0),
        )
        db.add(question)
        saved_questions.append(question)
    await db.flush()

    # 附加一致性校验结果与置信度（随解析结果返回，预览页展示）
    question_items = []
    for q, pq in zip(saved_questions, result.questions):
        item = _to_question_item(q)
        item.confidence = pq.get("confidence")
        item.issues = pq.get("issues", [])
        question_items.append(item)

    return UploadResponse(
        bank_id=bank.id,
        bank_name=bank.name,
        questions=question_items,
        errors=[ParseError(**e) for e in result.errors],
        template_name=result.template_name,
        ocr_used=result.ocr_used,
    )


@router.get("/{bank_id}/preview", response_model=UploadResponse)
async def preview_bank(
    bank_id: int,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """获取已上传题库的解析预览（分页）。

    返回题库信息和已解析的题目列表，用户可以在此阶段修改题目。
    """
    bank = await _get_bank(bank_id, user_id, db)

    # 查询题目
    stmt = (
        select(Question)
        .where(Question.bank_id == bank_id)
        .order_by(Question.sort_order)
    )
    result = await db.execute(stmt)
    questions = result.scalars().all()

    return UploadResponse(
        bank_id=bank.id,
        bank_name=bank.name,
        questions=[_to_question_item(q) for q in questions],
        errors=[],
        template_name="",
    )


@router.post("/{bank_id}/confirm", response_model=ConfirmResponse)
async def confirm_bank(
    bank_id: int,
    questions: list[QuestionItem],
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """确认解析结果，用前端修正后的题目覆盖暂存数据。

    此操作：
        1. 删除该题库下已有的暂存题目
        2. 写入前端修正后的题目列表
        3. 更新题库的 question_count
    """
    bank = await _get_bank(bank_id, user_id, db)

    # 删除旧题目（替换为修正后的题目）
    await db.execute(
        Question.__table__.delete().where(Question.bank_id == bank_id)
    )

    # 写入修正后的题目
    for i, q in enumerate(questions):
        question = Question(
            bank_id=bank_id,
            type=QuestionType(q.type),
            stem=q.stem,
            options=[o.model_dump() for o in q.options] if q.options else None,
            answer=q.answer,
            explanation=q.explanation,
            sort_order=i + 1,
        )
        db.add(question)

    bank.question_count = len(questions)
    await db.flush()

    return ConfirmResponse(
        bank_id=bank_id,
        question_count=len(questions),
    )


@router.get("", response_model=BankListResponse)
async def list_banks(
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """获取当前用户的题库列表。"""
    stmt = (
        select(QuestionBank)
        .where(QuestionBank.user_id == user_id)
        .order_by(QuestionBank.created_at.desc())
    )
    result = await db.execute(stmt)
    banks = result.scalars().all()

    return BankListResponse(
        banks=[BankListItem.model_validate(b) for b in banks]
    )


@router.delete("/{bank_id}")
async def delete_bank(
    bank_id: int,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """删除题库及关联数据（题目、答题记录、错题记录、上传文件）。"""
    bank = await _get_bank(bank_id, user_id, db)

    # 保存文件路径用于清理
    file_path = bank.original_file

    # 显式删除关联题目（ORM cascade 需加载对象才能生效）
    from sqlalchemy import delete as sql_delete
    await db.execute(sql_delete(Question).where(Question.bank_id == bank_id))
    await db.execute(sql_delete(PracticeRecord).where(
        PracticeRecord.question_id.in_(
            select(Question.id).where(Question.bank_id == bank_id)
        )
    ))
    await db.execute(sql_delete(WrongQuestion).where(
        WrongQuestion.question_id.in_(
            select(Question.id).where(Question.bank_id == bank_id)
        )
    ))
    await db.delete(bank)
    await db.flush()

    # 删除上传文件
    remove_file(file_path)

    return {"code": 200, "message": "已删除"}


# ── 内部工具函数 ────────────────────────────


async def _get_bank(bank_id: int, user_id: int, db: AsyncSession) -> QuestionBank:
    """获取题库并校验所有权。"""
    result = await db.execute(
        select(QuestionBank).where(QuestionBank.id == bank_id)
    )
    bank = result.scalar_one_or_none()
    if bank is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题库不存在")
    if bank.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问该题库")
    return bank


def _to_question_item(q: Question) -> QuestionItem:
    """将 ORM 模型转为 Pydantic 响应模型。"""
    return QuestionItem(
        id=q.id,
        bank_id=q.bank_id,
        stem=q.stem,
        type=q.type.value if isinstance(q.type, QuestionType) else q.type,
        options=[{"label": o["label"], "content": o["content"]} for o in q.options]
        if q.options
        else None,
        answer=q.answer,
        explanation=q.explanation,
        sort_order=q.sort_order,
    )
