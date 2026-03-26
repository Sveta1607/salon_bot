"""
Клавиатуры inline: услуги, мастера, дни, время, подтверждение и навигация.
"""
from datetime import date

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from aiogram.filters.callback_data import CallbackData


# Типизированные callback-данные для роутинга нажатий.
class ServiceCb(CallbackData, prefix="svc"):
    service_id: int


class SpecialistCb(CallbackData, prefix="spc"):
    specialist_id: int


class DayCb(CallbackData, prefix="day"):
    iso: str


class TimeCb(CallbackData, prefix="tm"):
    # Часы и минуты отдельно: в значении CallbackData нельзя использовать ":" (разделитель aiogram).
    hour: int
    minute: int


class ConfirmCb(CallbackData, prefix="ok"):
    yes: int  # 1 = да, 0 = нет


class NavCb(CallbackData, prefix="nav"):
    action: str


# Короткие подписи дней недели для кнопок календаря.
_WEEKDAY_RU = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")


def _day_label(d: date) -> str:
    """Текст на кнопке: день недели + дата."""
    return f"{_WEEKDAY_RU[d.weekday()]} {d.strftime('%d.%m')}"


def services_kb(items: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    """Одна кнопка на строку — удобно читать длинные названия услуг."""
    builder = InlineKeyboardBuilder()
    for sid, name in items:
        builder.row(
            InlineKeyboardButton(
                text=name, callback_data=ServiceCb(service_id=sid).pack()
            )
        )
    return builder.as_markup()


def specialists_kb(items: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    """Список мастеров, привязанных к выбранной услуге."""
    builder = InlineKeyboardBuilder()
    for spid, name in items:
        builder.row(
            InlineKeyboardButton(
                text=name, callback_data=SpecialistCb(specialist_id=spid).pack()
            )
        )
    builder.row(
        InlineKeyboardButton(
            text="« Назад к услугам", callback_data=NavCb(action="to_service").pack()
        )
    )
    return builder.as_markup()


def days_kb(dates: list[date]) -> InlineKeyboardMarkup:
    """Дни в сетке по 3 кнопки в ряд."""
    builder = InlineKeyboardBuilder()
    row: list[InlineKeyboardButton] = []
    for d in dates:
        row.append(
            InlineKeyboardButton(
                text=_day_label(d), callback_data=DayCb(iso=d.isoformat()).pack()
            )
        )
        if len(row) == 3:
            builder.row(*row)
            row = []
    if row:
        builder.row(*row)
    builder.row(
        InlineKeyboardButton(
            text="« Назад к мастерам", callback_data=NavCb(action="to_specialist").pack()
        )
    )
    return builder.as_markup()


def times_kb(times: list[str]) -> InlineKeyboardMarkup:
    """Свободные слоты времени, по 4 в ряд."""
    builder = InlineKeyboardBuilder()
    row: list[InlineKeyboardButton] = []
    for t in times:
        # "10:00" -> callback без двоеточия в payload (иначе .pack() падает).
        h, m = map(int, t.split(":"))
        row.append(
            InlineKeyboardButton(
                text=t, callback_data=TimeCb(hour=h, minute=m).pack()
            )
        )
        if len(row) == 4:
            builder.row(*row)
            row = []
    if row:
        builder.row(*row)
    builder.row(
        InlineKeyboardButton(
            text="« Другой день", callback_data=NavCb(action="to_day").pack()
        )
    )
    return builder.as_markup()


def no_slots_kb() -> InlineKeyboardMarkup:
    """Когда на день нет окон — только возврат к выбору дня или мастера."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="« Выбрать другой день", callback_data=NavCb(action="to_day").pack()
        )
    )
    builder.row(
        InlineKeyboardButton(
            text="« К мастерам", callback_data=NavCb(action="to_specialist").pack()
        )
    )
    return builder.as_markup()


def confirm_kb() -> InlineKeyboardMarkup:
    """Подтверждение записи или отмена без сохранения."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="Да, записать", callback_data=ConfirmCb(yes=1).pack()
        ),
        InlineKeyboardButton(
            text="Нет", callback_data=ConfirmCb(yes=0).pack()
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text="« Изменить время", callback_data=NavCb(action="to_time").pack()
        )
    )
    return builder.as_markup()
