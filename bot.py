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
    waiting_avatar = State()
    waiting_plan_price = State()


I18N = {
    "km": {
        "lang_label": "ខ្មែរ",
        "start_text": (
            "សូមប្រើ VBZz PAY ដោយស្មោះត្រង់\n"
            "ខ្ញុំបានបង្កើត VBZz PAY ដើម្បីជួយបងប្អូនដែលមិនទាន់មាន API ទូទាត់ផ្ទាល់ខ្លួន "
            "ឱ្យងាយស្រួលទទួលប្រាក់តាម KHQR នៅលើគេហទំព័រ ឬ Telegram Bot របស់ខ្លួន។\n\n"
            "មុនពេលទទួលប្រាក់ សូមប្រាប់អតិថិជនឱ្យច្បាស់ពីតម្លៃ និងអ្វីដែលពួកគាត់នឹងទទួលបាន។ "
            "សូមប្រគល់ទំនិញ ឬផ្តល់សេវាតាមការសន្យា។\n\n"
            "សូមកុំប្រើ VBZz PAY ដើម្បីបោកប្រាស់ ក្លែងខ្លួនជាអ្នកដទៃ ឬទទួលប្រាក់ពីសកម្មភាពខុសច្បាប់។\n\n"
            "អរគុណបងប្អូនដែលចូលរួមរក្សាទំនុកចិត្តក្នុងសហគមន៍យើង។"
        ),
        "btn_account": "👤 Account",
        "btn_create_key": "🔑 បង្កើត Key",
        "btn_my_keys": "🗂 មើល Key ខ្ញុំ",
        "btn_docs": "📄 ឯកសារ API Docs",
        "btn_plans": "💎 ទិញ Plan",
        "btn_setting": "⚙️ Setting",
        "btn_lang": "🌐 ប្ដូរភាសា",
        "btn_admin": "⚙️ ADMIN",
        "btn_back": "⬅️ ត្រឡប់ក្រោយ",
        "btn_back_admin": "⬅️ ត្រឡប់ Admin",
        "banned": "🚫 គណនីរបស់អ្នកត្រូវបានបេន (Banned)។",
        "not_set": "មិនទាន់កំណត់",
        "none": "គ្មាន",
        "setgroup_prompt": (
            "👥 <b>កំណត់ Telegram Group ID សម្រាប់ទទួលវិក្កយប័ត្រ</b>\n\n"
            "Group ID បច្ចុប្បន្ន: <code>{current}</code>\n"
            "សូមផ្ញើ Group ID (ឧទាហរណ៍ <code>-1001234567890</code>)\n"
            "<i>ចុច /start ដើម្បីបោះបង់។</i>"
        ),
        "setgroup_invalid": "⚠️ Group ID មិនត្រឹមត្រូវ! សូមផ្ញើជាលេខ ឧទាហរណ៍ <code>-1001234567890</code>",
        "setgroup_saved": "✅ បានរក្សាទុក Group ID: <code>{gid}</code>\nកុំភ្លេច Add @VBZzPaybot ចូល Group ជា Admin!",
        "account_text": (
            "👤 <b>ព័ត៌មានគណនី (Account)</b>\n"
            "━━━━━━━━━━━━━━━━\n"
            "• ID: <code>{tid}</code>\n"
            "• ឈ្មោះ: {name}\n"
            "• Username: @{username}\n"
            "• ភាសា: <b>{lang_label}</b>\n"
            "• Plan: <b>{plan}</b>\n"
            "• API Requests: <code>{used} / {limit}</code>\n"
            "• Group ID: <code>{gid}</code>"
        ),
        "ck_title": "🔑 <b>បង្កើត API Key ថ្មី</b>\n\nសូមជ្រើសរើសប្រភេទធនាគារដែលអ្នកចង់ភ្ជាប់៖",
        "ck_bakong_prompt": "💳 <b>បង្កើត Bakong API Key</b>\n\nសូមផ្ញើ <b>Bakong ID</b> របស់អ្នក (ឧទាហរណ៍: <code>yourname@aclb</code> ឬ <code>yourname@abaa</code>)៖",
        "ck_aba_prompt": "🏦 <b>បង្កើត ABA PayWay API Key</b>\n\nសូមផ្ញើ <b>ABA PayWay Link</b> របស់អ្នក (ឧទាហរណ៍: <code>https://link.payway.com.kh/ABAPAY...</code>)៖",
        "ck_bakong_invalid": "⚠️ Bakong ID មិនត្រឹមត្រូវទេ! ឧទាហរណ៍: <code>yourname@aclb</code>",
        "ck_aba_invalid": "⚠️ ABA PayWay Link មិនត្រឹមត្រូវទេ! ត្រូវចាប់ផ្ដើមដោយ <code>https://</code>",
        "ck_product_prompt": "🏷 សូមផ្ញើ <b>ឈ្មោះហាង / Product Name</b> (អតិបរមា 25 តួអក្សរ)៖",
        "ck_product_invalid": "⚠️ សូមបញ្ចូលឈ្មោះហាង / Product Name!",
        "ck_limit_reached": "⚠️ អ្នកបានប្រើចំនួន API Keys អស់កំណត់ហើយ។ សូមទិញ Plan បន្ថែម!",
        "ck_success": (
            "✅ <b>បង្កើត API Key ជោគជ័យ!</b>\n"
            "━━━━━━━━━━━━━━━━\n"
            "• ប្រភេទ: <b>{provider}</b>\n"
            "• ឈ្មោះហាង: <b>{product}</b>\n"
            "• Account/Link: <code>{ref}</code>\n"
            "• API Key:\n<code>{key}</code>\n"
            "━━━━━━━━━━━━━━━━\n"
            "🌐 Endpoint: <code>{url}/api/v1/{prov_low}/create</code>"
        ),
        "my_keys_empty": "🗂 <b>Key របស់ខ្ញុំ</b>\n\nអ្នកមិនទាន់មាន API Key នៅឡើយទេ។ ចុច <b>🔑 បង្កើត Key</b> ដើម្បីបង្កើត!",
        "my_keys_title": "🗂 <b>Key របស់ខ្ញុំ ({count})</b>\n",
        "btn_buy_plan_web": "💎 ទិញ Plan លើវេបសាយ",
        "plans_text": (
            "💎 <b>កញ្ចប់ Plan — VBZz PAY</b>\n"
            "━━━━━━━━━━━━━━━━\n"
            "• <b>Free (ឥតគិតថ្លៃ):</b> 3,100 req/ខែ · 2 keys\n"
            "• <b>Starter:</b> ${s:.2f}/ខែ — 300,000 req/ខែ · 5 keys\n"
            "• <b>Pro (ពេញនិយម):</b> ${p:.2f}/ខែ — 3,000,000 req/ខែ · 20 keys\n"
            "• <b>Scale:</b> ${sc:.2f}/ខែ — 30,000,000 req/ខែ · 100 keys\n"
            "• <b>Unlimited (តម្លៃល្អបំផុត):</b> ${u:.2f}/ខែ — គ្មានកំណត់\n\n"
            "ចុចប៊ូតុងខាងក្រោមដើម្បីទិញតាម KHQR លើវេបសាយ៖"
        ),
        "btn_setgroup": "👥 កំណត់ Group ID (/setgroup)",
        "btn_open_web": "🌐 បើកវេបសាយ",
        "setting_text": (
            "⚙️ <b>Setting</b>\n\n"
            "• ភាសា (Language): <b>{lang_label}</b>\n"
            "• Group ID វិក្កយប័ត្រ: <code>{gid}</code>\n"
            "• Website: {url}"
        ),
        "lang_title": (
            "🌐 <b>ជ្រើសរើសភាសា / Select Language / 选择语言</b>\n\n"
            "ភាសាបច្ចុប្បន្ន: <b>{lang_label}</b>\n"
            "ពេលប្ដូរភាសានៅទីនេះ ទាំង Bot និងវេបសាយ (ពេល Login) នឹងប្ដូរតាមភ្លាមៗ៖"
        ),
        "lang_updated": "✅ បានប្ដូរភាសាទៅជា <b>ខ្មែរ</b> រួចរាល់! វេបសាយនឹងប្ដូរតាមភ្លាមៗ។",
        "maint_msg": "🚨 វេបសាយកំពង់ស្ថិតក្នុងការអាប់គ្រេតបន្ថែមសូមកុំទាន់ប្រើប្រាស់រង់ចាំគ្រុមការងាយើងអាប់គ្រេតរួចរយះពេល 3-6 ថ្ងៃ",
        "btn_adm_stats": "📊 ស្ថិតិ",
        "btn_adm_users": "👥 អ្នកប្រើទាំងអស់",
        "btn_adm_avatar": "🖼️ ប្ដូររូប",
        "btn_adm_theme": "🎨 ប្ដូរពណ៍",
        "btn_adm_del_plan": "🗑️ លុប Plan",
        "btn_adm_edit_price": "💲 កែតម្លៃ Plan",
        "btn_adm_maint_on": "🚨 បិទជួសជុល",
        "btn_adm_maint_off": "✅ បើកវេបសាយវិញ",
        "btn_adm_broadcast": "📢 ផ្ញើសារ (Broadcast)",
        "btn_adm_ban": "🚫 បេន (Ban)",
        "btn_adm_unban": "✅ ដោះបេន (Unban)",
    },
    "en": {
        "lang_label": "English",
        "start_text": (
            "Please use VBZz PAY honestly\n"
            "I created VBZz PAY to help developers and merchants without their own payment API "
            "easily accept KHQR payments on their website or Telegram Bot.\n\n"
            "Before collecting payment, clearly inform customers about the price and what they will receive. "
            "Please deliver your product or service as promised.\n\n"
            "Please do not use VBZz PAY for scams, impersonation, or illegal activities.\n\n"
            "Thank you for helping keep trust in our community."
        ),
        "btn_account": "👤 Account",
        "btn_create_key": "🔑 Create Key",
        "btn_my_keys": "🗂 My Keys",
        "btn_docs": "📄 API Docs",
        "btn_plans": "💎 Buy Plan",
        "btn_setting": "⚙️ Settings",
        "btn_lang": "🌐 Language",
        "btn_admin": "⚙️ ADMIN",
        "btn_back": "⬅️ Back",
        "btn_back_admin": "⬅️ Back to Admin",
        "banned": "🚫 Your account has been banned.",
        "not_set": "Not set",
        "none": "None",
        "setgroup_prompt": (
            "👥 <b>Set Telegram Group ID for Payment Receipts</b>\n\n"
            "Current Group ID: <code>{current}</code>\n"
            "Send your Group ID (example: <code>-1001234567890</code>)\n"
            "<i>Send /start to cancel.</i>"
        ),
        "setgroup_invalid": "⚠️ Invalid Group ID! Please send a numeric ID like <code>-1001234567890</code>",
        "setgroup_saved": "✅ Saved Group ID: <code>{gid}</code>\nDon't forget to add @VBZzPaybot as Admin in your group!",
        "account_text": (
            "👤 <b>Account Info</b>\n"
            "━━━━━━━━━━━━━━━━\n"
            "• ID: <code>{tid}</code>\n"
            "• Name: {name}\n"
            "• Username: @{username}\n"
            "• Language: <b>{lang_label}</b>\n"
            "• Plan: <b>{plan}</b>\n"
            "• API Requests: <code>{used} / {limit}</code>\n"
            "• Group ID: <code>{gid}</code>"
        ),
        "ck_title": "🔑 <b>Create New API Key</b>\n\nChoose the bank/provider you want to connect:",
        "ck_bakong_prompt": "💳 <b>Create Bakong API Key</b>\n\nSend your <b>Bakong ID</b> (example: <code>yourname@aclb</code> or <code>yourname@abaa</code>):",
        "ck_aba_prompt": "🏦 <b>Create ABA PayWay API Key</b>\n\nSend your <b>ABA PayWay Link</b> (example: <code>https://link.payway.com.kh/ABAPAY...</code>):",
        "ck_bakong_invalid": "⚠️ Invalid Bakong ID! Example: <code>yourname@aclb</code>",
        "ck_aba_invalid": "⚠️ Invalid ABA PayWay Link! It must start with <code>https://</code>",
        "ck_product_prompt": "🏷 Send your <b>Shop / Product Name</b> (max 25 chars):",
        "ck_product_invalid": "⚠️ Please enter a Shop / Product Name!",
        "ck_limit_reached": "⚠️ You reached your API key limit. Please upgrade your plan!",
        "ck_success": (
            "✅ <b>API Key Created!</b>\n"
            "━━━━━━━━━━━━━━━━\n"
            "• Provider: <b>{provider}</b>\n"
            "• Product: <b>{product}</b>\n"
            "• Account/Link: <code>{ref}</code>\n"
            "• API Key:\n<code>{key}</code>\n"
            "━━━━━━━━━━━━━━━━\n"
            "🌐 Endpoint: <code>{url}/api/v1/{prov_low}/create</code>"
        ),
        "my_keys_empty": "🗂 <b>My Keys</b>\n\nYou don't have any API keys yet. Tap <b>🔑 Create Key</b> to generate one!",
        "my_keys_title": "🗂 <b>My Keys ({count})</b>\n",
        "btn_buy_plan_web": "💎 Buy Plan on Website",
        "plans_text": (
            "💎 <b>Pricing Plans — VBZz PAY</b>\n"
            "━━━━━━━━━━━━━━━━\n"
            "• <b>Free:</b> 3,100 req/mo · 2 keys\n"
            "• <b>Starter:</b> ${s:.2f}/mo — 300,000 req/mo · 5 keys\n"
            "• <b>Pro (Popular):</b> ${p:.2f}/mo — 3,000,000 req/mo · 20 keys\n"
            "• <b>Scale:</b> ${sc:.2f}/mo — 30,000,000 req/mo · 100 keys\n"
            "• <b>Unlimited (Best value):</b> ${u:.2f}/mo — Unlimited\n\n"
            "Tap below to pay via KHQR on the website:"
        ),
        "btn_setgroup": "👥 Set Group ID (/setgroup)",
        "btn_open_web": "🌐 Open Website",
        "setting_text": (
            "⚙️ <b>Settings</b>\n\n"
            "• Language: <b>{lang_label}</b>\n"
            "• Receipt Group ID: <code>{gid}</code>\n"
            "• Website: {url}"
        ),
        "lang_title": (
            "🌐 <b>Select Language / ជ្រើសរើសភាសា / 选择语言</b>\n\n"
            "Current language: <b>{lang_label}</b>\n"
            "Changing language here syncs both the Bot and Website automatically:"
        ),
        "lang_updated": "✅ Language switched to <b>English</b>! Your website will sync automatically.",
        "maint_msg": "🚨 The website is currently undergoing an upgrade. Please hold off for now — our team expects to finish in 3–6 days.",
        "btn_adm_stats": "📊 Stats",
        "btn_adm_users": "👥 All Users",
        "btn_adm_avatar": "🖼️ Change Avatar",
        "btn_adm_theme": "🎨 Change Theme",
        "btn_adm_del_plan": "🗑️ Delete Plan",
        "btn_adm_edit_price": "💲 Edit Plan Price",
        "btn_adm_maint_on": "🚨 Maintenance ON",
        "btn_adm_maint_off": "✅ Reopen Site",
        "btn_adm_broadcast": "📢 Broadcast",
        "btn_adm_ban": "🚫 Ban User",
        "btn_adm_unban": "✅ Unban User",
    },
    "zh": {
        "lang_label": "中文",
        "start_text": (
            "请诚信使用 VBZz PAY\n"
            "我创建了 VBZz PAY，旨在帮助还没有自己支付 API 的朋友，"
            "轻松在网站或 Telegram 机器人上通过 KHQR 接收付款。\n\n"
            "收款前，请清楚告知客户价格以及他们将获得的内容。"
            "请按承诺交付商品或提供服务。\n\n"
            "请勿使用 VBZz PAY 进行诈骗、冒充他人或从事非法活动。\n\n"
            "感谢大家共同维护我们社区的信任。"
        ),
        "btn_account": "👤 账户信息",
        "btn_create_key": "🔑 创建 Key",
        "btn_my_keys": "🗂 我的 Key",
        "btn_docs": "📄 API 文档",
        "btn_plans": "💎 购买套餐",
        "btn_setting": "⚙️ 设置",
        "btn_lang": "🌐 切换语言",
        "btn_admin": "⚙️ 管理员",
        "btn_back": "⬅️ 返回",
        "btn_back_admin": "⬅️ 返回管理",
        "banned": "🚫 您的账户已被封禁。",
        "not_set": "未设置",
        "none": "无",
        "setgroup_prompt": (
            "👥 <b>设置接收收据的 Telegram 群组 ID</b>\n\n"
            "当前群组 ID: <code>{current}</code>\n"
            "请发送群组 ID (例如: <code>-1001234567890</code>)\n"
            "<i>发送 /start 取消。</i>"
        ),
        "setgroup_invalid": "⚠️ 群组 ID 无效！请发送数字 ID，例如 <code>-1001234567890</code>",
        "setgroup_saved": "✅ 已保存群组 ID: <code>{gid}</code>\n请记得将 @VBZzPaybot 添加为群管理员！",
        "account_text": (
            "👤 <b>账户信息</b>\n"
            "━━━━━━━━━━━━━━━━\n"
            "• ID: <code>{tid}</code>\n"
            "• 名称: {name}\n"
            "• 用户名: @{username}\n"
            "• 语言: <b>{lang_label}</b>\n"
            "• 套餐: <b>{plan}</b>\n"
            "• API 请求数: <code>{used} / {limit}</code>\n"
            "• 群组 ID: <code>{gid}</code>"
        ),
        "ck_title": "🔑 <b>创建新的 API Key</b>\n\n请选择要连接的银行类型：",
        "ck_bakong_prompt": "💳 <b>创建 Bakong API Key</b>\n\n请发送您的 <b>Bakong ID</b> (例如: <code>yourname@aclb</code> 或 <code>yourname@abaa</code>)：",
        "ck_aba_prompt": "🏦 <b>创建 ABA PayWay API Key</b>\n\n请发送您的 <b>ABA PayWay 链接</b> (例如: <code>https://link.payway.com.kh/ABAPAY...</code>)：",
        "ck_bakong_invalid": "⚠️ Bakong ID 无效！例如: <code>yourname@aclb</code>",
        "ck_aba_invalid": "⚠️ ABA PayWay 链接无效！必须以 <code>https://</code> 开头",
        "ck_product_prompt": "🏷 请发送您的 <b>商店 / 商品名称</b> (最多 25 个字符)：",
        "ck_product_invalid": "⚠️ 请输入商店 / 商品名称！",
        "ck_limit_reached": "⚠️ 您的 API Key 数量已达上限，请升级套餐！",
        "ck_success": (
            "✅ <b>API Key 创建成功！</b>\n"
            "━━━━━━━━━━━━━━━━\n"
            "• 类型: <b>{provider}</b>\n"
            "• 商店名称: <b>{product}</b>\n"
            "• 账号/链接: <code>{ref}</code>\n"
            "• API Key:\n<code>{key}</code>\n"
            "━━━━━━━━━━━━━━━━\n"
            "🌐 接口地址: <code>{url}/api/v1/{prov_low}/create</code>"
        ),
        "my_keys_empty": "🗂 <b>我的 Key</b>\n\n您还没有 API Key，点击 <b>🔑 创建 Key</b> 立即生成！",
        "my_keys_title": "🗂 <b>我的 Key ({count})</b>\n",
        "btn_buy_plan_web": "💎 前往网站购买套餐",
        "plans_text": (
            "💎 <b>套餐价格 — VBZz PAY</b>\n"
            "━━━━━━━━━━━━━━━━\n"
            "• <b>Free (免费):</b> 3,100 次/月 · 2 个 Key\n"
            "• <b>Starter:</b> ${s:.2f}/月 — 300,000 次/月 · 5 个 Key\n"
            "• <b>Pro (热门):</b> ${p:.2f}/月 — 3,000,000 次/月 · 20 个 Key\n"
            "• <b>Scale:</b> ${sc:.2f}/月 — 30,000,000 次/月 · 100 个 Key\n"
            "• <b>Unlimited (超值):</b> ${u:.2f}/月 — 无限制\n\n"
            "点击下方按钮前往网站通过 KHQR 购买："
        ),
        "btn_setgroup": "👥 设置群组 ID (/setgroup)",
        "btn_open_web": "🌐 打开网站",
        "setting_text": (
            "⚙️ <b>设置</b>\n\n"
            "• 语言: <b>{lang_label}</b>\n"
            "• 收据群组 ID: <code>{gid}</code>\n"
            "• 网站: {url}"
        ),
        "lang_title": (
            "🌐 <b>选择语言 / Select Language / ជ្រើសរើសភាសា</b>\n\n"
            "当前语言: <b>{lang_label}</b>\n"
            "在此切换语言后，机器人与网站（登录后）将自动同步切换："
        ),
        "lang_updated": "✅ 语言已切换为 <b>中文</b>！网站也将自动同步。",
        "maint_msg": "🚨 网站正在升级维护中，请暂勿使用，我们的团队预计将在 3-6 天内完成升级。",
        "btn_adm_stats": "📊 数据统计",
        "btn_adm_users": "👥 所有用户",
        "btn_adm_avatar": "🖼️ 更换头像",
        "btn_adm_theme": "🎨 更换主题色",
        "btn_adm_del_plan": "🗑️ 删除套餐",
        "btn_adm_edit_price": "💲 修改价格",
        "btn_adm_maint_on": "🚨 开启维护模式",
        "btn_adm_maint_off": "✅ 恢复网站",
        "btn_adm_broadcast": "📢 群发消息",
        "btn_adm_ban": "🚫 封禁用户",
        "btn_adm_unban": "✅ 解封用户",
    },
}


def tr(user_id: int, key: str) -> str:
    lang = db.get_user_lang(user_id)
    pack = I18N.get(lang, I18N["km"])
    return pack.get(key, I18N["km"].get(key, key))


def main_menu_kb(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [
            ColorButton(text=tr(user_id, "btn_account"), callback_data="menu:account", style="success"),
            ColorButton(text=tr(user_id, "btn_create_key"), callback_data="menu:create_key", style="primary"),
        ],
        [
            ColorButton(text=tr(user_id, "btn_my_keys"), callback_data="menu:my_keys", style="primary"),
            ColorButton(text=tr(user_id, "btn_docs"), url=f"{WEB_URL}/#docs", style="success"),
        ],
        [
            ColorButton(text=tr(user_id, "btn_plans"), callback_data="menu:plans", style="primary"),
            ColorButton(text=tr(user_id, "btn_setting"), callback_data="menu:setting", style="danger"),
        ],
        [
            ColorButton(text=tr(user_id, "btn_lang"), callback_data="menu:lang", style="success"),
        ],
    ]
    if is_admin(user_id):
        rows.append([ColorButton(text=tr(user_id, "btn_admin"), callback_data="admin:home", style="danger")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_menu_kb(user_id: int = 0) -> InlineKeyboardMarkup:
    maint_on = db.get_setting("maintenance_mode", "0") == "1"
    maint_btn = (
        ColorButton(text=tr(user_id, "btn_adm_maint_off"), callback_data="admin:toggle_maint", style="success")
        if maint_on
        else ColorButton(text=tr(user_id, "btn_adm_maint_on"), callback_data="admin:toggle_maint", style="danger")
    )
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            ColorButton(text=tr(user_id, "btn_adm_stats"), callback_data="admin:stats", style="success"),
            ColorButton(text=tr(user_id, "btn_adm_users"), callback_data="admin:users", style="primary"),
        ],
        [
            ColorButton(text=tr(user_id, "btn_adm_avatar"), callback_data="admin:avatar", style="primary"),
            ColorButton(text=tr(user_id, "btn_adm_theme"), callback_data="admin:theme", style="success"),
        ],
        [
            ColorButton(text=tr(user_id, "btn_adm_del_plan"), callback_data="admin:del_plan", style="danger"),
            ColorButton(text=tr(user_id, "btn_adm_edit_price"), callback_data="admin:edit_price", style="primary"),
        ],
        [maint_btn],
        [
            ColorButton(text=tr(user_id, "btn_adm_broadcast"), callback_data="admin:broadcast", style="primary"),
        ],
        [
            ColorButton(text=tr(user_id, "btn_adm_ban"), callback_data="admin:ban", style="danger"),
            ColorButton(text=tr(user_id, "btn_adm_unban"), callback_data="admin:unban", style="success"),
        ],
        [
            ColorButton(text=tr(user_id, "btn_back"), callback_data="menu:home", style="danger"),
        ],
    ])


def back_home_kb(user_id: int = 0) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [ColorButton(text=tr(user_id, "btn_back"), callback_data="menu:home", style="danger")]
    ])


def lang_picker_kb(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            ColorButton(text="🇰🇭 ខ្មែរ", callback_data="setlang:km", style="success"),
            ColorButton(text="🇬🇧 English", callback_data="setlang:en", style="primary"),
            ColorButton(text="🇨🇳 中文", callback_data="setlang:zh", style="danger"),
        ],
        [ColorButton(text=tr(user_id, "btn_back"), callback_data="menu:home", style="danger")],
    ])


db.init_db()
dp = Dispatcher(storage=MemoryStorage())
bot: Optional[Bot] = Bot(token=BOT_TOKEN) if BOT_TOKEN else None


async def setup_commands(target_bot: Bot) -> None:
    await target_bot.set_my_commands([
        BotCommand(command="start", description="Start VBZz PAY menu"),
        BotCommand(command="lang", description="Switch language (ខ្មែរ / English / 中文)"),
        BotCommand(command="setgroup", description="Set Group ID for receipt alerts"),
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
        return await message.answer(tr(u.id, "banned"))
    if db.get_setting("maintenance_mode", "0") == "1" and not is_admin(u.id):
        lang = db.get_user_lang(u.id)
        maint_text = db.get_setting("maintenance_message", db.DEFAULT_MAINTENANCE_MSG) if lang == "km" else tr(u.id, "maint_msg")
        return await message.answer(maint_text)
    await message.answer(tr(u.id, "start_text"), reply_markup=main_menu_kb(u.id))


@dp.message(Command("lang"))
async def cmd_lang(message: Message, state: FSMContext):
    await state.clear()
    u = message.from_user
    db.upsert_user(u.id, u.username or "", u.first_name or "", u.last_name or "")
    await message.answer(
        tr(u.id, "lang_title").format(lang_label=tr(u.id, "lang_label")),
        parse_mode="HTML",
        reply_markup=lang_picker_kb(u.id),
    )


@dp.callback_query(F.data == "menu:lang")
async def cb_lang_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    uid = call.from_user.id
    await call.message.edit_text(
        tr(uid, "lang_title").format(lang_label=tr(uid, "lang_label")),
        parse_mode="HTML",
        reply_markup=lang_picker_kb(uid),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("setlang:"))
async def cb_set_lang(call: CallbackQuery):
    uid = call.from_user.id
    new_lang = call.data.split(":", 1)[1]
    db.set_user_lang(uid, new_lang)
    await call.message.edit_text(
        tr(uid, "lang_updated") + "\n\n" + tr(uid, "start_text"),
        parse_mode="HTML",
        reply_markup=main_menu_kb(uid),
    )
    await call.answer()


@dp.message(Command("setgroup"))
async def cmd_setgroup(message: Message, state: FSMContext):
    u = message.from_user
    user = db.upsert_user(u.id, u.username or "", u.first_name or "", u.last_name or "")
    if user.get("is_banned"):
        return await message.answer(tr(u.id, "banned"))
    await state.set_state(BotStates.waiting_group_id)
    current = user.get("group_id") or tr(u.id, "not_set")
    await message.answer(
        tr(u.id, "setgroup_prompt").format(current=current),
        parse_mode="HTML",
        reply_markup=back_home_kb(u.id),
    )


@dp.message(BotStates.waiting_group_id)
async def save_group_id(message: Message, state: FSMContext):
    uid = message.from_user.id
    gid = (message.text or "").strip()
    if not (gid.startswith("-") and gid[1:].isdigit()) and not gid.isdigit():
        return await message.answer(tr(uid, "setgroup_invalid"), parse_mode="HTML")
    db.set_user_group(uid, gid)
    await state.clear()
    await message.answer(
        tr(uid, "setgroup_saved").format(gid=gid),
        parse_mode="HTML",
        reply_markup=main_menu_kb(uid),
    )


@dp.callback_query(F.data == "menu:home")
async def cb_home(call: CallbackQuery, state: FSMContext):
    await state.clear()
    uid = call.from_user.id
    await call.message.edit_text(tr(uid, "start_text"), reply_markup=main_menu_kb(uid))
    await call.answer()


@dp.callback_query(F.data == "menu:account")
async def cb_account(call: CallbackQuery):
    uid = call.from_user.id
    user = db.get_user(uid) or db.upsert_user(uid, call.from_user.username or "", call.from_user.first_name or "")
    limit_txt = "Unlimited" if user["plan_limit"] < 0 else str(user["plan_limit"])
    await call.message.edit_text(
        tr(uid, "account_text").format(
            tid=user["telegram_id"],
            name=f"{user['first_name']} {user['last_name']}".strip(),
            username=user["username"] or tr(uid, "none"),
            lang_label=tr(uid, "lang_label"),
            plan=user["plan_name"],
            used=user["requests_used"],
            limit=limit_txt,
            gid=user.get("group_id") or tr(uid, "not_set"),
        ),
        parse_mode="HTML",
        reply_markup=back_home_kb(uid),
    )
    await call.answer()


# -------- Create Key Interactive Flow (Bakong / ABA) --------
@dp.callback_query(F.data == "menu:create_key")
async def cb_create_key(call: CallbackQuery, state: FSMContext):
    await state.clear()
    uid = call.from_user.id
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            ColorButton(text="💳 Bakong KHQR", callback_data="ck:bakong", style="danger"),
            ColorButton(text="🏦 ABA PayWay", callback_data="ck:aba", style="primary"),
        ],
        [ColorButton(text=tr(uid, "btn_back"), callback_data="menu:home", style="danger")],
    ])
    await call.message.edit_text(tr(uid, "ck_title"), parse_mode="HTML", reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data == "ck:bakong")
async def cb_ck_bakong(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    await state.set_state(BotStates.waiting_bakong_id)
    await state.update_data(provider="bakong")
    await call.message.edit_text(tr(uid, "ck_bakong_prompt"), parse_mode="HTML", reply_markup=back_home_kb(uid))
    await call.answer()


@dp.callback_query(F.data == "ck:aba")
async def cb_ck_aba(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    await state.set_state(BotStates.waiting_aba_link)
    await state.update_data(provider="aba")
    await call.message.edit_text(tr(uid, "ck_aba_prompt"), parse_mode="HTML", reply_markup=back_home_kb(uid))
    await call.answer()


@dp.message(BotStates.waiting_bakong_id)
async def msg_bakong_id(message: Message, state: FSMContext):
    uid = message.from_user.id
    bid = (message.text or "").strip()
    if "@" not in bid or len(bid) < 5:
        return await message.answer(tr(uid, "ck_bakong_invalid"), parse_mode="HTML")
    await state.update_data(account_ref=bid)
    await state.set_state(BotStates.waiting_product_name)
    await message.answer(tr(uid, "ck_product_prompt"), parse_mode="HTML")


@dp.message(BotStates.waiting_aba_link)
async def msg_aba_link(message: Message, state: FSMContext):
    uid = message.from_user.id
    link = (message.text or "").strip()
    if not link.startswith("http"):
        return await message.answer(tr(uid, "ck_aba_invalid"), parse_mode="HTML")
    await state.update_data(account_ref=link)
    await state.set_state(BotStates.waiting_product_name)
    await message.answer(tr(uid, "ck_product_prompt"), parse_mode="HTML")


@dp.message(BotStates.waiting_product_name)
async def msg_product_name(message: Message, state: FSMContext):
    uid = message.from_user.id
    product = (message.text or "").strip()[:25]
    if not product:
        return await message.answer(tr(uid, "ck_product_invalid"))
    data = await state.get_data()
    provider = data.get("provider", "bakong")
    account_ref = data.get("account_ref", "")
    user = db.get_user(uid) or db.upsert_user(uid, message.from_user.username or "", message.from_user.first_name or "")
    existing = db.get_user_api_keys(uid)
    if len(existing) >= int(user.get("max_keys", 2)):
        await state.clear()
        return await message.answer(tr(uid, "ck_limit_reached"), reply_markup=main_menu_kb(uid))
    row = db.create_api_key(telegram_id=uid, provider=provider, product_name=product, account_ref=account_ref)
    await state.clear()
    await message.answer(
        tr(uid, "ck_success").format(
            provider=provider.upper(),
            product=row["product_name"],
            ref=row["account_ref"],
            key=row["api_key"],
            url=WEB_URL,
            prov_low=provider,
        ),
        parse_mode="HTML",
        reply_markup=main_menu_kb(uid),
    )


@dp.callback_query(F.data == "menu:my_keys")
async def cb_my_keys(call: CallbackQuery):
    uid = call.from_user.id
    keys = db.get_user_api_keys(uid)
    if not keys:
        txt = tr(uid, "my_keys_empty")
    else:
        lines = [tr(uid, "my_keys_title").format(count=len(keys))]
        for i, k in enumerate(keys[:10], 1):
            lines.append(
                f"{i}. <b>{k['product_name']}</b> ({k['provider'].upper()})\n"
                f"   <code>{k['api_key']}</code>"
            )
        txt = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ColorButton(text=tr(uid, "btn_create_key"), callback_data="menu:create_key", style="primary")],
        [ColorButton(text=tr(uid, "btn_back"), callback_data="menu:home", style="danger")],
    ])
    await call.message.edit_text(txt, parse_mode="HTML", reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data == "menu:plans")
async def cb_plans(call: CallbackQuery):
    uid = call.from_user.id
    prices = db.get_plan_prices()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ColorButton(text=tr(uid, "btn_buy_plan_web"), url=f"{WEB_URL}/#billing", style="success")],
        [ColorButton(text=tr(uid, "btn_back"), callback_data="menu:home", style="danger")],
    ])
    await call.message.edit_text(
        tr(uid, "plans_text").format(
            s=float(prices.get("Starter", {}).get("month", 1.0)),
            p=float(prices.get("Pro", {}).get("month", 2.5)),
            sc=float(prices.get("Scale", {}).get("month", 5.0)),
            u=float(prices.get("Unlimited", {}).get("month", 9.99)),
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer()


@dp.callback_query(F.data == "menu:setting")
async def cb_setting(call: CallbackQuery):
    uid = call.from_user.id
    user = db.get_user(uid) or {}
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ColorButton(text=tr(uid, "btn_setgroup"), callback_data="menu:setgroup", style="success")],
        [ColorButton(text=tr(uid, "btn_lang"), callback_data="menu:lang", style="primary")],
        [ColorButton(text=tr(uid, "btn_open_web"), url=WEB_URL, style="primary")],
        [ColorButton(text=tr(uid, "btn_back"), callback_data="menu:home", style="danger")],
    ])
    await call.message.edit_text(
        tr(uid, "setting_text").format(
            lang_label=tr(uid, "lang_label"),
            gid=user.get("group_id") or tr(uid, "not_set"),
            url=WEB_URL,
        ),
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer()


@dp.callback_query(F.data == "menu:setgroup")
async def cb_setgroup(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    user = db.get_user(uid) or {}
    await state.set_state(BotStates.waiting_group_id)
    await call.message.edit_text(
        tr(uid, "setgroup_prompt").format(current=user.get("group_id") or tr(uid, "not_set")),
        parse_mode="HTML",
        reply_markup=back_home_kb(uid),
    )
    await call.answer()


# -------- ADMIN PANEL --------
@dp.callback_query(F.data == "admin:home")
async def cb_admin_home(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("Admin only!", show_alert=True)
    await state.clear()
    await call.message.edit_text("⚙️ <b>ADMIN PANEL — VBZz PAY</b>", parse_mode="HTML", reply_markup=admin_menu_kb(uid))
    await call.answer()


@dp.callback_query(F.data == "admin:stats")
async def cb_admin_stats(call: CallbackQuery):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    s = db.get_stats()
    await call.message.edit_text(
        f"📊 <b>Stats</b>\n"
        f"• Users: <b>{s['total_users']}</b>\n"
        f"• Banned: <b>{s['banned_users']}</b>\n"
        f"• API Keys: <b>{s['total_keys']}</b>\n"
        f"• QR/Orders: <b>{s['total_payments']}</b>\n"
        f"• Paid: <b>{s['paid_payments']}</b>\n"
        f"• Volume (USD): <b>${s['paid_volume_usd']:.2f}</b>",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(uid),
    )
    await call.answer()


@dp.callback_query(F.data == "admin:users")
async def cb_admin_users(call: CallbackQuery):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    users = db.get_all_users()
    lines = [f"👥 <b>All Users ({len(users)})</b>\n"]
    for u in users[:40]:
        badge = "🚫" if u["is_banned"] else "✅"
        lines.append(f"{badge} <code>{u['telegram_id']}</code> | {u['first_name']} (@{u['username'] or '-'}) | {u['plan_name']} | {u.get('lang','km').upper()}")
    await call.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=admin_menu_kb(uid))
    await call.answer()


@dp.callback_query(F.data == "admin:broadcast")
async def cb_admin_broadcast(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_broadcast)
    await call.message.edit_text(
        "📢 Send broadcast message (Text / Photo / Video / Voice / File / GIF / Sticker):",
        reply_markup=admin_menu_kb(uid),
    )
    await call.answer()


@dp.message(BotStates.waiting_broadcast)
async def handle_admin_broadcast(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid):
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
        f"✅ Broadcast done! Sent: <b>{sent}</b> | Failed: <b>{failed}</b>",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(uid),
    )


@dp.callback_query(F.data == "admin:ban")
async def cb_admin_ban(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_ban_id)
    await call.message.edit_text("🚫 Send Telegram ID to Ban:", reply_markup=admin_menu_kb(uid))
    await call.answer()


@dp.message(BotStates.waiting_ban_id)
async def handle_ban(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        return await message.answer("⚠️ Send a numeric Telegram ID!")
    ok = db.set_user_banned(int(txt), True)
    await state.clear()
    await message.answer("🚫 User banned!" if ok else "⚠️ ID not found.", reply_markup=admin_menu_kb(uid))


@dp.callback_query(F.data == "admin:unban")
async def cb_admin_unban(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_unban_id)
    await call.message.edit_text("✅ Send Telegram ID to Unban:", reply_markup=admin_menu_kb(uid))
    await call.answer()


@dp.message(BotStates.waiting_unban_id)
async def handle_unban(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        return await message.answer("⚠️ Send a numeric Telegram ID!")
    ok = db.set_user_banned(int(txt), False)
    await state.clear()
    await message.answer("✅ User unbanned!" if ok else "⚠️ ID not found.", reply_markup=admin_menu_kb(uid))


# -------- ADMIN FEATURES: Avatar, Theme, Maintenance, Delete Plan, Edit Price --------
@dp.callback_query(F.data == "admin:avatar")
async def cb_admin_avatar(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    await state.set_state(BotStates.waiting_avatar)
    await call.message.edit_text(
        "🖼️ <b>Change Website Avatar</b>\n\nSend a <b>Photo</b> or an image URL (<code>https://...</code>):",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(uid),
    )
    await call.answer()


@dp.message(BotStates.waiting_avatar)
async def handle_admin_avatar(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid):
        return
    avatar_url = ""
    if message.photo:
        import base64
        from io import BytesIO
        photo = message.photo[-1]
        buf = BytesIO()
        await message.bot.download(photo, destination=buf)
        b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
        avatar_url = f"data:image/jpeg;base64,{b64}"
    elif message.text and message.text.strip().startswith("http"):
        avatar_url = message.text.strip()
    else:
        return await message.answer("⚠️ Send a Photo or https://... URL!")
    db.set_setting("site_avatar", avatar_url)
    await state.clear()
    await message.answer("✅ Website avatar updated! Refresh the site to see it.", reply_markup=admin_menu_kb(uid))


@dp.callback_query(F.data == "admin:theme")
async def cb_admin_theme(call: CallbackQuery):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    cur = db.get_setting("site_theme", "green")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            ColorButton(text="🟢 Green-Black", callback_data="settheme:green", style="success"),
            ColorButton(text="🔵 Blue-Black", callback_data="settheme:blue", style="primary"),
        ],
        [
            ColorButton(text="🔴 Red-Black", callback_data="settheme:red", style="danger"),
            ColorButton(text="🟣 Purple-Black", callback_data="settheme:purple", style="primary"),
        ],
        [
            ColorButton(text="🟠 Orange-Black", callback_data="settheme:orange", style="danger"),
            ColorButton(text="🟡 Gold-Black", callback_data="settheme:gold", style="success"),
        ],
        [ColorButton(text=tr(uid, "btn_back_admin"), callback_data="admin:home", style="danger")],
    ])
    await call.message.edit_text(
        f"🎨 <b>Website Theme</b>\nCurrent: <b>{cur.upper()}</b>\n\nChoose a color:",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer()


@dp.callback_query(F.data.startswith("settheme:"))
async def cb_set_theme(call: CallbackQuery):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    theme = call.data.split(":", 1)[1]
    db.set_setting("site_theme", theme)
    await call.message.edit_text(
        f"✅ Website theme updated to <b>{theme.upper()}</b>! Refresh the website.",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(uid),
    )
    await call.answer()


@dp.callback_query(F.data == "admin:toggle_maint")
async def cb_toggle_maint(call: CallbackQuery):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    cur = db.get_setting("maintenance_mode", "0") == "1"
    new_val = "0" if cur else "1"
    db.set_setting("maintenance_mode", new_val)
    msg = db.get_setting("maintenance_message", db.DEFAULT_MAINTENANCE_MSG)
    if new_val == "1":
        txt = f"🚨 <b>Maintenance ON</b>\n\nMessage shown on site &amp; bot:\n{msg}"
    else:
        txt = "✅ <b>Website and Bot reopened normally!</b>"
    await call.message.edit_text(txt, parse_mode="HTML", reply_markup=admin_menu_kb(uid))
    await call.answer()


@dp.callback_query(F.data == "admin:del_plan")
async def cb_admin_del_plan(call: CallbackQuery):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    users = db.get_all_users()
    rows = []
    for u in users[:20]:
        rows.append([ColorButton(
            text=f"🗑️ {u['first_name']} ({u['telegram_id']}) · {u['plan_name']}",
            callback_data=f"delplan:{u['telegram_id']}",
            style="danger",
        )])
    rows.append([ColorButton(text=tr(uid, "btn_back_admin"), callback_data="admin:home", style="primary")])
    await call.message.edit_text(
        "🗑️ <b>Select a user to delete/reset plan to Free:</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("delplan:"))
async def cb_confirm_del_plan(call: CallbackQuery):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    tid = int(call.data.split(":", 1)[1])
    ok = db.reset_user_plan(tid)
    await call.message.edit_text(
        f"✅ Reset plan for ID <code>{tid}</code> to Free!" if ok else "⚠️ User not found.",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(uid),
    )
    await call.answer()


@dp.callback_query(F.data == "admin:edit_price")
async def cb_admin_edit_price(call: CallbackQuery):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    prices = db.get_plan_prices()
    rows = []
    for pname, info in prices.items():
        rows.append([ColorButton(
            text=f"💲 {pname} — ${float(info['month']):.2f}/mo",
            callback_data=f"eprice:{pname}",
            style="primary",
        )])
    rows.append([ColorButton(text=tr(uid, "btn_back_admin"), callback_data="admin:home", style="danger")])
    await call.message.edit_text(
        "💲 <b>Select a plan to edit its monthly price:</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("eprice:"))
async def cb_pick_plan_price(call: CallbackQuery, state: FSMContext):
    uid = call.from_user.id
    if not is_admin(uid):
        return await call.answer("No permission", show_alert=True)
    pname = call.data.split(":", 1)[1]
    await state.set_state(BotStates.waiting_plan_price)
    await state.update_data(edit_plan_name=pname)
    await call.message.edit_text(
        f"💲 Edit price for <b>{pname}</b>\nSend new monthly price in USD (e.g. <code>1.99</code> or <code>5</code>):",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(uid),
    )
    await call.answer()


@dp.message(BotStates.waiting_plan_price)
async def handle_new_plan_price(message: Message, state: FSMContext):
    uid = message.from_user.id
    if not is_admin(uid):
        return
    try:
        price = float((message.text or "").strip().replace("$", ""))
        if price < 0.01 or price > 10000:
            raise ValueError()
    except Exception:
        return await message.answer("⚠️ Send a numeric USD price like <code>2.50</code>", parse_mode="HTML")
    data = await state.get_data()
    pname = data.get("edit_plan_name", "Starter")
    db.set_plan_price(pname, price)
    await state.clear()
    await message.answer(
        f"✅ Updated <b>{pname}</b> to <b>${price:.2f}/mo</b>! Website updates immediately.",
        parse_mode="HTML",
        reply_markup=admin_menu_kb(uid),
    )


async def main():
    if not bot:
        raise RuntimeError("Please set BOT_TOKEN first!")
    await setup_commands(bot)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
