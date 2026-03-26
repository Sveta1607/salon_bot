"""
Сценарий записи: FSM и обработчики callback для услуга → мастер → день → время.
"""
from datetime import date

from aiogram import Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import db
from bot.keyboards import (
    ConfirmCb,
    DayCb,
    NavCb,
    ServiceCb,
    SpecialistCb,
    TimeCb,
    confirm_kb,
    days_kb,
    no_slots_kb,
    services_kb,
    specialists_kb,
    times_kb,
)

router = Router()


class BookingStates(StatesGroup):
    """Состояния диалога записи (последовательный выбор)."""

    choosing_service = State()
    choosing_specialist = State()
    choosing_day = State()
    choosing_time = State()
    confirming = State()


def _user_display(cq: CallbackQuery) -> str:
    """Имя или username для сохранения в БД."""
    u = cq.from_user
    if u.username:
        return f"@{u.username}"
    parts = [u.first_name or "", u.last_name or ""]
    return " ".join(p for p in parts if p).strip() or str(u.id)


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    """Старт: сброс состояния и выбор услуги."""
    await state.clear()
    items = await db.list_services()
    if not items:
        await message.answer("Справочник услуг пуст. Запустите бота после инициализации БД.")
        return
    await state.set_state(BookingStates.choosing_service)
    await message.answer(
        "Здравствуйте! На какую услугу хотите записаться?",
        reply_markup=services_kb(items),
    )


@router.callback_query(ServiceCb.filter(), StateFilter(BookingStates.choosing_service))
async def on_service(
    cq: CallbackQuery, callback_data: ServiceCb, state: FSMContext
) -> None:
    """Пользователь выбрал услугу — показываем мастеров."""
    await cq.answer()
    specialists = await db.list_specialists_for_service(callback_data.service_id)
    if not specialists:
        await cq.message.edit_text("К этой услуге пока не привязаны мастера.")
        await state.clear()
        return
    await state.update_data(service_id=callback_data.service_id)
    await state.set_state(BookingStates.choosing_specialist)
    await cq.message.edit_text(
        "Выберите специалиста:",
        reply_markup=specialists_kb(specialists),
    )


@router.callback_query(
    SpecialistCb.filter(), StateFilter(BookingStates.choosing_specialist)
)
async def on_specialist(
    cq: CallbackQuery, callback_data: SpecialistCb, state: FSMContext
) -> None:
    """Выбран мастер — показываем календарь на ближайшие дни."""
    await cq.answer()
    await state.update_data(specialist_id=callback_data.specialist_id)
    await state.set_state(BookingStates.choosing_day)
    days = list(db.iter_booking_dates())
    await cq.message.edit_text(
        "Выберите день:",
        reply_markup=days_kb(days),
    )


@router.callback_query(DayCb.filter(), StateFilter(BookingStates.choosing_day))
async def on_day(cq: CallbackQuery, callback_data: DayCb, state: FSMContext) -> None:
    """Выбран день — считаем свободные слоты или сообщаем об отсутствии."""
    await cq.answer()
    data = await state.get_data()
    specialist_id = int(data["specialist_id"])
    day_iso = callback_data.iso
    slots = await db.available_slots(specialist_id, day_iso)
    await state.update_data(booking_date=day_iso)

    if not slots:
        await cq.message.edit_text(
            "На этот день свободного времени нет. Выберите другой день или другого мастера.",
            reply_markup=no_slots_kb(),
        )
        return

    await state.set_state(BookingStates.choosing_time)
    await cq.message.edit_text(
        "Выберите время:",
        reply_markup=times_kb(slots),
    )


@router.callback_query(TimeCb.filter(), StateFilter(BookingStates.choosing_time))
async def on_time(cq: CallbackQuery, callback_data: TimeCb, state: FSMContext) -> None:
    """Выбрано время — сводка и подтверждение."""
    await cq.answer()
    # Собираем время из частей callback (в payload нельзя было передать "10:00" с двоеточием).
    booking_time = f"{callback_data.hour:02d}:{callback_data.minute:02d}"
    await state.update_data(booking_time=booking_time)
    data = await state.get_data()
    svc = await db.get_service_name(int(data["service_id"]))
    spec = await db.get_specialist_name(int(data["specialist_id"]))
    d = date.fromisoformat(str(data["booking_date"]))
    text = (
        "Проверьте запись:\n\n"
        f"Услуга: {svc}\n"
        f"Специалист: {spec}\n"
        f"Дата: {d.strftime('%d.%m.%Y')}\n"
        f"Время: {data['booking_time']}\n\n"
        "Подтвердить запись?"
    )
    await state.set_state(BookingStates.confirming)
    await cq.message.edit_text(text, reply_markup=confirm_kb())


@router.callback_query(ConfirmCb.filter(), StateFilter(BookingStates.confirming))
async def on_confirm(
    cq: CallbackQuery, callback_data: ConfirmCb, state: FSMContext
) -> None:
    """Да — пишем в SQLite; Нет — выходим без записи."""
    await cq.answer()
    if not callback_data.yes:
        await state.clear()
        await cq.message.edit_text("Запись отменена. Нажмите /start, чтобы начать снова.")
        return

    data = await state.get_data()
    ok = await db.create_booking(
        specialist_id=int(data["specialist_id"]),
        service_id=int(data["service_id"]),
        booking_date=str(data["booking_date"]),
        booking_time=str(data["booking_time"]),
        telegram_user_id=cq.from_user.id,
        telegram_username=cq.from_user.username,
        client_name=_user_display(cq),
    )
    await state.clear()
    if ok:
        await cq.message.edit_text(
            "Вы записаны! Администратор свяжется с вами при необходимости.\n"
            "Снова записаться: /start"
        )
    else:
        await cq.message.edit_text(
            "Это время только что заняли. Нажмите /start и выберите другое окно."
        )


@router.callback_query(NavCb.filter())
async def on_nav(cq: CallbackQuery, callback_data: NavCb, state: FSMContext) -> None:
    """Кнопки «Назад» по шагам сценария."""
    await cq.answer()
    action = callback_data.action
    data = await state.get_data()

    if action == "to_service":
        await state.set_state(BookingStates.choosing_service)
        await state.set_data({})
        items = await db.list_services()
        await cq.message.edit_text(
            "На какую услугу хотите записаться?",
            reply_markup=services_kb(items),
        )
        return

    if action == "to_specialist":
        service_id = data.get("service_id")
        if service_id is None:
            await cmd_start_from_callback(cq, state)
            return
        specialists = await db.list_specialists_for_service(int(service_id))
        await state.set_state(BookingStates.choosing_specialist)
        await cq.message.edit_text(
            "Выберите специалиста:",
            reply_markup=specialists_kb(specialists),
        )
        return

    if action == "to_day":
        specialist_id = data.get("specialist_id")
        if specialist_id is None:
            await cmd_start_from_callback(cq, state)
            return
        await state.set_state(BookingStates.choosing_day)
        days = list(db.iter_booking_dates())
        await cq.message.edit_text(
            "Выберите день:",
            reply_markup=days_kb(days),
        )
        return

    if action == "to_time":
        booking_date = data.get("booking_date")
        specialist_id = data.get("specialist_id")
        if booking_date is None or specialist_id is None:
            await cmd_start_from_callback(cq, state)
            return
        slots = await db.available_slots(int(specialist_id), str(booking_date))
        if not slots:
            await state.set_state(BookingStates.choosing_day)
            await cq.message.edit_text(
                "На этот день свободного времени нет. Выберите другой день.",
                reply_markup=days_kb(list(db.iter_booking_dates())),
            )
            return
        await state.set_state(BookingStates.choosing_time)
        await cq.message.edit_text(
            "Выберите время:",
            reply_markup=times_kb(slots),
        )


async def cmd_start_from_callback(cq: CallbackQuery, state: FSMContext) -> None:
    """Если в данных FSM потерялись поля — безопасно возвращаем к /start."""
    await state.clear()
    items = await db.list_services()
    await state.set_state(BookingStates.choosing_service)
    await cq.message.edit_text(
        "На какую услугу хотите записаться?",
        reply_markup=services_kb(items),
    )


@router.message(StateFilter(BookingStates))
async def ignore_text_in_flow(message: Message) -> None:
    """Во время выбора кнопок подсказываем использовать интерфейс."""
    await message.answer("Пожалуйста, выберите вариант кнопкой под сообщением.")
