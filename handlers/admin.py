from aiogram import Router, F, Bot
from aiogram.filters import Command, StateFilter
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State

import config
import database as db
import keyboards as kb

router = Router()

# Фильтр для проверки, является ли пользователь администратором
router.message.filter(lambda message: message.from_user.id in config.ADMIN_IDS)
router.callback_query.filter(lambda callback: callback.from_user.id in config.ADMIN_IDS)

# Состояния FSM для создания розыгрыша
class GiveawayCreation(StatesGroup):
    waiting_for_channel = State()
    waiting_for_title = State()

# Состояния FSM для ручного выбора победителей
class WinnerSelection(StatesGroup):
    selecting = State()

@router.message(Command("admin"))
@router.message(Command("start"), StateFilter(None))
async def admin_start(message: Message, state: FSMContext):
    """Показ главного меню админ-панели."""
    await state.clear()
    await message.answer(
        "🛠 **Панель администратора розыгрышей**\n\n"
        "Здесь вы можете создавать новые розыгрыши и управлять активными.",
        reply_markup=kb.get_admin_main_kb()
    )

@router.callback_query(F.data == "admin_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    """Возврат в главное меню."""
    await state.clear()
    await callback.message.edit_text(
        "🛠 **Панель администратора розыгрышей**\n\n"
        "Здесь вы можете создавать новые розыгрыши и управлять активными.",
        reply_markup=kb.get_admin_main_kb()
    )
    await callback.answer()

# --- СОЗДАНИЕ РОЗЫГРЫША ---

@router.callback_query(F.data == "admin_create")
async def start_giveaway_creation(callback: CallbackQuery, state: FSMContext):
    """Шаг 1: Запрос канала."""
    await callback.message.edit_text(
        "📣 **Шаг 1 из 2: Укажите Telegram-канал**\n\n"
        "Отправьте мне ID канала (например, `-1001234567890`) или его юзернейм (например, `@my_channel`).\n\n"
        "⚠️ **Важно**: Бот должен быть добавлен в этот канал в качестве администратора с правом публикации сообщений!"
    )
    await state.set_state(GiveawayCreation.waiting_for_channel)
    await callback.answer()

@router.message(GiveawayCreation.waiting_for_channel)
async def process_channel(message: Message, state: FSMContext):
    """Шаг 2: Валидация канала и запрос описания розыгрыша."""
    channel_input = message.text.strip()
    
    # Пытаемся проверить, что бот состоит в канале
    try:
        chat = await message.bot.get_chat(channel_input)
        if chat.type not in ["channel", "supergroup", "group"]:
            await message.answer("❌ Указанный ID/юзернейм не относится к каналу или группе. Пожалуйста, попробуйте еще раз:")
            return
    except Exception as e:
        await message.answer(
            f"❌ Не удалось получить доступ к каналу `{channel_input}`.\n"
            f"Убедитесь, что бот добавлен туда в качестве администратора, и ID указан верно.\n\n"
            f"Ошибка: {str(e)}\n\nПопробуйте ввести ID/юзернейм еще раз:"
        )
        return
    
    await state.update_data(channel_id=channel_input, channel_title=chat.title)
    await message.answer(
        f"✅ Канал **{chat.title}** успешно определен.\n\n"
        f"📝 **Шаг 2 из 2: Описание розыгрыша**\n"
        f"Отправьте описание розыгрыша. Это может быть как обычный текст, так и **ФОТО** с описанием в подписи (caption).\n\n"
        f"⚠️ Поддерживается форматирование Telegram и теги HTML."
    )
    await state.set_state(GiveawayCreation.waiting_for_title)

@router.message(GiveawayCreation.waiting_for_title)
async def process_title_and_publish(message: Message, state: FSMContext, bot: Bot):
    """Завершение создания розыгрыша и его публикация в канале."""
    import html # Импортируем стандартную библиотеку для дешифровки HTML-сущностей
    
    data = await state.get_data()
    channel_id = data['channel_id']
    channel_title = data['channel_title']
    
    image_id = None
    if message.photo:
        image_id = message.photo[-1].file_id
        raw_title = message.html_text or message.caption or ""
        if not raw_title:
            await message.answer("❌ Пожалуйста, отправьте фото с описанием розыгрыша (в подписи к фото).")
            return
    else:
        raw_title = message.html_text
        if not raw_title:
            await message.answer("❌ Пожалуйста, отправьте описание розыгрыша.")
            return

    # Поддерживаем как встроенное форматирование Telegram, так и вручную написанные HTML-теги
    title = html.unescape(raw_title)
    
    await message.answer("⏳ Публикую розыгрыш в канале...")
    
    # 1. Создаем розыгрыш в БД
    giveaway_id = await db.create_giveaway(channel_id=str(channel_id), message_id=0, title=title, image_id=image_id)
    
    # 2. Публикуем сообщение в канале с кнопкой участия
    try:
        if image_id:
            sent_message = await bot.send_photo(
                chat_id=channel_id,
                photo=image_id,
                caption=f"{title}\n\n🏆 Нажмите кнопку ниже, чтобы принять участие!",
                parse_mode="HTML",
                reply_markup=kb.get_participate_kb(giveaway_id)
            )
        else:
            sent_message = await bot.send_message(
                chat_id=channel_id,
                text=f"{title}\n\n🏆 Нажмите кнопку ниже, чтобы принять участие!",
                parse_mode="HTML",
                reply_markup=kb.get_participate_kb(giveaway_id)
            )
        
        # 3. Обновляем ID сообщения в базе данных
        async with db.aiosqlite.connect(db.DB_PATH) as conn:
            await conn.execute(
                "UPDATE giveaways SET message_id = ? WHERE id = ?",
                (sent_message.message_id, giveaway_id)
            )
            await conn.commit()
            
        await message.answer(
            f"🎉 Розыгрыш успешно создан и опубликован в канале **{channel_title}**!\n\n"
            f"Для управления розыгрышами используйте команду /admin.",
            reply_markup=kb.get_admin_main_kb()
        )
        await state.clear()
        
    except Exception as e:
        # Если не получилось опубликовать, удаляем запись из БД
        async with db.aiosqlite.connect(db.DB_PATH) as conn:
            await conn.execute("DELETE FROM giveaways WHERE id = ?", (giveaway_id,))
            await conn.commit()
            
        await message.answer(
            f"❌ Не удалось отправить сообщение в канал. Убедитесь, что у бота есть права на публикацию.\n"
            f"Ошибка: {str(e)}",
            reply_markup=kb.get_admin_main_kb()
        )
        await state.clear()

# --- СПИСОК РОЗЫГРЫШЕЙ ---

@router.callback_query(F.data == "admin_list")
async def list_giveaways(callback: CallbackQuery):
    """Показ списка активных розыгрышей."""
    giveaways = await db.get_active_giveaways()
    if not giveaways:
        await callback.message.edit_text(
            "📭 Активных розыгрышей нет.",
            reply_markup=kb.get_admin_main_kb()
        )
        await callback.answer()
        return
        
    await callback.message.edit_text(
        "📊 **Активные розыгрыши:**\nвыберите розыгрыш для управления:",
        reply_markup=kb.get_admin_list_kb(giveaways)
    )
    await callback.answer()

@router.callback_query(F.data.startswith("admin_view:"))
async def view_giveaway(callback: CallbackQuery, state: FSMContext):
    """Просмотр конкретного розыгрыша."""
    await state.clear() # Сбрасываем состояния, если были в процессе выбора
    giveaway_id = int(callback.data.split(":")[1])
    giveaway = await db.get_giveaway(giveaway_id)
    
    if not giveaway:
        await callback.answer("Розыгрыш не найден.", show_alert=True)
        return
        
    participant_count = await db.get_participant_count(giveaway_id)
    
    text = (
        f"🎁 **Управление розыгрышем**\n\n"
        f"📝 **Текст:**\n{giveaway['title'][:150]}...\n\n"
        f"📣 **Канал:** `{giveaway['channel_id']}`\n"
        f"👥 **Участников зарегистрировано:** {participant_count}\n"
        f"📅 **Создан:** {giveaway['created_at']}\n"
    )
    
    await callback.message.edit_text(text, reply_markup=kb.get_admin_view_kb(giveaway_id))
    await callback.answer()

# --- РУЧНОЙ ВЫБОР ПОБЕДИТЕЛЕЙ ---

@router.callback_query(F.data.startswith("admin_select_win:"))
async def start_winner_selection(callback: CallbackQuery, state: FSMContext):
    """Запуск процесса ручного выбора победителей."""
    giveaway_id = int(callback.data.split(":")[1])
    giveaway = await db.get_giveaway(giveaway_id)
    
    if not giveaway:
        await callback.answer("Розыгрыш не найден.", show_alert=True)
        return
        
    participants = await db.get_participants(giveaway_id)
    if not participants:
        await callback.answer("❌ Нет участников в этом розыгрыше! Некого выбирать.", show_alert=True)
        return
        
    # Инициализируем данные в FSM
    await state.set_state(WinnerSelection.selecting)
    await state.update_data(
        giveaway_id=giveaway_id,
        selected_ids=set(),
        page=0
    )
    
    await callback.message.edit_text(
        f"✍️ **Ручной выбор победителей** для розыгрыша #{giveaway_id}\n\n"
        f"👥 Всего участников: {len(participants)}\n\n"
        f"👉 Нажимайте на участников ниже, чтобы выбрать их в качестве победителей.\n"
        f"💬 Также вы можете отправить мне `@username` или `Telegram ID` текстом, "
        f"чтобы быстро найти и добавить участника к победителям.",
        reply_markup=kb.get_winners_selection_kb(giveaway_id, participants, set(), page=0)
    )
    await callback.answer()

@router.callback_query(WinnerSelection.selecting, F.data.startswith("sel_win_page:"))
async def process_selection_page(callback: CallbackQuery, state: FSMContext):
    """Пагинация списка участников при выборе победителей."""
    parts = callback.data.split(":")
    giveaway_id = int(parts[1])
    page = int(parts[2])
    
    data = await state.get_data()
    selected_ids = data.get("selected_ids", set())
    await state.update_data(page=page)
    
    participants = await db.get_participants(giveaway_id)
    
    await callback.message.edit_reply_markup(
        reply_markup=kb.get_winners_selection_kb(giveaway_id, participants, selected_ids, page=page)
    )
    await callback.answer()

@router.callback_query(WinnerSelection.selecting, F.data.startswith("sel_win_toggle:"))
async def process_selection_toggle(callback: CallbackQuery, state: FSMContext):
    """Выбор/снятие выбора участника кликом по кнопке."""
    parts = callback.data.split(":")
    giveaway_id = int(parts[1])
    user_id = int(parts[2])
    page = int(parts[3])
    
    data = await state.get_data()
    selected_ids = data.get("selected_ids", set())
    
    if user_id in selected_ids:
        selected_ids.remove(user_id)
    else:
        selected_ids.add(user_id)
        
    await state.update_data(selected_ids=selected_ids)
    
    participants = await db.get_participants(giveaway_id)
    
    await callback.message.edit_reply_markup(
        reply_markup=kb.get_winners_selection_kb(giveaway_id, participants, selected_ids, page=page)
    )
    await callback.answer()

@router.message(WinnerSelection.selecting)
async def process_winner_text_search(message: Message, state: FSMContext):
    """Поиск и добавление участника по текстовому вводу (Username или ID)."""
    search_query = message.text.strip()
    data = await state.get_data()
    giveaway_id = data['giveaway_id']
    selected_ids = data.get("selected_ids", set())
    page = data.get("page", 0)
    
    participants = await db.get_participants(giveaway_id)
    found_user = None
    
    # Пытаемся найти пользователя среди участников
    for p in participants:
        # Сравнение по ID
        if search_query.isdigit() and p['user_id'] == int(search_query):
            found_user = p
            break
        # Сравнение по Username (убираем @ для надежности)
        clean_query = search_query.lstrip("@").lower()
        if p['username'] and p['username'].lower() == clean_query:
            found_user = p
            break
            
    if not found_user:
        await message.answer(
            f"❌ Участник `{search_query}` не найден среди зарегистрированных пользователей.\n"
            f"Убедитесь, что он нажал кнопку «Участвовать!» в канале, а имя/ID написано верно."
        )
        return
        
    user_id = found_user['user_id']
    name_display = f"@{found_user['username']}" if found_user['username'] else f"{found_user['first_name']}"
    
    if user_id in selected_ids:
        await message.answer(f"ℹ️ {name_display} уже выбран в качестве победителя.")
    else:
        selected_ids.add(user_id)
        await state.update_data(selected_ids=selected_ids)
        await message.answer(f"✅ {name_display} успешно добавлен в список победителей!")
        
    # Обновляем клавиатуру в оригинальном сообщении выбора
    # Но так как сообщение отправлено ранее, нам нужно сохранить ID сообщения выбора.
    # Для простоты обновим интерфейс выбора, отправив информацию заново, или просто продублируем клавиатуру.
    # Лучше всего обновить клавиатуру последнего сообщения бота, если мы знаем его ID.
    # Но так как мы не сохранили ID сообщения бота, мы можем просто отправить клавиатуру админу снова или обновить старое.
    # Чтобы не усложнять, мы можем написать об успехе, и админ увидит изменения при кликах, или мы можем отправить новое сообщение.
    # Сделаем красивее: обновим список и отправим новое сообщение с обновленной клавиатурой, чтобы админу не пришлось листать наверх.
    await message.answer(
        f"✍️ **Список победителей обновлен**\n\n"
        f"Выбрано победителей: {len(selected_ids)}",
        reply_markup=kb.get_winners_selection_kb(giveaway_id, participants, selected_ids, page=page)
    )

@router.callback_query(WinnerSelection.selecting, F.data.startswith("sel_win_confirm:"))
async def confirm_winners(callback: CallbackQuery, state: FSMContext, bot: Bot):
    """Подтверждение выбора победителей и публикация результатов."""
    giveaway_id = int(callback.data.split(":")[1])
    data = await state.get_data()
    selected_ids = data.get("selected_ids", set())
    
    if not selected_ids:
        await callback.answer("❌ Пожалуйста, выберите хотя бы одного победителя перед подтверждением!", show_alert=True)
        return
        
    giveaway = await db.get_giveaway(giveaway_id)
    if not giveaway:
        await callback.answer("Розыгрыш не найден.", show_alert=True)
        await state.clear()
        return
        
    participants = await db.get_participants(giveaway_id)
    
    # Фильтруем участников, чтобы получить инфо о победителях
    winners_list = []
    winner_mentions = []
    
    for p in participants:
        if p['user_id'] in selected_ids:
            winners_list.append({
                'user_id': p['user_id'],
                'username': p['username']
            })
            
            # Формируем красивое упоминание в HTML
            if p['username']:
                mention = f"@{p['username']}"
            else:
                mention = f'<a href="tg://user?id={p["user_id"]}">{p["first_name"]}</a>'
            winner_mentions.append(mention)
            
    # Записываем победителей в БД и закрываем розыгрыш
    await db.add_winners(giveaway_id, winners_list)
    await db.complete_giveaway(giveaway_id)
    
    # 1. Редактируем сообщение розыгрыша в канале: убираем кнопку
    try:
        # Формируем текст объявления победителей
        winners_text = "\n".join(f"🏆 {i+1}-й победитель: {mention}" for i, mention in enumerate(winner_mentions))
        
        # Обновляем пост в канале (убираем инлайн клавиатуру и пишем, что розыгрыш завершен)
        channel_id = giveaway['channel_id']
        message_id = giveaway['message_id']
        
        # Новое текстовое содержание для поста розыгрыша
        updated_post_text = (
            f"{giveaway['title']}\n\n"
            f"⚡️ <b>Розыгрыш завершен!</b>\n\n"
            f"Поздравляем победителей:\n{winners_text}"
        )
        
        if giveaway['image_id']:
            await bot.edit_message_caption(
                chat_id=channel_id,
                message_id=message_id,
                caption=updated_post_text,
                parse_mode="HTML",
                reply_markup=None # Убираем кнопку
            )
        else:
            await bot.edit_message_text(
                chat_id=channel_id,
                message_id=message_id,
                text=updated_post_text,
                parse_mode="HTML",
                reply_markup=None # Убираем кнопку
            )
        
        # 2. Отправляем отдельное сообщение с поздравлением в канал
        congrats_message = (
            f"🎉 <b>Итоги розыгрыша завершены!</b>\n\n"
            f"В розыгрыше победили:\n{winners_text}\n\n"
            f"Поздравляем победителей! 🎁 Администрация свяжется с вами."
        )
        await bot.send_message(
            chat_id=channel_id,
            text=congrats_message,
            parse_mode="HTML"
        )
        
        # 3. Сообщаем админу об успехе
        await callback.message.edit_text(
            f"🎉 **Розыгрыш завершен успешно!**\n\n"
            f"Победители объявлены в канале `{channel_id}`.\n"
            f"Выбранные победители:\n" + "\n".join(f"- {m}" for m in winner_mentions),
            parse_mode="HTML",
            reply_markup=kb.get_admin_main_kb()
        )
        
    except Exception as e:
        await callback.message.edit_text(
            f"⚠️ Розыгрыш закрыт в БД, но **не удалось обновить сообщение в канале**.\n"
            f"Возможно, у бота нет прав на редактирование сообщений или канал недоступен.\n\n"
            f"Ошибка: {str(e)}\n\n"
            f"Выбранные победители:\n" + "\n".join(f"- {m}" for m in winner_mentions),
            parse_mode="HTML",
            reply_markup=kb.get_admin_main_kb()
        )
        
    await state.clear()
    await callback.answer()

# --- ЗАВЕРШЕНИЕ БЕЗ ПОБЕДИТЕЛЕЙ ---

@router.callback_query(F.data.startswith("admin_cancel:"))
async def cancel_giveaway(callback: CallbackQuery, bot: Bot):
    """Завершение розыгрыша без выбора победителей."""
    giveaway_id = int(callback.data.split(":")[1])
    giveaway = await db.get_giveaway(giveaway_id)
    
    if not giveaway:
        await callback.answer("Розыгрыш не найден.", show_alert=True)
        return
        
    await db.complete_giveaway(giveaway_id)
    
    try:
        updated_post_text = f"{giveaway['title']}\n\n❌ <b>Розыгрыш завершен без определения победителей.</b>"
        
        # Убираем кнопку из канала
        if giveaway['image_id']:
            await bot.edit_message_caption(
                chat_id=giveaway['channel_id'],
                message_id=giveaway['message_id'],
                caption=updated_post_text,
                parse_mode="HTML",
                reply_markup=None
            )
        else:
            await bot.edit_message_text(
                chat_id=giveaway['channel_id'],
                message_id=giveaway['message_id'],
                text=updated_post_text,
                parse_mode="HTML",
                reply_markup=None
            )
        
        await callback.message.edit_text(
            "❌ Розыгрыш завершен без победителей. Кнопка участия в канале удалена.",
            reply_markup=kb.get_admin_main_kb()
        )
    except Exception as e:
        await callback.message.edit_text(
            f"⚠️ Розыгрыш закрыт в БД, но не удалось обновить пост в канале.\nОшибка: {str(e)}",
            reply_markup=kb.get_admin_main_kb()
        )
        
    await callback.answer()
