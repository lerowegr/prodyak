"""Read the editorial workbook into a private, portable episode directory."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from openpyxl import load_workbook


def cell_text(sheet, row, col):
    value = sheet.cell(row, col).value
    return str(value).strip() if value is not None else ""


def import_book(source, destination, sheet_name):
    book = load_workbook(source, data_only=True)
    sheet = book[sheet_name]
    rows = []
    media = destination / "media"
    media.mkdir(parents=True, exist_ok=True)
    pictures = {}
    for picture in sheet._images:
        anchor = picture.anchor._from
        content = picture._data()
        name = hashlib.sha256(content).hexdigest()[:24] + "." + picture.format
        (media / name).write_bytes(content)
        pictures[anchor.row + 1, anchor.col + 1] = name
    round_no = 0
    finals = []
    for row in range(1, sheet.max_row + 1):
        title = cell_text(sheet, row, 1)
        if title.upper() == "СУПЕРИГРА":
            for n in range(row + 2, sheet.max_row + 1):
                theme, prompt = (cell_text(sheet, n, c) for c in (1, 2))
                if theme or prompt:
                    finals.append({"theme": theme, "prompt": prompt})
            break
        match = re.fullmatch(r"(\d+)\s+РАУНД", title.upper())
        if match:
            round_no = int(match[1])
            continue
        if not title or not round_no:
            continue
        # The answer can move down when the question spans several rows.
        end = row + 1
        while end <= sheet.max_row and not cell_text(sheet, end, 1):
            end += 1
        answer_row = max((r for r in range(row + 2, end)
                          if any(cell_text(sheet, r, c) for c in range(2, 7))),
                         default=row + 2)
        notes = [cell_text(sheet, r, 7) for r in range(row + 1, end)]
        note = "\n".join(filter(None, notes))
        if title.startswith(("http://", "https://")) and "мем" in note.lower():
            note = f"{note}\nСсылка в заголовке темы: {title}"
            title = "Угадай старый мем"
        for col in range(2, 7):
            price = sheet.cell(row, col).value
            if not isinstance(price, (float, int)):
                continue
            prompt = "\n".join(filter(None, (cell_text(sheet, r, col)
                                               for r in range(row + 1, answer_row))))
            image = next((pictures[r, col] for r in range(row + 1, answer_row)
                          if (r, col) in pictures), None)
            card = dict(id=f"r{row}c{col}", round=round_no, theme=title,
                        value=int(price), prompt=prompt, answer=cell_text(sheet, answer_row, col),
                        image=image, note=note)
            if round_no == 2 and title == "Под какой звук снят тикток?":
                card["clip"] = f'tt-{card["id"]}-01'
            rows.append(card)
    book.close()
    if not rows:
        raise ValueError("На листе не найдены игровые ячейки")
    target = destination / "pack.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps({"questions": rows, "finals": finals}, ensure_ascii=False, indent=2))
    temp.replace(target)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--sheet", default="наполнение_финал")
    parser.add_argument("--dest", type=Path, default=Path("data"))
    args = parser.parse_args()
    imported = import_book(args.workbook, args.dest, args.sheet)
    print(f"Ячеек: {len(imported)}. Пакет: {args.dest / 'pack.json'}")
