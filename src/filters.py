"""Швидкий попередній відсів (без ШІ): тема, порожнє, задовге, очевидна реклама, дублі тексту."""
import logging
import re

log = logging.getLogger("filters")


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def split_prefilter(posts: list[dict], config: dict) -> tuple[list[dict], list[dict]]:
    """Повертає пости для Ollama і відкинуті з причиною.

    Однакових авторів не відсіює: усі їхні пости має побачити модель,
    а програма все одно публікує лише один коментар за запуск.
    """
    seller = [re.compile(p, re.IGNORECASE) for p in config.get("seller_patterns", [])]
    topic = re.compile(config["topic_pattern"], re.IGNORECASE) if config.get("topic_pattern") else None
    intent = re.compile(config["intent_pattern"], re.IGNORECASE) if config.get("intent_pattern") else None
    max_len = config.get("max_text_length", 800)

    stats = {"порожній/задовгий": 0, "не по темі": 0,
             "немає ознаки інтересу": 0, "очевидна реклама": 0, "дубль тексту": 0}
    seen_texts, kept, rejected = set(), [], []

    for post in posts:
        text = post["text"]
        reason = ""
        if not text.strip() or len(text) > max_len:
            stats["порожній/задовгий"] += 1
            reason = "порожній або задовгий текст"
        elif topic and not topic.search(text):
            stats["не по темі"] += 1
            reason = "немає теми оренди чи каршерингу"
        elif intent and not intent.search(text):
            stats["немає ознаки інтересу"] += 1
            reason = "немає питання, поради, порівняння чи інтересу до оренди"
        elif any(rx.search(text) for rx in seller):
            stats["очевидна реклама"] += 1
            reason = "схоже на рекламу власного прокату"
        else:
            key = _norm(text)[:100]
            if key in seen_texts:
                stats["дубль тексту"] += 1
                reason = "повтор того самого тексту"
            else:
                seen_texts.add(key)
                kept.append(post)
                continue
        rejected.append({**post, "reject_reason": reason})

    log.info("Попередній відсів, відкинуто: %s", stats)
    return kept, rejected


def apply_prefilter(posts: list[dict], config: dict) -> list[dict]:
    kept, _rejected = split_prefilter(posts, config)
    return kept
