@echo off
chcp 65001 >nul
title Podpiski (бот продажи подписок)
cd /d "D:\Desktop\Proects\Podpiski"
set PYTHONIOENCODING=utf-8
echo Запуск Podpiski... Не закрывайте это окно, пока бот должен работать.
"D:\Desktop\Proects\FullClearBot\.venv\Scripts\python.exe" bot.py
echo.
echo Бот остановлен. Если это ошибка - текст выше. Нажмите любую клавишу.
pause >nul
