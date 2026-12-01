"""Збір постів через браузер (Playwright)."""
import logging
import random
import re
import time
from contextlib import contextmanager
from urllib.parse import quote

from playwright.sync_api import sync_playwright

from src.utils import BASE_DIR, resolve_path

log = logging.getLogger("search")

PROFILE_DIR = BASE_DIR / "browser_profile"

# JS, який виконується на сторінці: знаходить пости за посиланнями виду /@user/post/CODE
JS_EXTRACT = r"""
() => {
  const re = /^\/@([^\/]+)\/post\/([^\/?#]+)/;
  const out = [];
  const seen = new Set();
  document.querySelectorAll('a[href*="/post/"]').forEach(a => {
    const m = a.pathname.match(re);
    if (!m || !a.querySelector('time')) return;
    const code = m[2];
    if (seen.has(code)) return;
    seen.add(code);

    // піднімаємось по DOM, поки блок містить лише один пост
    let node = a, best = a;
    while (node.parentElement && node.parentElement !== document.body) {
      const p = node.parentElement;
      const codes = new Set();
      p.querySelectorAll('a[href*="/post/"]').forEach(x => {
        const mm = x.pathname.match(re);
        if (mm) codes.add(mm[2]);
      });
      if (codes.size > 1) break;
      best = p;
      node = p;
    }
    out.push({
      username: m[1],
      code: code,
      path: a.pathname,
      datetime: a.querySelector('time').getAttribute('datetime') || '',
      text: best.innerText || ''
    });
  });
  return out;
}
"""

SKIP_LINES = {"translate", "more", "verified", "reply", "repost", "share", "like",
              "перекласти", "ще", "відповісти", "/"}

TIME_RE = re.compile(r"\d+\s*(s|m|h|d|w|с|хв|ч|год|д|дн|тиж|нед|мин|min)\.?")


def _clean_text(raw: str, username: str) -> str:
    lines = [l.strip() for l in raw.splitlines() if l.strip()]

    # Якщо на початку є рядок часу ("1 дн."), усе перед ним це назва теми, її прибираємо
    for i, line in enumerate(lines[:4]):
        if TIME_RE.fullmatch(line.lower()):
            if all(len(x) < 40 for x in lines[:i]):
                lines = lines[i + 1:]
            break

    out = []
    for line in lines:
        low = line.lower()
        if low == username.lower() or low in SKIP_LINES:
            continue
        if re.fullmatch(r"[\d.,KkMmКк]+", line):       # лічильники лайків
            continue
        if out and out[-1].lower() == low:              # повтор рядка підряд
            continue
        out.append(line)
    return "\n".join(out)

def _clean_text(raw: str, username: str) -> str:
    out = []
    for line in raw.splitlines():
        line = line.strip()
        low = line.lower()
        if not line or low == username.lower() or low in SKIP_LINES:
            continue
        if re.fullmatch(r"[\d.,KkMmКк]+", line):                       # лічильники лайків
            continue
        if re.fullmatch(r"\d+\s?(s|m|h|d|w|с|хв|год|д|тиж)\.?", low):  # "5h", "2 год"
            continue
        out.append(line)
    return "\n".join(out)


def _normalize(item: dict, keyword: str) -> dict:
    username = item["username"]
    return {
        "id": item["code"],
        "date": item["datetime"][:16].replace("T", " "),
        "username": username,
        "profile_url": f"https://www.threads.com/@{username}",
        "post_url": f"https://www.threads.com{item['path']}",
        "text": _clean_text(item["text"], username),
        "keyword": keyword,
    }


def _pause(low: float, high: float) -> None:
    time.sleep(random.uniform(low, high))


def ensure_logged_in(page) -> None:
    url = page.url.lower()
    blocked = ("login", "challenge", "checkpoint", "consent", "two_factor")
    if any(part in url for part in blocked):
        raise SystemExit("Сесія втрачена або Threads просить підтвердження. Запустіть: python login.py")
    try:
        if page.locator('input[name="username"]').count() > 0:
            raise SystemExit("Сесія втрачена. Запустіть знову: python login.py")
    except SystemExit:
        raise
    except Exception:
        return


def read_posts(page) -> list[dict]:
    items = page.evaluate(JS_EXTRACT)
    return [_normalize(item, "") for item in items]


@contextmanager
def browser(config: dict):
    cfg = config["browser"]
    if not PROFILE_DIR.exists():
        raise SystemExit("Спочатку виконайте вхід: python login.py")
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            headless=cfg["headless"],
            viewport={"width": 1280, "height": 900},
        )
        page = context.pages[0] if context.pages else context.new_page()
        try:
            yield page
        finally:
            context.close()


def search_on_page(page, config: dict) -> list[dict]:
    cfg = config["browser"]
    found: dict[str, dict] = {}

    for index, keyword in enumerate(config["keywords"], start=1):
        log.info("Шукаю (%d/%d): %s", index, len(config["keywords"]), keyword)
        url = (f"https://www.threads.com/search?q={quote(keyword)}"
               f"&serp_type=default&filter=recent")
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(4000)
        except Exception as e:
            log.error("Не вдалось відкрити сторінку: %s", type(e).__name__)
            continue

        ensure_logged_in(page)

        count_before = len(found)
        for _ in range(cfg["max_scrolls"]):
            try:
                items = page.evaluate(JS_EXTRACT)
            except Exception as e:
                log.error("Помилка читання сторінки: %s", type(e).__name__)
                break
            for item in items:
                post = _normalize(item, keyword)
                if post["id"] not in found and post["text"].strip():
                    found[post["id"]] = post
            page.mouse.wheel(0, 2500)
            _pause(cfg["pause_min"], cfg["pause_max"])

        added = len(found) - count_before
        log.info("Нових постів за словом: %d", added)

        if added == 0:
            shot = resolve_path(f"logs/debug_{index}.png")
            page.screenshot(path=str(shot))
            log.warning("Нічого не знайдено. Скриншот для діагностики: %s", shot)

        if index < len(config["keywords"]):
            _pause(cfg["pause_between_keywords_min"], cfg["pause_between_keywords_max"])

    return list(found.values())


def run_search(config: dict, page=None) -> list[dict]:
    if page is not None:
        return search_on_page(page, config)
    with browser(config) as owned:
        return search_on_page(owned, config)