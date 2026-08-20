from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from src.asset_service import (
    add_version,
    create_asset,
    dashboard_stats,
    get_asset,
    list_assets,
    list_audit,
    list_versions,
    set_status,
    update_metadata,
)
from src.database import init_db
from src.demo_data import seed_demo
from src.errors import AssetError
from src.utils import human_size


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DAM_DB_PATH", BASE_DIR / "data" / "assets.db"))
STORAGE_DIR = Path(os.getenv("DAM_STORAGE_DIR", BASE_DIR / "storage"))

CATEGORIES = [
    "Документы",
    "Изображения",
    "Видео",
    "Аудио",
    "Таблицы",
    "Презентации",
    "Технические материалы",
    "Прочее",
]
STATUSES = ["Черновик", "Активен", "Архивирован"]


st.set_page_config(
    page_title="Digital Asset Hub",
    page_icon="🗂️",
    layout="wide",
)

init_db(DB_PATH)


def table_for_assets(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    view = df[
        [
            "asset_uid",
            "title",
            "category",
            "owner",
            "status",
            "current_version",
            "size_bytes",
            "updated_at",
            "tags",
        ]
    ].copy()
    view["size_bytes"] = view["size_bytes"].map(human_size)
    view.columns = [
        "ID",
        "Название",
        "Категория",
        "Владелец",
        "Статус",
        "Версия",
        "Размер",
        "Обновлён",
        "Теги",
    ]
    return view


def asset_label(row: dict) -> str:
    return f"{row['asset_uid']} | {row['title']}"


def preview_asset(asset: dict) -> None:
    path = Path(asset["storage_path"])
    if not path.exists():
        st.error("Файл не найден в локальном хранилище.")
        return

    mime = asset["mime_type"]
    extension = asset["extension"].lower()
    data = path.read_bytes()

    st.download_button(
        "Скачать текущую версию",
        data=data,
        file_name=asset["original_name"],
        mime=mime,
        use_container_width=True,
    )

    if mime.startswith("image/"):
        st.image(data, caption=asset["original_name"])
    elif extension == ".csv":
        try:
            st.dataframe(pd.read_csv(path), use_container_width=True)
        except Exception as exc:
            st.warning(f"Предпросмотр CSV недоступен: {exc}")
    elif extension == ".json":
        try:
            st.json(json.loads(data.decode("utf-8")))
        except Exception:
            st.code(data.decode("utf-8", errors="replace"), language="json")
    elif extension in {".txt", ".md", ".py", ".sql", ".yaml", ".yml", ".xml"}:
        language = extension.lstrip(".") or None
        st.code(data.decode("utf-8", errors="replace"), language=language)
    else:
        st.info("Для этого типа доступно скачивание, но не встроенный предпросмотр.")


st.title("🗂️ Digital Asset Hub")
st.caption(
    "Учебная система управления цифровыми активами: каталог, метаданные, "
    "поиск, версии, архив и журнал действий."
)

with st.sidebar:
    st.subheader("Навигация")
    page = st.radio(
        "Раздел",
        [
            "Панель управления",
            "Добавить актив",
            "Каталог",
            "Версии и журнал",
            "О проекте",
        ],
        label_visibility="collapsed",
    )
    st.divider()
    if st.button("Загрузить демоданные", use_container_width=True):
        created = seed_demo(DB_PATH, STORAGE_DIR)
        if created:
            st.success(f"Добавлено активов: {created}")
            st.rerun()
        else:
            st.info("В каталоге уже есть данные.")
    st.caption("Автор проекта: Гунин Егор Александрович")


if page == "Панель управления":
    stats = dashboard_stats(DB_PATH)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Всего активов", stats["total"])
    c2.metric("Активных", stats["active"])
    c3.metric("В архиве", stats["archived"])
    c4.metric("Всего версий", stats["total_versions"])
    c5.metric("Общий размер", human_size(stats["total_size"]))

    left, right = st.columns(2)
    with left:
        st.subheader("Распределение по категориям")
        category_df = pd.DataFrame(stats["by_category"])
        if category_df.empty:
            st.info("Нет данных для построения диаграммы.")
        else:
            st.bar_chart(
                category_df.set_index("category")["count"],
                x_label="Категория",
                y_label="Количество",
            )

    with right:
        st.subheader("Распределение по типам файлов")
        type_df = pd.DataFrame(stats["by_type"])
        if type_df.empty:
            st.info("Нет данных для построения диаграммы.")
        else:
            st.bar_chart(
                type_df.set_index("type")["count"],
                x_label="Расширение",
                y_label="Количество",
            )

    st.subheader("Последние изменения")
    recent = pd.DataFrame(stats["recent"])
    if recent.empty:
        st.info("Каталог пока пуст. Добавьте актив или загрузите демоданные.")
    else:
        recent.columns = [
            "ID",
            "Название",
            "Категория",
            "Статус",
            "Версия",
            "Обновлён",
        ]
        st.dataframe(recent, use_container_width=True, hide_index=True)


elif page == "Добавить актив":
    st.subheader("Регистрация цифрового актива")
    uploaded = st.file_uploader(
        "Выберите файл",
        help="Максимальный размер одного файла — 20 МБ.",
    )

    with st.form("create_asset_form"):
        title = st.text_input("Название актива")
        description = st.text_area("Описание")
        c1, c2 = st.columns(2)
        category = c1.selectbox("Категория", CATEGORIES)
        owner = c2.text_input("Владелец или подразделение")
        c3, c4 = st.columns(2)
        status = c3.selectbox("Статус", STATUSES, index=1)
        tags = c4.text_input("Теги через запятую")
        submitted = st.form_submit_button(
            "Добавить актив",
            use_container_width=True,
        )

    if submitted:
        if uploaded is None:
            st.error("Сначала выберите файл.")
        else:
            try:
                uid = create_asset(
                    DB_PATH,
                    STORAGE_DIR,
                    filename=uploaded.name,
                    content=uploaded.getvalue(),
                    title=title,
                    description=description,
                    category=category,
                    owner=owner,
                    status=status,
                    tags=tags,
                )
                st.success(f"Актив успешно зарегистрирован: {uid}")
            except AssetError as exc:
                st.error(str(exc))


elif page == "Каталог":
    st.subheader("Каталог цифровых активов")

    f1, f2, f3 = st.columns(3)
    query = f1.text_input("Поиск", placeholder="Название, ID, файл или описание")
    category = f2.selectbox("Категория", ["Все"] + CATEGORIES)
    status = f3.selectbox("Статус", ["Все"] + STATUSES)

    f4, f5 = st.columns(2)
    owner = f4.text_input("Владелец")
    tag = f5.text_input("Тег")

    rows = list_assets(
        DB_PATH,
        query=query,
        category="" if category == "Все" else category,
        status="" if status == "Все" else status,
        owner=owner,
        tag=tag,
    )

    st.caption(f"Найдено активов: {len(rows)}")
    table = table_for_assets(rows)
    if table.empty:
        st.info("По заданным условиям ничего не найдено.")
    else:
        st.dataframe(table, use_container_width=True, hide_index=True)

        selected_label = st.selectbox(
            "Открыть карточку",
            [asset_label(row) for row in rows],
        )
        selected_uid = selected_label.split(" | ", 1)[0]
        asset = get_asset(DB_PATH, selected_uid)

        st.divider()
        st.subheader(asset["title"])

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("ID", asset["asset_uid"])
        m2.metric("Статус", asset["status"])
        m3.metric("Текущая версия", asset["current_version"])
        m4.metric("Размер", human_size(asset["size_bytes"]))

        st.write(asset["description"] or "Описание не заполнено.")
        st.caption(
            f"Категория: {asset['category']} | "
            f"Владелец: {asset['owner'] or 'не указан'} | "
            f"Теги: {asset['tags'] or 'нет'}"
        )

        action1, action2 = st.columns(2)
        if asset["status"] != "Архивирован":
            if action1.button("Переместить в архив", use_container_width=True):
                set_status(DB_PATH, asset_uid=selected_uid, status="Архивирован")
                st.success("Актив перемещён в архив.")
                st.rerun()
        else:
            if action1.button("Восстановить из архива", use_container_width=True):
                set_status(DB_PATH, asset_uid=selected_uid, status="Активен")
                st.success("Актив восстановлен.")
                st.rerun()

        with st.expander("Редактировать метаданные"):
            with st.form("edit_metadata_form"):
                new_title = st.text_input("Название", value=asset["title"])
                new_description = st.text_area(
                    "Описание",
                    value=asset["description"],
                )
                ec1, ec2 = st.columns(2)
                new_category = ec1.selectbox(
                    "Категория",
                    CATEGORIES,
                    index=(
                        CATEGORIES.index(asset["category"])
                        if asset["category"] in CATEGORIES
                        else len(CATEGORIES) - 1
                    ),
                )
                new_owner = ec2.text_input("Владелец", value=asset["owner"])
                ec3, ec4 = st.columns(2)
                new_status = ec3.selectbox(
                    "Статус",
                    STATUSES,
                    index=STATUSES.index(asset["status"]),
                )
                new_tags = ec4.text_input("Теги", value=asset["tags"])
                save_metadata = st.form_submit_button(
                    "Сохранить изменения",
                    use_container_width=True,
                )

            if save_metadata:
                try:
                    update_metadata(
                        DB_PATH,
                        asset_uid=selected_uid,
                        title=new_title,
                        description=new_description,
                        category=new_category,
                        owner=new_owner,
                        status=new_status,
                        tags=new_tags,
                    )
                    st.success("Метаданные обновлены.")
                    st.rerun()
                except AssetError as exc:
                    st.error(str(exc))

        st.subheader("Предпросмотр и скачивание")
        preview_asset(asset)


elif page == "Версии и журнал":
    rows = list_assets(DB_PATH)
    if not rows:
        st.info("Сначала добавьте хотя бы один цифровой актив.")
    else:
        selected_label = st.selectbox(
            "Выберите актив",
            [asset_label(row) for row in rows],
        )
        selected_uid = selected_label.split(" | ", 1)[0]
        asset = get_asset(DB_PATH, selected_uid)

        st.subheader(f"Версии: {asset['title']}")
        new_file = st.file_uploader(
            "Файл новой версии",
            key="new_version_upload",
        )
        note = st.text_input(
            "Комментарий к версии",
            placeholder="Что было изменено",
        )
        if st.button("Добавить новую версию", use_container_width=True):
            if new_file is None:
                st.error("Выберите файл новой версии.")
            else:
                try:
                    version = add_version(
                        DB_PATH,
                        STORAGE_DIR,
                        asset_uid=selected_uid,
                        filename=new_file.name,
                        content=new_file.getvalue(),
                        note=note,
                    )
                    st.success(f"Создана версия {version}.")
                    st.rerun()
                except AssetError as exc:
                    st.error(str(exc))

        versions = list_versions(DB_PATH, selected_uid)
        version_df = pd.DataFrame(versions)
        if not version_df.empty:
            version_df["size_bytes"] = version_df["size_bytes"].map(human_size)
            version_df = version_df[
                [
                    "version_number",
                    "original_name",
                    "size_bytes",
                    "sha256",
                    "note",
                    "created_at",
                ]
            ]
            version_df.columns = [
                "Версия",
                "Имя файла",
                "Размер",
                "SHA-256",
                "Комментарий",
                "Дата",
            ]
            st.dataframe(version_df, use_container_width=True, hide_index=True)

        st.subheader("Журнал действий")
        audit = pd.DataFrame(list_audit(DB_PATH, selected_uid))
        if audit.empty:
            st.info("Записей журнала нет.")
        else:
            audit.columns = ["Действие", "Описание", "Дата"]
            st.dataframe(audit, use_container_width=True, hide_index=True)


else:
    st.subheader("О проекте")
    st.markdown(
        """
        **Digital Asset Hub** — учебный прототип системы управления цифровыми
        активами. Под цифровыми активами понимаются документы, изображения,
        таблицы, презентации, технические файлы и другие электронные материалы,
        представляющие ценность для организации.

        ### Реализованные функции

        - регистрация файлов и хранение метаданных;
        - присвоение уникального идентификатора;
        - категоризация, теги, поиск и фильтрация;
        - контроль дубликатов по SHA-256;
        - управление статусами и архивирование;
        - загрузка новых версий;
        - предпросмотр распространённых форматов;
        - журналирование действий;
        - аналитическая панель.

        ### Архитектура хранения

        Система использует комбинированный подход:

        1. бинарные файлы сохраняются в локальном файловом хранилище;
        2. метаданные, версии, теги и журнал действий хранятся в SQLite;
        3. интерфейс реализован на Streamlit;
        4. бизнес-логика разделена на независимые Python-модули.

        Такой подход упрощает работу с файлами и одновременно позволяет быстро
        выполнять поиск и аналитику по структурированным данным.
        """
    )
