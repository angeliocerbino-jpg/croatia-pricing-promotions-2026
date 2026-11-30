"""Refresh EUR catalog quotes from Croatian retail price lists."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
import json
import re
import subprocess
import unicodedata
from urllib.parse import urljoin, urlsplit

from scan_promotions import CFMOTO, TODAY, ZONTES, contents, download, in_class, page

CATALOG = Path(__file__).resolve().parents[1] / 'catalog.js'
PREFIX = 'window.croatiaCatalog = '
MONDO = 'https://www.moto-mondo.hr/cjenik-moto-mondo/'
HONDA = 'https://honda.hr/motocikli/cjenik/'
YAMAHA = 'https://yamaha-centar.hr/?p=562'
SUZUKI = 'https://www.suzuki-antarescentar.hr/cjenik/'
KAWASAKI = 'https://kawasaki-kms.eu/cjenik/'
MONEY = re.compile(r'(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?|\d+(?:[.,]\d{2})?)\s*€')
RECOMMENDED = re.compile(r'PREPORUČENA', re.I)


def normalized(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s.casefold()) if c.isalnum())


def value(token):
    cents = re.search(r'[.,](\d{2})$', token)
    whole = token[:cents.start()] if cents else token
    return int(re.sub(r'\D', '', whole)) + (int(cents[1]) / 100 if cents else 0)


def prices(text):
    return [value(m[1]) for m in MONEY.finditer(text)]


def single(values):
    candidates = set(values)
    return candidates.pop() if len(candidates) == 1 else None


def current_pdf(index, label):
    links = []
    for a in page(index).xpath('//a[@href]'):
        url = urljoin(index, a.get('href'))
        loc = urlsplit(url)
        if loc.scheme == 'https' and loc.netloc.removeprefix('www.') == urlsplit(index).netloc.removeprefix('www.') \
                and loc.path.lower().endswith('.pdf') and re.search(label, contents(a), re.I):
            links.append(url)
    target = single(links)
    if not target:
        raise ValueError('current price-list PDF link missing or ambiguous')
    raw = download(target, limit=18_000_000)
    if not raw.startswith(b'%PDF'):
        raise ValueError('current price list is not a PDF')
    text = subprocess.run(['pdftotext', '-layout', '-', '-'], input=raw, capture_output=True,
                          check=True, timeout=30).stdout.decode('utf-8')
    return target, text.splitlines()


def mondo():
    url, lines = current_pdf(MONDO, r'POGLEDAJ CJENIK')
    wanted = {'hr06': 'Liberty 50', 'hr07': 'SXR 50', 'hr09': 'SR GT 125 EU5+',
              'hr13': 'SR GT 400', 'hr14': 'Beverly 310'}
    out = {}
    for id, name in wanted.items():
        found = []
        for line in lines:
            cols = re.split(r'\s{2,}', line.strip())
            if len(cols) >= 3 and cols[0].isdigit() and normalized(cols[2]) == normalized(name):
                amounts = prices(line)
                if len(amounts) in (3, 4):
                    found.append(amounts[0])
        out[id] = (single(found), url)
    return out


def honda():
    url, lines = current_pdf(HONDA, r'^CJENIK HONDA')
    wanted = {'hr12': 'NF13A', 'hr20': 'RH23B', 'hr36': 'RH24A', 'hr42': 'PC69A', 'hr49': 'PC73A'}
    out = {}
    for id, code in wanted.items():
        found = []
        for line in lines:
            match = re.search(r'\b' + code + r'\b', line)
            if match:
                amounts = prices(line[match.end():])
                if amounts:
                    found.append(amounts[0])
        out[id] = (single(found), url)
    return out


def yamaha_columns(lines):
    # Split the two panels at the start of the right-hand section title.
    heading = next((line for line in lines if 'HYPER NAKED' in line and line.index('HYPER NAKED') > 90), None)
    headers = next((list(RECOMMENDED.finditer(line)) for line in lines
                    if len(list(RECOMMENDED.finditer(line))) == 2), None)
    if heading is None or headers is None:
        raise ValueError('Yamaha price-list format has changed')
    split = heading.index('HYPER NAKED')
    for start, stop, header in [(0, split, headers[0].start()), (split, None, headers[1].start())]:
        pending = ''
        for line in lines:
            col = line[start:stop]
            amounts = list(MONEY.finditer(col))
            name = re.sub(r'^JET KACIGA\s*', '', col[:amounts[0].start()] if amounts else col).strip()
            # Licence letters can be printed on the model label's line by itself.
            name = re.split(r'\s{2,}', name, maxsplit=1)[0]
            if not amounts:
                pending = name
                continue
            for amount in amounts:
                if -3 <= amount.start() + start - header <= 7:
                    yield normalized(name or pending), value(amount[1])
            pending = ''


def yamaha():
    url, lines = current_pdf(YAMAHA, r'^Motocikli\s+i\s+skuteri$')
    wanted = {
        'hr08': ('RayZR', 'RayZR 125'), 'hr10': ('NMAX 125', 'NMAX 125 Icon Blue', 'NMAX 125 Crystal Graphite'),
        'hr11': ('XMAX 300', 'XMAX 300 Tech Camo', 'XMAX 300 Icon Blue'), 'hr18': ('Ténéré 700', 'Ténéré 700 / 35kW'),
        'hr26': ('MT-125',), 'hr31': ('MT-07', 'MT-07 / 35kW'), 'hr34': ('MT-09',),
        'hr40': ('R3',), 'hr46': ('R7', 'R7 / 35kW'),
    }
    table = list(yamaha_columns(lines))
    return {id: (single(p for model, p in table if model in {normalized(s) for s in names}), url)
            for id, names in wanted.items()}


def suzuki():
    url, lines = current_pdf(SUZUKI, r'^MOTOCIKLI$')
    values = []
    for line in lines:
        cols = re.split(r'\s{2,}', line.strip())
        if cols and normalized(cols[0]) == normalized('V-STROM 800 M6'):
            token = cols[-1].removesuffix('€').strip()
            if re.fullmatch(r'\d[\d.]*,\d{2}', token):
                values.append(value(token))
    return {'hr23': (single(values), url)}


def kawasaki():
    wanted = {
        'hr17': ('KLE 500', '2026'), 'hr33': ('Z 650 S', '2026'), 'hr35': ('Z 900', '2027'),
        'hr43': ('Ninja 500', '2027'), 'hr45': ('Ninja ZX-6R', '2027'), 'hr48': ('Eliminator 500', '2026'),
    }
    table = []
    for card in page(KAWASAKI).xpath('//article[@data-price-row][@data-group="MOTOCIKLI"]'):
        model = card.xpath('string(.//div[contains(@class,"__model")]/a)')
        amount = card.xpath('string(.//div[contains(@class,"__total")]/strong)')
        table.append((normalized(model), card.get('data-year'), prices(amount)))
    return {id: (single(p for title, y, found in table if title == normalized(model) and year == y for p in found), KAWASAKI)
            for id, (model, year) in wanted.items()}


def zontes():
    found = []
    for card in page(ZONTES).xpath('//article[.//code[normalize-space(.)="ZT368T-G"]]'):
        for group in card.xpath(f'.//div[{in_class("pr")}]'):
            old = group.xpath('./s')
            published = old if old else group.xpath('./b')
            for amount in published:
                found.extend(prices(contents(amount)))
    return {'hr15': (single(found), ZONTES)}


def cfmoto(rows):
    wanted = {}
    for row in rows:
        quote = row.get('quote')
        if not quote or urlsplit(quote['url']).hostname != 'www.cfmoto.hr':
            continue
        year = re.search(r'\b20(\d{2})\b', quote['version'])
        if year:
            title = quote['version'][:year.start()].strip()
            title = title if title.startswith('CFLITE') else 'CFMOTO ' + title
            wanted[row['id']] = (urlsplit(quote['url']).path.rstrip('/'), normalized(title + year[1]), quote['url'])
    table = []
    pages = [CFMOTO]
    for url in pages:
        try:
            doc = page(url)
        except (OSError, ValueError) as error:
            if url == CFMOTO:
                raise
            print('CFMOTO listing:', url, error, flush=True)
            continue
        for href in doc.xpath('//a[contains(@href,"/hr/motocikli/page/")]/@href'):
            candidate = urljoin(CFMOTO, href)
            path = urlsplit(candidate)
            if (path.netloc == urlsplit(CFMOTO).netloc and re.fullmatch(r'/hr/motocikli/page/[2-9]', path.path)
                    and candidate not in pages):
                pages.append(candidate)
        for card in doc.xpath(f'//div[{in_class("category-product-content")}]'):
            anchor = card.xpath('.//h2/a[@href]')
            if not anchor:
                continue
            path = urlsplit(urljoin(url, anchor[0].get('href'))).path.rstrip('/')
            group = card.xpath(f'.//div[{in_class("category-price-details")}]/p')
            standard = [p for p in group if 'price-total-promotion' not in p.get('class', '').split()]
            table.append((path, normalized(contents(anchor[0])), [amount for p in standard for amount in prices(contents(p))]))
    return {id: (single(p for path, model, values in table if path == expected and model == title for p in values), url)
            for id, (expected, title, url) in wanted.items()}


def run_source(entry):
    name, reader = entry
    try:
        results = reader()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'{name}: {error}', flush=True)
        return {}
    print(f'{name}: {sum(price is not None for price, _ in results.values())}/{len(results)} matched', flush=True)
    return results


def load_catalog(path):
    raw = path.read_text(encoding='utf-8')
    return json.loads(raw.removeprefix(PREFIX).strip().removesuffix(';'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--catalog', type=Path, default=CATALOG)
    args = parser.parse_args()
    previous = load_catalog(args.catalog)
    initial_due = date.fromisoformat(previous['checkedOn']) + timedelta(days=15)
    due = date.fromisoformat(previous.get('priceScan', {}).get('nextDate', initial_due.isoformat()))
    if not args.force and TODAY < due:
        print('Next price scan:', due)
        return

    rows = previous['rows']
    sources = [('Moto Mondo', mondo), ('Honda', honda), ('Yamaha', yamaha), ('Suzuki', suzuki),
               ('Kawasaki', kawasaki), ('Zontes', zontes), ('CFMOTO', lambda: cfmoto(rows))]
    with ThreadPoolExecutor(max_workers=7) as pool:
        results = {id: data for batch in pool.map(run_source, sources) for id, data in batch.items()}

    total = 0
    matched = 0
    delta = []
    held = []
    for row in rows:
        quote = row.get('quote')
        if not quote:
            continue
        total += 1
        quote.setdefault('checkedOn', previous['checkedOn'])
        price, url = results.get(row['id'], (None, None))
        if price is None or price <= 0:
            held.append(row['model'])
            continue
        matched += 1
        if price != quote['price']:
            delta.append(f"{row['model']}: EUR {quote['price']} → {price}")
        quote.update(price=price, url=url, checkedOn=TODAY.isoformat())

    if not matched:
        raise RuntimeError('no confirmed catalog quotes; existing catalog kept')
    previous['priceScan'] = dict(checkedOn=TODAY.isoformat(), nextDate=(TODAY + timedelta(days=15)).isoformat(),
                                 matched=matched, total=total)
    temporary = args.catalog.with_suffix('.tmp')
    temporary.write_text(PREFIX + json.dumps(previous, ensure_ascii=False, indent=2) + ';\n', encoding='utf-8')
    temporary.replace(args.catalog)
    print(f'{matched}/{total} confirmed quotes, {len(delta)} price changes')
    if delta:
        print('\n'.join(delta))
    if held:
        print('Previous quote kept:', ', '.join(held))


if __name__ == '__main__':
    main()
