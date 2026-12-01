"""Запити до Threads API: GET /keyword_search."""
import logging
import time

import httpx

log = logging.getLogger("client")

FIELDS = "id,text,media_type,permalink,timestamp,username"


class ThreadsError(Exception):
    def __init__(self, message: str, fatal: bool = False):
        super().__init__(message)
        self.fatal = fatal  # True = продовжувати немає сенсу (поганий токен тощо)


def keyword_search(token: str, base_url: str, query: str,
                   search_type: str = "RECENT", limit: int = 25,
                   retries: int = 3) -> list[dict]:
    url = f"{base_url}/keyword_search"
    params = {
        "q": query,
        "search_type": search_type,
        "fields": FIELDS,
        "limit": limit,
        "access_token": token,
    }

    for attempt in range(1, retries + 1):
        try:
            resp = httpx.get(url, params=params, timeout=30)
        except httpx.HTTPError as e:
            # Не друкуємо сам текст помилки, щоб токен не потрапив у лог
            log.warning("Мережева помилка (%s), спроба %d/%d",
                        type(e).__name__, attempt, retries)
            time.sleep(2 * attempt)
            continue

        if resp.status_code == 200:
            return resp.json().get("data", [])

        # Тимчасові помилки та ліміти: чекаємо і пробуємо ще раз
        if resp.status_code in (429, 500, 502, 503, 504):
            wait = 5 * attempt
            log.warning("Код %d, чекаю %d с, спроба %d/%d",
                        resp.status_code, wait, attempt, retries)
            time.sleep(wait)
            continue

        # Поганий або прострочений токен, немає дозволу
        fatal = resp.status_code in (401, 403) or '"code":190' in resp.text.replace(" ", "")
        raise ThreadsError(f"Помилка API {resp.status_code}: {resp.text[:300]}", fatal=fatal)

    raise ThreadsError(f"Не вдалось виконати запит '{query}' після {retries} спроб")