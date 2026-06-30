from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, Message


def extract_item(message: Message) -> dict | None:
    if message.photo:
        return {"kind": "photo", "file_id": message.photo[-1].file_id,
                "text": (message.caption or "").strip()}
    if message.video:
        return {"kind": "video", "file_id": message.video.file_id,
                "text": (message.caption or "").strip()}
    if message.document:
        return {"kind": "document", "file_id": message.document.file_id,
                "text": (message.caption or "").strip()}
    if message.text:
        return {"kind": "text", "file_id": "", "text": message.text.strip()}
    return None


def item_label(item: dict) -> str:
    return {
        "photo": "🖼 фото",
        "video": "🎬 видео",
        "document": "📎 файл",
        "text": "📝 текст",
    }.get(item.get("kind"), "вложение")


async def send_item(bot: Bot, chat_id: int, item: dict,
                    reply_markup: InlineKeyboardMarkup | None = None) -> None:
    kind = item.get("kind")
    text = (item.get("text") or "").strip()
    fid = item.get("file_id") or ""
    if kind == "photo":
        await bot.send_photo(chat_id, fid, caption=text or None, reply_markup=reply_markup)
    elif kind == "video":
        await bot.send_video(chat_id, fid, caption=text or None, reply_markup=reply_markup)
    elif kind == "document":
        await bot.send_document(chat_id, fid, caption=text or None, reply_markup=reply_markup)
    elif text:
        await bot.send_message(chat_id, text, reply_markup=reply_markup)


async def send_items(bot: Bot, chat_id: int, items: list[dict],
                     reply_markup: InlineKeyboardMarkup | None = None) -> None:
    """Отправляет элементы; reply_markup (если задан) цепляется к последнему сообщению."""
    last = len(items) - 1
    for i, item in enumerate(items):
        await send_item(bot, chat_id, item,
                        reply_markup=reply_markup if i == last else None)
