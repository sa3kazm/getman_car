"""Пошук у Threads -> фільтр Ollama -> один коментар Getmancar -> Excel.

Запуск:
  python main.py            # пошук, аналіз, підтвердження, один новий коментар
  python main.py --reuse    # без нового пошуку, з data/raw_posts.json

Зупинка агента: створіть файл data/STOP або поставте agent.enabled: false у config.yaml.
"""
import json
import logging
import sys
from datetime import datetime

from src.agent import choose_best, generate_comment, generate_followup, text_key, validate_comment
from src.ai_filter import check_ollama, classify_posts, describe_one
from src.exporter import (
    DIALOG_HEADERS,
    LEAD_HEADERS,
    append_dialog_row,
    append_lead_rows,
    ensure_workbook,
    known_lead_links,
)
from src.filters import split_prefilter
from src.memory import load_state, save_state, stopped
from src.publisher import open_thread, publish_reply
from src.search import browser, run_search
from src.utils import load_company, load_config, resolve_path, setup_logging

log = logging.getLogger("main")


def ask_yes_no() -> bool:
    while True:
        answer = input("Опублікувати? Y або N: ").strip().lower()
        if answer == "y":
            return True
        if answer == "n":
            return False
        print("Введіть Y або N.")


def stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def show_candidate(post: dict, comment: str) -> None:
    print("\n--- Публікація ---")
    print(f"Автор: @{post.get('username', '')}")
    print(f"Посилання: {post.get('post_url', '')}")
    print(f"Оцінка: {post.get('ai_score')}/10, доречність {post.get('ai_comment_fit')}/10")
    print(f"Чому: {post.get('ai_reason', '')}")
    print("Текст:")
    print(post.get("text", "")[:700])
    print("\n--- Коментар ---")
    print(comment)
    print()


def lead_status(post: dict, config: dict, published_id: str) -> str:
    if post.get("id") == published_id:
        return "вибрано"
    ai_cfg = config["ai"]
    keep = set(ai_cfg.get("keep_categories", []))
    if post.get("ai_category") not in keep:
        return "не підходить"
    if post.get("ai_score", 0) < ai_cfg.get("min_score", 6):
        return "не підходить"
    if post.get("ai_comment_fit", 0) < ai_cfg.get("min_comment_fit", 6):
        return "не підходить"
    if post.get("ai_category") == "discussion":
        bar = ai_cfg.get("discussion_min_score", 7)
        if post.get("ai_score", 0) < bar or post.get("ai_comment_fit", 0) < bar:
            return "не підходить"
    return "підходить"


def continue_dialogs(page, config, company, state) -> None:
    agent_cfg = config["agent"]
    sent = 0
    limit = agent_cfg.get("max_followups_per_run", 2)
    per_dialog = agent_cfg.get("max_followups_per_dialog", 4)
    stop_path = config["paths"]["stop"]
    dialogs_path = resolve_path(config["paths"]["dialogs"])

    for post_id, dialog in list(state.get("dialogs", {}).items()):
        if sent >= limit or stopped(stop_path):
            return
        if dialog.get("status") != "open":
            continue
        if dialog.get("followups_sent", 0) >= per_dialog:
            log.info("Ліміт відповідей у діалозі @%s вичерпано", dialog.get("username"))
            continue
        url = dialog.get("our_comment_url") or dialog.get("post_url")
        if not url:
            continue
        try:
            visible = open_thread(page, url)
        except SystemExit:
            raise
        except Exception as exc:
            log.warning("Не вдалось прочитати діалог %s: %s", url, type(exc).__name__)
            continue

        if not dialog.get("our_comment_url"):
            needle = text_key(dialog.get("our_comment_text", ""))[:40]
            for item in visible:
                if needle and needle in text_key(item.get("text", "")):
                    dialog["our_comment_url"] = item["post_url"]
                    dialog["our_comment_id"] = item["id"]
                    dialog["our_username"] = item["username"]
                    break

        known = {message.get("id") for message in dialog.get("messages", [])}
        known.add(dialog.get("our_comment_id"))
        known.add(post_id)
        author = (dialog.get("username") or "").lower()

        for item in visible:
            if sent >= limit or stopped(stop_path):
                return
            message_id = item.get("id")
            if not message_id or message_id in known:
                continue
            if message_id in state["processed_message_ids"] or message_id in state["skipped_message_ids"]:
                continue
            if (item.get("username") or "").lower() != author:
                continue
            if not item.get("text", "").strip():
                continue
            attempts = int(state["reply_attempts"].get(message_id, 0))
            if attempts >= 2:
                state["skipped_message_ids"].append(message_id)
                continue

            decision = generate_followup(
                dialog, item, company, config["ai"], agent_cfg.get("min_confidence", 6)
            )
            if decision["action"] != "reply":
                log.info("Відповідь @%s пропущено: %s", author, decision.get("why"))
                state["skipped_message_ids"].append(message_id)
                save_state(config["paths"]["state"], state)
                continue
            ok, why = validate_comment(decision["text"], company, state["sent_texts"])
            if not ok:
                log.info("Відповідь не пройшла перевірку: %s", why)
                state["reply_attempts"][message_id] = attempts + 1
                save_state(config["paths"]["state"], state)
                continue

            print("\n--- Продовження діалогу ---")
            print(f"Автор: @{author}")
            print(f"Пост: {dialog.get('post_url')}")
            print(f"Людина: {item.get('text', '')[:500]}")
            print(f"Відповідь: {decision['text']}")
            if not ask_yes_no():
                state["skipped_message_ids"].append(message_id)
                save_state(config["paths"]["state"], state)
                continue
            if stopped(stop_path):
                print("Зупинку знайдено. Відповідь не опубліковано.")
                return

            result = publish_reply(page, item["post_url"], decision["text"])
            if not result["ok"]:
                print(f"Не опубліковано: {result['error']}")
                state["reply_attempts"][message_id] = attempts + 1
                save_state(config["paths"]["state"], state)
                continue

            when = stamp()
            dialog.setdefault("messages", []).append({
                "id": message_id, "role": "them", "text": item.get("text", ""),
                "url": item.get("post_url", ""), "at": when,
            })
            dialog["messages"].append({
                "id": result.get("id") or "", "role": "us", "text": decision["text"],
                "url": result.get("url") or "", "at": when,
            })
            dialog.setdefault("questions", []).extend(decision["questions"])
            dialog["followups_sent"] = dialog.get("followups_sent", 0) + 1
            state["processed_message_ids"].append(message_id)
            state["sent_texts"].append(decision["text"])
            append_dialog_row(dialogs_path, {
                "date": when,
                "author": dialog.get("username", ""),
                "post_url": dialog.get("post_url", ""),
                "our_text": dialog.get("our_comment_text", ""),
                "our_url": dialog.get("our_comment_url", ""),
                "their_text": item.get("text", ""),
                "their_url": item.get("post_url", ""),
                "status": "є відповідь",
            })
            append_dialog_row(dialogs_path, {
                "date": when,
                "author": dialog.get("username", ""),
                "post_url": dialog.get("post_url", ""),
                "next_text": decision["text"],
                "next_url": result.get("url", ""),
                "status": "продовжено",
            })
            save_state(config["paths"]["state"], state)
            sent += 1
            print("Відповідь у діалозі опубліковано.")


def publish_best(page, config, company, state, best: dict) -> str:
    """Повертає id опублікованого поста або порожній рядок. 'retry', якщо публікація зірвалась."""
    agent_cfg = config["agent"]
    if agent_cfg.get("max_new_comments_per_run", 1) < 1:
        return ""
    if stopped(config["paths"]["stop"]):
        print("Агента зупинено файлом data/STOP. Новий коментар не публікується.")
        return ""

    need = describe_one(best["text"], config["ai"])
    best["ai_need"] = need.get("need", "")
    decision = generate_comment(best, company, config["ai"], agent_cfg.get("min_confidence", 6))
    if decision["action"] != "comment":
        log.info("Агент пропустив найкращий пост: %s", decision.get("why"))
        best["ai_reason"] = f"{best.get('ai_reason', '')} Агент пропустив: {decision.get('why', '')}".strip()
        state["declined_post_ids"].append(best["id"])
        save_state(config["paths"]["state"], state)
        return ""
    ok, why = validate_comment(decision["text"], company, state["sent_texts"])
    if not ok:
        log.info("Коментар не пройшов перевірку: %s", why)
        best["ai_reason"] = f"{best.get('ai_reason', '')} Перевірка відхилила текст: {why}".strip()
        state["declined_post_ids"].append(best["id"])
        save_state(config["paths"]["state"], state)
        return ""

    show_candidate(best, decision["text"])
    if not ask_yes_no():
        state["declined_post_ids"].append(best["id"])
        save_state(config["paths"]["state"], state)
        print("Коментар пропущено.")
        return ""
    if stopped(config["paths"]["stop"]):
        print("Зупинку знайдено. Коментар не опубліковано.")
        return ""

    result = publish_reply(page, best["post_url"], decision["text"])
    if not result["ok"]:
        print(f"Не опубліковано: {result['error']}")
        print("Цю публікацію не записано як оброблену, наступний запуск зможе спробувати ще раз.")
        return "retry"

    when = stamp()
    state["commented_post_ids"].append(best["id"])
    state["sent_texts"].append(decision["text"])
    state["dialogs"][best["id"]] = {
        "post_id": best["id"],
        "post_url": best["post_url"],
        "username": best.get("username", ""),
        "status": "open",
        "our_comment_id": result.get("id") or "",
        "our_comment_url": result.get("url") or "",
        "our_comment_text": decision["text"],
        "our_username": "",
        "followups_sent": 0,
        "questions": decision["questions"],
        "messages": [{
            "id": result.get("id") or "",
            "role": "us",
            "text": decision["text"],
            "url": result.get("url") or "",
            "at": when,
        }],
    }
    append_dialog_row(resolve_path(config["paths"]["dialogs"]), {
        "date": when,
        "author": best.get("username", ""),
        "post_url": best.get("post_url", ""),
        "our_text": decision["text"],
        "our_url": result.get("url", ""),
        "status": "очікує відповіді",
    })
    save_state(config["paths"]["state"], state)
    if result.get("url"):
        print(f"Коментар опубліковано: {result['url']}")
    else:
        print("Коментар надіслано. Посилання на нього Threads ще не показав, діалог збережено.")
    return best["id"]


def main():
    config = load_config()
    setup_logging(config["paths"]["log"])
    if stopped(config["paths"]["stop"]) or not config.get("agent", {}).get("enabled", True):
        raise SystemExit("Агента зупинено. Приберіть data/STOP або увімкніть agent.enabled, щоб продовжити.")

    check_ollama(config["ai"])
    company = load_company()
    state = load_state(config["paths"]["state"])
    leads_path = resolve_path(config["paths"]["leads"])
    dialogs_path = resolve_path(config["paths"]["dialogs"])
    ensure_workbook(leads_path, LEAD_HEADERS, (18, 22, 22, 70, 46, 16, 55, 16))
    ensure_workbook(dialogs_path, DIALOG_HEADERS, (18, 22, 46, 55, 46, 55, 46, 55, 46, 22))

    raw_path = resolve_path("data/raw_posts.json")
    published_id = ""
    retry_id = ""

    with browser(config) as page:
        continue_dialogs(page, config, company, state)
        if stopped(config["paths"]["stop"]):
            print("Агента зупинено. Новий пошук не запускався.")
            return

        if "--reuse" in sys.argv and raw_path.exists():
            posts = json.loads(raw_path.read_text(encoding="utf-8"))
            log.info("Беремо збережені пости (без пошуку): %d", len(posts))
        else:
            posts = run_search(config, page=page)
            raw_path.write_text(json.dumps(posts, ensure_ascii=False), encoding="utf-8")
            log.info("Знайдено постів: %d", len(posts))

        known = known_lead_links(leads_path)
        posts = [post for post in posts if post.get("post_url") not in known]
        log.info("Нових для таблиці: %d", len(posts))

        kept, rejected = split_prefilter(posts, config)
        annotated = classify_posts(kept, config)
        best = choose_best(annotated, state, config)
        if best is None:
            log.info("Достатньо хорошої публікації для коментаря немає")
        else:
            outcome = publish_best(page, config, company, state, best)
            if outcome == "retry":
                retry_id = best["id"]
            elif outcome:
                published_id = outcome

    rows = []
    for post in rejected:
        rows.append({
            "date": post.get("date", ""),
            "username": post.get("username", ""),
            "text": post.get("text", ""),
            "post_url": post.get("post_url", ""),
            "ai_score": "",
            "reason": post.get("reject_reason", ""),
            "status": "не підходить",
        })
    for post in annotated:
        if post.get("id") == retry_id:
            continue
        rows.append({
            "date": post.get("date", ""),
            "username": post.get("username", ""),
            "text": post.get("text", ""),
            "post_url": post.get("post_url", ""),
            "ai_score": post.get("ai_score", ""),
            "reason": post.get("ai_reason", ""),
            "status": lead_status(post, config, published_id),
        })
    added = append_lead_rows(leads_path, rows)
    print(f"Готово. Нових рядків у Leads.xlsx: {added}. Діалоги: {dialogs_path}")


if __name__ == "__main__":
    main()
