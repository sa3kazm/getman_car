"""Один коментар через вже відкриту сесію Playwright.

Покращена версія: більш стійкі селектори + Ctrl+Enter + краще підтвердження.
"""
import logging
import re

from src.search import ensure_logged_in, read_posts
from src.utils import resolve_path

log = logging.getLogger("publisher")

REPLY_LABELS = ("Reply", "Відповісти", "Ответить")
SEND_LABELS = ("Post", "Опублікувати", "Опубликовать", "Reply", "Відповісти", "Ответить")


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def _screenshot(page, name: str) -> None:
    try:
        page.screenshot(path=str(resolve_path(f"logs/{name}")))
    except Exception:
        log.warning("Не вдалось зберегти скріншот %s", name)


def _open_composer(page):
    # Вже відкритий діалог
    dialog = page.locator('[role="dialog"] [role="textbox"], [role="dialog"] [contenteditable="true"]')
    if dialog.count() > 0:
        return dialog.last

    # Звичайне поле
    box = page.locator('[role="textbox"], [contenteditable="true"]')
    if box.count() > 0:
        return box.last

    # Клікаємо Reply
    for label in REPLY_LABELS:
        icon = page.locator(f'[aria-label="{label}"]').first
        if icon.count() > 0:
            icon.click()
            page.wait_for_timeout(1200)
            break

    dialog = page.locator('[role="dialog"] [role="textbox"], [role="dialog"] [contenteditable="true"]')
    if dialog.count() > 0:
        return dialog.last

    box = page.locator('[contenteditable="true"]')
    if box.count() > 0:
        return box.last

    return None


def _click_send(page, box) -> bool:
    """Спочатку Ctrl+Enter, потім пошук кнопки кількома способами."""
    # 1. Ctrl+Enter — найнадійніший спосіб
    try:
        box.click()
        page.keyboard.press("Control+Enter")
        page.wait_for_timeout(1200)
        try:
            if not box.inner_text().strip():
                return True
        except Exception:
            pass
    except Exception:
        pass

    # 2. Пошук кнопки
    dialog = page.locator('[role="dialog"]')
    scope = dialog.last if dialog.count() > 0 else page

    candidates = [
        scope.get_by_role("button", name=re.compile(r"Post|Опублікувати|Опубликовать|Reply|Відповісти|Ответить", re.I)),
        scope.locator('button[type="submit"]'),
        scope.locator('[data-testid*="post"], [data-testid*="reply"]'),
        scope.locator('div[role="button"]:has-text("Post"), div[role="button"]:has-text("Опублікувати")'),
        scope.locator('[role="dialog"] button:not([disabled])').last,
    ]

    for candidate in candidates:
        try:
            if candidate.count() == 0:
                continue
            target = candidate.last
            if target.is_disabled():
                continue
            target.click(timeout=2500)
            return True
        except Exception:
            continue

    return False


def _match_new(page, before_ids: set[str], text: str) -> dict | None:
    needle = _norm(text)[:40]
    for post in read_posts(page):
        if post["id"] in before_ids:
            continue
        if needle and needle in _norm(post["text"]):
            return post
    return None


def publish_reply(page, target_url: str, text: str) -> dict:
    """Повертає успіх лише після виявлення нового коментаря на сторінці."""
    try:
        page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2800)
        ensure_logged_in(page)

        before_ids = {post["id"] for post in read_posts(page)}

        box = _open_composer(page)
        if box is None:
            _screenshot(page, "publish_no_composer.png")
            return {"ok": False, "url": "", "id": "", "error": "не знайдено поле відповіді"}

        box.click()
        page.keyboard.press("Control+A")
        page.keyboard.press("Backspace")
        box.press_sequentially(text, delay=15)
        page.wait_for_timeout(600)

        if not _click_send(page, box):
            _screenshot(page, "publish_no_button.png")
            return {"ok": False, "url": "", "id": "", "error": "не знайдено кнопку публікації"}

        page.wait_for_timeout(4000)

        found = _match_new(page, before_ids, text)
        if found:
            return {"ok": True, "url": found["post_url"], "id": found["id"], "error": ""}

        # Додаткова перевірка — чи поле очистилося
        try:
            left = box.inner_text().strip()
            if left and _norm(text)[:30] in _norm(left):
                _screenshot(page, "publish_still_in_box.png")
                return {"ok": False, "url": "", "id": "", "error": "текст лишився в полі, публікація не підтвердилась"}
        except Exception:
            pass

        _screenshot(page, "publish_not_confirmed.png")
        return {
            "ok": False,
            "url": "",
            "id": "",
            "error": "не вдалося підтвердити появу коментаря на сторінці"
        }

    except SystemExit:
        raise
    except Exception as exc:
        _screenshot(page, "publish_error.png")
        log.exception("Помилка публікації")
        return {"ok": False, "url": "", "id": "", "error": type(exc).__name__}


def open_thread(page, url: str) -> list[dict]:
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2200)
    ensure_logged_in(page)
    for _ in range(3):
        page.mouse.wheel(0, 1800)
        page.wait_for_timeout(700)
    return read_posts(page)
