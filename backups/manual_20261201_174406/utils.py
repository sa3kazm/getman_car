"""Допоміжні функції: шляхи, конфіг, токен, логування."""
import logging
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

# Коренева папка проєкту (threads-leads), щоб усе працювало з будь-якої папки
BASE_DIR = Path(__file__).resolve().parent.parent


def resolve_path(relative: str) -> Path:
    path = BASE_DIR / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def load_config() -> dict:
    with open(BASE_DIR / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_company() -> dict:
    path = BASE_DIR / "company.yaml"
    if not path.exists():
        raise SystemExit("Немає company.yaml")
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise SystemExit("company.yaml порожній або пошкоджений")
    return data


def load_token() -> str:
    load_dotenv(BASE_DIR / ".env")
    token = os.getenv("THREADS_ACCESS_TOKEN", "").strip()
    if not token or token == "сюди_вставити_токен":
        raise SystemExit("Не знайдено токен. Вставте його у файл .env")
    return token


def setup_logging(log_relative_path: str) -> None:
    log_file = resolve_path(log_relative_path)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )