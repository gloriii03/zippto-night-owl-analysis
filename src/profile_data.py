from pathlib import Path
import duckdb

raw_dir = Path("data/raw")
con = duckdb.connect()

print("=== JSON FILES ===")
for p in sorted(raw_dir.glob("*.json")):
    print(f"\n--- {p.name} ---")
    print(p.read_text(encoding="utf-8"))

print("\n=== CSV FILES ===")
for p in sorted(raw_dir.glob("*.csv")):
    rel = p.as_posix()
    count = con.execute(f"SELECT COUNT(*) FROM read_csv_auto('{rel}', all_varchar=true)").fetchone()[0]
    cols = con.execute(f"DESCRIBE SELECT * FROM read_csv_auto('{rel}', all_varchar=true)").fetchall()
    col_names = [c[0] for c in cols]
    print(f"\n{p.name}: {count:,} rows | {len(col_names)} cols")
    print("Columns:", col_names)
    sample = con.execute(f"SELECT * FROM read_csv_auto('{rel}', all_varchar=true) LIMIT 3").fetchdf()
    print(sample.to_string(index=False))
