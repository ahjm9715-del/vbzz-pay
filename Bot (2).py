import asyncio
import os
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from typing import Optional
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)


class ColorButton(InlineKeyboardButton):
    # Telegram Bot API button colors: "success" (green), "primary" (blue), "danger" (red)
    style: Optional[str] = None

import db

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
WEB_URL = os.getenv("PUBLIC_BASE_URL", "https://vbzz-pay.render.com").rstrip("/")

if not BOT_TOKEN:
    raise RuntimeError("សូមកំណត់ BOT_TOKEN របស់ @VBZzPaybot នៅក្នុង .env ជាមុនសិន!")

db.init_db()
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class BotStates(StatesGroup):
    waiting_group_id = State()
    waiting_broadcast = State()
    waiting_ban_id = State()
    waiting_unban_id = State()


def is_admin(user_id: int) -> bool:
    raw = os.getenv("ADMIN_ID", "") + "," + os.getenv("ADMIN_IDS", "") + "," + os.getenv("admin_id", "")
    for part in raw.replace(";", ",").replace(" ", ",").split(","):
        if part.strip().isdigit() and int(part.strip()) == int(user_id):
            return True
    return False


def main_menu_kb(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [
            ColorButton(text="👤 Account", callback_data="menu:account", style="success"),
            ColorButton(text="🔑 API Key", callback_data="menu:apikeys", style="primary"),
        ],
        [
            ColorButton(text="🏦 មើល API ABA", callback_data="menu:aba", style="primary"),
            ColorButton(text="💳 មើល API Bakong", callback_data="menu:bakong", style="danger"),
        ],
        [
            ColorButton(text="📄 ឯកសារ API", url=f"{WEB_URL}/#docs", style="success"),
            ColorButton(text="📜 ប្រវត្តិការថ្មីៗ", callback_data="menu:history", style="primary"),
        ],
        [
            ColorButton(text="👥 កំណត់ Group ID (/setgroup)", callback_data="menu:setgroup", style="success"),
        ],
    ]
    if is_admin(user_id):
        rows.append([ColorButton(text="⚙️ ADMIN", callback_data="admin:home", style="danger")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            ColorButton(text="📊 ស្ថិតិ", callback_data="admin:stats", style="success"),
            ColorButton(text="👥 អ្នកប្រើទាំងអស់", callback_data="admin:users", style="primary"),
        ],
        [
            ColorButton(text="📢 ផ្ញើសារ (Broadcast)", callback_data="admin:broadcast", style="primary"),
        ],
        [
            ColorButton(text="🚫 បេន (Ban)", callback_data="admin:ban", style="danger"),
            ColorButton(text="✅ ដោះបេន (Unban)", callback_data="admin:unban", style="success"),
        ],
        [
            ColorButton(text="⬅️ ត្រឡប់ក្រោយ", callback_data="menu:home", style="danger"),
        ],
    ])


def back_home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [ColorButton(text="⬅️ ត្រឡប់ក្រោយ", callback_data="menu:home", style="danger")]
    ])


async def setup_commands() -> None:
    await bot.set_my_commands([
        BotCommand(command="start", description="ចាប់ផ្ដើម និងបើកម៉ឺនុយ VBZZ PAY"),
        BotCommand(command="setgroup", description="កំណត់ Group ID សម្រាប់ទទួលវិក្កយប័ត្រ"),
    ])


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    u = message.from_user
    user = db.upsert_user(
        telegram_id=u.id,
        username=u.username or "",
        first_name=u.first_name or "",
        last_name=u.last_name or "",
    )
    if user.get("is_banned"):
        return await message.answer("🚫 គណនីរបស់អ្នកត្រូវបានបេន (Banned)។")

    site_name = db.get_setting("site_name", "VBZZ PAY")
    await message.answer(
        f"👋 សួស្ដី <b>{u.first_name}</b>!\n"
        f"សូមស្វាគមន៍មកកាន់ <b>{site_name}</b> (@VBZzPaybot)\n\n"
        f"• 🌐 វេបសាយ: {WEB_URL}\n"
        f"• 📦 កញ្ចប់បច្ចុប្បន្ន: <b>{user['plan_name']}</b>\n"
        f"ជ្រើសរើសមុខងារខាងក្រោម៖",
        parse_mode="HTML",
        reply_markup=main_menu_kb(u.id),
    )


@dp.message(Command("setgroup"))
async def cmd_setgroup(message: Message, state: FSMContext):
    u = message.from_user
    user = db.upsert_user(u.id, u.username or "", u.first_name or "", u.last_name or "")
    if user.get("is_banned"):
        return await message.answer("🚫 គណនីរបស់អ្នកត្រូវបានបេន (Banned)។")

    await state.set_state(BotStates.waiting_group_id)
    current = user.get("group_id") or "មិនទាន់កំណត់"
    await message.answer(
        f"👥 <b>កំណត់ Telegram Group ID សម្រាប់ទទួលវិក្កយប័ត្រ</b>\n\n"
        f"Group ID បច្ចុប្បន្ន: <code>{current}</code>\n"
        f"សូមផ្ញើ Group ID របស់អ្នក (ឧទាហរណ៍: <code>-1001234567890</code>)\n"
        f"នៅពេលអតិថិជនបង់ប្រាក់តាមវេបសាយ ឬ API របស់អ្នក ប្រព័ន្ធនឹងផ្ញើវិក្កយប័ត្រចូល Group នោះដោយស្វ័យប្រវត្តិ!\n\n"
        f"<i>ចុច /start ដើម្បីបោះបង់។</i>",
        parse_mode="HTML",
    )


@dp.message(BotStates.waiting_group_id)
async def save_group_id(message: Message, state: FSMContext):
    gid = (message.text or "").strip()
    if not (gid.startswith("-") and gid[1:].isdigit()) and not gid.isdigit():
        return await message.answer("⚠️ Group ID មិនត្រឹមត្រូវ! សូមផ្ញើជាលេខ ឧទាហរណ៍ <code>-1001234567890</code>", parse_mode="HTML")
    db.set_user_group(message.from_user.id, gid)
    await state.clear()
    await message.answer(
        f"✅ បានរក្សាទុក Group ID: <code>{gid}</code>\n"
        f"កុំភ្លេច Add @VBZzPaybot ចូល Group នោះជា Admin ដើម្បីអាចផ្ញើវិក្កយប័ត្របាន!",
        parse_mode="HTML",
        reply_markup=main_menu_kb(message.from_user.id),
    )


@dp.callback_query(F.data == "menu:home")
async def cb_home(call: CallbackQuery, state: FSMContext):
    await state.clear()
    site_name = db.get_setting("site_name", "VBZZ PAY")
    await call.message.edit_text(
        f"🏠 <b>{site_name}</b> — ម៉ឺនុយមេ\nជ្រើសរើសមុខងារខាងក្រោម៖",
        parse_mode="HTML",
        reply_markup=main_menu_kb(call.from_user.id),
    )
    await call.answer()


@dp.callback_query(F.data == "menu:setgroup")
async def cb_setgroup(call: CallbackQuery, state: FSMContext):
    await state.set_state(BotStates.waiting_group_id)
    user = db.get_user(call.from_user.id) or {}
    await call.message.edit_text(
        f"👥 Group ID បច្ចុប្បន្ន: <code>{user.get('group_id') or 'មិនទាន់កំណត់'}</code>\n"
        f"សូមផ្ញើ Group ID របស់អ្នកមក (ឧទាហរណ៍ <code>-1001234567890</code>)។",
        parse_mode="HTML",
        reply_markup=back_home_kb(),
    )
    await call.answer()


@dp.callback_query(F.data == "menu:account")
async def cb_account(call: CallbackQuery):
    user = db.get_user(call.from_user.id)
    if not user:
        user = db.upsert_user(call.from_user.id, call.from_user.username or "", call.from_user.first_name or "")
    limit_txt = "Unlimited" if user["plan_limit"] < 0 else str(user["plan_limit"])
    await call.message.edit_text(
        f"👤 <b>ព័ត៌មានគណនី (Account)</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"• ID: <code>{user['telegram_id']}</code>\n"
        f"• ឈ្មោះ: {user['first_name']} {user['last_name']}\n"
        f"• Username: @{user['username'] or 'គ្មាន'}\n"
        f"• កញ្ចប់: <b>{user['plan_name']}</b>\n"
        f"• ការប្រើប្រាស់ API: <code>{user['requests_used']} / {limit_txt}</code>\n"
        f"• Group ID វិក្កយប័ត្រ: <code>{user.get('group_id') or 'មិនទាន់កំណត់'}</code>",
        parse_mode="HTML",
        reply_markup=back_home_kb(),
    )
    await call.answer()


@dp.callback_query(F.data == "menu:apikeys")
async def cb_apikeys(call: CallbackQuery):
    keys = db.get_user_api_keys(call.from_user.id)
    site_name = db.get_setting("site_name", "VBZZ PAY")
    text = (
        f"🔑 <b>API Keys — {site_name}</b>\n"
        f"• វេបសាយ: {WEB_URL}\n"
        f"• ទម្រង់ Auth: <code>Authorization: Bearer VB_live_...</code>\n"
        f"━━━━━━━━━━━━━━━━\n"
    )
    if not keys:
        text += "អ្នកមិនទាន់មាន API Key ទេ។ សូមចូលវេបសាយដើម្បីបង្កើត!"
    else:
        for idx, k in enumerate(keys[:10], 1):
            text += (
                f"{idx}. <b>{k['product_name']}</b> ({k['provider'].upper()})\n"
                f"   <code>{k['api_key']}</code>\n"
            )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ColorButton(text="🌐 បើកវេបសាយគ្រប់គ្រង API", url=WEB_URL, style="primary")],
        [ColorButton(text="⬅️ ត្រឡប់ក្រោយ", callback_data="menu:home", style="danger")],
    ])
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data == "menu:aba")
async def cb_aba(call: CallbackQuery):
    configured = bool(db.get_setting("upstream_aba_key", "").strip())
    status = "✅ រួចរាល់" if configured else "⚠️ មិនទាន់បានកំណត់ Upstream Key"
    await call.message.edit_text(
        f"🏦 <b>ABA PayWay API</b>\n"
        f"ស្ថានភាពប្រព័ន្ធ: {status}\n\n"
        f"• <b>Create QR:</b>\n<code>POST {WEB_URL}/api/v1/aba/create</code>\n"
        f"• <b>Check Payment:</b>\n<code>GET {WEB_URL}/api/v1/payment?id=VB...</code>\n"
        f"• <b>Auth Header:</b>\n<code>Authorization: Bearer VB_live_...</code>\n"
        f"• <b>Expiry:</b> 10 minutes",
        parse_mode="HTML",
        reply_markup=back_home_kb(),
    )
    await call.answer()


@dp.callback_query(F.data == "menu:bakong")
async def cb_bakong(call: CallbackQuery):
    configured = bool(db.get_setting("upstream_bakong_key", "").strip())
    status = "✅ រួចរាល់" if configured else "⚠️ មិនទាន់បានកំណត់ Upstream Key"
    await call.message.edit_text(
        f"💳 <b>Bakong KHQR API</b>\n"
        f"ស្ថានភាពប្រព័ន្ធ: {status}\n\n"
        f"• <b>Create QR:</b>\n<code>POST {WEB_URL}/api/v1/bakong/create</code>\n"
        f"• <b>Check Payment:</b>\n<code>GET {WEB_URL}/api/v1/payment?id=VB...</code>\n"
        f"• <b>Auth Header:</b>\n<code>Authorization: Bearer VB_live_...</code>\n"
        f"• <b>Expiry:</b> 10 minutes",
        parse_mode="HTML",
        reply_markup=back_home_kb(),
    )
    await call.answer()


@dp.callback_query(F.data == "menu:history")
async def cb_history(call: CallbackQuery):
    rows = db.get_user_payments(call.from_user.id, limit=10)
    if not rows:
        txt = "📜 <b>ប្រវត្តិការថ្មីៗ</b>\n\nមិនទាន់មានប្រវត្តិបង់ប្រាក់នៅឡើយទេ។"
    else:
        lines = ["📜 <b>ប្រវត្តិការថ្មីៗ (10 ចុងក្រោយ)</b>\n"]
        for p in rows:
            icon = "✅" if p["status"] == "Paid" else ("⏳" if p["status"] == "Pending" else "❌")
            lines.append(
                f"{icon} <code>{p['id']}</code> | {p['provider'].upper()} | <b>{float(p['amount']):.2f} {p['currency']}</b> ({p['status']})"
            )
        txt = "\n".join(lines)
    await call.message.edit_text(txt, parse_mode="HTML", reply_markup=back_home_kb())
    await call.answer()


# -------------------- ADMIN PANEL --------------------
@dp.callback_query(F.data == "admin:home")
async def cb_admin_home(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("សម្រាប់តែ Admin ប៉ុណ្ណោះ!", show_alert=True)
    await state.clear()
    await call.message.edit_text(
        "⚙️ <b>ADMIN PANEL — VBZZ PAY</b>\nជ្រើសរើសមុខងារគ្រប់គ្រង៖",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )
    await call.answer()


@dp.callback_query(F.data == "admin:stats")
async def cb_admin_stats(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        return await call.answer("No permission", show_alert=True)
    s = db.get_stats()
    await call.message.edit_text(
        f"📊 <b>ស្ថិតិប្រព័ន្ធ (Stats)</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"• អ្នកប្រើសរុប: <b>{s['total_users']}</b>\n"
        f"• អ្នកត្រូវបានបេន: <b>{s['banned_users']}</b>\n"
        f"• API Keys សរុប: <b>{s['total_keys']}</b>\n"
        f"• ការបញ្ជាទិញ/QR សរុប: <b>{s['total_payments']}</b>\n"
        f"• បង់ប្រាក់ជោគជ័យ: <b>{s['paid_payments']}</b>\n"
        f"• ទឹកប្រាក់សរុប (USD): <b>${s['paid_volume_usd']:.2f}</b>",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )
    await call.answer()


@dp.callback_query(F.data == "admin:users")
async def cb_admin_users(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        return await call.answer("No permission", show_alert=True)
    users = db.get_all_users()
    lines = [f"👥 <b>អ្នកប្រើទាំងអស់ ({len(users)})</b>\n"]
    for u in users[:40]:
        badge = "🚫" if u["is_banned"] else "✅"
        lines.append(f"{badge} <code>{u['telegram_id']}</code> | {u['first_name']} (@{u['username'] or '-'}) | {u['plan_name']}")
    if len(users) > 40:
        lines.append(f"\n... និង {len(users) - 40} នាក់ទៀត")
    await call.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=admin_menu_kb())
    await call.answer()


@dp.callback_query(F.data == "admin:broadcast")
async def cb_admin_broadcast(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_broadcast)
    await call.message.edit_text(
        "📢 <b>ផ្ញើសារទៅកាន់អ្នកប្រើទាំងអស់ (Broadcast)</b>\n\n"
        "សូមផ្ញើអ្វីដែលអ្នកចង់ Broadcast៖\n"
        "• អក្សរ (Text)\n"
        "• រូបភាព (Photo)\n"
        "• វីដេអូ (Video)\n"
        "• សំឡេង (Voice / Audio)\n"
        "• ឯកសារ (File / Document)\n"
        "• GIF / Animation\n"
        "• Sticker\n\n"
        "<i>ចុច /start ដើម្បីបោះបង់។</i>",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )
    await call.answer()


@dp.message(BotStates.waiting_broadcast)
async def handle_admin_broadcast(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    users = db.get_all_users()
    sent, failed = 0, 0
    status_msg = await message.answer(f"⏳ កំពុងផ្ញើសារទៅកាន់អ្នកប្រើ {len(users)} នាក់...")
    for u in users:
        try:
            await bot.copy_message(
                chat_id=int(u["telegram_id"]),
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await status_msg.edit_text(
        f"✅ ផ្ញើសាររួចរាល់!\n• ជោគជ័យ: <b>{sent}</b>\n• បរាជ័យ: <b>{failed}</b>",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )


@dp.callback_query(F.data == "admin:ban")
async def cb_admin_ban(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_ban_id)
    await call.message.edit_text(
        "🚫 សូមផ្ញើ <b>Telegram ID</b> របស់អ្នកដែលចង់បេន (Ban)៖",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )
    await call.answer()


@dp.message(BotStates.waiting_ban_id)
async def handle_ban(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        return await message.answer("⚠️ សូមផ្ញើជា Telegram ID (លេខប៉ុណ្ណោះ)!")
    tid = int(txt)
    ok = db.set_user_banned(tid, True)
    await state.clear()
    await message.answer(
        f"🚫 បានបេន ID <code>{tid}</code> រួចរាល់!" if ok else f"⚠️ រកមិនឃើញ ID <code>{tid}</code> ក្នុងប្រព័ន្ធ។",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )


@dp.callback_query(F.data == "admin:unban")
async def cb_admin_unban(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_unban_id)
    await call.message.edit_text(
        "✅ សូមផ្ញើ <b>Telegram ID</b> របស់អ្នកដែលចង់ដោះបេន (Unban)៖",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )
    await call.answer()


@dp.message(BotStates.waiting_unban_id)
async def handle_unban(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        return await message.answer("⚠️ សូមផ្ញើជា Telegram ID (លេខប៉ុណ្ណោះ)!")
    tid = int(txt)
    ok = db.set_user_banned(tid, False)
    await state.clear()
    await message.answer(
        f"✅ បានដោះបេន ID <code>{tid}</code> រួចរាល់!" if ok else f"⚠️ រកមិនឃើញ ID <code>{tid}</code> ក្នុងប្រព័ន្ធ។",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )


async def main():
    await setup_commands()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())