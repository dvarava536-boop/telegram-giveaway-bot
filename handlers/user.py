from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
import database as db

router = Router()

@router.message(CommandStart())
async def cmd_start(message: Message):
    """Приветственное сообщение для обычных пользователей."""
    # Мы не делаем здесь проверку админа, так как для админа будет отдельный роутер
    # с более высоким приоритетом.
    welcome_text = (
        "👋 Привет! Я бот для проведения розыгрышей.\n\n"
        "Я помогаю администраторам каналов регистрировать участников и подводить итоги. "
        "Чтобы поучаствовать в розыгрыше, нажмите кнопку под постом в канале!"
    )
    await message.answer(welcome_text)

@router.callback_query(F.data.startswith("join_giveaway:"))
async def process_join_giveaway(callback: CallbackQuery):
    """Регистрация пользователя в розыгрыше при клике на кнопку в канале."""
    giveaway_id_str = callback.data.split(":")[1]
    
    try:
        giveaway_id = int(giveaway_id_str)
    except ValueError:
        await callback.answer("Ошибка: неверный ID розыгрыша.", show_alert=True)
        return

    # Проверяем, активен ли розыгрыш
    giveaway = await db.get_giveaway(giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден.", show_alert=True)
        return

    if giveaway['status'] != 'active':
        await callback.answer("К сожалению, этот розыгрыш уже завершен! 😔", show_alert=True)
        return

    user = callback.from_user
    username = user.username
    first_name = user.first_name
    last_name = user.last_name

    # Добавляем в базу данных
    success = await db.add_participant(
        giveaway_id=giveaway_id,
        user_id=user.id,
        username=username,
        first_name=first_name,
        last_name=last_name
    )

    if success:
        # Получаем новое число участников для информирования (опционально)
        count = await db.get_participant_count(giveaway_id)
        await callback.answer(
            text=f"🎉 Вы успешно зарегистрировались в розыгрыше!\n"
                 f"Вы стали участником #{count}.",
            show_alert=True
        )
    else:
        await callback.answer(
            text="Вы уже участвуете в этом розыгрыше! 😎",
            show_alert=True
        )
