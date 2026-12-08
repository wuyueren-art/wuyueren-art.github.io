#!/usr/bin/env python3
"""
全自动同步大乐透与双色球最新开奖数据，并重新注入生成单文件版 index.html。
供 GitHub Actions 每晚定时任务及本地一键更新共同调用。
"""

import datetime
import json
import pathlib
import re
import statistics
import time
import urllib.request

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent


def fetch_html(url: str, retries: int = 3) -> str:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("gbk", errors="ignore")
        except Exception as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(1.5 * (2 ** attempt))
    raise RuntimeError(f"抓取失败 {url}: {last_err}")


def parse_dlt(text: str):
    rows = re.findall(r"<tr class=[\"']t_tr1[\"']>(.*?)</tr>", text, re.S)
    records = []
    for r in rows:
        tds = [re.sub(r"<.*?>|&nbsp;|,", "", td).strip() for td in re.findall(r"<td.*?>(.*?)</td>", r, re.S)]
        if len(tds) >= 16 and re.match(r"^\d{5}$", tds[1]):
            records.append([
                tds[1],
                tds[15],
                sorted(int(x) for x in tds[2:7]),
                sorted(int(x) for x in tds[7:9]),
                int(tds[10]) if tds[10].isdigit() else 0,
                int(tds[11]) if tds[11].isdigit() else 0,
            ])
    records.sort(key=lambda x: x[0])
    return records


def parse_ssq(text: str):
    rows = re.findall(r"<tr class=[\"']t_tr1[\"']>(.*?)</tr>", text, re.S)
    records = []
    for r in rows:
        tds = [re.sub(r"<.*?>|&nbsp;|,", "", td).strip() for td in re.findall(r"<td.*?>(.*?)</td>", r, re.S)]
        if len(tds) >= 17 and re.match(r"^\d{5}$", tds[1]):
            records.append([
                tds[1],
                tds[16],
                sorted(int(x) for x in tds[2:8]),
                [int(tds[8])],
                int(tds[11]) if tds[11].isdigit() else 0,
                int(tds[12]) if tds[12].isdigit() else 0,
            ])
    records.sort(key=lambda x: x[0])
    return records


def update_site_html(html_path: pathlib.Path, bundle: dict):
    html = html_path.read_text(encoding="utf-8")
    payload = "window.LOTTERY_HISTORY = " + json.dumps(bundle, ensure_ascii=False, separators=(",", ":")) + ";"
    pattern = r"<!-- DATA_BUNDLE_START -->.*?<!-- DATA_BUNDLE_END -->"
    replacement = f"<!-- DATA_BUNDLE_START -->\n  <script>{payload}</script>\n  <!-- DATA_BUNDLE_END -->"
    if not re.search(pattern, html, re.S):
        raise RuntimeError("index.html 中未找到 DATA_BUNDLE 占位标记")
    new_html = re.sub(pattern, lambda _: replacement, html, flags=re.S)
    html_path.write_text(new_html, encoding="utf-8")


def main():
    dlt_url = "https://datachart.500.com/dlt/history/newinc/history.php?start=07001&end=29999"
    ssq_url = "https://datachart.500.com/ssq/history/newinc/history.php?start=03001&end=29999"

    dlt_draws = parse_dlt(fetch_html(dlt_url))
    ssq_draws = parse_ssq(fetch_html(ssq_url))

    if len(dlt_draws) < 2000 or len(ssq_draws) < 2000:
        raise RuntimeError(f"抓取期数异常，中止覆盖: dlt={len(dlt_draws)}, ssq={len(ssq_draws)}")

    tz_cn = datetime.timezone(datetime.timedelta(hours=8))
    synced_at = datetime.datetime.now(tz_cn).strftime("%Y-%m-%d %H:%M")

    bundle = {
        "syncedAt": synced_at,
        "dltDraws": dlt_draws,
        "ssqDraws": ssq_draws,
    }

    for name in ("index.html", "fused.html"):
        target_html = ROOT_DIR / name
        if target_html.exists():
            update_site_html(target_html, bundle)
    print(
        f"[{synced_at}] Synced OK: DLT={len(dlt_draws)} (latest {dlt_draws[-1][0]} {dlt_draws[-1][1]}), "
        f"SSQ={len(ssq_draws)} (latest {ssq_draws[-1][0]} {ssq_draws[-1][1]})"
    )


if __name__ == "__main__":
    main()
