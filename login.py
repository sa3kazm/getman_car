"""Одноразовий вхід в акаунт Threads. Сесія зберігається в папці browser_profile."""
from playwright.sync_api import sync_playwright

from src.utils import BASE_DIR

PROFILE_DIR = BASE_DIR / "browser_profile"

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        str(PROFILE_DIR),
        headless=False,
        viewport={"width": 1280, "height": 900},
    )
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://www.threads.com/login")
    print("Увійдіть в акаунт Threads у вікні браузера.")
    input("Коли побачите стрічку Threads, поверніться сюди і натисніть Enter... ")
    context.close()
    print("Сесію збережено.")