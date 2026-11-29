import asyncio
import logging
import os
import re
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, CallbackQuery, ChatJoinRequest, InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

from .storage import init_db, upsert_user, remove_user, list_users, save_invite, consume_invite

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("smoke-hub-access")


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


BOT_TOKEN = required_env("BOT_TOKEN")
OWNER_ID = int(required_env("OWNER_ID"))
# Leave group IDs as 0 for the first boot. Use /chatid in each group,
# then set the real IDs in Railway Variables and redeploy.
MAIN_GROUP_ID = int(os.getenv("MAIN_GROUP_ID", "0") or "0")
ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "0") or "0")
DATABASE_PATH = os.getenv("DATABASE_PATH", "/data/smoke_hub.sqlite3")


class AddFlow(StatesGroup):
    waiting_for_user_id = State()


class RemoveFlow(StatesGroup):
    waiting_for_user_id = State()


bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())


def is_owner(user_id: Optional[int]) -> bool:
    return user_id == OWNER_ID


def panel() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Додати користувача", callback_data="add")],
        [InlineKeyboardButton(text="➖ Забрати доступ", callback_data="remove")],
        [InlineKeyboardButton(text="👥 Користувачі", callback_data="users")],
        [InlineKeyboardButton(text="🆔 Перевірити ID чату", callback_data="chatid")],
    ])


def role_keyboard(prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚚 Кур'єр — основна група", callback_data=f"{prefix}:courier")],
        [InlineKeyboardButton(text="🔐 Адміністратор — приватна група", callback_data=f"{prefix}:admin")],
        [InlineKeyboardButton(text="↩️ Скасувати", callback_data="cancel")],
    ])


async def owner_only_message(message: Message) -> bool:
    if not message.from_user or not is_owner(message.from_user.id):
        await message.answer("⛔ Ця команда доступна лише власнику SMOKE HUB.")
        return False
    return True


async def owner_only_callback(call: CallbackQuery) -> bool:
    if not call.from_user or not is_owner(call.from_user.id):
        await call.answer("Доступ заборонено.", show_alert=True)
        return False
    return True


@dp.message(CommandStart())
async def start(message: Message):
    if not await owner_only_message(message):
        return
    await message.answer(
        "🚀 <b>SMOKE HUB ACCESS</b>\n\n"
        "Панель власника. Тут можна видавати й відкликати доступ "
        "до окремих груп, а також переглядати список користувачів.",
        reply_markup=panel()
    )


@dp.message(Command("help"))
async def help_cmd(message: Message):
    if not await owner_only_message(message):
        return
    await message.answer(
        "<b>Команди власника</b>\n"
        "/start — панель керування\n"
        "/add — видати доступ\n"
        "/remove — забрати доступ\n"
        "/users — список користувачів\n"
        "/chatid — показати ID поточного чату\n"
        "/cancel — скасувати поточну дію"
    )


@dp.message(Command("chatid"))
async def chatid_cmd(message: Message):
    if not await owner_only_message(message):
        return
    await message.answer(f"ID цього чату: <code>{message.chat.id}</code>")


@dp.message(Command("add"))
async def add_cmd(message: Message, state: FSMContext):
    if not await owner_only_message(message):
        return
    await state.set_state(AddFlow.waiting_for_user_id)
    await message.answer(
        "Надішли числовий Telegram ID користувача.\n"
        "Наприклад: <code>123456789</code>\n\n"
        "Користувач має сам відкрити бота й натиснути Start, "
        "щоб Telegram дозволив йому отримати персональне запрошення."
    )


@dp.message(Command("remove"))
async def remove_cmd(message: Message, state: FSMContext):
    if not await owner_only_message(message):
        return
    await state.set_state(RemoveFlow.waiting_for_user_id)
    await message.answer("Надішли Telegram ID користувача, доступ якого потрібно відкликати.")


@dp.message(Command("users"))
async def users_cmd(message: Message):
    if not await owner_only_message(message):
        return
    users = await list_users(DATABASE_PATH)
    if not users:
        await message.answer("Поки немає користувачів у базі.")
        return
    lines = ["<b>Користувачі SMOKE HUB</b>"]
    for row in users:
        lines.append(f"• <code>{row['user_id']}</code> — {row['role']} — {row['status']}")
    await message.answer("\n".join(lines))


@dp.message(Command("cancel"))
async def cancel_cmd(message: Message, state: FSMContext):
    if not await owner_only_message(message):
        return
    await state.clear()
    await message.answer("Дію скасовано.", reply_markup=panel())


@dp.message(AddFlow.waiting_for_user_id)
async def add_user_id(message: Message, state: FSMContext):
    if not await owner_only_message(message):
        return
    raw = (message.text or "").strip()
    if not re.fullmatch(r"\d{5,15}", raw):
        await message.answer("Невірний формат. Надішли лише числовий Telegram ID.")
        return
    await state.update_data(target_id=int(raw))
    await state.set_state(None)
    await message.answer("Обери роль:", reply_markup=role_keyboard("grant"))


@dp.message(RemoveFlow.waiting_for_user_id)
async def remove_user_id(message: Message, state: FSMContext):
    if not await owner_only_message(message):
        return
    raw = (message.text or "").strip()
    if not re.fullmatch(r"\d{5,15}", raw):
        await message.answer("Невірний формат. Надішли лише числовий Telegram ID.")
        return
    await state.update_data(target_id=int(raw))
    await state.set_state(None)
    await message.answer("Який саме доступ відкликати?", reply_markup=role_keyboard("revoke"))


@dp.callback_query(F.data == "cancel")
async def cancel_callback(call: CallbackQuery, state: FSMContext):
    if not await owner_only_callback(call):
        return
    await state.clear()
    await call.message.edit_text("Дію скасовано.")
    await call.answer()


@dp.callback_query(F.data.in_({"add", "remove", "users", "chatid"}))
async def panel_actions(call: CallbackQuery, state: FSMContext):
    if not await owner_only_callback(call):
        return
    if call.data == "add":
        await state.set_state(AddFlow.waiting_for_user_id)
        await call.message.answer("Надішли числовий Telegram ID користувача.")
    elif call.data == "remove":
        await state.set_state(RemoveFlow.waiting_for_user_id)
        await call.message.answer("Надішли Telegram ID користувача, доступ якого потрібно відкликати.")
    elif call.data == "users":
        users = await list_users(DATABASE_PATH)
        if not users:
            await call.message.answer("Поки немає користувачів у базі.")
        else:
            lines = ["<b>Користувачі SMOKE HUB</b>"]
            lines += [f"• <code>{r['user_id']}</code> — {r['role']} — {r['status']}" for r in users]
            await call.message.answer("\n".join(lines))
    elif call.data == "chatid":
        await call.message.answer(
            "Надішли команду /chatid окремо в кожній групі, "
            "щоб отримати її ID. Бот має бути адміністратором."
        )
    await call.answer()


@dp.callback_query(F.data.startswith("grant:"))
async def grant_access(call: CallbackQuery, state: FSMContext):
    if not await owner_only_callback(call):
        return
    data = await state.get_data()
    target_id = data.get("target_id")
    if not target_id:
        await call.answer("Спочатку введи Telegram ID.", show_alert=True)
        return
    role = call.data.split(":", 1)[1]
    chat_id = MAIN_GROUP_ID if role == "courier" else ADMIN_GROUP_ID
    if not chat_id:
        await call.message.answer(
            "Спочатку налаштуй MAIN_GROUP_ID та ADMIN_GROUP_ID у Railway. "
            "Надішли /chatid у кожній групі, скопіюй ID у Variables і перезапусти сервіс."
        )
        await state.clear()
        await call.answer()
        return
    try:
        invite = await bot.create_chat_invite_link(
            chat_id=chat_id,
            creates_join_request=True,
            name=f"SMH-{role}-{target_id}"
        )
        await upsert_user(DATABASE_PATH, target_id, role, "invite_created")
        await save_invite(DATABASE_PATH, invite.invite_link, chat_id, target_id, role)
        try:
            await bot.send_message(
                target_id,
                "Вітаємо! Тобі видано запрошення до SMOKE HUB.\n"
                f"Роль: <b>{'Кур’єр' if role == 'courier' else 'Адміністратор'}</b>\n"
                f"Посилання (одноразове): {invite.invite_link}"
            )
            delivery = "Посилання надіслано користувачу в особисті повідомлення."
        except Exception:
            delivery = (
                "Не вдалося написати користувачу. Нехай він спочатку відкриє "
                f"@{(await bot.get_me()).username} і натисне Start, потім повтори /add."
            )
        await call.message.answer(f"✅ Запрошення створено для <code>{target_id}</code>.\n{delivery}")
    except Exception as exc:
        log.exception("Could not create invite link")
        await call.message.answer(
            "❌ Не вдалося створити запрошення. Перевір, що бот є адміністратором "
            "потрібної групи та має право запрошувати користувачів.\n"
            f"<code>{type(exc).__name__}</code>"
        )
    await state.clear()
    await call.answer()


@dp.callback_query(F.data.startswith("revoke:"))
async def revoke_access(call: CallbackQuery, state: FSMContext):
    if not await owner_only_callback(call):
        return
    data = await state.get_data()
    target_id = data.get("target_id")
    if not target_id:
        await call.answer("Спочатку введи Telegram ID.", show_alert=True)
        return
    role = call.data.split(":", 1)[1]
    chat_id = MAIN_GROUP_ID if role == "courier" else ADMIN_GROUP_ID
    if not chat_id:
        await call.message.answer("Спочатку налаштуй ID обох груп у Railway Variables.")
        await state.clear()
        await call.answer()
        return
    try:
        await bot.ban_chat_member(chat_id, target_id)
        await bot.unban_chat_member(chat_id, target_id, only_if_banned=True)
        await remove_user(DATABASE_PATH, target_id, role)
        await call.message.answer(
            f"✅ Доступ ролі <b>{role}</b> відкликано для <code>{target_id}</code>."
        )
    except Exception as exc:
        log.exception("Could not revoke access")
        await call.message.answer(
            "❌ Не вдалося відкликати доступ. Перевір ID групи та права бота.\n"
            f"<code>{type(exc).__name__}</code>"
        )
    await state.clear()
    await call.answer()


@dp.chat_join_request()
async def approve_known_invite(request: ChatJoinRequest):
    # Only approve a join request if the invite link was issued for this exact Telegram ID.
    link = request.invite_link.invite_link if request.invite_link else None
    if not link:
        await bot.decline_chat_join_request(request.chat.id, request.from_user.id)
        return
    expected = await consume_invite(
        DATABASE_PATH, link, request.chat.id, request.from_user.id
    )
    if expected:
        await bot.approve_chat_join_request(request.chat.id, request.from_user.id)
        await upsert_user(DATABASE_PATH, request.from_user.id, expected, "active")
        try:
            await bot.send_message(
                request.from_user.id,
                "✅ Твій доступ до SMOKE HUB підтверджено."
            )
        except Exception:
            pass
    else:
        await bot.decline_chat_join_request(request.chat.id, request.from_user.id)


async def main():
    await init_db(DATABASE_PATH)
    me = await bot.get_me()
    log.info("Starting @%s", me.username)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
