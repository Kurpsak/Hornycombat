import os
import json
import random
from datetime import datetime 
from aiogram import Bot, Dispatcher, types # type: ignore
from aiogram.filters import Command # type: ignore
from aiogram.types import Message, InlineQuery, InlineQueryResultArticle, InputTextMessageContent, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery # type: ignore
from dotenv import load_dotenv # type: ignore
from aiogram.utils.keyboard import InlineKeyboardBuilder # type: ignore
import asyncio

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
DATA_FILE = "players.json"

# --- Сначала инициализация базы игроков и функций сохранения ---
if os.path.exists(DATA_FILE):
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        players = json.load(f)
else:
    players = {}

def save_players():
    """Сохранение данных игроков"""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(players, f, ensure_ascii=False, indent=2)

# --- Теперь все остальные функции, включая init_player ---
def init_player(user_id: str):
    """Инициализация нового игрока"""
    if user_id not in players:
        players[user_id] = {
            "attack": 10,
            "defense": 5,
            "wins": 0,
            "losses": 0,
            "last_grow": 0,
            "consecutive_losses": 0,
            "daily_luck_used": False,
            "last_daily_reset": 0,
            "win_streak": 0
        }
        save_players()

def reset_daily_luck():
    """Сброс удачи дня для всех игроков"""
    current_day = datetime.now().strftime("%Y-%m-%d")
    for user_id in players:
        last_reset = players[user_id].get("last_daily_reset", "")
        if last_reset != current_day:
            players[user_id]["daily_luck_used"] = False
            players[user_id]["last_daily_reset"] = current_day
    save_players()

def get_underdog_bonus(weaker_power, stronger_power):
    """Бонус для более слабого игрока (эффект Давида и Голиафа)"""
    power_diff = stronger_power - weaker_power
    if power_diff <= 0:
        return 1.0
    bonus = min(2.0, 1.0 + (power_diff * 0.04))  # До +100% к урону
    return bonus

def get_giant_penalty(stronger_power, weaker_power):
    """Штраф для более сильного игрока (медлительность гиганта)"""
    power_diff = stronger_power - weaker_power
    if power_diff <= 0:
        return 1.0
    penalty = max(0.7, 1.0 - (power_diff * 0.015))  # До -30% к урону
    return penalty

def apply_battle_effects(attacker_stats, defender_stats, attacker_id, defender_id):
    """Применение всех боевых эффектов"""
    effects = {
        "attacker_effects": [],
        "defender_effects": [],
        "attacker_multiplier": 1.0,
        "defender_multiplier": 1.0
    }
    reset_daily_luck()
    attacker_power = attacker_stats["attack"] + attacker_stats["defense"] * 2
    defender_power = defender_stats["attack"] + defender_stats["defense"] * 2

    # 1. ЭФФЕКТ "АЗАРТ" (3 поражения подряд)
    attacker_azart = players[attacker_id].get("consecutive_losses", 0) >= 3
    defender_azart = players[defender_id].get("consecutive_losses", 0) >= 3
    if attacker_azart:
        effects["attacker_multiplier"] *= 3
        effects["attacker_effects"].append("🎲 АЗАРТ (+150% урона)")
    if defender_azart:
        effects["defender_multiplier"] *= 2
        effects["defender_effects"].append("🎲 АЗАРТ (+100% урона)")

    # 2. з (бонусы/штрафы за разницу в силе)
    if attacker_power > defender_power:
        underdog_bonus = get_underdog_bonus(defender_power, attacker_power)
        giant_penalty = get_giant_penalty(attacker_power, defender_power)
        effects["defender_multiplier"] *= underdog_bonus
        effects["attacker_multiplier"] *= giant_penalty
        if underdog_bonus > 1.1:
            effects["defender_effects"].append(f"⚡ ДАВИД ({int((underdog_bonus-1)*100)}% урона)")
            if random.random() < 0.5:  # 50% шанс
                effects["defender_multiplier"] *= 1.5
                effects["defender_effects"].append("💥 Давид-крит (+50% урона)")
        if giant_penalty < 0.9:
            effects["attacker_effects"].append(f"🐌 ГИГАНТ ({int((1-giant_penalty)*100)}% штрафа)")
    elif defender_power > attacker_power:
        underdog_bonus = get_underdog_bonus(attacker_power, defender_power)
        giant_penalty = get_giant_penalty(defender_power, attacker_power)
        effects["attacker_multiplier"] *= underdog_bonus
        effects["defender_multiplier"] *= giant_penalty
        if underdog_bonus > 1.1:
            effects["attacker_effects"].append(f"⚡ ДАВИД ({int((underdog_bonus-1)*100)}% урона)")
            if random.random() < 0.15:  # 15% шанс
                effects["attacker_multiplier"] *= 1.5
                effects["attacker_effects"].append("💥 Давид-крит (+50% урона)")
        if giant_penalty < 0.9:
            effects["defender_effects"].append(f"🐌 ГИГАНТ ({int((1-giant_penalty)*100)}% штрафа)")

    # 3. БЕРСЕРК (5% шанс, +100% урона, -50% защиты)
    attacker_berserk = False
    defender_berserk = False
    if random.random() < 0.05:
        effects["attacker_multiplier"] *= 2.0
        effects["attacker_effects"].append("🔥 БЕРСЕРК (+100% урона, -50% защиты)")
        attacker_berserk = True
    if random.random() < 0.05:
        effects["defender_multiplier"] *= 2.0
        effects["defender_effects"].append("🔥 БЕРСЕРК (+100% урона, -50% защиты)")
        defender_berserk = True

    # 4. ОСЛЕПЛЕНИЕ (8% шанс, урон уменьшается в 2-3 раза)
    if random.random() < 0.08:
        effects["attacker_multiplier"] *= random.uniform(0.3, 0.5)
        effects["attacker_effects"].append("🌫️ ОСЛЕПЛЕНИЕ (-50-70% урона)")
    if random.random() < 0.08:
        effects["defender_multiplier"] *= random.uniform(0.3, 0.5)
        effects["defender_effects"].append("🌫️ ОСЛЕПЛЕНИЕ (-50-70% урона)")

    # 5. УДАЧА ДНЯ (раз в день, +75% урона)
    if not players[attacker_id].get("daily_luck_used", False) and random.random() < 0.12:
        effects["attacker_multiplier"] *= 1.75
        effects["attacker_effects"].append("🍀 УДАЧА ДНЯ (+75% урона)")
        players[attacker_id]["daily_luck_used"] = True
    if not players[defender_id].get("daily_luck_used", False) and random.random() < 0.12:
        effects["defender_multiplier"] *= 1.75
        effects["defender_effects"].append("🍀 УДАЧА ДНЯ (+75% урона)")
        players[defender_id]["daily_luck_used"] = True

    # 6. КОНТРАТАКА (7% шанс, получаешь 30% от нанесенного урона обратно)
    counterattack_attacker = random.random() < 0.07
    counterattack_defender = random.random() < 0.07
    if counterattack_attacker:
        effects["attacker_effects"].append("⚡ КОНТРАТАКА (30% урона вернется)")
    if counterattack_defender:
        effects["defender_effects"].append("⚡ КОНТРАТАКА (30% урона вернется)")

    # Новый штраф за усталость
    win_streak = players[attacker_id].get("win_streak", 0)
    if win_streak >= 3:
        effects["attacker_multiplier"] *= 0.6  # -50% урона за серию побед
        effects["attacker_effects"].append("😴 УСТАЛОСТЬ (-40% урона)")

    # --- ОХОТА ЗА ЛИДЕРАМИ ПО РАЗМЕРУ ---
    top3_size = get_top3_size()
    leader_debuffs = [
        {"mult": 0.5, "def_mult": 0.5, "blind_chance": 0.5, "text": "👑 ОХОТА ЗА ЛИДЕРОМ №1 (-50% урона, -50% защиты, 50% ослепления)"},
        {"mult": 0.7, "def_mult": 0.7, "blind_chance": 0.3, "text": "🥈 ОХОТА ЗА ЛИДЕРОМ №2 (-30% урона, -30% защиты, 30% ослепления)"},
        {"mult": 0.85, "def_mult": 0.85, "blind_chance": 0.15, "text": "🥉 ОХОТА ЗА ЛИДЕРОМ №3 (-15% урона, -15% защиты, 15% ослепления)"}
    ]
    for idx, leader_id in enumerate(top3_size):
        if attacker_id == leader_id:
            effects["attacker_multiplier"] *= leader_debuffs[idx]["mult"]
            attacker_stats["defense"] = int(attacker_stats["defense"] * leader_debuffs[idx]["def_mult"])
            effects["attacker_effects"].append(leader_debuffs[idx]["text"])
            if random.random() < leader_debuffs[idx]["blind_chance"]:
                effects["attacker_multiplier"] *= random.uniform(0.3, 0.5)
                effects["attacker_effects"].append("🌫️ ОСЛЕПЛЕНИЕ (охота за лидером)")
        if defender_id == leader_id:
            effects["defender_multiplier"] *= leader_debuffs[idx]["mult"]
            defender_stats["defense"] = int(defender_stats["defense"] * leader_debuffs[idx]["def_mult"])
            effects["defender_effects"].append(leader_debuffs[idx]["text"])
            if random.random() < leader_debuffs[idx]["blind_chance"]:
                effects["defender_multiplier"] *= random.uniform(0.3, 0.5)
                effects["defender_effects"].append("🌫️ ОСЛЕПЛЕНИЕ (охота за лидером)")

    return effects, counterattack_attacker, counterattack_defender, attacker_berserk, defender_berserk

def calculate_battle_damage_improved(attacker_stats, defender_stats, effects_multiplier, is_berserk=False):
    attack = attacker_stats["attack"]
    defense = defender_stats["defense"]
    if is_berserk:
        defense *= 0.5
    # Новый диапазон для атаки и защиты
    base_damage = attack * random.uniform(1.0, 2.0)
    defense_reduction = defense * random.uniform(0.2, 0.6)
    damage = base_damage - defense_reduction
    damage = max(5, round(damage))  # Минимум 5 урона
    damage = int(damage * effects_multiplier)
    is_crit = random.random() < 0.12
    if is_crit:
        damage = int(damage * random.uniform(1.6, 2.8))
    is_miss = random.random() < 0.12
    if is_miss:
        damage = 0
        is_crit = False
    is_crushing = random.random() < 0.03
    if is_crushing and not is_miss:
        damage = int(attack * random.uniform(1.5, 2.5) * effects_multiplier)
        return damage, is_crit, is_miss, False, is_crushing
    return damage, is_crit, is_miss, False, False

def calculate_win_probability(player1_stats, player2_stats, player1_id, player2_id):
    """Примерный расчет шансов на победу с учетом всех эффектов"""
    p1_power = player1_stats["attack"] + player1_stats["defense"] * 2
    p2_power = player2_stats["attack"] + player2_stats["defense"] * 2
    if p1_power == p2_power:
        base_chance = 50
    else:
        power_ratio = p1_power / p2_power
        base_chance = 100 / (1 + (1/power_ratio) ** 0.5)
    if players[player1_id].get("consecutive_losses", 0) >= 3:
        base_chance += 15
    if players[player2_id].get("consecutive_losses", 0) >= 3:
        base_chance -= 15
    if not players[player1_id].get("daily_luck_used", False):
        base_chance += 5
    if not players[player2_id].get("daily_luck_used", False):
        base_chance -= 5
    base_chance += random.randint(-8, 8)
    return max(15, min(85, round(base_chance)))

# --- Дальше твой основной код (оставь как есть до accept_) ---

async def get_top_text(top_type: str):
    """Генерация текста для топа"""
    if not players:
        return "Нет данных для таблицы лидеров."

    if top_type == "wins":
        sorted_players = sorted(players.items(), key=lambda x: x[1].get("wins", 0), reverse=True)
        title = "🏆 Топ-10 по победам:"
        value_func = lambda p: f"{p['wins']} побед"
    elif top_type == "size":
        sorted_players = sorted(players.items(), key=lambda x: (x[1].get("attack", 0) + x[1].get("defense", 0)), reverse=True)
        title = "🥒🍒 Топ-10 по сумме члена и сисек:"
        value_func = lambda p: f"{p['attack']}см + {p['defense']} lvl"
    elif top_type == "winrate":
        def winrate(p):
            total = p["wins"] + p["losses"]
            return (p["wins"] / total * 100) if total > 0 else 0
        # Фильтруем игроков с минимум 3 боями для винрейта
        filtered_players = {k: v for k, v in players.items() if (v["wins"] + v["losses"]) >= 3}
        if not filtered_players:
            return "📊 Топ-10 по винрейту:\n\nНедостаточно данных (нужно минимум 3 боя)"
        sorted_players = sorted(filtered_players.items(), key=lambda x: winrate(x[1]), reverse=True)
        title = "📊 Топ-10 по винрейту (мин. 3 боя):"
        value_func = lambda p: f"{(p['wins'] / (p['wins'] + p['losses']) * 100):.1f}%"
    elif top_type == "losses":
        sorted_players = sorted(players.items(), key=lambda x: x[1].get("losses", 0), reverse=True)
        title = "💀 Топ-10 по поражениям:"
        value_func = lambda p: f"{p['losses']} поражений"
    else:
        return "Неизвестный тип топа."

    text = f"{title}\n\n"
    for i, (user_id, data) in enumerate(sorted_players[:10], 1):
        # Получаем имя игрока
        name = data.get("name")
        if not name:
            try:
                user = await bot.get_chat(int(user_id))
                name = user.full_name[:20] if user.full_name else f"ID:{user_id}"
                players[user_id]["name"] = name
                save_players()
            except:
                name = f"ID:{user_id}"
        
        text += f"{i}. {name} — {value_func(data)}\n"
    
    return text

def get_top_keyboard(current: str, owner_id: str):
    """Создание клавиатуры для переключения между топами"""
    order = ["wins", "size", "winrate", "losses"]
    labels = {
        "wins": "🏆 Победы",
        "size": "🥒🍒 Размер", 
        "winrate": "📊 Винрейт",
        "losses": "💀 Поражения"
    }
    
    try:
        idx = order.index(current)
        next_type = order[(idx + 1) % len(order)]
    except ValueError:
        next_type = "wins"
    
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_menu_{owner_id}"),
            InlineKeyboardButton(text=f"➡️ {labels[next_type]}", callback_data=f"top_{next_type}_{owner_id}")
        ]
    ])

GROW_COOLDOWN = 2 * 60 * 60  # 2 часа в секундах

# Инициализация бота
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Загружаем или создаём базу
if os.path.exists(DATA_FILE):
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        players = json.load(f)
else:
    players = {}

pending_fights = {}  # Для хранения активных вызовов на бой
message_owners = {}  # Для хранения владельцев сообщений {message_id: user_id}

ADMIN_ID = 887888895

def init_player(user_id: str):
    """Инициализация нового игрока"""
    if user_id not in players:
        players[user_id] = {
            "attack": 10,  # стандарт 10 см
            "defense": 5,  # стандарт 5 lvl
            "wins": 0,
            "losses": 0,
            "last_grow": 0
        }
        save_players()

def save_players():
    """Сохранение данных игроков"""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(players, f, ensure_ascii=False, indent=2)

def get_name(user: types.User):
    """Получение имени пользователя"""
    return f"@{user.username}" if user.username else user.full_name[:20]

def get_grow_cooldown_text(user_id: str) -> str:
    """Получение текста с оставшимся временем до следующего роста"""
    now_ts = int(datetime.now().timestamp())
    last_grow_ts = players[user_id]["last_grow"]
    remain = GROW_COOLDOWN - (now_ts - last_grow_ts)
    
    if remain <= 0:
        return "Можно растить! 🌱"
    
    hours = remain // 3600
    minutes = (remain % 3600) // 60
    seconds = remain % 60
    
    if hours > 0:
        return f"Подожди {hours}ч {minutes}м {seconds}с"
    else:
        return f"Подожди {minutes}м {seconds}с"

def can_grow(user_id: str) -> bool:
    """Проверка, можно ли расти"""
    now_ts = int(datetime.now().timestamp())
    last_grow_ts = players[user_id]["last_grow"]
    return now_ts - last_grow_ts >= GROW_COOLDOWN

def grow_player(user_id: str) -> dict:
    cucumber_change = random.randint(-2, 13)
    shield_change = random.randint(-2, 5)
    players[user_id]["attack"] += cucumber_change
    players[user_id]["defense"] += shield_change
    players[user_id]["last_grow"] = int(datetime.now().timestamp())
    save_players()
    return {
        "cucumber_change": cucumber_change,
        "shield_change": shield_change,
        "new_attack": players[user_id]["attack"],
        "new_defense": players[user_id]["defense"]
    }

def calculate_battle_damage(attacker_stats, defender_stats):
    """Улучшенная система расчета урона с большей случайностью"""
    attack = attacker_stats["attack"]
    defense = defender_stats["defense"]
    
    # Базовый урон с большим разбросом
    base_damage = attack * random.uniform(0.5, 1.8)  # от 50% до 180% от атаки
    
    # Защита снижает урон, но не полностью
    defense_reduction = defense * random.uniform(0.3, 0.8)  # защита работает от 30% до 80%
    
    # Финальный урон
    damage = base_damage - defense_reduction
    damage = max(1, round(damage))  # минимум 1 урона
    
    # Шанс критического удара (15%)
    is_crit = random.random() < 0.15
    if is_crit:
        damage = int(damage * random.uniform(1.5, 2.5))  # крит от 150% до 250%
    
    # Шанс промаха (10%) - урон становится 0
    is_miss = random.random() < 0.10
    if is_miss:
        damage = 0
        is_crit = False
    
    # Шанс удачного удара (5%) - игнорирует защиту
    is_lucky = random.random() < 0.05
    if is_lucky and not is_miss:
        damage = int(attack * random.uniform(1.2, 2.0))
        return damage, is_crit, is_miss, is_lucky
    
    return damage, is_crit, is_miss, False

def get_profile_text(user_id: str, user: types.User) -> str:
    """Генерация текста профиля"""
    if user_id not in players:
        return "❌ Сначала нужно начать игру!"
    
    p = players[user_id]
    total = p["wins"] + p["losses"]
    winrate = (p["wins"] / total * 100) if total > 0 else 0
    
    return (
        f"👤 Профиль {get_name(user)}\n"
        f"🥒 Член: {p['attack']}см\n"
        f"🍒Сиськи: {p['defense']} lvl\n"
        f"🏆 Побед: {p['wins']}\n"
        f"💀 Поражений: {p['losses']}\n"
        f"📊 Винрейт: {winrate:.1f}%\n\n"
        f"🕐 Рост: {get_grow_cooldown_text(user_id)}"
    )

def get_main_keyboard(owner_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Профиль", callback_data=f"profile_{owner_id}")],
        [InlineKeyboardButton(text="🌱 Вырастить член", callback_data=f"grow_{owner_id}")],
        [InlineKeyboardButton(text="⚔️ Атака", callback_data=f"attack_{owner_id}")],
        [InlineKeyboardButton(text="🏆 Топ", callback_data=f"top_wins_{owner_id}")]
    ])

def get_fight_keyboard(attacker_id: str) -> InlineKeyboardMarkup:
    """Создание клавиатуры для боя"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚔️ Принять бой!", callback_data=f"fight_accept_{attacker_id}")]
    ])

# ===================
# INLINE HANDLERS
# ===================

@dp.inline_query()
async def inline_query_handler(query: InlineQuery):
    """Обработчик inline запросов"""
    user_id = str(query.from_user.id)
    init_player(user_id)
    
    # Создаем статью с главным меню
    article = InlineQueryResultArticle(
        id="main_menu",
        title="🎮 RPG H&C",
        description="Твоя RPG игра с членами и сисками!",
        input_message_content=InputTextMessageContent(
            message_text="🎮 **RPG H&C** - мини-RPG игра\n\nВыбери действие:",
            parse_mode="Markdown"
        ),
        reply_markup=get_main_keyboard(user_id),
    )
    
    await query.answer([article], cache_time=1)

# ===================
# CALLBACK HANDLERS
# ===================

@dp.callback_query(lambda c: c.data.startswith("profile_"))
async def callback_profile(callback: CallbackQuery):
    """Показ профиля через callback с проверкой владельца"""
    # Извлекаем ID владельца из callback_data
    owner_id = callback.data.replace("profile_", "")
    user_id = str(callback.from_user.id)
    user = callback.from_user

    # Проверяем, что пользователь может видеть только свой профиль
    if owner_id != user_id:
        await callback.answer("❌ Это не твое меню! Создай свое через inline режим", show_alert=True)
        return

    init_player(user_id)

    if user_id not in players:
        await callback.answer("Сначала используй /grow!", show_alert=True)
        return

    p = players[user_id]
    total = p["wins"] + p["losses"]
    winrate = (p["wins"] / total * 100) if total > 0 else 0

    profile_text = (
        f"👤 Профиль {get_name(user)}\n"
        f"🥒 Член: {p['attack']}см\n"
        f"🍒Сиськи: {p['defense']} лвл\n"
        f"🏆 Побед: {p['wins']}\n"
        f"💀 Поражений: {p['losses']}\n"
        f"📊 Винрейт: {winrate:.1f}%"
    )

    if callback.inline_message_id:
        await bot.edit_message_text(
            text=profile_text,
            inline_message_id=callback.inline_message_id,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_menu_{user_id}")]
            ])
        )
    else:
        await callback.message.edit_text(
            text=profile_text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_menu_{user_id}")]
            ])
        )
    await callback.answer()

@dp.callback_query(lambda c: c.data.startswith("grow_"))
async def callback_grow(callback: CallbackQuery):
    """Рост огурца через callback с проверкой владельца"""
    # Извлекаем ID владельца из callback_data
    owner_id = callback.data.replace("grow_", "")
    user_id = str(callback.from_user.id)
    
    if owner_id != user_id:
        await callback.answer("❌ Это не твое меню! Создай свое через inline режим", show_alert=True)
        return
    
    init_player(user_id)

    if not can_grow(user_id):
        cooldown_text = get_grow_cooldown_text(user_id)
        
        if callback.inline_message_id:
            await bot.edit_message_text(
                text=f"⏰ {cooldown_text}",
                inline_message_id=callback.inline_message_id,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_menu_{user_id}")]
                ])
            )
        else:
            await callback.message.edit_text(
                f"⏰ {cooldown_text}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_menu_{user_id}")]
                ])
            )
        await callback.answer("Еще рано растить! ⏰")
        return

    # Новая система роста с большими значениями
    result = grow_player(user_id)
    
    # Эмодзи для изменений
    cucumber_emoji = "📈" if result["cucumber_change"] > 0 else "📉" if result["cucumber_change"] < 0 else "➡️"
    shield_emoji = "📈" if result["shield_change"] > 0 else "📉" if result["shield_change"] < 0 else "➡️"
    
    # Дополнительные эмодзи для больших изменений
    if result["cucumber_change"] >= 10:
        cucumber_emoji = "🚀"
    elif result["cucumber_change"] <= -2:
        cucumber_emoji = "💥"
        
    if result["shield_change"] >= 4:
        shield_emoji = "🚀"
    elif result["shield_change"] <= -2:
        shield_emoji = "💥"

    grow_text = (
        f"🌱 **Результат роста:**\n\n"
        f"🥒 Член: {cucumber_emoji} {result['cucumber_change']:+}см (теперь {result['new_attack']}см)\n"
        f"🍒Сиськи: {shield_emoji} {result['shield_change']:+} lvl (теперь {result['new_defense']} lvl)"
    )
    
    if callback.inline_message_id:
        await bot.edit_message_text(
            text=grow_text,
            inline_message_id=callback.inline_message_id,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_menu_{user_id}")]
            ])
        )
    else:
        await callback.message.edit_text(
            grow_text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_menu_{user_id}")]
            ])
        )
    await callback.answer("Ты вырос! 🌱")

@dp.callback_query(lambda c: c.data.startswith("attack_"))
async def callback_attack(callback: CallbackQuery):
    """Вызов на бой через callback (убираем проверку владельца для атаки)"""
    # Извлекаем ID владельца из callback_data
    owner_id = callback.data.replace("attack_", "")
    user_id = str(callback.from_user.id)
    
    init_player(owner_id)  # инициализируем владельца (того, кто вызвал)
    
    p = players[owner_id]
    
    # Создаем уникальный fight_id для этого боя
    fight_id = f"fight_{owner_id}_{int(datetime.now().timestamp())}"
    
    attack_text = (
        f"⚔ {get_name(callback.from_user)} вызывает на бой!\n"
        f"Член: {p['attack']}, Сиськи: {p['defense']}\n"
        f"Побед: {p['wins']}, поражений: {p['losses']}\n"
    )
    
    if callback.inline_message_id:
        await bot.edit_message_text(
            text=attack_text,
            inline_message_id=callback.inline_message_id,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⚔️ Согласиться", callback_data=f"accept_{fight_id}")]
            ])
        )
    else:
        await callback.message.edit_text(
            text=attack_text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⚔️ Согласиться", callback_data=f"accept_{fight_id}")]
            ])
        )
    
    # Сохраняем информацию о вызове
    pending_fights[fight_id] = owner_id
    
    await callback.answer("Ты готов к бою! ⚔️")

@dp.callback_query(lambda c: c.data.startswith("accept_"))
async def callback_fight_accept_improved(callback: CallbackQuery):
    fight_id = callback.data.replace("accept_", "")
    if fight_id not in pending_fights:
        await callback.answer("Этот бой уже завершен!", show_alert=True)
        return

    attacker_id = pending_fights[fight_id]
    defender_id = str(callback.from_user.id)

    if attacker_id == defender_id:
        await callback.answer("Нельзя сражаться с самим собой! 🤪", show_alert=True)
        return

    if attacker_id not in players or defender_id not in players:
        await callback.answer("Один из игроков не инициализирован!", show_alert=True)
        return

    if players[attacker_id]["attack"] < 3 or players[attacker_id]["defense"] < 1:
        await callback.answer("У противника слишком маленькие характеристики для боя!", show_alert=True)
        return
    if players[defender_id]["attack"] < 3 or players[defender_id]["defense"] < 1:
        await callback.answer("У тебя слишком маленькие характеристики для боя!", show_alert=True)
        return

    attacker = players[attacker_id]
    defender = players[defender_id]

    effects, counter1, counter2, is_attacker_berserk, is_defender_berserk = apply_battle_effects(attacker, defender, attacker_id, defender_id)
    dmg1, crit1, miss1, lucky1, crushing1 = calculate_battle_damage_improved(
        attacker, defender, effects["attacker_multiplier"], is_attacker_berserk
    )
    dmg2, crit2, miss2, lucky2, crushing2 = calculate_battle_damage_improved(
        defender, attacker, effects["defender_multiplier"], is_defender_berserk
    )

    counter_dmg1 = int(dmg1 * 0.3) if counter1 else 0
    counter_dmg2 = int(dmg2 * 0.3) if counter2 else 0
    final_dmg1 = dmg1 + counter_dmg2
    final_dmg2 = dmg2 + counter_dmg1

    winner_attack_bonus = random.randint(2, 6)
    winner_defense_bonus = random.randint(1, 4)

    if final_dmg1 > final_dmg2:
        attacker["wins"] += 1
        defender["losses"] += 1
        attacker["consecutive_losses"] = 0
        defender["consecutive_losses"] = defender.get("consecutive_losses", 0) + 1
        attacker["attack"] += winner_attack_bonus
        attacker["defense"] += winner_defense_bonus
        defender["attack"] = max(1, defender["attack"] - winner_attack_bonus)
        defender["defense"] = max(1, defender["defense"] - winner_defense_bonus)
        try:
            attacker_user = await bot.get_chat(int(attacker_id))
            attacker_name = f"@{attacker_user.username}" if attacker_user.username else attacker_user.full_name[:20]
        except:
            attacker_name = "Атакующий"
        result = f"🏆 Победитель: {attacker_name}"
        winner_bonus = f"\n🎁 Получает: +{winner_attack_bonus}см, +{winner_defense_bonus}lvl сисек"
    elif final_dmg2 > final_dmg1:
        defender["wins"] += 1
        attacker["losses"] += 1
        defender["consecutive_losses"] = 0
        attacker["consecutive_losses"] = attacker.get("consecutive_losses", 0) + 1
        defender["attack"] += winner_attack_bonus
        defender["defense"] += winner_defense_bonus
        attacker["attack"] = max(1, attacker["attack"] - winner_attack_bonus)
        attacker["defense"] = max(1, attacker["defense"] - winner_defense_bonus)
        result = f"🏆 Победитель: {get_name(callback.from_user)}"
        winner_bonus = f"\n🎁 Получает: +{winner_attack_bonus}см, +{winner_defense_bonus}lvl сисек"
    else:
        attacker["consecutive_losses"] = max(0, attacker.get("consecutive_losses", 0) - 1)
        defender["consecutive_losses"] = max(0, defender.get("consecutive_losses", 0) - 1)
        result = "🤝 Ничья! Серии поражений уменьшены на 1."
        winner_bonus = ""

    save_players()
    del pending_fights[fight_id]

    try:
        attacker_user = await bot.get_chat(int(attacker_id))
        attacker_name = f"@{attacker_user.username}" if attacker_user.username else attacker_user.full_name[:20]
    except:
        attacker_name = "Атакующий"

    text = "⚔️ **ЭПИЧНАЯ БИТВА!**\n\n"
    if effects["attacker_effects"]:
        text += f"🔸 {attacker_name}:\n"
        for effect in effects["attacker_effects"]:
            text += f"   {effect}\n"
        text += f"   💥 {dmg1} урона"
        if counter_dmg2 > 0:
            text += f" + {counter_dmg2} контратака"
        if crit1:
            text += " 🔥КРИТ!"
        if miss1:
            text = text.replace(f"💥 {dmg1} урона", "💨 ПРОМАХ!")
        if crushing1:
            text += " ⚡СОКРУШЕНИЕ!"
        text += f" = {final_dmg1} итого\n"
    else:
        text += f"🔸 {attacker_name}: 💥 {final_dmg1} урона\n"
    text += "\n"
    if effects["defender_effects"]:
        text += f"🔹 {get_name(callback.from_user)}:\n"
        for effect in effects["defender_effects"]:
            text += f"   {effect}\n"
        text += f"   💥 {dmg2} урона"
        if counter_dmg1 > 0:
            text += f" + {counter_dmg1} контратака"
        if crit2:
            text += " 🔥КРИТ!"
        if miss2:
            text = text.replace(f"💥 {dmg2} урона", "💨 ПРОМАХ!")
        if crushing2:
            text += " ⚡СОКРУШЕНИЕ!"
        text += f" = {final_dmg2} итого\n"
    else:
        text += f"🔹 {get_name(callback.from_user)}: 💥 {final_dmg2} урона\n"
    text += f"\n{result}{winner_bonus}"

    att_losses = attacker.get("consecutive_losses", 0)
    def_losses = defender.get("consecutive_losses", 0)
    if att_losses >= 2 or def_losses >= 2:
        text += f"\n\n📊 **Серии поражений:**"
        if att_losses >= 2:
            text += f"\n🔸 {attacker_name}: {att_losses} поражений подряд"
            if att_losses >= 3:
                text += " (АЗАРТ активен!)"
        if def_losses >= 2:
            text += f"\n🔹 {get_name(callback.from_user)}: {def_losses} поражений подряд"
            if def_losses >= 3:
                text += " (АЗАРТ активен!)"

    if callback.inline_message_id:
        await bot.edit_message_text(
            text=text,
            inline_message_id=callback.inline_message_id,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Главное меню", callback_data=f"back_to_menu_{attacker_id}")]
            ])
        )
    else:
        await callback.message.edit_text(
            text=text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Главное меню", callback_data=f"back_to_menu_{attacker_id}")]
            ])
        )
    await callback.answer("ЭПИЧНЫЙ БОЙ! ⚔️")

@dp.message(Command("chances"))
async def cmd_chances(message: Message):
    """Команда для показа шансов против конкретного игрока"""
    if not message.reply_to_message:
        await message.answer("Ответь этой командой на сообщение игрока, чтобы узнать шансы на победу!")
        return
    user_id = str(message.from_user.id)
    target_id = str(message.reply_to_message.from_user.id)
    if user_id not in players or target_id not in players:
        await message.answer("Один из игроков не инициализирован!")
        return
    chance = calculate_win_probability(players[user_id], players[target_id], user_id, target_id)
    await message.answer(
        f"🎯 **Шансы на победу против {get_name(message.reply_to_message.from_user)}:**\n\n"
        f"📊 Примерно {chance}% на победу\n"
        f"📊 Примерно {100-chance}% на поражение\n\n"
        f"💡 *Помни: в бою есть много случайных эффектов!*\n"
        f"*Даже при 20% шансов можно победить!* 🍀",
        parse_mode="Markdown"
    )

# ===================
# ОБЫЧНЫЕ КОМАНДЫ (для совместимости)
# ===================

@dp.message(Command("start"))
async def cmd_start(message: Message):
    """Команда старт"""
    user_id = str(message.from_user.id)
    init_player(user_id)
    
    await message.answer(
        f"🎮 Добро пожаловать в **RPG H&C**, (автор @knnzas), {get_name(message.from_user)}!\n\n"
        f"Как играть:\n"
        f"Ты можешь использовать бота двумя способами:\n"
        f"1️⃣ **Inline режим**: напиши `@{(await bot.get_me()).username}` в любом чате\n"
        f"2️⃣ **Команды**: /grow, /profile, /fight\n\n"
        f"🌱 **Возможности:**\n"
        f"• Расти свой член для - Атаки\n"
        f"• Увеличивать уровень своих Сисек для - Защиты\n"
        f"• Сражаться с другими игроками в боях\n"
        f"• Смотреть свой профиль для статистики\n"
        f"• В боях есть криты, промахи и удача!\n"
        f"• Даже слабый игрок может победить сильного!\n\n"
        f"Удачи в приключениях! 🌱",
        parse_mode="Markdown"
    )

@dp.message(Command("grow"))
async def cmd_grow(message: Message):
    """Команда роста (совместимость)"""
    user_id = str(message.from_user.id)
    init_player(user_id)
    
    if not can_grow(user_id):
        cooldown_text = get_grow_cooldown_text(user_id)
        await message.answer(f"⏰ {cooldown_text}")
        return
    
    result = grow_player(user_id)
    cucumber_emoji = "📈" if result["cucumber_change"] > 0 else "📉" if result["cucumber_change"] < 0 else "➡️"
    shield_emoji = "📈" if result["shield_change"] > 0 else "📉" if result["shield_change"] < 0 else "➡️"
    
    # Специальные эмодзи для экстремальных значений
    if result["cucumber_change"] >= 10:
        cucumber_emoji = "🚀"
    elif result["cucumber_change"] <= -2:
        cucumber_emoji = "💥"
        
    if result["shield_change"] >= 4:
        shield_emoji = "🚀"
    elif result["shield_change"] <= -2:
        shield_emoji = "💥"
    
    await message.answer(
        f"🌱 **Результат роста:**\n\n"
        f"🥒 Член: {cucumber_emoji} {result['cucumber_change']:+}см (теперь {result['new_attack']}см)\n"
        f"🍒Сиськи: {shield_emoji} {result['shield_change']:+} lvl (теперь {result['new_defense']} lvl)",
        parse_mode="Markdown"
    )

@dp.message(Command("profile"))
async def cmd_profile(message: Message):
    """Команда профиля (совместимость)"""
    user_id = str(message.from_user.id)
    init_player(user_id)
    
    profile_text = get_profile_text(user_id, message.from_user)
    await message.answer(profile_text)

@dp.message(Command("fight"))
async def cmd_fight(message: Message):
    """Команда боя (совместимость)"""
    if not message.reply_to_message:
        await message.answer("Ответь этой командой на сообщение игрока, чтобы вызвать его на бой!")
        return
    
    user_id = str(message.from_user.id)
    init_player(user_id)
    
    p = players[user_id]
    await message.answer(
        f"⚔️ **{get_name(message.from_user)} готов к бою!**\n\n"
        f"🥒 Член: {p['attack']}см\n"
        f"🍒Сиськи: {p['defense']} lvl\n"
        f"🏆 Побед: {p['wins']}\n"
        f"💀 Поражений: {p['losses']}\n\n"
        f"Кто осмелится принять вызов?\n"
        f"💡 *Теперь в боях есть криты, промахи и удача!*",
        parse_mode="Markdown",
        reply_markup=get_fight_keyboard(user_id)
    )

@dp.message(Command("admin_reset_all"))
async def admin_reset_all(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("Нет доступа.")
        return
    for user_id in players:
        players[user_id] = {
            "attack": 10,
            "defense": 5,  # стандарт 5 lvl
            "wins": 0,
            "losses": 0,
            "last_grow": 0
        }
    save_players()
    await message.answer("✅ Все пользователи сброшены.")

@dp.message(Command("admin_reset"))
async def admin_reset(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("Нет доступа.")
        return
    if not message.reply_to_message:
        await message.answer("Ответь этой командой на сообщение пользователя для сброса.")
        return
    target_id = str(message.reply_to_message.from_user.id)
    players[target_id] = {
        "attack": 10,
        "defense": 5,  # стандарт 5 lvl
        "wins": 0,
        "losses": 0,
        "last_grow": 0
    }
    save_players()
    await message.answer(f"✅ Пользователь {get_name(message.reply_to_message.from_user)} сброшен.")

@dp.message(Command("admin_set"))
async def admin_set(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("Нет доступа.")
        return
    if not message.reply_to_message:
        await message.answer("Ответь этой командой на сообщение пользователя.\nФормат: /admin_set 15 3")
        return
    args = message.text.split()
    if len(args) != 3:
        await message.answer("Формат: /admin_set <см> <lvl>\nПример: /admin_set 15 3")
        return
    try:
        attack = int(args[1])
        defense = int(args[2])
    except ValueError:
        await message.answer("Значения должны быть числами.")
        return
    target_id = str(message.reply_to_message.from_user.id)
    if target_id not in players:
        init_player(target_id)
    players[target_id]["attack"] = attack
    players[target_id]["defense"] = defense
    save_players()
    await message.answer(f"✅ Установлено {attack}см и {defense} lvl для {get_name(message.reply_to_message.from_user)}.")

@dp.message(Command("top"))
async def cmd_top(message: Message):
    """Команда для показа топа"""
    user_id = str(message.from_user.id)
    text = await get_top_text("wins")
    keyboard = get_top_keyboard("wins", user_id)
    await message.answer(text, reply_markup=keyboard)

@dp.callback_query(lambda c: c.data.startswith("back_to_menu_"))
async def callback_back_to_menu(callback: CallbackQuery):
    """Возврат в главное меню"""
    owner_id = callback.data.replace("back_to_menu_", "")
    if callback.inline_message_id:
        await bot.edit_message_text(
            "🎮 **RPG H&C** - мини-RPG игра\n\nВыбери действие:",
            inline_message_id=callback.inline_message_id,
            parse_mode="Markdown",
            reply_markup=get_main_keyboard(owner_id)
        )
    else:
        await callback.message.edit_text(
            "🎮 **RPG H&C** - мини-RPG игра\n\nВыбери действие:",
            parse_mode="Markdown",
            reply_markup=get_main_keyboard(owner_id)
        )
    await callback.answer()

@dp.callback_query(lambda c: c.data.startswith("top_"))
async def callback_top(callback: CallbackQuery):
    """Обработка переключения между топами"""
    # Парсим callback_data: top_TYPE_OWNER_ID
    parts = callback.data.split("_")
    if len(parts) < 3:
        await callback.answer("Ошибка в данных!", show_alert=True)
        return
    
    top_type = parts[1]
    owner_id = "_".join(parts[2:])  # На случай если в ID есть подчеркивания
    user_id = str(callback.from_user.id)
    
    # Проверяем владельца только для inline сообщений
    if callback.inline_message_id and owner_id != user_id:
        await callback.answer("❌ Это не твое меню! Создай свое через inline режим", show_alert=True)
        return
    
    # Получаем текст топа
    text = await get_top_text(top_type)
    keyboard = get_top_keyboard(top_type, owner_id)
    
    try:
        if callback.inline_message_id:
            await bot.edit_message_text(
                text=text,
                inline_message_id=callback.inline_message_id,
                reply_markup=keyboard
            )
        else:
            await callback.message.edit_text(
                text=text,
                reply_markup=keyboard
            )
    except Exception as e:
        print(f"Ошибка при обновлении топа: {e}")
        await callback.answer("Произошла ошибка при обновлении", show_alert=True)
        return
    
    await callback.answer()

def get_top3_size():
    """Возвращает user_id топ-3 по сумме attack+defense"""
    sorted_players = sorted(players.items(), key=lambda x: x[1].get("attack", 0) + x[1].get("defense", 0), reverse=True)
    return [user_id for user_id, _ in sorted_players[:3]]

async def main():
    """Основная функция запуска бота"""
    try:
        print("🚀 RPG H&C бот запущен!")
        await dp.start_polling(bot)
    except Exception as e:
        print(f"❌ Ошибка при запуске: {e}")
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())