"""Optional CLI workbook writer. Keep exact signature and amount strings out of formula input."""

import json
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation


def write_workbook(folder):
    src = json.loads((folder / "evidence.json").read_text(encoding="utf8"))
    book = Workbook()
    book.remove(book.active)
    money = '#,##0;[Red](#,##0);"-"'
    coin = '#,##0.000000000;[Red](#,##0.000000000);"-"'

    def page(name, caption, subtitle, headers, widths):
        sheet = book.create_sheet(name)
        sheet.sheet_view.showGridLines = False
        for row, txt in ((1, caption), (2, subtitle)):
            sheet.merge_cells(start_row=row, end_row=row, start_column=1, end_column=len(headers))
            cell = sheet.cell(row, 1, txt)
            cell.font = Font(
                name="맑은 고딕",
                bold=row == 1,
                color="FFFFFF" if row == 1 else "334155",
                size=15 if row == 1 else 10,
            )
            cell.fill = PatternFill("solid", fgColor="133454" if row == 1 else "E6F2F5")
            cell.alignment = Alignment(vertical="center", indent=1, wrap_text=True)
            sheet.row_dimensions[row].height = 35
        for j, (h, width) in enumerate(zip(headers, widths), 1):
            sheet.column_dimensions[get_column_letter(j)].width = width
            cell = sheet.cell(4, j, h)
            cell.fill = PatternFill("solid", fgColor="176F77")
            cell.font = Font(name="맑은 고딕", bold=True, color="FFFFFF")
            cell.alignment = Alignment(horizontal="center", vertical="center")
        sheet.row_dimensions[4].height = 25
        sheet.freeze_panes = "B5"
        return sheet

    def insert(sheet, row, values, formats):
        for j, (val, fmt) in enumerate(zip(values, formats), 1):
            cell = sheet.cell(row, j, val)
            cell.font = Font(name="맑은 고딕", size=10, color="14354E")
            cell.number_format = fmt
            cell.alignment = Alignment(
                vertical="center", horizontal="right" if fmt != "General" else "center", indent=1
            )
            if row % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="EDF5F8")
        sheet.row_dimensions[row].height = 22

    monthly = src["monthly"]["series"]
    last = 4 + len(monthly)
    summary = page(
        "가정",
        "Mriya  |  송금 귀속 시나리오",
        "파란색 셀에서 운영자 인출로 보는 비율을 바꾸면 기간 손익과 일평균을 다시 계산합니다. 보유 자산 시장가격 변동 및 외부 정산은 제외합니다.",
        ["인출 귀속률", "기간 송금액 (원)", "수량 변화 평가 (원)", "기간 추정액 (원)", "일평균 (원)"],
        [19, 24, 25, 23, 21],
    )
    for i, ratio in enumerate((0, 0.5, 1), 5):
        insert(
            summary,
            i,
            [
                ratio,
                f"=SUM('일별'!D5:D{last})",
                f"=SUM('일별'!E5:E{last})",
                f"=B{i}*A{i}+C{i}",
                f"=D{i}/COUNT('일별'!A5:A{last})",
            ],
            ["0.0%", money, money, money, money],
        )
        summary[f"A{i}"].font = Font(name="맑은 고딕", bold=True, color="1253C9")
    valid = DataValidation(
        type="decimal", operator="between", formula1="0", formula2="1", showErrorMessage=True
    )
    summary.add_data_validation(valid)
    valid.add("A5:A7")
    daily = page(
        "일별",
        "Mriya  |  일별 집계",
        "한국 시간 기준. 고유 서명에는 실패와 단순 송금이 포함됩니다. 마지막 열은 전액 귀속 가정입니다.",
        ["기준일", "고유 서명", "실패", "송금액 (원)", "수량 변화 (원)", "전액 가정 (원)"],
        [18, 15, 15, 22, 22, 22],
    )
    for i, d in enumerate(monthly, 5):
        insert(
            daily,
            i,
            [
                date.fromisoformat(d["day"]),
                d["signatures"],
                d["failed"],
                d["swept_krw"],
                d["inventory_krw"],
                f"=D{i}+E{i}",
            ],
            ["yyyy-mm-dd", money, money, money, money, money],
        )
    daily.auto_filter.ref = f"A4:F{last}"
    routes = page(
        "HAMX",
        "HAMX  |  후속 거래",
        "후보 포착은 실시간 체결을 보장하지 않습니다. 잔액 변화는 네트워크 수수료를 포함한 지불자 기준입니다. 순번을 눌러 거래를 확인하세요.",
        ["순번", "엔트리", "매수 경로", "기존 B형", "금고 포함", "순변화 (SOL)", "수수료 (SOL)"],
        [12, 13, 21, 15, 15, 23, 22],
    )
    for i, t in enumerate(src["replay"]["routes"], 5):
        insert(
            routes,
            i,
            [
                t["index"],
                t["entry"],
                t["venues"][0],
                "포착" if t["v19_pass"] else "누락",
                "포착" if t["extended_candidate"] else "누락",
                t["payer_liquid_delta_lamports"] / 1e9,
                t["fee_lamports"] / 1e9,
            ],
            ["General"] * 5 + [coin, coin],
        )
        routes[f"A{i}"].hyperlink = "https://solscan.io/tx/" + t["signature"]
        routes[f"A{i}"].font = Font(name="맑은 고딕", color="1253C9", underline="single")
    path = folder / "research.xlsx"
    book.save(path)
    return str(path)
