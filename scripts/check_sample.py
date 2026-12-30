"""Verify published Mriya sample totals from CSV using only the standard library."""

import csv
import json
from pathlib import Path

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def read_rows(name):
    with (REPORTS / name).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len({r["signature"] for r in rows}) != len(rows):
        raise ValueError(f"Duplicate transaction in {name}")
    return rows


def main():
    rows = read_rows("mriya_partial.csv")
    cycles = [r for r in rows if r["sol_only"] == "True" and r["kind"] == "cycle"]
    if cycles != read_rows("mriya_cycles.csv"):
        raise ValueError("Published cycle subset differs from the candidate table")
    prior = [r for r in cycles if r["has10"] == "True"]
    evaluated = [r for r in prior if r["trigger"] and r["v19"]]
    detected = [r for r in evaluated if r["extended"] == "True"]
    later = [r for r in detected if int(r["entry_gap"]) >= 1]
    possible = [r for r in later if r["budget"] == "True" and r["exit_verified"] == "True"]
    if possible != [r for r in cycles if r["conditional_match"] == "True"]:
        raise ValueError("Conditional match labels differ from the calculated subset")
    print(
        json.dumps(
            dict(
                candidates=len(rows),
                cycles=len(cycles),
                within_capital=sum(r["budget"] == "True" for r in cycles),
                prior_10_slots=len(prior),
                comparable=len(evaluated),
                v19=sum(r["v19"] == "True" for r in evaluated),
                extended=len(detected),
                later_entry=len(later),
                conditional_matches=len(possible),
                within_default_size=sum(int(r["principal_krw"]) <= 100_000 for r in possible),
                hypothetical_krw_after_infrastructure=sum(int(r["net_krw"]) for r in possible) - 200_000,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
