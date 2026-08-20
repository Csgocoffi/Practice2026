from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .database import connection, init_db
from .errors import (
    AssetNotFoundError,
    DuplicateAssetError,
    DuplicateVersionError,
    ValidationError,
)
from .utils import detect_mime_type, normalize_tags, safe_extension, sha256_bytes


MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _validate_upload(filename: str, content: bytes) -> None:
    if not filename or not filename.strip():
        raise ValidationError("Не указано имя файла.")
    if not content:
        raise ValidationError("Файл пуст.")
    if len(content) > MAX_FILE_SIZE:
        raise ValidationError("Размер файла превышает 20 МБ.")


def _write_atomic(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_bytes(content)
    os.replace(temp_path, path)


def _asset_row_by_uid(conn, asset_uid: str):
    row = conn.execute(
        "SELECT * FROM assets WHERE asset_uid = ?",
        (asset_uid,),
    ).fetchone()
    if row is None:
        raise AssetNotFoundError(f"Актив {asset_uid} не найден.")
    return row


def create_asset(
    db_path: str | Path,
    storage_dir: str | Path,
    *,
    filename: str,
    content: bytes,
    title: str,
    description: str = "",
    category: str = "Прочее",
    owner: str = "",
    status: str = "Активен",
    tags: str | list[str] = "",
) -> str:
    init_db(db_path)
    _validate_upload(filename, content)

    title = title.strip()
    if not title:
        raise ValidationError("Название актива не может быть пустым.")

    digest = sha256_bytes(content)
    extension = safe_extension(filename)
    mime_type = detect_mime_type(filename)
    asset_uid = f"AST-{uuid.uuid4().hex[:8].upper()}"
    stored_path = Path(storage_dir) / asset_uid / f"v001{extension}"
    created_at = _now()
    normalized_tags = normalize_tags(tags)

    try:
        with connection(db_path) as conn:
            duplicate = conn.execute(
                "SELECT asset_uid, title FROM assets WHERE sha256 = ?",
                (digest,),
            ).fetchone()
            if duplicate is not None:
                raise DuplicateAssetError(
                    f"Такой файл уже зарегистрирован как {duplicate['asset_uid']} "
                    f"«{duplicate['title']}»."
                )

            _write_atomic(stored_path, content)

            cursor = conn.execute(
                """
                INSERT INTO assets (
                    asset_uid, title, description, category, owner, status,
                    current_version, original_name, mime_type, extension,
                    size_bytes, sha256, storage_path, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    asset_uid,
                    title,
                    description.strip(),
                    category.strip() or "Прочее",
                    owner.strip(),
                    status,
                    filename,
                    mime_type,
                    extension,
                    len(content),
                    digest,
                    str(stored_path),
                    created_at,
                    created_at,
                ),
            )
            asset_id = int(cursor.lastrowid)

            conn.execute(
                """
                INSERT INTO asset_versions (
                    asset_id, version_number, original_name, mime_type,
                    size_bytes, sha256, storage_path, note, created_at
                )
                VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    asset_id,
                    filename,
                    mime_type,
                    len(content),
                    digest,
                    str(stored_path),
                    "Первая версия",
                    created_at,
                ),
            )

            conn.executemany(
                "INSERT INTO asset_tags (asset_id, tag) VALUES (?, ?)",
                [(asset_id, tag) for tag in normalized_tags],
            )

            conn.execute(
                """
                INSERT INTO audit_log (asset_id, action, details, created_at)
                VALUES (?, 'Создание', ?, ?)
                """,
                (asset_id, f"Зарегистрирован файл {filename}", created_at),
            )
    except Exception:
        if stored_path.exists():
            stored_path.unlink(missing_ok=True)
        raise

    return asset_uid


def add_version(
    db_path: str | Path,
    storage_dir: str | Path,
    *,
    asset_uid: str,
    filename: str,
    content: bytes,
    note: str = "",
) -> int:
    init_db(db_path)
    _validate_upload(filename, content)

    digest = sha256_bytes(content)
    extension = safe_extension(filename)
    mime_type = detect_mime_type(filename)
    created_at = _now()
    stored_path: Path | None = None

    try:
        with connection(db_path) as conn:
            asset = _asset_row_by_uid(conn, asset_uid)
            if digest == asset["sha256"]:
                raise DuplicateVersionError(
                    "Новая версия полностью совпадает с текущей."
                )

            version_number = int(asset["current_version"]) + 1
            stored_path = (
                Path(storage_dir)
                / asset_uid
                / f"v{version_number:03d}{extension}"
            )
            _write_atomic(stored_path, content)

            conn.execute(
                """
                INSERT INTO asset_versions (
                    asset_id, version_number, original_name, mime_type,
                    size_bytes, sha256, storage_path, note, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    asset["id"],
                    version_number,
                    filename,
                    mime_type,
                    len(content),
                    digest,
                    str(stored_path),
                    note.strip(),
                    created_at,
                ),
            )

            conn.execute(
                """
                UPDATE assets
                SET current_version = ?, original_name = ?, mime_type = ?,
                    extension = ?, size_bytes = ?, sha256 = ?,
                    storage_path = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    version_number,
                    filename,
                    mime_type,
                    extension,
                    len(content),
                    digest,
                    str(stored_path),
                    created_at,
                    asset["id"],
                ),
            )

            conn.execute(
                """
                INSERT INTO audit_log (asset_id, action, details, created_at)
                VALUES (?, 'Новая версия', ?, ?)
                """,
                (
                    asset["id"],
                    f"Добавлена версия {version_number}: {filename}",
                    created_at,
                ),
            )
    except Exception:
        if stored_path is not None and stored_path.exists():
            stored_path.unlink(missing_ok=True)
        raise

    return version_number


def update_metadata(
    db_path: str | Path,
    *,
    asset_uid: str,
    title: str,
    description: str,
    category: str,
    owner: str,
    status: str,
    tags: str | list[str],
) -> None:
    title = title.strip()
    if not title:
        raise ValidationError("Название актива не может быть пустым.")

    updated_at = _now()
    normalized_tags = normalize_tags(tags)

    with connection(db_path) as conn:
        asset = _asset_row_by_uid(conn, asset_uid)
        conn.execute(
            """
            UPDATE assets
            SET title = ?, description = ?, category = ?, owner = ?,
                status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                title,
                description.strip(),
                category.strip() or "Прочее",
                owner.strip(),
                status,
                updated_at,
                asset["id"],
            ),
        )
        conn.execute("DELETE FROM asset_tags WHERE asset_id = ?", (asset["id"],))
        conn.executemany(
            "INSERT INTO asset_tags (asset_id, tag) VALUES (?, ?)",
            [(asset["id"], tag) for tag in normalized_tags],
        )
        conn.execute(
            """
            INSERT INTO audit_log (asset_id, action, details, created_at)
            VALUES (?, 'Изменение метаданных', ?, ?)
            """,
            (asset["id"], "Обновлены карточка и теги", updated_at),
        )


def set_status(
    db_path: str | Path,
    *,
    asset_uid: str,
    status: str,
) -> None:
    if status not in {"Черновик", "Активен", "Архивирован"}:
        raise ValidationError("Недопустимый статус.")

    updated_at = _now()
    with connection(db_path) as conn:
        asset = _asset_row_by_uid(conn, asset_uid)
        conn.execute(
            "UPDATE assets SET status = ?, updated_at = ? WHERE id = ?",
            (status, updated_at, asset["id"]),
        )
        conn.execute(
            """
            INSERT INTO audit_log (asset_id, action, details, created_at)
            VALUES (?, 'Изменение статуса', ?, ?)
            """,
            (asset["id"], f"Новый статус: {status}", updated_at),
        )


def get_asset(db_path: str | Path, asset_uid: str) -> dict[str, Any]:
    with connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                a.*,
                COALESCE(GROUP_CONCAT(t.tag, ', '), '') AS tags
            FROM assets a
            LEFT JOIN asset_tags t ON t.asset_id = a.id
            WHERE a.asset_uid = ?
            GROUP BY a.id
            """,
            (asset_uid,),
        ).fetchone()
        if row is None:
            raise AssetNotFoundError(f"Актив {asset_uid} не найден.")
        return dict(row)


def list_assets(
    db_path: str | Path,
    *,
    query: str = "",
    category: str = "",
    status: str = "",
    owner: str = "",
    tag: str = "",
) -> list[dict[str, Any]]:
    init_db(db_path)
    conditions: list[str] = []
    params: list[str] = []

    if query.strip():
        term = f"%{query.strip().lower()}%"
        conditions.append(
            "(LOWER(a.title) LIKE ? OR LOWER(a.description) LIKE ? "
            "OR LOWER(a.original_name) LIKE ? OR LOWER(a.asset_uid) LIKE ?)"
        )
        params.extend([term, term, term, term])
    if category:
        conditions.append("a.category = ?")
        params.append(category)
    if status:
        conditions.append("a.status = ?")
        params.append(status)
    if owner.strip():
        conditions.append("LOWER(a.owner) LIKE ?")
        params.append(f"%{owner.strip().lower()}%")
    if tag.strip():
        conditions.append(
            "EXISTS (SELECT 1 FROM asset_tags tx "
            "WHERE tx.asset_id = a.id AND LOWER(tx.tag) LIKE ?)"
        )
        params.append(f"%{tag.strip().lower()}%")

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

    sql = f"""
        SELECT
            a.*,
            COALESCE(GROUP_CONCAT(t.tag, ', '), '') AS tags
        FROM assets a
        LEFT JOIN asset_tags t ON t.asset_id = a.id
        {where_clause}
        GROUP BY a.id
        ORDER BY a.updated_at DESC, a.id DESC
    """

    with connection(db_path) as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def list_versions(
    db_path: str | Path,
    asset_uid: str,
) -> list[dict[str, Any]]:
    with connection(db_path) as conn:
        asset = _asset_row_by_uid(conn, asset_uid)
        rows = conn.execute(
            """
            SELECT *
            FROM asset_versions
            WHERE asset_id = ?
            ORDER BY version_number DESC
            """,
            (asset["id"],),
        ).fetchall()
        return [dict(row) for row in rows]


def list_audit(
    db_path: str | Path,
    asset_uid: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    with connection(db_path) as conn:
        if asset_uid:
            asset = _asset_row_by_uid(conn, asset_uid)
            rows = conn.execute(
                """
                SELECT action, details, created_at
                FROM audit_log
                WHERE asset_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (asset["id"], limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT
                    l.action,
                    l.details,
                    l.created_at,
                    COALESCE(a.asset_uid, '') AS asset_uid,
                    COALESCE(a.title, '') AS title
                FROM audit_log l
                LEFT JOIN assets a ON a.id = l.asset_id
                ORDER BY l.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]


def dashboard_stats(db_path: str | Path) -> dict[str, Any]:
    init_db(db_path)
    with connection(db_path) as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'Активен' THEN 1 ELSE 0 END) AS active,
                SUM(CASE WHEN status = 'Архивирован' THEN 1 ELSE 0 END) AS archived,
                COALESCE(SUM(size_bytes), 0) AS total_size,
                COALESCE(SUM(current_version), 0) AS total_versions
            FROM assets
            """
        ).fetchone()

        by_category = [
            dict(row)
            for row in conn.execute(
                """
                SELECT category, COUNT(*) AS count
                FROM assets
                GROUP BY category
                ORDER BY count DESC, category
                """
            ).fetchall()
        ]

        by_type = [
            dict(row)
            for row in conn.execute(
                """
                SELECT
                    CASE WHEN extension = '' THEN 'без расширения' ELSE extension END AS type,
                    COUNT(*) AS count
                FROM assets
                GROUP BY extension
                ORDER BY count DESC, type
                """
            ).fetchall()
        ]

        recent = [
            dict(row)
            for row in conn.execute(
                """
                SELECT asset_uid, title, category, status, current_version, updated_at
                FROM assets
                ORDER BY updated_at DESC, id DESC
                LIMIT 7
                """
            ).fetchall()
        ]

    return {
        "total": int(totals["total"] or 0),
        "active": int(totals["active"] or 0),
        "archived": int(totals["archived"] or 0),
        "total_size": int(totals["total_size"] or 0),
        "total_versions": int(totals["total_versions"] or 0),
        "by_category": by_category,
        "by_type": by_type,
        "recent": recent,
    }
