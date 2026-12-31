import re
from urllib.parse import quote
import httpx
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="TG Intelligence", version="1.0.0")
app.mount("/static", StaticFiles(directory="static"), name="static")

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{5,32}$")

@app.get("/")
async def home():
    return FileResponse("static/index.html")

@app.get("/api/lookup/{username}")
async def lookup(username: str):
    username = username.strip().lstrip("@")
    if not USERNAME_RE.fullmatch(username):
        raise HTTPException(400, "Введите корректный username (5–32 символа: латиница, цифры, _).")

    url = f"https://t.me/{quote(username)}"
    headers = {"User-Agent": "Mozilla/5.0 (compatible; TGIntelligence/1.0)"}
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=12) as client:
            response = await client.get(url, headers=headers)
    except httpx.HTTPError:
        raise HTTPException(502, "Не удалось связаться с публичной страницей Telegram.")

    if response.status_code == 404 or "tgme_page_extra" not in response.text and response.status_code >= 400:
        raise HTTPException(404, "Публичная страница не найдена или недоступна.")

    soup = BeautifulSoup(response.text, "html.parser")
    def meta(prop):
        tag = soup.find("meta", property=prop) or soup.find("meta", attrs={"name": prop})
        return tag.get("content", "").strip() if tag else ""

    title = meta("og:title")
    description = meta("og:description")
    image = meta("og:image")
    canonical = soup.find("link", rel="canonical")
    page_url = canonical.get("href") if canonical and canonical.get("href") else url

    # Telegram may return a generic landing page; report only what is actually present.
    generic = not title and not description and not image
    return {
        "username": "@" + username,
        "url": page_url,
        "page_reachable": response.status_code < 400,
        "title": title or None,
        "description": description or None,
        "public_image_url": image or None,
        "note": (
            "Telegram не предоставил публичные метаданные для этой страницы."
            if generic else
            "Показаны только метаданные, опубликованные на общедоступной странице Telegram."
        ),
        "limitations": [
            "Это не раскрывает скрытые поля профиля, номер телефона, IP-адрес или приватные сообщения.",
            "Отсутствие данных не доказывает, что аккаунт не существует.",
            "Telegram может ограничивать или менять доступность публичных метаданных."
        ]
    }