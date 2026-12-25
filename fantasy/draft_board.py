"""Build REAL MFL draft-day Excel board with live roster/need formulas."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo
import pandas as pd

from common import FANTASY_ARTIFACTS_DIR, FANTASY_SETTINGS_DIR

SRC = FANTASY_ARTIFACTS_DIR / "fantasy_2026_top100_league.csv"
OUT = FANTASY_SETTINGS_DIR / "REAL_MFL_2026_draft_board.xlsx"
N_PLAYERS = 400
LAST = 1 + N_PLAYERS  # row 401

NAVY = "1B3A4B"
GOLD = "C4A35A"
GREEN = "1F7A4D"
LIGHT_GREEN = "D8F3DC"
GRAY = "9CA3AF"
LIGHT_GRAY = "F3F4F6"
ORANGE = "F4A261"
WHITE = "FFFFFF"
RED = "9B2226"

THIN = Border(
    left=Side(style="thin", color="D1D5DB"),
    right=Side(style="thin", color="D1D5DB"),
    top=Side(style="thin", color="D1D5DB"),
    bottom=Side(style="thin", color="D1D5DB"),
)


def fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_color)


def header_font() -> Font:
    return Font(name="Calibri", bold=True, color=WHITE, size=11)


def title_font(size: int = 18) -> Font:
    return Font(name="Calibri", bold=True, color=NAVY, size=size)


def apply_header_row(ws, row: int, start: int, end: int) -> None:
    for col in range(start, end + 1):
        cell = ws.cell(row, col)
        cell.fill = fill(NAVY)
        cell.font = header_font()
        cell.alignment = Alignment(horizontal="center", wrap_text=True, vertical="center")


def main() -> None:
    df = pd.read_csv(SRC)
    df = df.sort_values(["category", "rank"]).reset_index(drop=True)
    repl = {
        "QB": float(df.loc[df["category"] == "QB"].nlargest(12, "league_pts")["league_pts"].min()),
        "RB": float(df.loc[df["category"] == "RB"].nlargest(24, "league_pts")["league_pts"].min()),
        "WR": float(df.loc[df["category"] == "WR"].nlargest(36, "league_pts")["league_pts"].min()),
        "TE": float(df.loc[df["category"] == "TE"].nlargest(12, "league_pts")["league_pts"].min()),
    }

    wb = Workbook()

    # --- HowTo ---
    how = wb.active
    how.title = "HowTo"
    how["A1"] = "REAL MFL — 2026 draft board"
    how["A1"].font = title_font(22)
    how.merge_cells("A1:G1")
    how["A2"] = "Yahoo league 864832 · 12 team · 0.25 PPR · 3 WR + FLEX · ranks = 2025 REG with your scoring"
    how["A2"].font = Font(italic=True, color="4B5563", size=11)
    how.merge_cells("A2:G2")

    steps = [
        "",
        "During the draft",
        "1. Stay on the Board sheet (or Available).",
        "2. When someone else drafts a player: type X in column A (Drafted).",
        "3. When YOU draft a player: type ME in column A.",
        "4. Dashboard and Available update immediately — starter holes, FLEX, and Next pick.",
        "5. Use the Pos filter on Board if you only want WRs, etc.",
        "",
        "What the formulas do",
        "• Have / Holes: counts of ME by position vs starter slots (1 QB, 3 WR, 2 RB, 1 TE, 1 FLEX).",
        "• FLEX fills after those starters. Extra RB/WR/TE count toward FLEX, then bench.",
        "• Need on each player: STARTER if you still need that slot, FLEX if only FLEX is open, else BENCH.",
        "• PickScore = VORP + 100 if STARTER hole + 40 if FLEX. Available is sorted by PickScore.",
        "• VORP = 2025 league points minus replacement (QB12 / RB24 / WR36 / TE12 in a 12-team league).",
        "• K and DEF are not ranked here — type those names on Dashboard when you take them.",
        "",
        "Works in regular Excel (no 365 required). Enable editing if the file opens Protected.",
        "Rebuild ranks anytime: python -m fantasy.ranks then python -m fantasy.draft_board",
    ]
    for i, line in enumerate(steps, start=4):
        how[f"A{i}"] = line
        if line and not line.startswith("•") and not line[0].isdigit() and line != "":
            how[f"A{i}"].font = Font(bold=True, color=NAVY, size=13)
        how.merge_cells(f"A{i}:G{i}")
    how.column_dimensions["A"].width = 28
    how.row_dimensions[1].height = 28

    # --- Dashboard ---
    dash = wb.create_sheet("Dashboard", 0)
    dash["A1"] = "REAL MFL draft day"
    dash["A1"].font = title_font(20)
    dash.merge_cells("A1:F1")
    dash["A2"] = 'Type ME or X in Board column A. This sheet is formulas only — do not type over them (except K/DEF).'
    dash["A2"].font = Font(italic=True, color="4B5563")
    dash.merge_cells("A2:F2")

    dash["A4"] = "NEXT PICK"
    dash["A4"].font = Font(bold=True, color=WHITE, size=12)
    dash["A4"].fill = fill(GOLD)
    dash["A5"] = f'=IFERROR(INDEX(Board!C:C,MATCH(1,Board!T:T,0)),"—")'
    dash["A5"].font = Font(bold=True, size=18, color=NAVY)
    dash["A6"] = (
        f'=IFERROR(INDEX(Board!E:E,MATCH(1,Board!T:T,0))&" · "&'
        f'INDEX(Board!R:R,MATCH(1,Board!T:T,0)),"")'
    )
    dash["A6"].font = Font(size=12, color="4B5563")

    dash["A8"] = "Starter holes"
    dash["A8"].font = Font(bold=True, color=WHITE)
    dash["A8"].fill = fill(NAVY)
    for col, h in enumerate(["Pos", "Need", "Have (ME)", "Holes", "Repl. pts"], start=1):
        cell = dash.cell(8, col, h if col > 1 or h == "Pos" else "Starter holes")
    apply_header_row(dash, 8, 1, 5)
    dash["A8"] = "Pos"

    # rows 9-12 QB RB WR TE, 13 FLEX
    pos_rows = [("QB", 1, repl["QB"]), ("RB", 2, repl["RB"]), ("WR", 3, repl["WR"]), ("TE", 1, repl["TE"])]
    for i, (pos, need, rp) in enumerate(pos_rows):
        r = 9 + i
        dash[f"A{r}"] = pos
        dash[f"B{r}"] = need
        dash[f"C{r}"] = f'=COUNTIFS(Board!$E$2:$E${LAST},A{r},Board!$A$2:$A${LAST},"ME")'
        dash[f"D{r}"] = f"=MAX(0,B{r}-C{r})"
        dash[f"E{r}"] = round(rp, 1)
        dash[f"D{r}"].font = Font(bold=True, size=14)
    dash["A13"] = "FLEX"
    dash["B13"] = 1
    dash["C13"] = "=MIN(1,MAX(0,C10-B10)+MAX(0,C11-B11)+MAX(0,C12-B12))"
    dash["D13"] = "=MAX(0,B13-C13)"
    dash["E13"] = "—"
    dash["A14"] = "Total ME"
    dash["C14"] = f'=COUNTIF(Board!A2:A{LAST},"ME")'
    dash["D14"] = '=16-C14'
    dash["A14"].font = Font(bold=True)
    dash["C15"] = "roster spots left (incl. K/DEF/bench)"
    dash["C15"].font = Font(italic=True, size=9, color="6B7280")

    for r in range(9, 14):
        for c in range(1, 6):
            dash.cell(r, c).border = THIN
            dash.cell(r, c).alignment = Alignment(horizontal="center")
        if dash[f"D{r}"].value not in (None, "—"):
            pass
    dash["D13"].font = Font(bold=True, size=14)

    dash["A17"] = "Your starters (auto from ME)"
    dash["A17"].font = Font(bold=True, color=WHITE)
    apply_header_row(dash, 17, 1, 4)
    dash["A17"] = "Slot"
    dash["B17"] = "Player"
    dash["C17"] = "Team"
    dash["D17"] = "Pts"

    slots = [
        (18, "QB", "QB", 1),
        (19, "WR1", "WR", 1),
        (20, "WR2", "WR", 2),
        (21, "WR3", "WR", 3),
        (22, "RB1", "RB", 1),
        (23, "RB2", "RB", 2),
        (24, "TE", "TE", 1),
    ]
    def nth_me(col: str, pos: str, nth: int, empty: str) -> str:
        return (
            f'=IFERROR(INDEX(Board!${col}$2:${col}${LAST},'
            f'AGGREGATE(15,6,(ROW(Board!${col}$2:${col}${LAST})-1)/'
            f'((Board!$A$2:$A${LAST}="ME")*(Board!$E$2:$E${LAST}="{pos}")),{nth})),"{empty}")'
        )

    for r, label, pos, nth in slots:
        dash[f"A{r}"] = label
        dash[f"B{r}"] = nth_me("C", pos, nth, "—")
        dash[f"C{r}"] = nth_me("D", pos, nth, "")
        dash[f"D{r}"] = nth_me("H", pos, nth, "")
        dash[f"D{r}"].number_format = "0.0"
        for c in range(1, 5):
            dash.cell(r, c).border = THIN

    dash["A25"] = "FLEX"
    dash["B25"] = (
        f'=IF(D13=1,"— (FLEX still open)",'
        f'IFERROR(INDEX(FILTER(Board!$C$2:$C${LAST},(Board!$A$2:$A${LAST}="ME")*'
        f'(((Board!$E$2:$E${LAST}="RB")+(Board!$E$2:$E${LAST}="WR")+(Board!$E$2:$E${LAST}="TE"))>0)),'
        f'C10+C11+C12),"—"))'
    )
    # FLEX name: the last extra skill player is messy; show all extras instead
    dash["B25"] = (
        '=IF(D13>0,"— still need FLEX",'
        '"filled by extra RB/WR/TE (see My team)")'
    )
    dash["A26"] = "K (type)"
    dash["B26"] = ""
    dash["A27"] = "DEF (type)"
    dash["B27"] = ""
    for r in range(25, 28):
        for c in range(1, 5):
            dash.cell(r, c).border = THIN
    dash["B26"].fill = fill("FFF3BF")
    dash["B27"].fill = fill("FFF3BF")

    dash["A29"] = "Name"
    dash["B29"] = "Team"
    dash["C29"] = "Pos"
    dash["D29"] = "Years"
    dash["E29"] = "G"
    dash["F29"] = "Pts"
    dash["G29"] = "PPG"
    apply_header_row(dash, 29, 1, 7)
    dash["A28"] = "My team (everyone marked ME)"
    dash["A28"].font = Font(bold=True, color=NAVY, size=12)
    dash.merge_cells("A28:G28")
    for i in range(1, 17):
        r = 29 + i
        dash[f"A{r}"] = (
            f'=IFERROR(INDEX(Board!$C$2:$C${LAST},'
            f'AGGREGATE(15,6,(ROW(Board!$C$2:$C${LAST})-1)/(Board!$A$2:$A${LAST}="ME"),{i})),"")'
        )
        dash[f"B{r}"] = (
            f'=IFERROR(INDEX(Board!$D$2:$D${LAST},'
            f'AGGREGATE(15,6,(ROW(Board!$D$2:$D${LAST})-1)/(Board!$A$2:$A${LAST}="ME"),{i})),"")'
        )
        dash[f"C{r}"] = (
            f'=IFERROR(INDEX(Board!$E$2:$E${LAST},'
            f'AGGREGATE(15,6,(ROW(Board!$E$2:$E${LAST})-1)/(Board!$A$2:$A${LAST}="ME"),{i})),"")'
        )
        dash[f"D{r}"] = (
            f'=IFERROR(INDEX(Board!$F$2:$F${LAST},'
            f'AGGREGATE(15,6,(ROW(Board!$F$2:$F${LAST})-1)/(Board!$A$2:$A${LAST}="ME"),{i})),"")'
        )
        dash[f"E{r}"] = (
            f'=IFERROR(INDEX(Board!$G$2:$G${LAST},'
            f'AGGREGATE(15,6,(ROW(Board!$G$2:$G${LAST})-1)/(Board!$A$2:$A${LAST}="ME"),{i})),"")'
        )
        dash[f"F{r}"] = (
            f'=IFERROR(INDEX(Board!$H$2:$H${LAST},'
            f'AGGREGATE(15,6,(ROW(Board!$H$2:$H${LAST})-1)/(Board!$A$2:$A${LAST}="ME"),{i})),"")'
        )
        dash[f"G{r}"] = (
            f'=IFERROR(INDEX(Board!$I$2:$I${LAST},'
            f'AGGREGATE(15,6,(ROW(Board!$I$2:$I${LAST})-1)/(Board!$A$2:$A${LAST}="ME"),{i})),"")'
        )
        dash[f"F{r}"].number_format = "0.0"
        dash[f"G{r}"].number_format = "0.00"

    dash.conditional_formatting.add(
        "D9:D13",
        FormulaRule(formula=["D9>0"], fill=fill("FDE68A"), font=Font(bold=True, color=RED)),
    )
    dash.column_dimensions["A"].width = 14
    dash.column_dimensions["B"].width = 28
    dash.column_dimensions["C"].width = 14
    dash.column_dimensions["D"].width = 12
    dash.column_dimensions["E"].width = 12
    dash.row_dimensions[1].height = 26
    dash.row_dimensions[5].height = 28
    dash.freeze_panes = "A4"

    # --- Board ---
    board = wb.create_sheet("Board")
    headers = [
        "Drafted",
        "PosRk",
        "Name",
        "Team",
        "Pos",
        "Years",
        "G",
        "Pts",
        "PPG",
        "Rec",
        "PassYd",
        "PassTD",
        "RushYd",
        "RushTD",
        "RecYd",
        "RecTD",
        "VORP",
        "Need",
        "PickScore",
        "AvailRank",
    ]
    for col, h in enumerate(headers, start=1):
        board.cell(1, col, h)
    apply_header_row(board, 1, 1, len(headers))
    board.row_dimensions[1].height = 22

    dv = DataValidation(type="list", formula1='"ME,X"', allow_blank=True)
    dv.error = "Use ME (you) or X (someone else)"
    dv.prompt = "ME = you drafted · X = someone else"
    dv.promptTitle = "Drafted"
    board.add_data_validation(dv)
    dv.add(f"A2:A{LAST}")

    for i, row in enumerate(df.itertuples(index=False), start=2):
        board.cell(i, 2, int(row.rank))
        board.cell(i, 3, row.name)
        board.cell(i, 4, row.team)
        board.cell(i, 5, row.category)
        board.cell(i, 6, int(row.years_exp) if pd.notna(row.years_exp) else None)
        board.cell(i, 7, int(row.games) if pd.notna(row.games) else 0)
        board.cell(i, 8, round(float(row.league_pts), 1))
        board.cell(i, 9, round(float(row.league_ppg), 2))
        board.cell(i, 10, int(row.rec) if pd.notna(row.rec) else 0)
        board.cell(i, 11, int(row.pass_yds) if pd.notna(row.pass_yds) else 0)
        board.cell(i, 12, int(row.pass_td) if pd.notna(row.pass_td) else 0)
        board.cell(i, 13, int(row.rush_yds) if pd.notna(row.rush_yds) else 0)
        board.cell(i, 14, int(row.rush_td) if pd.notna(row.rush_td) else 0)
        board.cell(i, 15, int(row.rec_yds) if pd.notna(row.rec_yds) else 0)
        board.cell(i, 16, int(row.rec_td) if pd.notna(row.rec_td) else 0)
        board.cell(i, 8).number_format = "0.0"
        board.cell(i, 9).number_format = "0.00"
        board.cell(i, 17, f'=IF(A{i}="X","",H{i}-VLOOKUP(E{i},Dashboard!$A$9:$E$12,5,FALSE))')
        board.cell(i, 17).number_format = "0.0"
        board.cell(
            i,
            18,
            (
                f'=IF(A{i}<>"","",'
                f'IF(AND(E{i}="QB",Dashboard!$D$9>0),"STARTER",'
                f'IF(AND(E{i}="RB",Dashboard!$D$10>0),"STARTER",'
                f'IF(AND(E{i}="WR",Dashboard!$D$11>0),"STARTER",'
                f'IF(AND(E{i}="TE",Dashboard!$D$12>0),"STARTER",'
                f'IF(AND(OR(E{i}="RB",E{i}="WR",E{i}="TE"),Dashboard!$D$13>0),"FLEX","BENCH"))))))'
            ),
        )
        board.cell(i, 19, f'=IF(A{i}<>"","",Q{i}+IF(R{i}="STARTER",100,IF(R{i}="FLEX",40,0)))')
        board.cell(i, 19).number_format = "0.0"
        board.cell(
            i,
            20,
            (
                f'=IF(A{i}<>"","",'
                f'COUNTIFS($A$2:$A${LAST},"<>ME",$A$2:$A${LAST},"<>X",$S$2:$S${LAST},">"&S{i})+'
                f'COUNTIFS($A$2:$A{i},"<>ME",$A$2:$A{i},"<>X",$S$2:$S{i},S{i}))'
            ),
        )
        for c in range(1, 21):
            board.cell(i, c).border = THIN
            board.cell(i, c).alignment = Alignment(horizontal="center")
        board.cell(i, 3).alignment = Alignment(horizontal="left")

    board.conditional_formatting.add(
        f"A2:T{LAST}",
        FormulaRule(formula=['$A2="ME"'], fill=fill(LIGHT_GREEN)),
    )
    board.conditional_formatting.add(
        f"A2:T{LAST}",
        FormulaRule(formula=["$A2=\"X\""], fill=fill(LIGHT_GRAY), font=Font(color=GRAY, strike=True)),
    )
    board.conditional_formatting.add(
        f"R2:R{LAST}",
        FormulaRule(formula=["$R2=\"STARTER\""], fill=fill("FDE68A"), font=Font(bold=True, color=RED)),
    )
    board.conditional_formatting.add(
        f"R2:R{LAST}",
        FormulaRule(formula=["$R2=\"FLEX\""], fill=fill("DBEAFE")),
    )

    widths = {
        "A": 11,
        "B": 8,
        "C": 22,
        "D": 8,
        "E": 6,
        "F": 8,
        "G": 6,
        "H": 8,
        "I": 7,
        "J": 6,
        "K": 9,
        "L": 8,
        "M": 9,
        "N": 8,
        "O": 8,
        "P": 8,
        "Q": 8,
        "R": 11,
        "S": 11,
        "T": 11,
    }
    for col, w in widths.items():
        board.column_dimensions[col].width = w
    board.auto_filter.ref = f"A1:T{LAST}"
    board.freeze_panes = "A2"
    board.auto_filter.add_filter_column(0, [])
    board.auto_filter.add_filter_column(4, [])

    # --- Available ---
    avail = wb.create_sheet("Available")
    avail["A1"] = "Undrafted players, sorted by PickScore (starter holes first, then FLEX, then VORP)"
    avail["A1"].font = title_font(14)
    avail.merge_cells("A1:G1")
    avail["A2"] = "This list is a live formula. Do not type here. Mark ME/X on Board."
    avail["A2"].font = Font(italic=True, color="4B5563")
    headers_a = ["Name", "Team", "Pos", "Years", "G", "Pts", "PPG", "Need", "PickScore", "VORP"]
    for col, h in enumerate(headers_a, start=1):
        avail.cell(4, col, h)
    apply_header_row(avail, 4, 1, len(headers_a))
    # FILTER Board C,D,E,F,G,H,I,R,S,Q where A is blank, sort by PickScore (S)
    avail["A3"] = "Live INDEX/MATCH off Board AvailRank. Do not type here. Mark ME/X on Board."
    avail["A3"].font = Font(size=9, color="6B7280")
    avail_headers = ["Name", "Team", "Pos", "Years", "G", "Pts", "PPG", "Need", "PickScore", "VORP"]
    avail_cols = ["C", "D", "E", "F", "G", "H", "I", "R", "S", "Q"]
    for col, h in enumerate(avail_headers, start=1):
        avail.cell(4, col, h)
    apply_header_row(avail, 4, 1, len(avail_headers))
    for n in range(1, 81):
        r = 4 + n
        for col, src in enumerate(avail_cols, start=1):
            avail.cell(
                r,
                col,
                f'=IFERROR(INDEX(Board!{src}:{src},MATCH({n},Board!$T:$T,0)),"")',
            )
        avail.cell(r, 6).number_format = "0.0"
        avail.cell(r, 7).number_format = "0.00"
        avail.cell(r, 9).number_format = "0.0"
        avail.cell(r, 10).number_format = "0.0"
    for col, w in enumerate([22, 8, 6, 8, 6, 8, 7, 11, 11, 8], start=1):
        avail.column_dimensions[get_column_letter(col)].width = w
    avail.freeze_panes = "A5"

    # --- Settings (roster constants, documented) ---
    st = wb.create_sheet("Settings")
    st["A1"] = "League constants (Dashboard formulas use these only if you retarget them)"
    st["A1"].font = title_font(14)
    st["A3"] = "League"
    st["B3"] = "REAL MFL Fantasy"
    st["A4"] = "Yahoo ID"
    st["B4"] = 864832
    st["A5"] = "Teams"
    st["B5"] = 12
    st["A6"] = "Scoring"
    st["B6"] = "0.25 PPR, 4pt pass TD, -1 INT, 25 pass yds/pt, bonuses on"
    st["A8"] = "Starter slots"
    st["A9"] = "QB"
    st["B9"] = 1
    st["A10"] = "RB"
    st["B10"] = 2
    st["A11"] = "WR"
    st["B11"] = 3
    st["A12"] = "TE"
    st["B12"] = 1
    st["A13"] = "FLEX (W/R/T)"
    st["B13"] = 1
    st["A14"] = "K"
    st["B14"] = 1
    st["A15"] = "DEF"
    st["B15"] = 1
    st["A16"] = "Bench"
    st["B16"] = 6
    st["A18"] = "Changing B9:B16 does not auto-rewrite Dashboard. Edit Dashboard B9:B12 / B13 if you change starters."
    st["A18"].font = Font(italic=True, color="6B7280")
    st.column_dimensions["A"].width = 22
    st.column_dimensions["B"].width = 56

    wb._sheets = [how, dash, board, avail, st]
    # HowTo first for first-time open? User wants draft use — Dashboard first.
    wb._sheets = [dash, board, avail, how, st]

    wb.calculation.calcMode = "auto"
    wb.calculation.fullCalcOnLoad = True
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
