"""
Асинхронная работа с SQLite: схема, тестовые данные, запросы для записи и слотов.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from typing import Iterable

import aiosqlite

from bot import config

# Блокировка: один writer за раз, чтобы не ловить гонки при записи слота.
_write_lock = asyncio.Lock()


def _time_slots_for_day() -> list[str]:
    """
    Список времени начала слотов за день по настройкам WORK_* и SLOT_MINUTES.
    Последний слот не должен выходить за WORK_END_HOUR.
    """
    slots: list[str] = []
    minutes = 0
    end_minutes = (config.WORK_END_HOUR - config.WORK_START_HOUR) * 60
    while minutes < end_minutes:
        total = config.WORK_START_HOUR * 60 + minutes
        h, m = divmod(total, 60)
        slots.append(f"{h:02d}:{m:02d}")
        minutes += config.SLOT_MINUTES
    return slots


ALL_SLOT_TIMES: tuple[str, ...] = tuple(_time_slots_for_day())


async def init_db() -> None:
    """
    Создаёт папку для БД, таблицы и начальные услуги/мастера (как в вашем CSV).
    """
    config.DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(config.DATABASE_PATH) as db:
        await db.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS specialists (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS specialist_service (
                specialist_id INTEGER NOT NULL REFERENCES specialists(id) ON DELETE CASCADE,
                service_id INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
                PRIMARY KEY (specialist_id, service_id)
            );

            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                specialist_id INTEGER NOT NULL REFERENCES specialists(id),
                service_id INTEGER NOT NULL REFERENCES services(id),
                booking_date TEXT NOT NULL,
                booking_time TEXT NOT NULL,
                telegram_user_id INTEGER NOT NULL,
                telegram_username TEXT,
                client_name TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (specialist_id, booking_date, booking_time)
            );
            """
        )
        await _seed_reference_data(db)
        await db.commit()


async def _seed_reference_data(db: aiosqlite.Connection) -> None:
    """Тестовый справочник услуг и привязка мастеров (идемпотентно)."""
    services = [
        (1, "Маникюр"),
        (2, "Педикюр"),
        (3, "Стрижка"),
        (4, "Косметолог"),
        (5, "Массаж"),
    ]
    specialists = [
        (1, "Анна Иванова"),
        (2, "Мария Петрова"),
        (3, "Елена Сидорова"),
        (4, "Олег Козлов"),
    ]
    links = [
        (1, 1),
        (1, 2),
        (2, 3),
        (3, 4),
        (4, 5),
    ]
    await db.executemany(
        "INSERT OR IGNORE INTO services (id, name) VALUES (?, ?)", services
    )
    await db.executemany(
        "INSERT OR IGNORE INTO specialists (id, name) VALUES (?, ?)", specialists
    )
    await db.executemany(
        "INSERT OR IGNORE INTO specialist_service (specialist_id, service_id) VALUES (?, ?)",
        links,
    )


async def list_services() -> list[tuple[int, str]]:
    """Все услуги для кнопок выбора."""
    async with aiosqlite.connect(config.DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT id, name FROM services ORDER BY id")
        rows = await cur.fetchall()
        return [(int(r["id"]), str(r["name"])) for r in rows]


async def list_specialists_for_service(service_id: int) -> list[tuple[int, str]]:
    """Мастера, которые оказывают выбранную услугу."""
    async with aiosqlite.connect(config.DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            """
            SELECT s.id, s.name
            FROM specialists s
            JOIN specialist_service ss ON ss.specialist_id = s.id
            WHERE ss.service_id = ?
            ORDER BY s.id
            """,
            (service_id,),
        )
        rows = await cur.fetchall()
        return [(int(r["id"]), str(r["name"])) for r in rows]


def iter_booking_dates() -> Iterable[date]:
    """Даты на ближайшие DAYS_AHEAD дней, начиная с сегодня."""
    today = date.today()
    for i in range(config.DAYS_AHEAD):
        yield today + timedelta(days=i)


async def get_booked_times(specialist_id: int, booking_date: str) -> set[str]:
    """Занятые времена начала для мастера в конкретный день."""
    async with aiosqlite.connect(config.DATABASE_PATH) as db:
        cur = await db.execute(
            """
            SELECT booking_time FROM bookings
            WHERE specialist_id = ? AND booking_date = ?
            """,
            (specialist_id, booking_date),
        )
        rows = await cur.fetchall()
        return {str(r[0]) for r in rows}


def _filter_slots_for_today(slots: list[str], now: datetime) -> list[str]:
    """На сегодня оставляем только слоты не раньше now + буфер."""
    cutoff = now + timedelta(minutes=config.TODAY_BUFFER_MINUTES)
    result: list[str] = []
    for t in slots:
        h, m = map(int, t.split(":"))
        slot_dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if slot_dt >= cutoff:
            result.append(t)
    return result


async def available_slots(
    specialist_id: int,
    booking_date: str,
    *,
    now: datetime | None = None,
) -> list[str]:
    """
    Свободные слоты: все штатные минус занятые; для сегодня — ещё минус прошедшее время.
    """
    now = now or datetime.now()
    booked = await get_booked_times(specialist_id, booking_date)
    free = [t for t in ALL_SLOT_TIMES if t not in booked]
    d = date.fromisoformat(booking_date)
    if d == now.date():
        free = _filter_slots_for_today(free, now)
    return free


async def create_booking(
    specialist_id: int,
    service_id: int,
    booking_date: str,
    booking_time: str,
    telegram_user_id: int,
    telegram_username: str | None,
    client_name: str | None,
) -> bool:
    """
    Сохраняет запись. False — слот уже занят (гонка или дубль).
    """
    async with _write_lock:
        async with aiosqlite.connect(config.DATABASE_PATH) as db:
            try:
                await db.execute(
                    """
                    INSERT INTO bookings (
                        specialist_id, service_id, booking_date, booking_time,
                        telegram_user_id, telegram_username, client_name
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        specialist_id,
                        service_id,
                        booking_date,
                        booking_time,
                        telegram_user_id,
                        telegram_username,
                        client_name,
                    ),
                )
                await db.commit()
            except aiosqlite.IntegrityError:
                return False
    return True


async def get_service_name(service_id: int) -> str | None:
    async with aiosqlite.connect(config.DATABASE_PATH) as db:
        cur = await db.execute("SELECT name FROM services WHERE id = ?", (service_id,))
        row = await cur.fetchone()
        return str(row[0]) if row else None


async def get_specialist_name(specialist_id: int) -> str | None:
    async with aiosqlite.connect(config.DATABASE_PATH) as db:
        cur = await db.execute(
            "SELECT name FROM specialists WHERE id = ?", (specialist_id,)
        )
        row = await cur.fetchone()
        return str(row[0]) if row else None
