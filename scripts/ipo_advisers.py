"""Read the parties section of a final Chinese HKEX listing document."""

import re
from urllib.parse import urlencode, urljoin, urlparse

from lxml import html
from opencc import OpenCC
import pypdfium2 as pdfium


_SIMPLIFY = OpenCC("t2s")
_PARTIES = re.compile(r"参与.{0,10}(?:发售|上市|发行).{0,6}(?:各方|人士|有关方)")
_ROLE = re.compile(
    r"^(?P<issuer>(?:本公司|公司|发行人)[的之]?法律顾问)"
    r"|^(?P<sponsor>(?:独家|联席|联合)?保荐人(?:[及和、与]\s*(?:包销商|承销商))?[的之]?法律顾问)"
    r"|^(?P<accountant>(?:核数师[及和兼、])?申报会计师(?:[及和兼、]核数师)?)", re.M
)
# Match whole general-law headings, never a geographic word inside a litigation,
# data protection, sanctions or business-operations mandate.
_SCOPE = re.compile(
    r"^(?:有关|关于|就)?(?P<place>香港|中国内地|中国大陆|中国|内地|开曼群岛)"
    r"(?:及美国|和美国|、美国)?(?:法律|法例|法)"
    r"(?:方面|及有关中国数据合规事宜)?[：:]\s*", re.M
)
_LAW_FIRM = re.compile(
    r"(?:[\u3400-\u9fff·‧•（）()、]{1,38}(?:律师事务所|律师行|律师楼)(?:有限法律责任合伙)?"
    r"|诺顿罗氏香港)"
)
_ACCOUNTANT = re.compile(r"[\u3400-\u9fff·‧•（）、]{1,30}会计师(?:事务所|行)(?:有限公司)?")
FIELDS = ("issuerHK", "issuerMainland", "sponsorHK", "sponsorMainland", "accountant")


def find_document(company, stock_id, title_search, fetch):
    """Identify the Chinese original by stock ID, publication date and document type."""
    day = company["prospectusDate"].replace("-", "")
    query = urlencode({
        "category": 0, "documentType": -1, "lang": "ZH", "market": "SEHK",
        "searchType": 0, "stockId": stock_id, "from": day, "to": day,
        "t1code": -2, "t2Gcode": -2, "t2code": -2,
    })
    doc = html.fromstring(fetch(f"{title_search}?{query}", attempts=3).decode("utf-8"))
    choices = set()
    for row in doc.xpath("//tr"):
        label = re.sub(r"\s+", "", row.text_content())
        if "上市文件" not in label or not re.search("全球發售|介紹方式|以介紹形式", label):
            continue
        for href in row.xpath('.//a[contains(@href,".pdf")]/@href'):
            url = urljoin(title_search, href)
            parts = urlparse(url)
            if (parts.scheme == "https" and parts.hostname == "www1.hkexnews.hk"
                    and parts.path.startswith("/listedco/listconews/sehk/") and parts.path.endswith(".pdf")):
                choices.add(url)
    if len(choices) != 1:
        raise ValueError(f"found {len(choices)} Chinese listing documents on {day}")
    return choices.pop()


def _section(doc, code):
    def page(i):
        p = doc[i]
        text = p.get_textpage().get_text_bounded()
        return "\n".join(re.sub(r"\s+", "", line) for line in text.splitlines() if line.strip())

    cover = "".join(page(i) for i in range(min(3, len(doc)))).replace("\n", "")
    if not re.search(r"(?:股份代號|股份代碼|股票代號|股票代碼)[：:]?0*" + str(int(code)) + r"(?!\d)", cover):
        raise ValueError("stock code missing or inconsistent on cover")
    start, end = 0, min(len(doc), 180)
    for mark in doc.get_toc():
        dest = mark.get_dest()
        if not dest:
            continue
        pos = dest.get_index()
        if start and pos > start and mark.level == 0:
            end = pos
            break
        if _PARTIES.search(_SIMPLIFY.convert(re.sub(r"\s+", "", mark.get_title()))):
            start = pos
            end = min(pos + 40, len(doc))
    pages = {}
    for i in range(start, end):
        raw = page(i)
        if start or _PARTIES.search(_SIMPLIFY.convert(raw[:90] + raw[-90:])):
            pages[i + 1] = _SIMPLIFY.convert(raw)
    if not pages:
        raise ValueError("no parties section in listing document")
    return pages


def parse_parties(pages):
    """Separate issuer and sponsor mandates. Retain page numbers for the audit trail."""
    text = "\n".join(pages.values())
    matches = list(_ROLE.finditer(text))
    if not {"issuer", "sponsor", "accountant"}.issubset({m.lastgroup for m in matches}):
        raise ValueError("incomplete or unrecognised parties section")
    names = {}
    for i, role in enumerate(matches):
        chunk = text[role.end():matches[i+1].start() if i+1 < len(matches) else None].lstrip("：:\n")
        if role.lastgroup == "accountant":
            name = chunk.split("\n", 1)[0]
            if _ACCOUNTANT.fullmatch(name):
                names.setdefault("accountant", []).append(name)
            continue
        for scope in _SCOPE.finditer(chunk):
            place = scope["place"]
            area = {"香港": "HK", "开曼群岛": "Cayman"}.get(place, "Mainland")
            key = role.lastgroup + area
            rows = chunk[scope.end():].splitlines()
            if not rows or not _LAW_FIRM.fullmatch(rows[0]):
                raise ValueError(f"unrecognised law firm for {key}")
            names.setdefault(key, []).append(rows[0])
            for other in rows[1:]:
                if not _LAW_FIRM.fullmatch(other):
                    break
                names[key].append(other)
    result = {key: "、".join(dict.fromkeys(values)) for key, values in names.items()}
    # An overseas issuer may have no separate mainland mandates. Do not treat
    # an unreadable field, or a specialist mandate, as an absent appointment.
    if ("issuerCayman" in result and not re.search(r"(?:中国|内地)(?:大陆|内地)?(?:法律|法例|法)", text)
            and "issuerHK" in result and "sponsorHK" in result):
        result.setdefault("issuerMainland", "未单列")
        result.setdefault("sponsorMainland", "未单列")
    missing = [key for key in FIELDS if not result.get(key)]
    if missing:
        raise ValueError(f"unverified roles {missing}")
    result["pdfPages"] = [i for i, s in pages.items() if re.search(r"法律顾问|申报会计师|律师事务所|律师行", s)]
    return result


def extract_advisers(pdf, code, source):
    if not pdf.startswith(b"%PDF"):
        raise ValueError("HKEX listing document is not a PDF")
    with pdfium.PdfDocument(pdf) as doc:
        return {**parse_parties(_section(doc, code)), "source": source}
