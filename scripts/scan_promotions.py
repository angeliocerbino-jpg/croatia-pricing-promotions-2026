"""Refresh confirmed two-wheel offers from public Croatia-market pages."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
import argparse
import json
import re
import subprocess
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from lxml import html

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / 'promotions' / 'scan-data.js'
PREFIX = 'const promotionScan = '
TODAY = datetime.now(ZoneInfo('Europe/Zagreb')).date()
EUR = re.compile(r'(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d+)([,.]\d{2})?\s*€')
DATE = re.compile(r'(?<!\d)(\d{1,2})\.\s*(\d{1,2})\.\s*(20\d{2})(?!\d)')
MONDO = 'https://www.moto-mondo.hr/skuteri-i-motocikli-na-akciji/'
MONDO_INDEX = 'https://www.moto-mondo.hr/category/akcije/'
YAMAHA = 'https://yamaha-centar.hr/?page_id=10984'
HONDA = 'https://www.njuskalo.hr/trgovina/hpmotori'
ZONTES = 'https://www.mimesa.hr/zontes-cjenik.html'
CFMOTO = 'https://www.cfmoto.hr/hr/motocikli'
KAWASAKI = 'https://viktormotosport.hr/Shop/promocije-akcije/akcija-motocikli/'


def contents(node):
    return ' '.join(' '.join(node.itertext()).split())


def in_class(name):
    return f'contains(concat(" ", normalize-space(@class), " "), " {name} ")'


def amounts(value):
    return [round(int(re.sub(r'\D', '', whole)) + (int(frac[1:]) / 100 if frac else 0), 2)
            for whole, frac in EUR.findall(value)]


def end_after(value, cue):
    match = re.search(cue + r'\s*' + DATE.pattern, value, re.I)
    if match:
        day, month, year = map(int, match.groups()[-3:])
        return date(year, month, day).isoformat()
    return None


def download(url, limit=4_000_000):
    request = Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'hr-HR,hr;q=0.9,en;q=0.6'})
    with urlopen(request, timeout=18) as response:
        if response.status != 200:
            raise ValueError(f'HTTP {response.status}')
        if urlsplit(response.url).hostname.removeprefix('www.') != urlsplit(url).hostname.removeprefix('www.'):
            raise ValueError('unexpected redirect')
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError('document too large')
        return data


def page(url):
    return html.fromstring(download(url).decode('utf-8', errors='replace'))


def source_image(node, base):
    for value in node.xpath(
        './/img/@data-src | .//img/@data-lazy-src | .//img/@src | .//picture/source/@srcset'
    ):
        if not value.strip():
            continue
        candidate = urljoin(base, value.split(',')[0].strip().split()[0])
        parts = urlsplit(candidate)
        if (parts.scheme == 'https' and re.search(r'\.(?:jpe?g|png|webp|avif)$', parts.path, re.I)
                and not re.search(r'placeholder|no[-_]?image|logo|sprite|blank', parts.path, re.I)):
            return candidate
    return None


def campaign_image(doc, base):
    for value in doc.xpath('//meta[@property="og:image"]/@content'):
        candidate = urljoin(base, value)
        if candidate.startswith('https://'):
            return candidate
    return None


def offer(brand, publisher, dealer, model, title, url, **fields):
    return dict(brand=brand, publisher=publisher, dealer=dealer, model=model,
                title=title, url=url, checkedOn=TODAY.isoformat(),
                scope='当地经销商库存' if dealer else '克罗地亚市场', **fields)


def moto_mondo(brand):
    article_urls = [MONDO]
    try:
        index = page(MONDO_INDEX)
        for link in index.xpath(f'//h2[{in_class("entry-title")}]/a[@href]'):
            title = contents(link)
            url = urljoin(MONDO_INDEX, link.get('href'))
            if brand.lower() in title.lower() and url not in article_urls:
                article_urls.append(url)
    except (OSError, ValueError) as error:
        print(f'{brand} index: {error}')
    records = []
    for url in article_urls[:5]:
        try:
            doc = page(url)
        except (OSError, ValueError) as error:
            if url == MONDO:
                raise
            print(f'{brand} article: {error}')
            continue
        sections = doc.xpath(f'//div[{in_class("entry-content__inner")}]')
        if not sections:
            if url == MONDO:
                raise ValueError('missing Moto Mondo article body')
            continue
        block = sections[0]
        artwork = campaign_image(doc, url)
        relevant = False
        for node in block:
            value = contents(node)
            if node.tag == 'h2':
                relevant = value.lower().startswith(brand.lower())
                continue
            if not relevant or node.tag not in {'p', 'li', 'ul'}:
                continue
            parts = node.xpath('./li') if node.tag == 'ul' else [node]
            for part in parts:
                line = contents(part)
                link_names = [contents(a) for a in part.xpath('.//a') if contents(a)]
                values = amounts(line)
                if not link_names and re.match(r'Piaggio MP3 (?:310|530)\s+[–-]', line, re.I):
                    link_names = [line.split(' – ')[0]]
                if not link_names or not re.search(r'popust|poklon', line, re.I):
                    continue
                model = ' / '.join(link_names)
                gift = bool(re.search(r'poklon', line, re.I))
                discount = values[0] if values and re.search(r'popust', line, re.I) else None
                if not discount and not gift:
                    continue
                original_text = line
                if brand == 'Piaggio' and 'Beverly' in model:
                    original_text += ' 25th Anniversary 特别版除外。'
                if gift and not discount:
                    following = part.getnext()
                    if following is not None and following.tag == 'p' and re.search(r'prtljažnik|nosač', contents(following), re.I):
                        original_text += ' ' + contents(following)
                records.append(offer(brand, 'Moto Mondo', True, model, model + ' 库存活动', url,
                                     type='赠品' if gift and not discount else '现金优惠' if not gift else '现金优惠及赠品',
                                     discount=discount, summary='仅适用参与活动的门店库存，具体车型和赠品以原文为准。',
                                     originalText=original_text[:360], timing='库存与活动截止日期需向门店确认',
                                     remoteImage=artwork, imageCaption='活动来源配图'))
        if url != MONDO:
            description = ' '.join(contents(p) for p in block.xpath('./p'))
            title = doc.xpath(f'//h1[{in_class("entry-title")}]')
            if len(description) > 30 and title and not any(row['url'] == url for row in records):
                # Historical or differently formatted articles are best read from the original.
                end = end_after(description, r'(?:vrijedi|traje)\s+do')
                if end:
                    records.append(offer(brand, 'Moto Mondo', True, '见原文', contents(title[0]), url,
                                         end=end, type='品牌活动', summary='当地门店活动，适用车型与条款见原文。',
                                         remoteImage=artwork, imageCaption='活动来源配图'))
    return records


def yamaha():
    doc = page(YAMAHA)
    block = doc.xpath(f'//div[{in_class("post-content")}]')[0]
    description = contents(block)
    artwork = source_image(block, YAMAHA) or campaign_image(doc, YAMAHA)
    end = end_after(description, r'(?:vrijede|vrijedi)\s+do')
    pdf_paths = [a.get('href') for a in block.xpath('.//a[@href]')
                 if 'cjenik' in contents(a).lower() and '.pdf' in a.get('href').lower()]
    if not end or not pdf_paths:
        raise ValueError('missing Yamaha terms or price list')
    pdf_url = urljoin(YAMAHA, pdf_paths[0])
    if urlsplit(pdf_url).hostname != urlsplit(YAMAHA).hostname:
        raise ValueError('unexpected Yamaha price list host')
    pdf = download(pdf_url, limit=18_000_000)
    content = subprocess.run(['pdftotext', '-layout', '-', '-'], input=pdf, capture_output=True,
                             check=True, timeout=20).stdout.decode()
    records = []
    row_pattern = re.compile(r'^(?:JET KACIGA\s+)?([^€]+?)\s{2,}([\d.,]+\s*€)\s+([\d.,]+\s*€)')
    for line in content.splitlines():
        for column in re.split(r'(?<=\S)\s{8,}(?=[A-ZÀ-Ž])', line.strip()):
            if not (row := row_pattern.match(column)):
                continue
            model, regular, sale = row.groups()
            model = model.strip().removesuffix('*').strip()
            if not model or not re.match(r'[A-ZÀ-Ž]', model):
                continue
            original, current = amounts(regular + ' ' + sale)
            if current >= original or re.search(r'\b(?:ATV|R1 Race|R6 Race)\b', model, re.I):
                continue
            terms = '活动适用期内或售完即止。适用款赠 3+2 年质保，标记 Jet Kaciga 的踏板赠送头盔。'
            records.append(offer('Yamaha', 'Yamaha Centar Zagreb', True, model.strip(), model.strip() + ' 秋季促销',
                                 YAMAHA, original=original, price=current, priceUrl=pdf_url, end=end,
                                 type='现金优惠', summary=terms, remoteImage=artwork, imageCaption='活动海报'))
    if not records:
        raise ValueError('no Yamaha price pairs recognized')
    return records


def zontes():
    doc = page(ZONTES)
    products = doc.xpath(f'//article[{in_class("pc")}]')
    if not products:
        raise ValueError('missing Zontes price list')
    end = end_after(contents(doc), r'vrijedi\s+do')
    records = []
    for item in products:
        if not item.xpath(f'.//span[{in_class("t-ak")}]'):
            continue
        title = contents(item.xpath('.//h3')[0])
        original_text = ' '.join(contents(p) for p in item.xpath(f'.//p[{in_class("pnote")}]'))
        original = amounts(' '.join(contents(n) for n in item.xpath('.//s')))
        reduced = amounts(' '.join(contents(n) for n in item.xpath(f'.//div[{in_class("pr")}]/b')))
        if original and reduced and reduced[0] < original[0]:
            records.append(offer('Zontes', 'Mimesa Zagreb', True, title, title + ' 门店优惠', ZONTES,
                                 type='现金优惠及赠品' if 'gratis' in original_text.lower() else '现金优惠',
                                 original=original[0], price=reduced[0], originalText=original_text,
                                 end=end, summary='现金付款报价，含当地税费，活动可提前撤回。'))
    return records


def cfmoto():
    records = []
    for url in [CFMOTO, CFMOTO + '/page/2', CFMOTO + '/page/3']:
        doc = page(url)
        cards = doc.xpath(f'//div[{in_class("category-product-content")}]')
        if not cards:
            raise ValueError('missing CFMOTO product cards')
        for card in cards:
            anchor = card.xpath('.//h2/a[@href]')[0]
            model = contents(anchor)
            if not model.startswith('CFMOTO '):
                continue
            sale = card.xpath(f'.//p[{in_class("price-total-promotion")}]')
            if not sale:
                continue
            prices = amounts(' '.join(contents(p) for p in sale[0].getparent().xpath('./p')))
            if len(prices) != 2 or prices[1] >= prices[0]:
                continue
            ends = card.xpath('.//*[@data-end_date]/@data-end_date')
            end = ends[0][:10] if ends and re.match(r'^20\d\d-\d\d-\d\d', ends[0]) else None
            records.append(offer('CFMOTO', 'CFMOTO Hrvatska', False, model, model + ' 限时优惠',
                                 urljoin(url, anchor.get('href')), type='现金优惠', original=prices[0],
                                 price=prices[1], end=end, summary='克罗地亚官网公示欧元价（含 PDV），库存及成交条件以当地报价为准。',
                                 remoteImage=source_image(card, url), imageCaption='官网车型图'))
    return records


def honda():
    records = []
    for url in [HONDA, HONDA + '?page=4']:
        doc = page(url)
        cards = doc.xpath(f'//li[{in_class("EntityList-item")}]')
        if not cards:
            raise ValueError('missing dealer listings')
        for card in cards:
            anchors = card.xpath('.//h3/a[@href]')
            if not anchors:
                continue
            anchor = anchors[0]
            title = contents(anchor)
            if not re.search(r'\bHonda\b', title, re.I) or not re.search(r'akcija|popust', title, re.I):
                continue
            price = amounts(' '.join(contents(n) for n in card.xpath(f'.//*[{in_class("price-item")}]')))
            if price and re.search(r'Novi motor', contents(card), re.I):
                model = re.sub(r'[*!]+|\bakcija\b', '', title, flags=re.I).strip()
                records.append(offer('Honda', 'HP Motori / Njuškalo', True, model, model + ' 经销商促销',
                                     urljoin(url, anchor.get('href')), type='现金优惠', price=price[0],
                                     summary='普拉门店发布的新车优惠报价。公告未公布活动结束日期。',
                                     remoteImage=source_image(card, url), imageCaption='经销商车型图'))
    return records


def kawasaki():
    docs = [page(KAWASAKI)]
    for category in ['kawasaki-naked', 'kawasaki-cruiser', 'kawasaki-adventure', 'kawasaki-supersport']:
        docs.append(page('https://viktormotosport.hr/Shop/motocikli/kawasaki/' + category + '/'))
    records = []
    for doc in docs:
        cards = doc.xpath(f'//li[{in_class("product")}]')
        if not cards:
            raise ValueError('missing Kawasaki dealer cards')
        for card in cards:
            anchors = card.xpath('.//h2/a[@href]|.//h3/a[@href]')
            if not anchors:
                continue
            name = contents(anchors[0])
            if not name.lower().startswith('kawasaki '):
                continue
            old = amounts(' '.join(contents(n) for n in card.xpath('.//del')))
            current = amounts(' '.join(contents(n) for n in card.xpath('.//ins')))
            if old and current and current[0] < old[0]:
                records.append(offer('Kawasaki', 'Viktor Motosport', True, name, name + ' 经销商促销',
                                     urljoin(KAWASAKI, anchors[0].get('href')), original=old[0], price=current[0],
                                     type='现金优惠', summary='优惠适用于门店指定库存及付款方式，具体条件见原文。',
                                     remoteImage=source_image(card, KAWASAKI), imageCaption='经销商车型图'))
    return records


SOURCES = {
    'Piaggio': (MONDO, lambda: moto_mondo('Piaggio')),
    'Aprilia': (MONDO, lambda: moto_mondo('Aprilia')),
    'Yamaha': (YAMAHA, yamaha),
    'Honda': (HONDA, honda),
    'Zontes': (ZONTES, zontes),
    'CFMOTO': (CFMOTO, cfmoto),
    'Kawasaki': (KAWASAKI, kawasaki),
}


def key(item):
    return (item['brand'], item['publisher'], item['model'].casefold(), item['url'].rstrip('/'))


def scan_source(entry):
    brand, (url, handler) = entry
    try:
        offers = list({key(item): item for item in handler()}.values())
        return offers, dict(brand=brand, url=url, offers=len(offers), status='ok')
    except (OSError, ValueError, IndexError, subprocess.SubprocessError) as error:
        print(f'{brand}: {error}', flush=True)
        return [], dict(brand=brand, url=url, offers=0, status='failed')


def load_snapshot():
    body = SNAPSHOT.read_text(encoding='utf-8')
    return json.loads(body.removeprefix(PREFIX).strip().removesuffix(';'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--force', action='store_true', help='Scan before the scheduled date.')
    args = parser.parse_args()
    previous = load_snapshot()
    due = date.fromisoformat(previous['checkedOn']) + timedelta(days=30)
    if not args.force and TODAY < due:
        print('Next scan:', due)
        return
    with ThreadPoolExecutor(max_workers=7) as pool:
        batches = list(pool.map(scan_source, SOURCES.items()))
    reports = [report for _, report in batches]
    offers = {key(item): item for items, _ in batches for item in items}
    failed = {report['brand'] for report in reports if report['status'] == 'failed'}
    if len(failed) == len(SOURCES):
        raise RuntimeError('all public promotion sources failed')
    for prior in previous['offers']:
        if key(prior) in offers:
            current = offers[key(prior)]
            if not current.get('remoteImage') and prior.get('remoteImage'):
                current.update(remoteImage=prior['remoteImage'], imageCaption=prior.get('imageCaption'))
            continue
        if prior.get('manual') and (not prior.get('end') or prior['end'] >= TODAY.isoformat()):
            offers[key(prior)] = prior
        elif prior['brand'] in failed and not prior.get('archived'):
            offers[key(prior)] = {**prior, 'stale': True}
        elif TODAY - date.fromisoformat(prior['checkedOn']) <= timedelta(days=180):
            offers[key(prior)] = {**prior, 'archived': True}
    history = [entry for entry in previous.get('history', []) if entry['date'] != TODAY.isoformat()]
    history.append(dict(date=TODAY.isoformat(), offers=len([r for r in offers.values() if not r.get('archived')]),
                        sources=len(SOURCES) - len(failed)))
    snapshot = dict(checkedOn=TODAY.isoformat(), nextDate=(TODAY + timedelta(days=30)).isoformat(),
                    sources=reports, offers=list(offers.values()), history=history[-24:])
    temporary = SNAPSHOT.with_suffix('.tmp')
    temporary.write_text(PREFIX + json.dumps(snapshot, ensure_ascii=False, indent=2) + ';\n', encoding='utf-8')
    temporary.replace(SNAPSHOT)
    print([(r['brand'], r['status'], r['offers']) for r in reports])


if __name__ == '__main__':
    main()
