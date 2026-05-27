# -*- coding: utf-8 -*-
"""
MOPS 合併財報下載器
從公開資訊觀測站抓取指定公司的四大合併財報，輸出 txt
支援一次輸入多家公司代號
"""
import io
import os
import sys
import time

try:
    import requests
    import pandas as pd
except ImportError as e:
    print(f"缺少必要套件: {e.name}")
    print("請先執行: pip install requests pandas lxml")
    sys.exit(1)

REPORTS = [
    ("ajax_t164sb03", "合併資產負債表"),
    ("ajax_t164sb04", "合併綜合損益表"),
    ("ajax_t164sb05", "合併權益變動表"),
    ("ajax_t164sb06", "合併現金流量表"),
]

BASE_URL = "https://mopsov.twse.com.tw/mops/web/{}"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def fetch_report(endpoint: str, co_id: str, roc_year: str, season: str) -> str:
    """向 MOPS 抓單一報表的 HTML 原文（已解碼）"""
    data = {
        "encodeURIComponent": "1",
        "step": "1",
        "firstin": "1",
        "off": "1",
        "queryName": "co_id",
        "inpuType": "co_id",
        "TYPEK": "all",
        "isnew": "false",
        "co_id": co_id,
        "year": roc_year,
        "season": season,
    }
    resp = requests.post(BASE_URL.format(endpoint), data=data, headers=HEADERS, timeout=30)
    resp.encoding = "utf-8"
    return resp.text


def parse_main_table(html: str) -> pd.DataFrame | None:
    """從回傳 HTML 中找出主要的財報表格（取面積最大的那張）"""
    try:
        tables = pd.read_html(io.StringIO(html), flavor="lxml")
    except ValueError:
        return None
    if not tables:
        return None
    main = max(tables, key=lambda t: t.shape[0] * t.shape[1])
    if main.shape[0] < 3 or main.shape[1] < 2:
        return None
    return main


def _flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    """MOPS 表格常有多層欄位，攤平成單層字串方便輸出"""
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = [
            " / ".join(str(x) for x in tup if str(x) != "nan").strip()
            for tup in df.columns.to_flat_index()
        ]
    return df


def save_txt(df: pd.DataFrame, out_dir: str, base_name: str) -> str:
    """輸出 txt（tab 分隔）"""
    df = _flatten_columns(df)
    txt_path = os.path.join(out_dir, base_name + ".txt")
    df.to_csv(txt_path, sep="\t", index=False, encoding="utf-8-sig")
    return txt_path


def find_desktop() -> str:
    """跨平台找使用者桌面：支援 Windows / Mac / Linux、中英文、有無 OneDrive"""
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(home, "OneDrive", "桌面"),
        os.path.join(home, "OneDrive", "Desktop"),
        os.path.join(home, "OneDrive - Personal", "桌面"),
        os.path.join(home, "Desktop"),
        os.path.join(home, "桌面"),
    ]
    for c in candidates:
        if os.path.isdir(c):
            return c
    print(f"找不到桌面資料夾，改用家目錄: {home}")
    return home


def ask_inputs():
    print("=" * 60)
    print("  MOPS 合併財報下載器")
    print("=" * 60)

    def _ask(prompt: str) -> str:
        return input(prompt).strip().lstrip("\ufeff").strip()

    # 支援多家公司，逗號分隔
    co_id_in = _ask("請輸入公司股票代號 (可多選，例如 2330,2454,2317): ")
    co_ids = [c.strip() for c in co_id_in.split(",") if c.strip()]
    if not co_ids:
        sys.exit("未輸入股票代號，結束。")

    year_in = _ask("請輸入年度 (西元 2024 或民國 113 都可): ")
    if not year_in.isdigit():
        sys.exit("年度格式錯誤，結束。")
    y = int(year_in)
    roc_year = str(y - 1911) if y > 1911 else str(y)

    print("季別: 1=Q1, 2=Q2, 3=Q3, 4=Q4")
    season_in = _ask("請輸入要抓的季 (可多選，例如 1,2,3,4 或單一 4): ")
    seasons = [s.strip() for s in season_in.split(",") if s.strip() in {"1", "2", "3", "4"}]
    if not seasons:
        sys.exit("未選擇任何季別，結束。")

    return co_ids, roc_year, seasons


def main():
    co_ids, roc_year, seasons = ask_inputs()

    total_ok, total_fail = 0, 0

    for co_id in co_ids:
        out_root = os.path.join(find_desktop(), "mops_reports", f"{co_id}_民國{roc_year}")
        os.makedirs(out_root, exist_ok=True)
        print(f"\n{'=' * 60}")
        print(f"  公司: {co_id}  |  輸出資料夾: {os.path.abspath(out_root)}")
        print(f"{'=' * 60}")

        ok_count, fail_count = 0, 0

        for season in seasons:
            for endpoint, report_name in REPORTS:
                tag = f"{co_id} {roc_year}Q{season} {report_name}"
                print(f"→ 抓取 {tag} ...", end=" ", flush=True)
                try:
                    html = fetch_report(endpoint, co_id, roc_year, f"0{season}")
                    df = parse_main_table(html)
                    if df is None:
                        print("查無資料 (公司/季別可能尚未公告)")
                        fail_count += 1
                        continue
                    base = f"{co_id}_民國{roc_year}Q{season}_{report_name}"
                    txt_path = save_txt(df, out_root, base)
                    print(f"OK  rows={df.shape[0]}  cols={df.shape[1]}")
                    ok_count += 1
                except Exception as e:
                    print(f"失敗: {e}")
                    fail_count += 1
                time.sleep(1.2)  # 禮貌延遲，避免被擋

        print(f"\n[{co_id}] 成功 {ok_count} 份 / 失敗或查無 {fail_count} 份")
        total_ok += ok_count
        total_fail += fail_count

    print("\n" + "=" * 60)
    print(f"全部完成: 共成功 {total_ok} 份 / 失敗或查無 {total_fail} 份")
    print("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n使用者中斷")
    finally:
        if sys.stdin.isatty():
            input("\n按 Enter 鍵結束...")

