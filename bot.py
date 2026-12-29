import asyncio
import os
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import db

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEB_URL = (
    os.getenv("PUBLIC_BASE_URL")
    or os.getenv("RENDER_EXTERNAL_URL")
    or "https://vbzz-pay.onrender.com"
).rstrip("/")


def is_admin(user_id: int) -> bool:
    raw = (
        os.getenv("ADMIN_ID", "")
        + ","
        + os.getenv("ADMIN_IDS", "")
        + ","
        + os.getenv("admin_id", "")
    )
    for part in raw.replace(";", ",").replace(" ", ",").split(","):
        if part.strip().isdigit() and int(part.strip()) == int(user_id):
            return True
    return False


class ColorButton(InlineKeyboardButton):
    # Telegram Bot API button colors: "success" (green), "primary" (blue), "danger" (red)
    style: Optional[str] = None


class BotStates(StatesGroup):
    waiting_bakong_id = State()
    waiting_aba_link = State()
    waiting_product_name = State()
    waiting_group_id = State()
    waiting_broadcast = State()
    waiting_ban_id = State()
    waiting_unban_id = State()


START_TEXT = (
    "សូមប្រើ VBZZ Pay ដោយស្មោះត្រង់\n"
    "ខ្ញុំបានបង្កើត AngKerPay ដើម្បីជួយបងប្អូនដែលមិនទាន់មាន API ទូទាត់ផ្ទាល់ខ្លួន "
    "ឱ្យងាយស្រួលទទួលប្រាក់តាម KHQR នៅលើគេហទំព័រ ឬ Telegram Bot របស់ខ្លួន។\n\n"
    "មុនពេលទទួលប្រាក់ សូមប្រាប់អតិថិជនឱ្យច្បាស់ពីតម្លៃ និងអ្វីដែលពួកគាត់នឹងទទួលបាន។ "
    "សូមប្រគល់ទំនិញ ឬផ្តល់សេវាតាមការសន្យា។\n\n"
    "សូមកុំប្រើ VBZZ Pay ដើម្បីបោកប្រាស់ ក្លែងខ្លួនជាអ្នកដទៃ ឬទទួលប្រាក់ពីសកម្មភាពខុសច្បាប់។\n\n"
    "អរគុណបងប្អូនដែលចូលរួមរក្សាទំនុកចិត្តក្នុងសហគមន៍យើង។"
)


def main_menu_kb(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [
            ColorButton(text="👤 Account", callback_data="menu:account", style="success"),
            ColorButton(text="🔑 បង្កើត Key", callback_data="menu:create_key", style="primary"),
        ],
        [
            ColorButton(text="🗂 មើល Key ខ្ញុំ", callback_data="menu:my_keys", style="primary"),
            ColorButton(text="📄 ឯកសារ API Docs", url=f"{WEB_URL}/#docs", style="success"),
        ],
        [
            ColorButton(text="💎 ទិញ Plan", callback_data="menu:plans", style="primary"),
            ColorButton(text="⚙️ Setting", callback_data="menu:setting", style="danger"),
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


db.init_db()
dp = Dispatcher(storage=MemoryStorage())
bot: Optional[Bot] = Bot(token=BOT_TOKEN) if BOT_TOKEN else None


async def setup_commands(target_bot: Bot) -> None:
    await target_bot.set_my_commands([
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
    await message.answer(START_TEXT, reply_markup=main_menu_kb(u.id))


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
        f"សូមផ្ញើ Group ID (ឧទាហរណ៍ <code>-1001234567890</code>)\n"
        f"<i>ចុច /start ដើម្បីបោះបង់។</i>",
        parse_mode="HTML",
        reply_markup=back_home_kb(),
    )


@dp.message(BotStates.waiting_group_id)
async def save_group_id(message: Message, state: FSMContext):
    gid = (message.text or "").strip()
    if not (gid.startswith("-") and gid[1:].isdigit()) and not gid.isdigit():
        return await message.answer("⚠️ Group ID មិនត្រឹមត្រូវ! សូមផ្ញើជាលេខ ឧទាហរណ៍ <code>-1001234567890</code>", parse_mode="HTML")
    db.set_user_group(message.from_user.id, gid)
    await state.clear()
    await message.answer(
        f"✅ បានរក្សាទុក Group ID: <code>{gid}</code>\nកុំភ្លេច Add @VBZzPaybot ចូល Group ជា Admin!",
        parse_mode="HTML",
        reply_markup=main_menu_kb(message.from_user.id),
    )


@dp.callback_query(F.data == "menu:home")
async def cb_home(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text(START_TEXT, reply_markup=main_menu_kb(call.from_user.id))
    await call.answer()


@dp.callback_query(F.data == "menu:account")
async def cb_account(call: CallbackQuery):
    user = db.get_user(call.from_user.id) or db.upsert_user(
        call.from_user.id, call.from_user.username or "", call.from_user.first_name or ""
    )
    limit_txt = "Unlimited" if user["plan_limit"] < 0 else str(user["plan_limit"])
    await call.message.edit_text(
        f"👤 <b>ព័ត៌មានគណនី (Account)</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"• ID: <code>{user['telegram_id']}</code>\n"
        f"• ឈ្មោះ: {user['first_name']} {user['last_name']}\n"
        f"• Username: @{user['username'] or 'គ្មាន'}\n"
        f"• Plan: <b>{user['plan_name']}</b>\n"
        f"• API Requests: <code>{user['requests_used']} / {limit_txt}</code>\n"
        f"• Group ID: <code>{user.get('group_id') or 'មិនទាន់កំណត់'}</code>",
        parse_mode="HTML",
        reply_markup=back_home_kb(),
    )
    await call.answer()


# -------- Create Key Interactive Flow (Bakong / ABA) --------
@dp.callback_query(F.data == "menu:create_key")
async def cb_create_key(call: CallbackQuery, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            ColorButton(text="💳 Bakong KHQR", callback_data="ck:bakong", style="danger"),
            ColorButton(text="🏦 ABA PayWay", callback_data="ck:aba", style="primary"),
        ],
        [ColorButton(text="⬅️ ត្រឡប់ក្រោយ", callback_data="menu:home", style="danger")],
    ])
    await call.message.edit_text(
        "🔑 <b>បង្កើត API Key ថ្មី</b>\n\nសូមជ្រើសរើសប្រភេទធនាគារដែលអ្នកចង់ភ្ជាប់៖",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer()


@dp.callback_query(F.data == "ck:bakong")
async def cb_ck_bakong(call: CallbackQuery, state: FSMContext):
    await state.set_state(BotStates.waiting_bakong_id)
    await state.update_data(provider="bakong")
    await call.message.edit_text(
        "💳 <b>បង្កើត Bakong API Key</b>\n\nសូមផ្ញើ <b>Bakong ID</b> របស់អ្នក (ឧទាហរណ៍: <code>yourname@aclb</code> ឬ <code>yourname@abaa</code>)៖",
        parse_mode="HTML",
        reply_markup=back_home_kb(),
    )
    await call.answer()


@dp.callback_query(F.data == "ck:aba")
async def cb_ck_aba(call: CallbackQuery, state: FSMContext):
    await state.set_state(BotStates.waiting_aba_link)
    await state.update_data(provider="aba")
    await call.message.edit_text(
        "🏦 <b>បង្កើត ABA PayWay API Key</b>\n\nសូមផ្ញើ <b>ABA PayWay Link</b> របស់អ្នក (ឧទាហរណ៍: <code>https://link.payway.com.kh/ABAPAY...</code>)៖",
        parse_mode="HTML",
        reply_markup=back_home_kb(),
    )
    await call.answer()


@dp.message(BotStates.waiting_bakong_id)
async def msg_bakong_id(message: Message, state: FSMContext):
    bid = (message.text or "").strip()
    if "@" not in bid or len(bid) < 5:
        return await message.answer("⚠️ Bakong ID មិនត្រឹមត្រូវទេ! ឧទាហរណ៍: <code>yourname@aclb</code>", parse_mode="HTML")
    await state.update_data(account_ref=bid)
    await state.set_state(BotStates.waiting_product_name)
    await message.answer("🏷 សូមផ្ញើ <b>ឈ្មោះហាង / Product Name</b> (អតិបរមា 25 តួអក្សរ)៖", parse_mode="HTML")


@dp.message(BotStates.waiting_aba_link)
async def msg_aba_link(message: Message, state: FSMContext):
    link = (message.text or "").strip()
    if not link.startswith("http"):
        return await message.answer("⚠️ ABA PayWay Link មិនត្រឹមត្រូវទេ! ត្រូវចាប់ផ្ដើមដោយ <code>https://</code>", parse_mode="HTML")
    await state.update_data(account_ref=link)
    await state.set_state(BotStates.waiting_product_name)
    await message.answer("🏷 សូមផ្ញើ <b>ឈ្មោះហាង / Product Name</b> (អតិបរមា 25 តួអក្សរ)៖", parse_mode="HTML")


@dp.message(BotStates.waiting_product_name)
async def msg_product_name(message: Message, state: FSMContext):
    product = (message.text or "").strip()[:25]
    if not product:
        return await message.answer("⚠️ សូមបញ្ចូលឈ្មោះហាង / Product Name!")
    data = await state.get_data()
    provider = data.get("provider", "bakong")
    account_ref = data.get("account_ref", "")
    user = db.get_user(message.from_user.id) or db.upsert_user(
        message.from_user.id, message.from_user.username or "", message.from_user.first_name or ""
    )
    existing = db.get_user_api_keys(message.from_user.id)
    if len(existing) >= int(user.get("max_keys", 2)):
        await state.clear()
        return await message.answer(
            "⚠️ អ្នកបានប្រើចំនួន API Keys អស់កំណត់ហើយ។ សូមទិញ Plan បន្ថែម!",
            reply_markup=main_menu_kb(message.from_user.id),
        )
    row = db.create_api_key(
        telegram_id=message.from_user.id,
        provider=provider,
        product_name=product,
        account_ref=account_ref,
    )
    await state.clear()
    await message.answer(
        f"✅ <b>បង្កើត API Key ជោគជ័យ!</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"• ប្រភេទ: <b>{provider.upper()}</b>\n"
        f"• ឈ្មោះហាង: <b>{row['product_name']}</b>\n"
        f"• Account/Link: <code>{row['account_ref']}</code>\n"
        f"• API Key:\n<code>{row['api_key']}</code>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"🌐 Endpoint: <code>{WEB_URL}/api/v1/{provider}/create</code>",
        parse_mode="HTML",
        reply_markup=main_menu_kb(message.from_user.id),
    )


@dp.callback_query(F.data == "menu:my_keys")
async def cb_my_keys(call: CallbackQuery):
    keys = db.get_user_api_keys(call.from_user.id)
    if not keys:
        txt = "🗂 <b>Key របស់ខ្ញុំ</b>\n\nអ្នកមិនទាន់មាន API Key នៅឡើយទេ។ ចុច <b>🔑 បង្កើត Key</b> ដើម្បីបង្កើត!"
    else:
        lines = [f"🗂 <b>Key របស់ខ្ញុំ ({len(keys)})</b>\n"]
        for i, k in enumerate(keys[:10], 1):
            lines.append(
                f"{i}. <b>{k['product_name']}</b> ({k['provider'].upper()})\n"
                f"   <code>{k['api_key']}</code>"
            )
        txt = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ColorButton(text="🔑 បង្កើត Key ថ្មី", callback_data="menu:create_key", style="primary")],
        [ColorButton(text="⬅️ ត្រឡប់ក្រោយ", callback_data="menu:home", style="danger")],
    ])
    await call.message.edit_text(txt, parse_mode="HTML", reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data == "menu:plans")
async def cb_plans(call: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ColorButton(text="💎 ទិញ Plan លើវេបសាយ", url=f"{WEB_URL}/#billing", style="success")],
        [ColorButton(text="⬅️ ត្រឡប់ក្រោយ", callback_data="menu:home", style="danger")],
    ])
    await call.message.edit_text(
        "💎 <b>កញ្ចប់ Plan — VBZZ PAY</b>\n"
        "━━━━━━━━━━━━━━━━\n"
        "• <b>Free (ឥតគិតថ្លៃ):</b> 3,100 req/ខែ · 2 keys\n"
        "• <b>Starter:</b> $1/ខែ ($10/ឆ្នាំ · $29 អចិន្ត្រៃយ៍) — 300,000 req/ខែ · 5 keys\n"
        "• <b>Pro (ពេញនិយម):</b> $2.50/ខែ ($25/ឆ្នាំ · $69 អចិន្ត្រៃយ៍) — 3,000,000 req/ខែ · 20 keys\n"
        "• <b>Scale:</b> $5/ខែ ($50/ឆ្នាំ · $149 អចិន្ត្រៃយ៍) — 30,000,000 req/ខែ · 100 keys\n"
        "• <b>Unlimited (តម្លៃល្អបំផុត):</b> $9.99/ខែ ($99/ឆ្នាំ · $299 អចិន្ត្រៃយ៍) — គ្មានកំណត់\n\n"
        "ចុចប៊ូតុងខាងក្រោមដើម្បីទិញតាម KHQR លើវេបសាយ៖",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer()


@dp.callback_query(F.data == "menu:setting")
async def cb_setting(call: CallbackQuery):
    user = db.get_user(call.from_user.id) or {}
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ColorButton(text="👥 កំណត់ Group ID (/setgroup)", callback_data="menu:setgroup", style="success")],
        [ColorButton(text="🌐 បើកវេបសាយ", url=WEB_URL, style="primary")],
        [ColorButton(text="⬅️ ត្រឡប់ក្រោយ", callback_data="menu:home", style="danger")],
    ])
    await call.message.edit_text(
        f"⚙️ <b>Setting</b>\n\n"
        f"• Group ID វិក្កយប័ត្រ: <code>{user.get('group_id') or 'មិនទាន់កំណត់'}</code>\n"
        f"• Website: {WEB_URL}",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer()


@dp.callback_query(F.data == "menu:setgroup")
async def cb_setgroup(call: CallbackQuery, state: FSMContext):
    await state.set_state(BotStates.waiting_group_id)
    await call.message.edit_text(
        "👥 សូមផ្ញើ <b>Telegram Group ID</b> របស់អ្នក (ឧទាហរណ៍ <code>-1001234567890</code>)៖",
        parse_mode="HTML",
        reply_markup=back_home_kb(),
    )
    await call.answer()


# -------- ADMIN PANEL --------
@dp.callback_query(F.data == "admin:home")
async def cb_admin_home(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("សម្រាប់តែ Admin ប៉ុណ្ណោះ!", show_alert=True)
    await state.clear()
    await call.message.edit_text("⚙️ <b>ADMIN PANEL — VBZZ PAY</b>", parse_mode="HTML", reply_markup=admin_menu_kb())
    await call.answer()


@dp.callback_query(F.data == "admin:stats")
async def cb_admin_stats(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        return await call.answer("No permission", show_alert=True)
    s = db.get_stats()
    await call.message.edit_text(
        f"📊 <b>ស្ថិតិប្រព័ន្ធ</b>\n"
        f"• អ្នកប្រើសរុប: <b>{s['total_users']}</b>\n"
        f"• អ្នកត្រូវបានបេន: <b>{s['banned_users']}</b>\n"
        f"• API Keys សរុប: <b>{s['total_keys']}</b>\n"
        f"• QR/Orders សរុប: <b>{s['total_payments']}</b>\n"
        f"• បង់ជោគជ័យ: <b>{s['paid_payments']}</b>\n"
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
    await call.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=admin_menu_kb())
    await call.answer()


@dp.callback_query(F.data == "admin:broadcast")
async def cb_admin_broadcast(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_broadcast)
    await call.message.edit_text(
        "📢 សូមផ្ញើសារដែលចង់ Broadcast (Text / Photo / Video / Voice / File / GIF / Sticker)៖",
        reply_markup=admin_menu_kb(),
    )
    await call.answer()


@dp.message(BotStates.waiting_broadcast)
async def handle_admin_broadcast(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    active_bot = message.bot
    users = db.get_all_users()
    sent, failed = 0, 0
    for u in users:
        try:
            await active_bot.copy_message(
                chat_id=int(u["telegram_id"]),
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await message.answer(
        f"✅ ផ្ញើសាររួចរាល់! ជោគជ័យ: <b>{sent}</b> | បរាជ័យ: <b>{failed}</b>",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(),
    )


@dp.callback_query(F.data == "admin:ban")
async def cb_admin_ban(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_ban_id)
    await call.message.edit_text("🚫 សូមផ្ញើ Telegram ID ដែលចង់បេន៖", reply_markup=admin_menu_kb())
    await call.answer()


@dp.message(BotStates.waiting_ban_id)
async def handle_ban(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        return await message.answer("⚠️ សូមផ្ញើជាលេខ Telegram ID!")
    ok = db.set_user_banned(int(txt), True)
    await state.clear()
    await message.answer("🚫 បានបេនរួចរាល់!" if ok else "⚠️ រកមិនឃើញ ID នេះទេ។", reply_markup=admin_menu_kb())


@dp.callback_query(F.data == "admin:unban")
async def cb_admin_unban(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_unban_id)
    await call.message.edit_text("✅ សូមផ្ញើ Telegram ID ដែលចង់ដោះបេន៖", reply_markup=admin_menu_kb())
    await call.answer()


@dp.message(BotStates.waiting_unban_id)
async def handle_unban(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        return await message.answer("⚠️ សូមផ្ញើជាលេខ Telegram ID!")
    ok = db.set_user_banned(int(txt), False)
    await state.clear()
    await message.answer("✅ បានដោះបេនរួចរាល់!" if ok else "⚠️ រកមិនឃើញ ID នេះទេ។", reply_markup=admin_menu_kb())


async def main():
    if not bot:
        raise RuntimeError("សូមកំណត់ BOT_TOKEN ជាមុនសិន!")
    await setup_commands(bot)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
