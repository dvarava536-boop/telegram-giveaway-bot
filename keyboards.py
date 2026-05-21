from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

def get_participate_kb(giveaway_id: int) -> InlineKeyboardMarkup:
    """Кнопка участия под постом в канале."""
    builder = InlineKeyboardBuilder()
    builder.add(InlineKeyboardButton(
        text="Участвовать! 🎟️", 
        callback_data=f"join_giveaway:{giveaway_id}"
    ))
    return builder.as_markup()

def get_admin_main_kb() -> InlineKeyboardMarkup:
    """Главное меню панели администратора."""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Создать розыгрыш 🎁", callback_data="admin_create"))
    builder.row(InlineKeyboardButton(text="Активные розыгрыши 📊", callback_data="admin_list"))
    return builder.as_markup()

def get_admin_list_kb(giveaways: list) -> InlineKeyboardMarkup:
    """Список активных розыгрышей для администратора."""
    builder = InlineKeyboardBuilder()
    for g in giveaways:
        builder.row(InlineKeyboardButton(
            text=f"🎁 {g['title'][:25]}...", 
            callback_data=f"admin_view:{g['id']}"
        ))
    builder.row(InlineKeyboardButton(text="◀️ Назад в меню", callback_data="admin_main"))
    return builder.as_markup()

def get_admin_view_kb(giveaway_id: int) -> InlineKeyboardMarkup:
    """Меню управления конкретным розыгрышем."""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(
        text="Выбрать победителей вручную ✍️", 
        callback_data=f"admin_select_win:{giveaway_id}"
    ))
    builder.row(InlineKeyboardButton(
        text="Завершить без победителей ❌", 
        callback_data=f"admin_cancel:{giveaway_id}"
    ))
    builder.row(InlineKeyboardButton(text="◀️ К списку розыгрышей", callback_data="admin_list"))
    return builder.as_markup()

def get_winners_selection_kb(giveaway_id: int, participants: list, selected_ids: set, page: int = 0, per_page: int = 8) -> InlineKeyboardMarkup:
    """
    Интерактивная клавиатура выбора победителей с пагинацией.
    participants: список строк (aiosqlite.Row) с участниками.
    selected_ids: set с ID выбранных в данный момент пользователей.
    page: номер текущей страницы.
    """
    builder = InlineKeyboardBuilder()
    
    total = len(participants)
    start_idx = page * per_page
    end_idx = start_idx + per_page
    
    # Кнопки для участников на текущей странице
    page_participants = participants[start_idx:end_idx]
    
    for p in page_participants:
        user_id = p['user_id']
        # Формируем текст: галочка, юзернейм или имя
        is_selected = user_id in selected_ids
        prefix = "✅ " if is_selected else "⬜️ "
        
        name_part = f"@{p['username']}" if p['username'] else f"{p['first_name']} {p['last_name'] or ''}".strip()
        button_text = f"{prefix}{name_part}"
        
        builder.row(InlineKeyboardButton(
            text=button_text,
            callback_data=f"sel_win_toggle:{giveaway_id}:{user_id}:{page}"
        ))
    
    # Кнопки пагинации (Предыдущая / Страница / Следующая)
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️ Пред.", callback_data=f"sel_win_page:{giveaway_id}:{page-1}"))
    
    # Показываем номер страницы, только если страниц больше одной
    if total > per_page:
        total_pages = (total + per_page - 1) // per_page
        nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="noop"))
        
    if end_idx < total:
        nav_buttons.append(InlineKeyboardButton(text="След. ▶️", callback_data=f"sel_win_page:{giveaway_id}:{page+1}"))
        
    if nav_buttons:
        builder.row(*nav_buttons)
        
    # Кнопки действия: Подтвердить / Назад
    builder.row(
        InlineKeyboardButton(text=f"Подтвердить (выбрано: {len(selected_ids)}) ✅", callback_data=f"sel_win_confirm:{giveaway_id}"),
        InlineKeyboardButton(text="◀️ Отмена", callback_data=f"admin_view:{giveaway_id}")
    )
    
    return builder.as_markup()
