"""Step 3 demand: passengers per directed airport pair, season (calendar quarter) and day.

Sources: DGCA 2025 city-pair tables (pairs with BOM), Eurostat 2024 route tables (other pairs)
and one assumption (DXB-JFK). Values are passengers carried on nonstop segments, not true O-D.
Writes data/demand_daily.csv.
"""
import csv
import gzip
from pathlib import Path

from project_step2_demand import IATA, REPORTERS

ROOT = Path(__file__).parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "demand_daily.csv"

SEASONS = ["Q1", "Q2", "Q3", "Q4"]
DAYS_2024 = [91, 91, 92, 92]  # days per quarter, Eurostat year
DAYS_2025 = [90, 91, 92, 92]  # days per quarter, DGCA year and model year
WEEKEND = 1.2                 # Saturday and Sunday demand relative to a weekday
DAY_FACTOR = [1, 1, 1, 1, 1, WEEKEND, WEEKEND]  # Monday .. Sunday

DGCA_CITY = {"AMSTERDAM": "AMS", "PARIS": "CDG", "DUBAI": "DXB", "ISTANBUL": "IST",
             "NEW YORK": "JFK"}  # Newark is listed separately and left out
# ASSUMED, both directions: BTS reports only list the pair as below 734,623 (their 50th pair)
DXB_JFK_ANNUAL = 700_000


def dgca():
    """{(origin, destination): [passengers per quarter 2025]} for the pairs with BOM."""
    import openpyxl  # only needed to rebuild the demand, not to solve

    flows = {}
    for q in range(4):
        sheet = openpyxl.load_workbook(RAW / "dgca" / f"25Q{q + 1}_4.xlsx", read_only=True,
                                       data_only=True)["CITYWISE"]
        seen = set()
        for row in sheet.iter_rows(values_only=True):
            if len(row) < 5 or row[2] != "MUMBAI" or row[1] not in DGCA_CITY:
                continue
            city = DGCA_CITY[row[1]]
            assert city not in seen, f"two rows for {city} in Q{q + 1}"
            seen.add(city)
            flows.setdefault((city, "BOM"), [0] * 4)[q] = row[3]  # to Mumbai
            flows.setdefault(("BOM", city), [0] * 4)[q] = row[4]  # from Mumbai
        assert seen == set(DGCA_CITY.values()), f"Q{q + 1}: found only {sorted(seen)}"
    return flows


def eurostat():
    """Quarterly and annual 2024 flows by direction; two reporters of a pair are averaged."""
    quarterly, annual = {}, {}
    columns = [f"2024-Q{q}" for q in range(1, 5)] + ["2024"]
    for country, hub in REPORTERS.items():
        with gzip.open(RAW / "eurostat" / f"avia_par_{country}.tsv.gz", "rt",
                       encoding="utf-8") as fh:
            rows = csv.reader(fh, delimiter="\t")
            header = [h.strip() for h in next(rows)]
            cols = [header.index(c) for c in columns]
            for row in rows:
                freq, unit, measure, code = row[0].split(",")
                if unit != "PAS" or measure not in ("PAS_CRD_DEP", "PAS_CRD_ARR"):
                    continue
                _, origin, _, partner = code.split("_")
                if origin != hub or partner not in IATA:
                    continue
                pair = (IATA[hub], IATA[partner])
                if measure == "PAS_CRD_ARR":
                    pair = pair[::-1]
                cells = [row[c].split()[0] for c in cols]
                if freq == "Q" and ":" not in cells[:4]:
                    quarterly.setdefault(pair, []).append([int(v) for v in cells[:4]])
                elif freq == "A" and cells[4] != ":":
                    annual.setdefault(pair, []).append(int(cells[4]))
    return ({p: [sum(v) / len(v) for v in zip(*values)] for p, values in quarterly.items()},
            {p: sum(v) / len(v) for p, v in annual.items()})


def weekly_demand():
    """{(origin, destination): ([passengers in the average week of each quarter], source)}."""
    weekly = {}
    quarterly, annual = eurostat()
    for pair, values in quarterly.items():
        weekly[pair] = ([7 * v / n for v, n in zip(values, DAYS_2024)], "eurostat_2024")
    # CDG-DXB quarters are confidential: annual total with the AMS-DXB quarterly shape
    for pair, shape in ((("CDG", "DXB"), ("AMS", "DXB")), (("DXB", "CDG"), ("DXB", "AMS"))):
        share = [v / sum(quarterly[shape]) for v in quarterly[shape]]
        weekly[pair] = ([7 * annual[pair] * s / n for s, n in zip(share, DAYS_2024)],
                        "eurostat_2024_annual")
    for pair, values in dgca().items():  # replaces Eurostat for the pairs with BOM
        weekly[pair] = ([7 * v / n for v, n in zip(values, DAYS_2025)], "dgca_2025")
    for pair in (("DXB", "JFK"), ("JFK", "DXB")):
        weekly[pair] = ([7 * DXB_JFK_ANNUAL / 2 / sum(DAYS_2025)] * 4, "assumed")
    return weekly


def main():
    weekly = weekly_demand()
    airports = {a for pair in weekly for a in pair}
    assert len(weekly) == len(airports) * (len(airports) - 1), "missing airport pairs"

    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["season", "origin", "destination", "day", "passengers", "source"])
        for q, season in enumerate(SEASONS):
            for (o, d), (values, source) in sorted(weekly.items()):
                for day, factor in enumerate(DAY_FACTOR):
                    w.writerow([season, o, d, day, round(values[q] * factor / sum(DAY_FACTOR)),
                                source])

    print("annual passengers in the model year (weekly x days / 7):")
    for (o, d), (values, source) in sorted(weekly.items()):
        total = sum(v * n / 7 for v, n in zip(values, DAYS_2025))
        print(f"  {o}-{d}: {total:11,.0f}  {source}")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
