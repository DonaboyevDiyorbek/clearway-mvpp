#!/data/data/com.termux/files/usr/bin/bash
set -e
cd "$(dirname "$0")/../backend"
python -m pip install -r requirements.txt
if [ ! -f .env ]; then cp .env.example .env; fi
echo "API va botni alohida Termux sessiyalarida ishga tushiring:"
echo "API: uvicorn app.main:app --host 0.0.0.0 --port 8000"
echo "BOT: python -m app.bot"
