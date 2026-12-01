"""Excel: читання вже збережених постів і додавання нових."""
import shutil
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font

HEADERS = ["Дата", "Профіль", "Пост", "Текст", "Слово", "Тип", "Оцінка",
           "Ніша", "Пояснення ШІ", "Статус", "Нотатки"]
POST_COL = 3
CATEGORY_UA = {"seeker": "шукає виконавця", "complaint": "скаржиться на сайт"}


def load_existing_links(path: Path) -> set[str]:
    if not Path(path).exists():
        return set()
    wb = load_workbook(path)
    ws = wb.active
    links = {str(row[POST_COL - 1]) for row in ws.iter_rows(min_row=2, values_only=True)
             if row[POST_COL - 1]}
    wb.close()
    return links


def _create_new(path: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Leads"
    ws.append(HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    widths = (17, 38, 42, 65, 24, 20, 9, 20, 45, 14, 35)
    for col, width in zip("ABCDEFGHIJK", widths):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    return wb, ws


def _clean(text: str) -> str:
    return ILLEGAL_CHARACTERS_RE.sub("", text)


def append_to_excel(path: Path, leads: list[dict]) -> int:
    if not leads:
        return 0
    if Path(path).exists():
        wb = load_workbook(path)
        ws = wb.active
    else:
        wb, ws = _create_new(path)

    for lead in leads:
        ws.append([
            lead["date"], lead["profile_url"], lead["post_url"], _clean(lead["text"]),
            lead["keyword"], CATEGORY_UA.get(lead["ai_category"], lead["ai_category"]),
            lead["ai_score"], _clean(lead["ai_business"]), _clean(lead["ai_reason"]),
            "новий", "",
        ])
        row = ws.max_row
        for col in (2, 3):
            cell = ws.cell(row=row, column=col)
            if cell.value:
                cell.hyperlink = cell.value
                cell.font = Font(color="0563C1", underline="single")
        for col in (4, 9):
            ws.cell(row=row, column=col).alignment = Alignment(wrap_text=True, vertical="top")

    try:
        wb.save(path)
    except PermissionError:
        raise SystemExit("Не вдалось записати файл. Закрийте leads.xlsx в Excel і запустіть знову.")
    return len(leads)


LEAD_HEADERS = ["Дата", "Автор", "Username", "Текст публікації", "Посилання на публікацію",
                 "Оцінка Ollama", "Причина релевантності", "Статус"]
LEAD_LINK_COL = 5

DIALOG_HEADERS = ["Дата", "Автор публікації", "Посилання на початкову публікацію",
                  "Текст нашого коментаря", "Посилання на наш коментар",
                  "Текст відповіді людини", "Посилання на відповідь людини",
                  "Текст наступних відповідей", "Посилання на кожне наступне повідомлення",
                  "Статус діалогу"]
DIALOG_LINK_COLS = (3, 5, 7, 9)


def _open_sheet(path: Path, headers: list[str], widths: tuple[int, ...]):
    path = Path(path)
    if path.exists():
        wb = load_workbook(path)
        ws = wb.active
        return wb, ws
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for col, width in zip("ABCDEFGHIJ", widths):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    return wb, ws


def _save(wb, path: Path) -> None:
    try:
        wb.save(path)
    except PermissionError:
        raise SystemExit(f"Не вдалось записати {path.name}. Закрийте файл в Excel і запустіть знову.")


def _link(cell) -> None:
    if cell.value:
        cell.hyperlink = str(cell.value)
        cell.font = Font(color="0563C1", underline="single")


def known_lead_links(path: Path) -> set[str]:
    path = Path(path)
    if not path.exists():
        return set()
    wb = load_workbook(path)
    ws = wb.active
    links = set()
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row and len(row) >= LEAD_LINK_COL and row[LEAD_LINK_COL - 1]:
            links.add(str(row[LEAD_LINK_COL - 1]))
    wb.close()
    return links


def ensure_workbook(path: Path, headers: list[str], widths: tuple[int, ...]) -> None:
    path = Path(path)
    if path.exists():
        return
    wb, _ws = _open_sheet(path, headers, widths)
    _save(wb, path)


def append_lead_rows(path: Path, rows: list[dict]) -> int:
    if not rows:
        return 0
    wb, ws = _open_sheet(path, LEAD_HEADERS, (18, 22, 22, 70, 46, 16, 55, 16))
    existing = set()
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row and len(row) >= LEAD_LINK_COL and row[LEAD_LINK_COL - 1]:
            existing.add(str(row[LEAD_LINK_COL - 1]))
    added = 0
    for lead in rows:
        url = str(lead.get("post_url") or "")
        if not url or url in existing:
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
        row = ws.max_row
        _link(ws.cell(row=row, column=LEAD_LINK_COL))
        ws.cell(row=row, column=4).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=row, column=7).alignment = Alignment(wrap_text=True, vertical="top")
        existing.add(url)
        added += 1
    _save(wb, path)
    return added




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



def append_dialog_row(path: Path, row: dict) -> None:
    wb, ws = _open_sheet(path, DIALOG_HEADERS, (18, 22, 46, 55, 46, 55, 46, 55, 46, 22))
    ws.append([
        row.get("date", ""),
        row.get("author", ""),
        row.get("post_url", ""),
        _clean(str(row.get("our_text", ""))),
        row.get("our_url", ""),
        _clean(str(row.get("their_text", ""))),
        row.get("their_url", ""),
        _clean(str(row.get("next_text", ""))),
        row.get("next_url", ""),
        row.get("status", ""),
    ])
    excel_row = ws.max_row
    for col in DIALOG_LINK_COLS:
        _link(ws.cell(row=excel_row, column=col))
    for col in (4, 6, 8):
        ws.cell(row=excel_row, column=col).alignment = Alignment(wrap_text=True, vertical="top")
    _save(wb, path)


def copy_excel(path: Path, target_dir: str) -> None:
    """Копіює таблицю в іншу папку (для майбутнього агента-коментатора)."""
    if not target_dir:
        return
    target = Path(target_dir)
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target / Path(path).name)
