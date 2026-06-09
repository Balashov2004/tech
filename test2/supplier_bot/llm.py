import json
import os
import urllib.error
import urllib.request

OPENROUTER_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_OPENROUTER_MODEL = "openrouter/free"


def is_llm_enabled() -> bool:
    return bool(os.getenv("OPENROUTER_API_KEY"))


def generate_text(prompt: str) -> str:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set")

    selected_model = os.getenv("OPENROUTER_MODEL", DEFAULT_OPENROUTER_MODEL)
    payload = {
        "model": selected_model,
        "messages": [
            {
                "role": "system",
                "content": "Ты помощник закупщика food-поставщиков. Отвечай строго по контексту и возвращай структурированный JSON.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 1200,
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL", "http://localhost"),
        "X-Title": os.getenv("OPENROUTER_APP_NAME", "Supplier Finder Bot"),
    }

    request = urllib.request.Request(
        OPENROUTER_ENDPOINT,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"OpenRouter API error: {error.code} {body}") from error

    choices = data.get("choices", [])
    if not choices:
        return "LLM не вернула ответ. Показываю найденных поставщиков без генерации."
    return choices[0].get("message", {}).get("content", "").strip()


def build_structured_output_prompt(user_query: str, context: str) -> str:
    return f"""
Ты AI-агент для подбора food-поставщиков.
Верни результат строго в JSON без markdown.

Схема:
{{
  "query": "исходный запрос пользователя",
  "summary": "короткий вывод по подборке",
  "best_supplier": "имя поставщика, с которым лучше связаться первым",
  "suppliers": [
    {{
      "name": "имя поставщика",
      "contacts": "телефон или email",
      "website": "сайт",
      "city": "город",
      "work_region": "регион работы",
      "price": "ориентировочная цена",
      "min_order": "минимальный заказ",
      "certificates": "документы/сертификаты",
      "delivery": "условия доставки",
      "reason": "почему подходит"
    }}
  ],
  "next_steps": ["что уточнить перед заказом"]
}}

Правила:
- используй только контекст;
- не выдумывай контакты, цены и сайты;
- suppliers: 3-5 элементов;
- если данные синтетические, отметь это в summary.

Запрос пользователя:
{user_query}

Контекст:
{context}
""".strip()

