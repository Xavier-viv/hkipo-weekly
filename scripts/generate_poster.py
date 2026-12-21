#!/usr/bin/env python3
"""Generate the shareable long PNG. The QR code always points to this site."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
W, H = 1080, 3400
C = {
    "ruby": "#8b1a2b", "red": "#c41230", "burgundy": "#590d1a",
    "cream": "#fff7e9", "cream2": "#f3ddbd", "ivory": "#f5f2ef",
    "white": "#ffffff", "ink": "#182235", "muted": "#687487",
    "line": "#e4e7ec", "blue": "#405a7a", "green": "#078f6b",
}


def font_path(bold: bool) -> str:
    env_name = "POSTER_FONT_BOLD" if bold else "POSTER_FONT_REGULAR"
    candidates = [
        os.environ.get(env_name),
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    raise RuntimeError("No suitable poster font found. Install Noto Sans CJK or set POSTER_FONT_REGULAR/BOLD.")


REGULAR = None
BOLD = None


def f(size: int, bold: bool = False):
    global REGULAR, BOLD
    if REGULAR is None:
        REGULAR, BOLD = font_path(False), font_path(True)
    return ImageFont.truetype(BOLD if bold else REGULAR, size)


def pct(value, digits=1):
    if value is None:
        return "—"
    return f"{'+' if value > 0 else ''}{value * 100:.{digits}f}%"


def money(value):
    return f"HK${value:,.1f}亿"


def short_date(value):
    return value[5:].replace("-", ".")


def rr(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def text(draw, xy, value, size, fill=C["ink"], bold=False, anchor="la"):
    draw.text(xy, str(value), font=f(size, bold), fill=fill, anchor=anchor)


def fit_text(draw, value, box, size, fill=C["ink"], bold=False, max_lines=2, spacing=5):
    x1, y1, x2, _ = box
    chars = list(str(value))
    lines, line = [], ""
    font = f(size, bold)
    for char in chars:
        trial = line + char
        if draw.textlength(trial, font=font) > x2 - x1 and line:
            lines.append(line)
            line = char
        else:
            line = trial
    if line:
        lines.append(line)
    draw.multiline_text((x1, y1), "\n".join(lines[:max_lines]), font=font, fill=fill, spacing=spacing)


def vertical_gradient(image, top, bottom, y1, y2):
    top_rgb = tuple(int(top[i:i+2], 16) for i in (1, 3, 5))
    bottom_rgb = tuple(int(bottom[i:i+2], 16) for i in (1, 3, 5))
    for y in range(y1, y2):
        t = (y - y1) / max(1, y2 - y1 - 1)
        color = tuple(round(a + (b - a) * t) for a, b in zip(top_rgb, bottom_rgb))
        ImageDraw.Draw(image).line((0, y, W, y), fill=color)


def adviser_layout(item):
    """Calculate the actual row height before drawing. Keep complete legal names."""
    team = item.get("advisers") or {}
    labels = []
    font = f(14)

    def lines(value, width):
        parts = []
        for name in value.split(" / "):
            line = ""
            for char in name:
                if line and font.getlength(line + char) > width:
                    parts.append(line)
                    line = ""
                line += char
            parts.append(line)
        return parts

    left = 14
    for title, value in (("保荐人", item.get("sponsors") or "—"), ("申报会计师", team.get("accountant", "待核验"))):
        labels.append((92, left, title, True))
        for line in lines(value, 245):
            labels.append((176, left, line, False))
            left += 21
        left += 5

    for x, title in ((456, "律师"), (506, "发行人"), (760, "保荐人及承销商")):
        labels.append((x, 14, title, True))
    right = 40
    for key, title in (("HK", "香港"), ("Mainland", "内地"), ("Cayman", "开曼")):
        if key == "Cayman" and not (team.get("issuerCayman") or team.get("sponsorCayman")):
            continue
        labels.append((456, right, title, False))
        row_count = 1
        for side, x in (("issuer", 506), ("sponsor", 760)):
            value = team.get(side + key, "—" if key == "Cayman" else "待核验")
            names = lines(value, 238)
            row_count = max(row_count, len(names))
            for j, line in enumerate(names):
                labels.append((x, right + j * 21, line, False))
        right += row_count * 21 + 4
    return max(left, right) + 6, labels


def generate(report, site_url, output):
    weekly = report["issuance"]["weekly"]
    teams = [adviser_layout(item) for item in weekly["companies"]]
    listing_table_height = max(170, 110 + sum(60 + height for height, _ in teams))
    image = Image.new("RGB", (W, H + listing_table_height), C["ivory"])
    draw = ImageDraw.Draw(image)
    vertical_gradient(image, C["burgundy"], C["red"], 0, 520)
    draw.ellipse((760, -320, 1280, 200), outline="#a85c68", width=2)
    text(draw, (68, 62), "HONG KONG IPO MARKET", 18, C["white"], True)
    text(draw, (68, 112), "港股市场", 58, C["white"], True, "lt")
    rr(draw, (48, 178, 770, 292), 0, C["cream"])
    text(draw, (72, 235), "审核动态周报", 72, "#711322", True, "lm")
    period = f"{short_date(report['meta']['weekStart'])}—{short_date(report['meta']['weekEnd'])}"
    text(draw, (68, 338), period, 38, C["white"], True, "lm")
    text(draw, (360, 338), f"数据截至 {report['meta']['asOf']}", 20, "#efd6db", anchor="lm")
    draw.line((68, 382, 1012, 382), fill="#b96976", width=1)
    headline = f"本周 {weekly['count']} 家上市   {len(report['hkex']['weeklyPhips'])} 宗通过聆讯"
    text(draw, (68, 451), headline, 24, C["white"], True, "lm")
    qr = qrcode.make(site_url, box_size=3, border=4).convert("RGB")
    if qr.width > 130:
        raise RuntimeError("Site URL is too long for the poster QR panel")
    image.paste(qr, (1012 - qr.width, 451 - qr.height // 2))
    text(draw, (990 - qr.width, 451), "扫码查看周报", 17, C["white"], True, "rm")

    y = 570
    def section(index, title_value, subtitle):
        nonlocal y
        rr(draw, (58, y, 124, y + 66), 17, C["ruby"])
        text(draw, (91, y + 42), index, 22, C["white"], True, "mm")
        text(draw, (146, y + 3), title_value, 38, C["ink"], True, "lt")
        text(draw, (146, y + 58), subtitle, 17, C["muted"], anchor="lt")
        y += 105

    section("01", "发行上市情况", "港交所官方发行和行情数据")
    rr(draw, (58, y, 1022, y + listing_table_height), 24, C["white"], C["line"])
    text(draw, (84, y + 22), "本周新上市及中介机构", 21, C["ruby"], True)
    text(draw, (988, y + 22), f"{weekly['count']}家", 18, C["ruby"], True, "ra")
    for label, x in zip(("公司", "行业", "募资额", "发行市盈率", "首日涨跌"), (92, 321, 506, 682, 875)):
        text(draw, (x, y + 61), label, 15, C["muted"], True)
    draw.line((86, y + 89, 994, y + 89), fill=C["line"])
    yy = y + 116
    if not teams:
        text(draw, (92, yy), "本周无新上市公司", 16, C["muted"])
    for item, (height, labels) in zip(weekly["companies"], teams):
        fit_text(draw, item.get("shortName") or item["name"], (92, yy - 13, 308, yy + 15), 19, bold=True, max_lines=1)
        text(draw, (321, yy), item.get("industry", "其他"), 16, C["ruby"], True, "lm")
        text(draw, (506, yy), money(item["fundraisingHkd100m"]) if item["offerPrice"] > 0 else "—", 18, bold=True, anchor="lm")
        text(draw, (682, yy), item["issuePeDisplay"], 18, C["ruby"], True, "lm")
        return_value = item["firstDayReturn"]
        return_color = C["muted"] if not return_value else C["red"] if return_value > 0 else C["green"]
        text(draw, (875, yy), pct(return_value), 18, return_color, True, "lm")
        top = yy + 22
        rr(draw, (76, top, 1004, top + height), 12, "#faf7f5")
        draw.line((435, top + 12, 435, top + height - 12), fill="#e5d9d5")
        for x, dy, value, heading in labels:
            text(draw, (x, top + dy), value, 14, C["ruby"] if heading else C["ink"], heading, "lt")
        yy += height + 60
    y += listing_table_height + 30
    rr(draw, (58, y, 1022, y + 205), 24, C["white"], C["line"])
    text(draw, (84, y + 18), "年内概览", 20, C["ruby"], True)
    rr(draw, (84, y + 60, 362, y + 164), 16, C["ruby"])
    text(draw, (106, y + 73), "累计募资", 15, "#f0c9cf", anchor="lt")
    text(draw, (106, y + 105), money(report["issuance"]["annual"]["fundraisingHkd100m"]), 25, C["white"], True, "lt")
    rr(draw, (382, y + 60, 602, y + 164), 16, "#fafbfc", C["line"])
    text(draw, (404, y + 73), "IPO / 介绍上市", 14, C["muted"], anchor="lt")
    text(draw, (404, y + 102), f"{report['issuance']['annual']['count']}家", 30, C["ruby"], True, "lt")
    rr(draw, (622, y + 60, 998, y + 185), 16, "#fafbfc", C["line"])
    text(draw, (644, y + 69), "年内涨幅前五", 14, C["muted"], True)
    for idx, item in enumerate(report["issuance"]["annual"]["topPerformers"][:5]):
        text(draw, (644, y + 93 + idx * 17), f"{idx + 1}  {(item.get('shortName') or item['name'])[:16]} · {item.get('industry', '其他')}", 12, bold=True)
        text(draw, (980, y + 93 + idx * 17), pct(item["latestReturn"]), 12, C["ruby"], True, "ra")
    y += 240

    section("02", "联交所审核动态", "主板＋GEM工作量及本周文件节点")
    rr(draw, (58, y, 508, y + 350), 24, C["white"], C["line"])
    text(draw, (84, y + 40), "主板＋GEM审核工作量", 18, C["ruby"], True)
    text(draw, (480, y + 43), "截至 " + report["hkex"]["officialWorkload"]["asOf"], 14, C["muted"], anchor="ra")
    text(draw, (280, y + 175), report["hkex"]["officialWorkload"]["underProcessing"], 58, C["blue"], True, "mm")
    text(draw, (280, y + 215), "宗处理中", 15, C["muted"], True, "mm")
    text(draw, (90, y + 278), f"公开有效申请 {report['hkex']['activeCount']}宗", 15, C["blue"], True)
    text(draw, (90, y + 310), f"年内纳入处理 {report['hkex']['officialWorkload']['processed']}宗", 15, C["ruby"], True)
    text(draw, (310, y + 310), f"已获批尚待上市 {report['hkex']['officialWorkload']['approvedPending']}宗", 15, C["muted"], True)
    for box_y, number, title_value, records in (
        (y, len(report["hkex"]["weeklyPhips"]), "本周通过聆讯", report["hkex"]["weeklyPhips"]),
        (y + 180, len(report["hkex"]["weeklyApplicationProofs"]), "本周申请版本", report["hkex"]["weeklyApplicationProofs"]),
    ):
        rr(draw, (530, box_y, 1022, box_y + 160), 24, C["white"], C["line"])
        text(draw, (562, box_y + 80), number, 50, C["ruby"], True, "lm")
        text(draw, (636, box_y + 24), title_value, 19, C["ruby"], True)
        names = [f"{x['company']}（{x.get('industry', '其他')}）" for x in records]
        if 1 <= len(names) <= 3 and all(f(14, True).getlength(s) <= 354 for s in names):
            for i, name in enumerate(names):
                text(draw, (636, box_y + 60 + 25 * i), name, 14, bold=True)
        else:
            fit_text(draw, " · ".join(names) or "暂无", (636, box_y + 60, 990, box_y + 145), 14, bold=True, max_lines=4)
    y += 410

    section("03", "中国证监会备案进度", "最新备案情况表时点数据")
    statuses = report["csrc"].get("statusCounts", {})
    stats = (("备案表记录", report["csrc"]["recordCount"]), ("状态：已接收", statuses.get("已接收", 0)), ("状态：征求意见", statuses.get("征求意见", 0)), ("状态：补充材料", statuses.get("补充材料", 0)))
    for idx, (label, value) in enumerate(stats):
        x = 58 + idx * 241
        rr(draw, (x, y, x + 224, y + 104), 17, C["ruby"])
        text(draw, (x + 18, y + 17), label, 14, "#f2cbd1", anchor="lt")
        text(draw, (x + 18, y + 49), f"{value}项", 30, C["white"], True, anchor="lt")
    y += 134
    rr(draw, (58, y, 558, y + 430), 24, C["white"], C["line"])
    text(draw, (84, y + 42), "当前状态分布", 20, C["ruby"], True)
    entries = sorted(statuses.items(), key=lambda x: x[1], reverse=True)
    maximum = max([v for _, v in entries] or [1])
    for idx, (label, value) in enumerate(entries):
        yy = y + 105 + idx * 76
        text(draw, (84, yy - 7), label, 16, bold=True, anchor="lm")
        rr(draw, (190, yy - 19, 470, yy + 5), 12, "#f0e5e7")
        rr(draw, (190, yy - 19, 190 + 280 * value / maximum, yy + 5), 12, C["ruby"])
        text(draw, (535, yy - 7), f"{value}项", 16, C["ruby"], True, "rm")
    rr(draw, (580, y, 1022, y + 430), 24, C["white"], C["line"])
    text(draw, (606, y + 42), "本周新增已接收", 20, C["ruby"], True)
    text(draw, (996, y + 42), f"{len(report['csrc']['weeklyNewReceived'])}项", 17, C["ruby"], True, "ra")
    for idx, item in enumerate(report["csrc"]["weeklyNewReceived"][:11]):
        text(draw, (606, y + 88 + idx * 30), item["company"][:21], 13, bold=True)
        text(draw, (850, y + 88 + idx * 30), item.get("industry", "其他"), 11, C["ruby"], True)
        text(draw, (994, y + 88 + idx * 30), item["receivedOn"], 12, C["muted"], anchor="ra")
    y += 485

    section("04", "IPO发行窗口观察", "排队、行情、估值和市场情绪")
    decision = report["decision"]
    market = decision["market"]
    valuation = decision["valuation"]
    sentiment = decision["sentiment"]
    congestion = decision["congestion"]
    rr(draw, (58, y, 1022, y + 82), 18, C["ruby"])
    text(draw, (82, y + 11), "本周窗口变化", 13, "#efcbd1", True)
    fit_text(draw, decision["windowSummary"], (82, y + 34, 998, y + 80), 18, C["white"], True, max_lines=2, spacing=1)
    cards = [
        ("申报拥挤度", f"{congestion['underProcessing']}宗 · {congestion['label']}", f"公开{congestion['publicVisible']}宗 · 年内新申请/上市{congestion['newApplicationToListingRatio']:.1f}x · {congestion['medianApplicationToHearingBundleDays']}天"),
        ("二级市场", f"恒指 {pct(market['hsiWeeklyReturn'])}", f"国企指数{pct(market['hsceiWeeklyReturn'])} · 周五成交额环比{pct(market['turnoverWeeklyChange'])}"),
        ("估值水平 · " + valuation["asOf"], f"可选消费 {valuation['consumerDiscretionaryPe']:.1f}x", f"恒指{valuation['hsiPe']:.1f}x · 恒科{valuation['hstechPe']:.1f}x"),
        ("市场情绪", f"新股中位数 {pct(sentiment['weeklyIpoMedianReturn'])}", (f"上涨比例{sentiment['weeklyIpoPositiveRatio']*100:.0f}% · 涨跌证券比{market['advanceDeclineRatio']:.2f}" if sentiment.get('weeklyIpoPositiveRatio') is not None else f"上涨比例— · 涨跌证券比{market['advanceDeclineRatio']:.2f}")),
    ]
    for idx, (label, value, detail) in enumerate(cards):
        col, row = idx % 2, idx // 2
        x1 = 58 + col * 490
        yy = y + 104 + row * 132
        rr(draw, (x1, yy, x1 + 472, yy + 112), 17, C["white"], C["line"])
        text(draw, (x1 + 20, yy + 17), label, 13, C["muted"], True, "lt")
        text(draw, (x1 + 20, yy + 41), value, 24, C["ruby"], True, "lt")
        text(draw, (x1 + 20, yy + 82), detail, 12, C["muted"], anchor="lt")
    footer_y = y + 104 + 132 + 112 + 45
    footer_bottom = footer_y + 110
    if footer_bottom > image.height:
        raise RuntimeError(f"Poster content exceeds canvas: {footer_bottom} > {image.height}")
    draw.rectangle((0, footer_y, W, footer_bottom), fill=C["ink"])
    text(draw, (58, footer_y + 43), "港股市场审核动态周报", 15, C["white"], True)
    text(draw, (58, footer_y + 75), "仅供信息参考，不构成投资建议", 12, "#aab4c5")
    text(draw, (1020, footer_y + 75), report["meta"]["asOf"], 12, "#aab4c5", anchor="ra")
    output.parent.mkdir(parents=True, exist_ok=True)
    image.crop((0, 0, W, footer_bottom)).save(output, "PNG", optimize=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=str(ROOT / "data" / "report.json"))
    parser.add_argument("--output", default=str(ROOT / "poster.png"))
    parser.add_argument("--site-url", required=True, help="Canonical URL encoded in the QR code")
    parser.add_argument("--archive-dir", default=str(ROOT / "archive"))
    args = parser.parse_args()
    report = json.loads(Path(args.input).read_text(encoding="utf-8"))
    output_path = Path(args.output)
    generate(report, args.site_url, output_path)
    archive_dir = Path(args.archive_dir)
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_path = archive_dir / f"{report['meta']['asOf']}.png"
    if output_path.resolve() != archive_path.resolve():
        shutil.copy2(output_path, archive_path)
    entries = []
    for image_path in sorted(archive_dir.glob("????-??-??.png"), reverse=True):
        entries.append({"date": image_path.stem, "file": image_path.name})
    (archive_dir / "index.json").write_text(
        json.dumps({"reports": entries}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"output": args.output, "archive": str(archive_path), "siteUrl": args.site_url}, ensure_ascii=False))


if __name__ == "__main__":
    main()

