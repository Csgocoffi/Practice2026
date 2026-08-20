from pathlib import Path

import pytest

from src.asset_service import (
    add_version,
    create_asset,
    get_asset,
    list_assets,
    list_versions,
    set_status,
    update_metadata,
)
from src.errors import DuplicateAssetError, DuplicateVersionError


def test_create_and_search_asset(tmp_path: Path) -> None:
    db = tmp_path / "assets.db"
    storage = tmp_path / "storage"

    uid = create_asset(
        db,
        storage,
        filename="guide.txt",
        content=b"first content",
        title="Brand Guide",
        description="Rules",
        category="Documents",
        owner="Marketing",
        status="Активен",
        tags="brand, guide",
    )

    asset = get_asset(db, uid)
    assert asset["title"] == "Brand Guide"
    assert asset["current_version"] == 1
    assert "brand" in asset["tags"]
    assert Path(asset["storage_path"]).exists()

    found = list_assets(db, query="brand", tag="guide")
    assert len(found) == 1
    assert found[0]["asset_uid"] == uid


def test_duplicate_asset_is_rejected(tmp_path: Path) -> None:
    db = tmp_path / "assets.db"
    storage = tmp_path / "storage"
    kwargs = dict(
        filename="same.txt",
        content=b"same bytes",
        title="Same",
        category="Documents",
    )

    create_asset(db, storage, **kwargs)
    with pytest.raises(DuplicateAssetError):
        create_asset(db, storage, **kwargs)


def test_versioning_and_duplicate_version_check(tmp_path: Path) -> None:
    db = tmp_path / "assets.db"
    storage = tmp_path / "storage"

    uid = create_asset(
        db,
        storage,
        filename="manual.txt",
        content=b"version one",
        title="Manual",
    )

    version = add_version(
        db,
        storage,
        asset_uid=uid,
        filename="manual_v2.txt",
        content=b"version two",
        note="Updated text",
    )
    assert version == 2

    asset = get_asset(db, uid)
    assert asset["current_version"] == 2

    versions = list_versions(db, uid)
    assert [row["version_number"] for row in versions] == [2, 1]

    with pytest.raises(DuplicateVersionError):
        add_version(
            db,
            storage,
            asset_uid=uid,
            filename="manual_copy.txt",
            content=b"version two",
        )


def test_metadata_and_archive_flow(tmp_path: Path) -> None:
    db = tmp_path / "assets.db"
    storage = tmp_path / "storage"

    uid = create_asset(
        db,
        storage,
        filename="table.csv",
        content=b"a,b\n1,2\n",
        title="Table",
        status="Черновик",
    )

    update_metadata(
        db,
        asset_uid=uid,
        title="Product Table",
        description="Updated",
        category="Таблицы",
        owner="Analytics",
        status="Активен",
        tags="data, csv",
    )
    updated = get_asset(db, uid)
    assert updated["title"] == "Product Table"
    assert updated["status"] == "Активен"
    assert updated["category"] == "Таблицы"

    set_status(db, asset_uid=uid, status="Архивирован")
    archived = get_asset(db, uid)
    assert archived["status"] == "Архивирован"

    results = list_assets(db, status="Архивирован")
    assert len(results) == 1
