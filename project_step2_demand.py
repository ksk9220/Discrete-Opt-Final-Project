"""Extract 2024 annual passengers for the Step 2 airport pairs from the Eurostat route tables.

Values are passengers carried on nonstop segments, both directions combined.
"""
import csv
import gzip
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).parent
RAW = ROOT / "data" / "raw" / "eurostat"
OUT = ROOT / "data" / "pair_passengers_eurostat.csv"
YEAR = "2024"
ICAO = {"JFK": "KJFK", "AMS": "EHAM", "CDG": "LFPG", "DXB": "OMDB", "BOM": "VABB", "IST": "LTFM"}
IATA = {v: k for k, v in ICAO.items()}
REPORTERS = {"nl": "EHAM", "fr": "LFPG", "tr": "LTFM"}  # reporting airport in each table


def read_table(country, hub):
    """{partner airport: passengers} for the reporting hub in one year."""
    found = {}
    with gzip.open(RAW / f"avia_par_{country}.tsv.gz", "rt", encoding="utf-8") as fh:
        rows = csv.reader(fh, delimiter="\t")
        header = [h.strip() for h in next(rows)]
        col = header.index(YEAR)
        for row in rows:
            freq, unit, measure, pair = row[0].split(",")
            if (freq, unit, measure) != ("A", "PAS", "PAS_CRD"):
                continue
            _, origin, _, partner = pair.split("_")
            value = row[col].split()[0]
            if origin == hub and partner in IATA and value != ":":
                found[IATA[partner]] = int(value)
    return found


def monthly():
    """Write 2024 monthly passengers per pair (first reporter listed wins)."""
    months = [f"{YEAR}-{m:02d}" for m in range(1, 13)]
    series = {}
    for country, hub in REPORTERS.items():
        with gzip.open(RAW / f"avia_par_{country}.tsv.gz", "rt", encoding="utf-8") as fh:
            rows = csv.reader(fh, delimiter="	")
            header = [h.strip() for h in next(rows)]
            cols = [header.index(m) for m in months]
            for row in rows:
                freq, unit, measure, code = row[0].split(",")
                if (freq, unit, measure) != ("M", "PAS", "PAS_CRD"):
                    continue
                _, origin, _, partner = code.split("_")
                if origin != hub or partner not in IATA:
                    continue
                cells = [row[c].split()[0] for c in cols]
                pair = tuple(sorted((IATA[hub], IATA[partner])))
                series.setdefault(pair, (country, [None if v == ":" else int(v) for v in cells]))

    with (ROOT / "data" / "pair_passengers_monthly.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["airport_a", "airport_b", "month", "passengers", "reporter"])
        for pair, (country, values) in sorted(series.items()):
            for month, v in zip(months, values):
                if v is not None:
                    w.writerow([*pair, month, v, country])
            got = [v for v in values if v is not None]
            print(f"{'-'.join(pair)}: {len(got)} months, min {min(got, default=0)}, "
                  f"max {max(got, default=0)}, sum {sum(got)}")


def main():
    values = {}
    for country, hub in REPORTERS.items():
        for partner, pax in read_table(country, hub).items():
            pair = tuple(sorted((IATA[hub], partner)))
            values.setdefault(pair, {})[country] = pax

    missing = []
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["airport_a", "airport_b", "year", "passengers_nl", "passengers_fr", "passengers_tr"])
        for pair in combinations(sorted(ICAO), 2):
            v = values.get(pair)
            if v is None:
                missing.append("-".join(pair))
                continue
            w.writerow([*pair, YEAR, v.get("nl", ""), v.get("fr", ""), v.get("tr", "")])
            print("-".join(pair), v)
    print("not in Eurostat:", missing)
    monthly()


if __name__ == "__main__":
    main()
