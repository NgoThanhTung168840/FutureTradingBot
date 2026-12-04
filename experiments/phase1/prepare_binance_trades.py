"""Convert an official Binance USD-M Futures daily trades ZIP to research CSV.

Download the archive and its CHECKSUM from data.binance.vision yourself.
This converter never connects to a trading endpoint.
"""
import argparse
import csv
import hashlib
import io
import itertools
import zipfile
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument('archive', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--sha256', help='Expected SHA-256 from official CHECKSUM')
    p.add_argument('--max-rows', type=int, help='Explicit pilot limit; truncates the archive')
    a = p.parse_args()
    if a.sha256:
        hasher = hashlib.sha256()
        with a.archive.open('rb') as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b''):
                hasher.update(chunk)
        digest = hasher.hexdigest()
        if digest.lower() != a.sha256.lower():
            p.error('SHA-256 mismatch')
    count = 0
    last_t = None
    with zipfile.ZipFile(a.archive) as z:
        names = [x for x in z.namelist() if x.lower().endswith('.csv')]
        if len(names) != 1:
            p.error('Expected exactly one CSV member')
        with z.open(names[0]) as raw, a.output.open('w', newline='', encoding='utf-8') as out:
            reader = csv.reader(io.TextIOWrapper(raw, encoding='utf-8-sig'))
            writer = csv.writer(out)
            writer.writerow(['timestamp', 'price'])
            first = next(reader)
            rows = [first] if first and first[0].isdigit() else []
            for row in itertools.chain(rows, reader):
                if len(row) < 5:
                    p.error('Expected Binance USD-M trades columns: id,price,qty,quoteQty,time,...')
                t = int(row[4])
                if t > 10**14:  # microseconds -> milliseconds
                    t //= 1000
                if last_t is not None and t < last_t:
                    p.error('Archive is not timestamp sorted')
                price = float(row[1])
                if price <= 0:
                    p.error('Non-positive trade price')
                writer.writerow([t, price])
                last_t = t
                count += 1
                if a.max_rows and count >= a.max_rows:
                    break
    print(f'converted {count} trades to {a.output}' +
          (' (truncated pilot)' if a.max_rows else ''))


if __name__ == '__main__':
    main()
