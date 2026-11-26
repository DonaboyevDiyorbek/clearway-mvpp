from aiogram import Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message, KeyboardButton, ReplyKeyboardMarkup, WebAppInfo
from .config import WEBAPP_URL


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher()

    @dp.message(CommandStart())
    async def start(message: Message):
        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(
                text="🚨 CLEARWAYni ochish",
                web_app=WebAppInfo(url=WEBAPP_URL)
            )]],
            resize_keyboard=True
        )
        await message.answer(
            "CLEARWAY platformasiga xush kelibsiz.\\n\\n"
            "Bu ilova YPX inspektori o‘rnini bosmaydi. Jarohat yoki og‘ir holatda "
            "darhol YPX va tez yordam chaqiring.",
            reply_markup=kb
        )

    return dp
