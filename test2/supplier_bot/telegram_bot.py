import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from supplier_bot.agent import format_agent_answer, run_supplier_agent
from supplier_bot.config import API_URL
from supplier_bot.export import export_results_csv
from supplier_bot.formatters import format_results, split_message
from supplier_bot.models import SearchRequest
from supplier_bot.search import parse_request_text, search_suppliers


def api_request(token: str, method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or {}
    data = urllib.parse.urlencode({
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in payload.items()
    }).encode("utf-8")

    request = urllib.request.Request(API_URL.format(token=token, method=method), data=data)
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.loads(response.read().decode("utf-8"))


def send_message(token: str, chat_id: int, text: str, reply_markup: dict[str, Any] | None = None) -> None:
    chunks = split_message(text)
    for index, chunk in enumerate(chunks):
        payload: dict[str, Any] = {"chat_id": chat_id, "text": chunk}
        if reply_markup and index == 0:
            payload["reply_markup"] = reply_markup
        api_request(token, "sendMessage", payload)


def send_document(token: str, chat_id: int, file_path: Path, caption: str = "") -> None:
    boundary = "----SupplierFinderBoundary"
    fields = {"chat_id": str(chat_id), "caption": caption}

    body = bytearray()
    for name, value in fields.items():
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        body.extend(str(value).encode("utf-8"))
        body.extend(b"\r\n")

    body.extend(f"--{boundary}\r\n".encode())
    body.extend(f'Content-Disposition: form-data; name="document"; filename="{file_path.name}"\r\n'.encode())
    body.extend(b"Content-Type: text/csv\r\n\r\n")
    body.extend(file_path.read_bytes())
    body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode())

    request = urllib.request.Request(
        API_URL.format(token=token, method="sendDocument"),
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        json.loads(response.read().decode("utf-8"))


def start_text() -> str:
    return (
        "Привет! Я бот для поиска и сравнения food-поставщиков.\n\n"
        "Что я умею:\n"
        "- искать поставщиков по категории и региону;\n"
        "- сравнивать MOQ, цены, документы и доставку;\n"
        "- давать структурированную рекомендацию через RAG + AI-agent;\n"
        "- выгружать результаты в CSV для Excel / Google Sheets.\n\n"
        "Команды:\n"
        "/search категория; регион\n"
        "Точный поиск по базе. Подходит, если вы уже знаете категорию товара.\n"
        "Пример: /search молочные продукты; екатеринбург\n\n"
        "/ask свободный запрос\n"
        "Умный поиск: RAG находит релевантных поставщиков, AI-agent структурирует ответ.\n"
        "Пример: /ask нужна молочная продукция в Екатеринбурге с документами\n\n"
        "/export категория; регион\n"
        "Выгружает найденных поставщиков в CSV-файл для Excel или Google Sheets.\n"
        "Пример: /export упаковка; Москва\n\n"
        "/help\n"
        "Показывает краткую справку.\n\n"
        "Формат для /search и /export:\n"
        "категория; город или регион\n\n"
        "Попробуйте кнопки ниже или отправьте свой запрос."
    )


def help_text() -> str:
    return (
        "Команды:\n"
        "/start — описание сервиса\n"
        "/search категория; регион — поиск поставщиков\n"
        "/ask свободный запрос — RAG по базе поставщиков и краткая рекомендация\n"
        "/export категория; регион — CSV-выгрузка для Excel/Google Sheets\n"
        "/help — помощь\n\n"
        "RAG ищет по описанию карточек: категории, региону, MOQ, цене, документам, доставке и заметкам."
    )




def is_greeting_or_help_message(text: str) -> bool:
    normalized = text.lower().replace("ё", "е")
    greeting_words = ["привет", "здравствуй", "здравствуйте", "что ты умеешь", "что умеешь", "помощь", "help"]
    return any(word in normalized for word in greeting_words)

def demo_keyboard() -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [{"text": "Упаковка / Москва", "callback_data": "s:pack_msk"}],
            [{"text": "AI-подбор молочки", "callback_data": "a:milk_ekb"}],
            [{"text": "CSV ингредиенты", "callback_data": "e:ing_sib"}],
        ]
    }


def handle_search(token: str, chat_id: int, request: SearchRequest) -> None:
    results = search_suppliers(request)
    send_message(token, chat_id, format_results(results, request))


def handle_ask(token: str, chat_id: int, query: str) -> None:
    try:
        state = run_supplier_agent(query)
        send_message(token, chat_id, format_agent_answer(state))
    except RuntimeError as error:
        send_message(token, chat_id, f"AI-агент недоступен: {error}")


def handle_export(token: str, chat_id: int, request: SearchRequest) -> None:
    results = search_suppliers(request)
    if not results:
        send_message(token, chat_id, "Нет данных для экспорта. Попробуйте другой запрос.")
        return

    file_path = export_results_csv(results, request)
    caption = f"CSV-сравнение поставщиков: {request.label}. Файл открывается в Excel и импортируется в Google Sheets."
    send_document(token, chat_id, file_path, caption)


def handle_update(token: str, update: dict[str, Any]) -> None:
    if "callback_query" in update:
        callback = update["callback_query"]
        chat_id = callback["message"]["chat"]["id"]
        data = callback.get("data", "")
        api_request(token, "answerCallbackQuery", {"callback_query_id": callback["id"]})

        quick_actions = {
            "s:pack_msk": ("search", "упаковка", "Москва"),
            "a:milk_ekb": ("ask", "нужна молочная продукция в Екатеринбурге с документами", ""),
            "e:ing_sib": ("export", "ингредиенты", "Сибирь"),
        }
        if data in quick_actions:
            action, first, second = quick_actions[data]
            if action == "ask":
                handle_ask(token, chat_id, first)
            elif action == "export":
                handle_export(token, chat_id, SearchRequest(category=first, region=second))
            else:
                handle_search(token, chat_id, SearchRequest(category=first, region=second))
        elif data.startswith("search|") or data.startswith("export|"):
            action, category, region = data.split("|", 2)
            request = SearchRequest(category=category, region=region)
            if action == "export":
                handle_export(token, chat_id, request)
            else:
                handle_search(token, chat_id, request)
        elif data.startswith("ask|"):
            handle_ask(token, chat_id, data.split("|", 1)[1])
        return

    message = update.get("message")
    if not message or "text" not in message:
        return

    chat_id = message["chat"]["id"]
    text = message["text"].strip()

    if text.startswith("/start"):
        send_message(token, chat_id, start_text(), demo_keyboard())
    elif text.startswith("/help"):
        send_message(token, chat_id, help_text())
    elif text.startswith("/ask"):
        query = text[len("/ask"):].strip()
        if not query:
            send_message(token, chat_id, "Напишите свободный запрос. Пример: /ask нужна упаковка для кофейни в Москве")
            return
        handle_ask(token, chat_id, query)
    elif text.startswith("/export"):
        request = parse_request_text(text, "/export")
        if request is None:
            send_message(token, chat_id, "Укажи категорию и регион. Пример: /export упаковка; Москва")
            return
        handle_export(token, chat_id, request)
    elif text.startswith("/search"):
        request = parse_request_text(text, "/search")
        if request is None:
            send_message(token, chat_id, "Укажи категорию и регион. Пример: /search упаковка; Москва")
            return
        handle_search(token, chat_id, request)
    else:
        if is_greeting_or_help_message(text):
            send_message(token, chat_id, start_text(), demo_keyboard())
            return
        handle_ask(token, chat_id, text)


def run_bot() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit(
            "Не найден TELEGRAM_BOT_TOKEN. Установите переменную окружения или запустите demo-режим:\n"
            "python app.py demo упаковка Москва\n"
            "python app.py rag нужна упаковка для кофейни в Москве\n"
            "python app.py ask нужна упаковка для кофейни в Москве"
        )

    print("Supplier Finder Bot started. Press Ctrl+C to stop.")
    offset = 0
    while True:
        try:
            response = api_request(token, "getUpdates", {"offset": offset, "timeout": 30})
            for update in response.get("result", []):
                offset = update["update_id"] + 1
                handle_update(token, update)
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="ignore")
            print(f"Telegram API error: {error.code} {body}. Retry in 3 seconds.")
            time.sleep(3)
        except urllib.error.URLError as error:
            print(f"Network error: {error}. Retry in 3 seconds.")
            time.sleep(3)
        except KeyboardInterrupt:
            print("Bot stopped.")
            return






