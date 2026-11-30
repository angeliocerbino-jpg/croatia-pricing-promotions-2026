"""Keep export data by scan date and recover older snapshots from Git history."""
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / 'data/export-history'
SOURCES = {
    'promotions': ('promotions/scan-data.js', 'const promotionScan = ', 'offers'),
    'prices': ('catalog.js', 'window.croatiaCatalog = ', 'rows'),
}


def scan_date(kind, snapshot):
    if kind == 'prices':
        return snapshot.get('priceScan', {}).get('checkedOn') or snapshot.get('checkedOn')
    return snapshot.get('checkedOn')


def save(kind, body, replace):
    _, prefix, collection = SOURCES[kind]
    content = body.strip()
    if not content.startswith(prefix):
        raise ValueError('Expected data assignment')
    snapshot = json.loads(content[len(prefix):].removesuffix(';'))
    stamp = scan_date(kind, snapshot)
    if not stamp or date.fromisoformat(stamp).isoformat() != stamp:
        raise ValueError('Missing or invalid scan date')
    records = snapshot[collection]
    if not isinstance(records, list):
        raise ValueError('Expected snapshot records')
    target = ARCHIVE / kind / f'{stamp}.json'
    if replace or not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(snapshot, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')


def git(*args, check=True):
    return subprocess.run(
        ['git', *args], cwd=ROOT, check=check, capture_output=True, encoding='utf-8'
    )


def backfill(kind, source):
    # Newest first so multiple runs on one date keep that day's final snapshot.
    for revision in git('log', '--first-parent', '--format=%H', '--', source).stdout.splitlines():
        result = git('show', f'{revision}:{source}', check=False)
        if result.returncode:
            continue
        try:
            save(kind, result.stdout, replace=False)
        except (KeyError, TypeError, ValueError) as error:
            print(f'Skipping {source} at {revision[:8]}: {error}')


def main():
    kinds = sys.argv[1:]
    manifest = ARCHIVE / 'index.json'
    index = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    for kind in kinds:
        source, _, _ = SOURCES[kind]
        save(kind, (ROOT / source).read_text(encoding='utf-8'), replace=True)
        if kind not in index:
            backfill(kind, source)
        index[kind] = sorted(
            item.stem for item in (ARCHIVE / kind).glob('*.json')
            if re.fullmatch(r'\d{4}-\d{2}-\d{2}', item.stem)
        )
    manifest.write_text(json.dumps(index, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
