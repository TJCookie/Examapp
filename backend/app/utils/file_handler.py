"""文件上传处理工具：校验、保存、清理。"""

import uuid
from pathlib import Path

from fastapi import UploadFile, HTTPException, status

from app.config import settings


async def validate_and_save(upload_file: UploadFile) -> tuple[str, str]:
    """校验上传文件并保存到本地。

    Args:
        upload_file: FastAPI UploadFile 对象

    Returns:
        (保存后的文件路径, 原始文件名)

    Raises:
        HTTPException: 文件类型不支持或大小超限时
    """
    # ── 扩展名校验 ──────────────────────────
    original_name = upload_file.filename or "unknown"
    ext = Path(original_name).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"不支持的文件类型 '{ext}'，仅允许：{', '.join(sorted(settings.ALLOWED_EXTENSIONS))}",
        )

    # ── 读取内容并校验大小 ───────────────────
    content = await upload_file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"文件大小超过限制（最大 {settings.MAX_UPLOAD_SIZE_MB}MB）",
        )

    # ── 保存文件（UUID 重命名防冲突）─────────
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved_name = f"{uuid.uuid4()}{ext}"
    saved_path = upload_dir / saved_name
    saved_path.write_bytes(content)

    return str(saved_path), original_name


def remove_file(file_path: str) -> None:
    """安全删除上传文件（仅限 uploads 目录内）。"""
    p = Path(file_path).resolve()
    upload_dir = Path(settings.UPLOAD_DIR).resolve()
    if not str(p).startswith(str(upload_dir)):
        return  # 安全检查：禁止删除 uploads 目录外的文件
    if p.exists():
        p.unlink()
