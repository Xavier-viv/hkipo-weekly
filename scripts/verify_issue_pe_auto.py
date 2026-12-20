#!/usr/bin/env python3
"""Regression checks for automatic HKEX issue P/E extraction."""

from __future__ import annotations

from datetime import date

from fetch_data import Listing, derive_issue_pe_record, hkex_active_stock_ids


CASES = (
    ("02437", "坦博尔", "2026-12-07", "2026-12-15", "9.4x"),
    ("07682", "保济元和", "2026-12-08", "2026-12-16", "10.7x"),
    ("06800", "晶存科技", "2026-12-10", "2026-12-18", "22.7x"),
    ("03275", "常州微亿智造科技股份有限公司", "2026-11-23", "2026-12-04", "760.3x"),
    ("01821", "中旅港澳文旅控股有限公司", "2026-10-30", "2026-11-26", "—（介绍上市）"),
    ("09941", "北京先通国际医药科技股份有限公司", "2026-11-16", "2026-11-24", "NM（亏损）"),
    ("09621", "远信储能", "2026-10-30", "2026-11-09", "22.3x"),
    ("06731", "本末科技", "2026-09-21", "2026-09-29", "NM（亏损）"),
    ("09607", "彤程新材", "2026-09-21", "2026-09-29", "46.2x"),
    ("03757", "罗博特科", "2026-09-21", "2026-09-29", "NM（亏损）"),
    ("03228", "景旺电子", "2026-09-21", "2026-09-29", "52.7x"),
    ("01256", "奕斯伟计算", "2026-09-28", "2026-10-09", "NM（亏损）"),
)


def main() -> None:
    stock_ids = hkex_active_stock_ids()
    for code, name, prospectus_date, listing_date, expected in CASES:
        listing = Listing(
            code=code,
            name=name,
            prospectus_date=date.fromisoformat(prospectus_date),
            listing_date=date.fromisoformat(listing_date),
            sponsors="",
            funds_hkd=0 if code == "01821" else 1,
            offer_price={"02437": 11.00, "07682": 1.32, "06800": 218.00}.get(code, 0),
        )
        record = derive_issue_pe_record(listing, stock_ids[code])
        actual = record["display"]
        if code == "07682" and (record["fiscalYear"] != 2026 or "7,122.8万港元" not in record["basis"]):
            raise RuntimeError("07682: expected FY March 2026 profit attributable to owners in HKD")
        if actual != expected:
            raise RuntimeError(f"{code}: expected {expected}, got {actual}")
        print(f"{code}: {actual}")


if __name__ == "__main__":
    main()
