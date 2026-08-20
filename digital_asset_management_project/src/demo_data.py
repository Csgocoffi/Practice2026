from __future__ import annotations

import json
from pathlib import Path

from .asset_service import create_asset, list_assets
from .errors import DuplicateAssetError


DEMO_ASSETS = [
    {
        "filename": "brand_guide.txt",
        "title": "Руководство по фирменному стилю",
        "description": "Правила использования логотипа, типографики и визуальных элементов.",
        "category": "Документы",
        "owner": "Отдел маркетинга",
        "status": "Активен",
        "tags": "бренд, дизайн, руководство",
        "content": (
            "DIGITAL ASSET HUB\n\n"
            "Руководство по фирменному стилю\n"
            "1. Логотип используется на светлом фоне.\n"
            "2. Минимальный охранный отступ — 24 px.\n"
            "3. Основной шрифт — системный sans-serif.\n"
        ).encode("utf-8"),
    },
    {
        "filename": "product_catalog.csv",
        "title": "Каталог цифровых продуктов",
        "description": "Демонстрационный реестр продуктов и ответственных подразделений.",
        "category": "Таблицы",
        "owner": "Продуктовый отдел",
        "status": "Активен",
        "tags": "каталог, продукты, csv",
        "content": (
            "product_id,name,owner,status\n"
            "P-001,Личный кабинет,Команда A,active\n"
            "P-002,Мобильное приложение,Команда B,active\n"
            "P-003,Архивный портал,Команда C,archived\n"
        ).encode("utf-8"),
    },
    {
        "filename": "metadata_schema.json",
        "title": "Схема метаданных",
        "description": "JSON-описание обязательных полей карточки цифрового актива.",
        "category": "Технические материалы",
        "owner": "ИТ-отдел",
        "status": "Черновик",
        "tags": "json, метаданные, схема",
        "content": json.dumps(
            {
                "required": ["title", "category", "owner", "status"],
                "statuses": ["Черновик", "Активен", "Архивирован"],
                "versioning": True,
                "checksum": "SHA-256",
            },
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8"),
    },
    {
        "filename": "release_notes.md",
        "title": "Описание релиза 1.0",
        "description": "Список изменений демонстрационной версии системы.",
        "category": "Документы",
        "owner": "Проектная команда",
        "status": "Архивирован",
        "tags": "релиз, документация, markdown",
        "content": (
            "# Релиз 1.0\n\n"
            "- Добавлен каталог активов.\n"
            "- Реализованы теги и фильтры.\n"
            "- Добавлен контроль версий.\n"
            "- Реализован журнал действий.\n"
        ).encode("utf-8"),
    },
]


def seed_demo(db_path: str | Path, storage_dir: str | Path) -> int:
    if list_assets(db_path):
        return 0

    created = 0
    for item in DEMO_ASSETS:
        try:
            create_asset(db_path, storage_dir, **item)
            created += 1
        except DuplicateAssetError:
            pass
    return created
