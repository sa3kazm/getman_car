from pathlib import Path
from datetime import datetime
import shutil
import py_compile
import sys

ROOT = Path.cwd()
FILES = [
    Path("main.py"),
    Path("src/agent.py"),
    Path("src/exporter.py"),
    Path("src/publisher.py"),
    Path("config.yaml"),
]

for f in FILES:
    if not f.exists():
        raise SystemExit(f"Не знайдено файл: {f}")

# Читаємо всі файли до внесення будь-яких змін
data = {str(f).replace(chr(92), "/"): f.read_text(encoding="utf-8") for f in FILES}

# Перевіряємо точні фрагменти, щоб не застосувати неповний патч
checks = [
    ("main.py", "    append_lead_rows,\n"),
    ("main.py", '    if post.get("ai_score", 0) < ai_cfg.get("min_score", 6):'),
    ("main.py", "    added = append_lead_rows(leads_path, rows)"),
    ("src/agent.py", '    min_score = ai_cfg.get("min_score", 6)'),
    ("src/exporter.py", "def append_dialog_row(path: Path, row: dict) -> None:"),
    ("src/publisher.py", '        return {"ok": True, "url": "", "id": "", "error": ""}'),
    ("config.yaml", "  min_score: 7\n"),
]
for filename, anchor in checks:
    if anchor not in data[filename]:
        raise SystemExit(f"Не знайдено очікуваний фрагмент у {filename}. Файли не змінювалися.")

# Резервні копії
backup_dir = Path("backups") / datetime.now().strftime("patch_%Y%m%d_%H%M%S")
backup_dir.mkdir(parents=True, exist_ok=False)

for f in FILES:
    target = backup_dir / f
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(f, target)

leads_file = Path("data/Leads.xlsx")
if leads_file.exists():
    shutil.copy2(leads_file, backup_dir / "Leads.xlsx")

print(f"Резервні копії: {backup_dir}")

# ---------- EXPORTER.PY ----------
exporter = data["src/exporter.py"]

new_function = '''

def recreate_lead_rows(path: Path, rows: list[dict]) -> int:
    """Створює Leads.xlsx заново лише з кандидатами поточного запуску."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "Leads"
    ws.append(LEAD_HEADERS)

    for cell in ws[1]:
        cell.font = Font(bold=True)

    widths = (18, 22, 22, 70, 46, 16, 55, 16)
    for col, width in zip("ABCDEFGH", widths):
        ws.column_dimensions[col].width = width

    ws.freeze_panes = "A2"

    seen = set()
    added = 0

    for lead in rows:
        url = str(lead.get("post_url") or "").strip()
        if not url or url in seen:
            continue

        try:
            score = float(lead.get("ai_score") or 0)
        except (TypeError, ValueError):
            score = 0

        if score < 5:
            continue

        ws.append([
            lead.get("date", ""),
            lead.get("username", ""),
            lead.get("username", ""),
            _clean(str(lead.get("text", ""))),
            url,
            lead.get("ai_score", ""),
            _clean(str(lead.get("reason", ""))),
            lead.get("status", ""),
        ])

        row_num = ws.max_row
        _link(ws.cell(row=row_num, column=LEAD_LINK_COL))
        ws.cell(row=row_num, column=4).alignment = Alignment(
            wrap_text=True, vertical="top"
        )
        ws.cell(row=row_num, column=7).alignment = Alignment(
            wrap_text=True, vertical="top"
        )

        seen.add(url)
        added += 1

    temp_path = path.with_name(path.stem + ".tmp" + path.suffix)
    try:
        wb.save(temp_path)
        wb.close()
        temp_path.replace(path)
    except PermissionError:
        wb.close()
        if temp_path.exists():
            temp_path.unlink()
        raise SystemExit(
            f"Не вдалося оновити {path.name}. Закрийте файл в Excel і запустіть знову."
        )
    except Exception:
        wb.close()
        if temp_path.exists():
            temp_path.unlink()
        raise

    return added

'''

exporter = exporter.replace(
    "def append_dialog_row(path: Path, row: dict) -> None:",
    new_function + "\n\ndef append_dialog_row(path: Path, row: dict) -> None:",
    1
)
data["src/exporter.py"] = exporter

# ---------- AGENT.PY ----------
agent = data["src/agent.py"]
agent = agent.replace(
    '    min_score = ai_cfg.get("min_score", 6)',
    '    min_score = ai_cfg.get("comment_min_score", 7)',
    1
)
data["src/agent.py"] = agent

# ---------- MAIN.PY ----------
main = data["main.py"]

main = main.replace(
    "    append_lead_rows,\n",
    "    recreate_lead_rows,\n",
    1
)

main = main.replace(
    '    if post.get("ai_score", 0) < ai_cfg.get("min_score", 6):',
    '    if post.get("ai_score", 0) < ai_cfg.get("comment_min_score", 7):',
    1
)

# Діагностика рішення генератора
main = main.replace(
    '    if decision["action"] != "comment":',
    '    print(f"Рішення генератора: action={decision.get(\'action\')}, "\n'
    '          f"confidence={decision.get(\'confidence\')}, "\n'
    '          f"причина={decision.get(\'why\', \'\')}")\n\n'
    '    if decision["action"] != "comment":',
    1
)

old_rows = '''    rows = []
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
'''

new_rows = '''    rows = []
    for post in annotated:
        try:
            score = float(post.get("ai_score") or 0)
        except (TypeError, ValueError):
            score = 0

        if score < 5:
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

    added = recreate_lead_rows(leads_path, rows)
'''

if old_rows not in main:
    raise SystemExit("Не збігся блок формування Leads у main.py. Перевірте резервні копії.")

main = main.replace(old_rows, new_rows, 1)
data["main.py"] = main

# ---------- PUBLISHER.PY ----------
publisher = data["src/publisher.py"]

publisher = publisher.replace(
    '    """Повертає ok, url, id. ok=True лише якщо поле очистилось або коментар видно на сторінці."""',
    '    """Повертає успіх лише після виявлення нового коментаря на сторінці."""',
    1
)

publisher = publisher.replace(
    '        return {"ok": True, "url": "", "id": "", "error": ""}',
    '        _screenshot(page, "publish_not_confirmed.png")\n'
    '        return {\n'
    '            "ok": False,\n'
    '            "url": "",\n'
    '            "id": "",\n'
    '            "error": "не вдалося підтвердити появу коментаря на сторінці"\n'
    '        }',
    1
)

data["src/publisher.py"] = publisher

# ---------- CONFIG ----------
config = data["config.yaml"]
config = config.replace(
    "  min_score: 7\n",
    "  min_score: 5\n  comment_min_score: 7\n",
    1
)
data["config.yaml"] = config

# Записуємо лише після успішної перевірки всіх змін
for filename, content in data.items():
    Path(filename).write_text(content, encoding="utf-8")

print("Файли оновлено.")

# Перевірка синтаксису
for filename in [
    "main.py",
    "src/agent.py",
    "src/exporter.py",
    "src/publisher.py",
]:
    py_compile.compile(filename, doraise=True)
    print(f"OK: {filename}")

print("\nPATCH УСПІШНО ЗАСТОСОВАНО.")
print("Leads.xlsx: кандидати від 5/10, перезапис на кожному запуску.")
print("Поріг коментування: 7/10.")
print("Dialogs.xlsx та історію діалогів не змінено.")

