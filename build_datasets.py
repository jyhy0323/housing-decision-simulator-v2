import csv
import json
import pathlib
import statistics
from collections import defaultdict

DOWNLOADS = pathlib.Path(r"c:\Users\82105\OneDrive\바탕 화면\Downloads")
OUT_PATH = pathlib.Path(r"c:\Users\82105\Desktop\housing_app\preloaded_data.js")

RENTAL_FILES = [
    {
        "id": "seoul_2025",
        "name": "서울특별시_전월세가_2025.csv",
        "label": "서울 전월세가 2025",
        "type": "seoul",
        "encoding": "cp949",
        "path": DOWNLOADS / "서울특별시_전월세가_2025.csv",
    },
    {
        "id": "seoul_2024",
        "name": "서울특별시_전월세가_2024.csv",
        "label": "서울 전월세가 2024",
        "type": "seoul",
        "encoding": "cp949",
        "path": DOWNLOADS / "서울특별시_전월세가_2024.csv",
    },
    {
        "id": "seoul_2023",
        "name": "서울특별시_전월세가_2023.csv",
        "label": "서울 전월세가 2023",
        "type": "seoul",
        "encoding": "utf-8-sig",
        "path": DOWNLOADS / "서울특별시_전월세가_2023.csv",
    },
    {
        "id": "seoul_2022",
        "name": "서울특별시_전월세가_2022.csv",
        "label": "서울 전월세가 2022",
        "type": "seoul",
        "encoding": "cp949",
        "path": DOWNLOADS / "서울특별시_전월세가_2022.csv",
    },
    {
        "id": "seoul_2021",
        "name": "서울특별시_전월세가_2021.txt",
        "label": "서울 전월세가 2021",
        "type": "seoul",
        "encoding": "cp949",
        "path": DOWNLOADS / "서울특별시_전월세가_2021.txt",
    },
    {
        "id": "apt_2026",
        "name": "아파트(전월세)_실거래가_20261201142936.csv",
        "label": "아파트 전월세 실거래가 (2026.12)",
        "type": "molit_apt",
        "encoding": "cp949",
        "path": DOWNLOADS / "아파트(전월세)_실거래가_20261201142936.csv",
    },
]


def normalize_area(sigungu_str: str) -> str:
    parts = sigungu_str.strip().split()
    if not parts:
        return "기타"
    if len(parts) >= 3 and (parts[1].endswith("시") and parts[2].endswith("구")):
        return f"{parts[0]} {parts[1]} {parts[2]}"
    if len(parts) >= 2:
        return f"{parts[0]} {parts[1]}"
    return parts[0]


def classify_kind(raw_kind: str, deposit: float, monthly: float) -> str:
    if "전세" in raw_kind and "반전세" not in raw_kind and monthly == 0:
        return "전세"
    if "반전세" in raw_kind or (deposit > 2000 and monthly > 0):
        return "반전세"
    return "월세"


def calc_stats(rows):
    if not rows:
        return {"count": 0, "medDep": 0, "medMon": 0, "medSqm": 0}
    deps = [r[0] for r in rows]
    mons = [r[1] for r in rows]
    sqms = [r[2] for r in rows]
    return {
        "count": len(rows),
        "medDep": round(statistics.median(deps)),
        "medMon": round(statistics.median(mons)),
        "medSqm": round(statistics.median(sqms), 1),
    }


def process_rental_file(spec):
    fp = spec["path"]
    enc = spec["encoding"]
    raw_count = 0
    valid_count = 0

    # area -> kind -> list of (dep, mon, sqm)
    buckets = defaultdict(lambda: {"전세": [], "반전세": [], "월세": []})
    samples_by_area = defaultdict(list)

    with open(fp, "r", encoding=enc, errors="replace") as f:
        reader = csv.reader(f)
        if spec["type"] == "seoul":
            header = next(reader)
            idx_gu = header.index("자치구명")
            idx_kind = header.index("전월세구분")
            idx_sqm = header.index("임대면적")
            idx_dep = header.index("보증금(만원)")
            idx_mon = header.index("임대료(만원)")
            idx_ren = header.index("신규계약구분")

            for row in reader:
                raw_count += 1
                if len(row) <= idx_ren:
                    continue
                try:
                    sqm = float(row[idx_sqm])
                    dep = float(row[idx_dep].replace(",", "") or 0)
                    mon = float(row[idx_mon].replace(",", "") or 0)
                except ValueError:
                    continue

                ren = row[idx_ren].strip()
                if ren and ren != "신규":
                    continue
                if not (0 < sqm <= 40 and dep > 0):
                    continue

                raw_kind = row[idx_kind].strip()
                if "전세" in raw_kind and "반전세" not in raw_kind:
                    if mon != 0:
                        continue
                else:
                    if mon <= 0:
                        continue

                kind = classify_kind(raw_kind, dep, mon)
                gu = row[idx_gu].strip()
                area = f"서울특별시 {gu}" if gu and not gu.startswith("서울") else (gu or "서울특별시")

                valid_count += 1
                buckets[area][kind].append((dep, mon, sqm))
                if len(samples_by_area[area]) < 6:
                    samples_by_area[area].append({
                        "area": area,
                        "areaSqm": round(sqm, 1),
                        "renewType": "신규",
                        "kind": kind,
                        "deposit": round(dep),
                        "monthly": round(mon),
                    })

        elif spec["type"] == "molit_apt":
            header = None
            for row in reader:
                if row and "시군구" in row and ("전용면적(㎡)" in row or "계약면적(㎡)" in row):
                    header = row
                    break
            if not header:
                raise RuntimeError(f"Header not found in {fp}")

            idx_area = header.index("시군구")
            idx_kind = header.index("전월세구분")
            sqm_col = "전용면적(㎡)" if "전용면적(㎡)" in header else "계약면적(㎡)"
            idx_sqm = header.index(sqm_col)
            idx_dep = header.index("보증금(만원)")
            idx_mon = header.index("월세금(만원)")
            idx_ren = header.index("계약구분")

            for row in reader:
                raw_count += 1
                if len(row) <= idx_ren:
                    continue
                try:
                    sqm = float(row[idx_sqm])
                    dep = float(row[idx_dep].replace(",", "") or 0)
                    mon = float(row[idx_mon].replace(",", "") or 0)
                except ValueError:
                    continue

                ren = row[idx_ren].strip()
                if ren != "신규":
                    continue
                if not (0 < sqm <= 40 and dep > 0):
                    continue

                raw_kind = row[idx_kind].strip()
                if "전세" in raw_kind and "반전세" not in raw_kind:
                    if mon != 0:
                        continue
                else:
                    if mon <= 0:
                        continue

                kind = classify_kind(raw_kind, dep, mon)
                area = normalize_area(row[idx_area])

                valid_count += 1
                buckets[area][kind].append((dep, mon, sqm))
                if len(samples_by_area[area]) < 6:
                    samples_by_area[area].append({
                        "area": area,
                        "areaSqm": round(sqm, 1),
                        "renewType": "신규",
                        "kind": kind,
                        "deposit": round(dep),
                        "monthly": round(mon),
                    })

    areas_out = {}
    for area, kind_map in sorted(buckets.items()):
        areas_out[area] = {
            "전세": calc_stats(kind_map["전세"]),
            "반전세": calc_stats(kind_map["반전세"]),
            "월세": calc_stats(kind_map["월세"]),
            "samples": samples_by_area[area],
        }

    print(f"[DONE] {spec['name']}: raw={raw_count:,}, valid={valid_count:,}, areas={len(areas_out)}")
    return {
        "id": spec["id"],
        "name": spec["name"],
        "label": spec["label"],
        "rawCount": raw_count,
        "validCount": valid_count,
        "areas": areas_out,
    }


def process_loan_rates():
    fp = DOWNLOADS / "예금은행 대출금리(신규취급액 기준)_01145154.csv"
    rates = {}
    latest_period = ""
    with open(fp, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader)
        latest_period = header[-1].strip()
        for row in reader:
            if len(row) < 5:
                continue
            item = row[1].strip()
            val_str = row[-1].strip()
            try:
                val = float(val_str)
            except ValueError:
                continue
            if "전세자금대출" in item:
                rates["jeonseLoanRate"] = val
            elif item.startswith("대출평균"):
                rates["avgLoanRate"] = val
            elif item == "가계대출":
                rates["householdLoanRate"] = val
            elif item == "주택담보대출":
                rates["mortgageRate"] = val
    rates["period"] = latest_period
    rates["fileName"] = fp.name
    return rates


def process_household_income():
    fp = DOWNLOADS / "가구특성별_소득원천별_가구소득_20261201145615.csv"
    income_stats = {"fileName": fp.name, "items": []}
    targets = {
        "(가구원수) 1인": "1인가구",
        "(가구주 연령) 29세 이하": "29세 이하",
        "(가구주 연령) 30-39세": "30~39세",
        "(가구주 연령) 39세 이하": "39세 이하",
        "전체": "전체 가구",
    }
    with open(fp, "r", encoding="cp949") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) < 4:
                continue
            group = row[0].strip()
            source = row[1].strip()
            if group in targets and source == "경상소득":
                avg_yr = float(row[2]) if row[2] not in ("-", "") else 0
                med_yr = float(row[3]) if row[3] not in ("-", "") else 0
                income_stats["items"].append({
                    "key": group,
                    "label": targets[group],
                    "avgAnnual": round(avg_yr),
                    "medAnnual": round(med_yr),
                    "avgMonthly": round(avg_yr / 12),
                    "medMonthly": round(med_yr / 12),
                })
    return income_stats


def main():
    datasets = [process_rental_file(spec) for spec in RENTAL_FILES]
    loan_rates = process_loan_rates()
    income_stats = process_household_income()

    payload = {
        "rentalDatasets": datasets,
        "loanRatesRef": loan_rates,
        "incomeStatsRef": income_stats,
    }
    OUT_PATH.write_text(
        "window.PRELOADED_DATASETS = " + json.dumps(payload, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    size_kb = OUT_PATH.stat().st_size / 1024
    print(f"Saved {OUT_PATH} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
