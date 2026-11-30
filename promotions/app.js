'use strict';

const byId = (id) => document.getElementById(id);
const brandFilter = byId('brand');
const typeFilter = byId('type');
const statusFilter = byId('status');
const query = byId('query');
const output = byId('results');
const exportButton = byId('export');
const download = byId('download');
const downloadStatus = byId('download-status');
const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'EUR', minimumFractionDigits: 0, maximumFractionDigits: 2 });
const percentage = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 });
const unlisted = '未公示';
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Zagreb' }).format(new Date());
let downloadUrl;
let visibleOffers = [];

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function externalLink(text, url, className) {
  const link = element('a', className, text);
  link.href = url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

function offerStatus(offer) {
  if (offer.end && offer.end < today) return '已结束';
  if (offer.start && offer.start > today) return '尚未开始';
  if (offer.archived) return '历史快照';
  if (offer.stale) return '本轮未核对';
  if (offer.manual) return '公告快照';
  return offer.end ? '在公告有效期内' : '有效期需确认';
}

function savings(offer) {
  return offer.discount ?? (offer.original > 0 && offer.price != null ? offer.original - offer.price : null);
}

const scan = promotionScan;
const allOffers = scan.offers;
const canonicalUrl = (url) => url.replace(/\/$/, '');
const removedKey = 'croatia-promotions-removed-v1';
let removedOffers = new Set();
try {
  const saved = JSON.parse(localStorage.getItem(removedKey) || '[]');
  if (Array.isArray(saved)) removedOffers = new Set(saved);
} catch {
  // Allow removals for the current session if browser storage is unavailable.
}

function offerId(offer) {
  return JSON.stringify([offer.brand, offer.publisher, canonicalUrl(offer.url), offer.model]);
}

function setRemoved(offer, removed) {
  if (removed) removedOffers.add(offerId(offer));
  else removedOffers.delete(offerId(offer));
  try {
    localStorage.setItem(removedKey, JSON.stringify([...removedOffers]));
  } catch {
    // The in-memory selection still applies.
  }
  render();
}

function renderRemoved() {
  const removed = allOffers.filter((offer) => removedOffers.has(offerId(offer)));
  byId('removed-details').hidden = !removed.length;
  byId('removed-count').textContent = '已移除活动（' + removed.length + '）';
  byId('removed-list').replaceChildren(...removed.map((offer) => {
    const item = element('li', 'removed-row');
    const restore = element('button', 'remove-offer', '恢复');
    restore.type = 'button';
    restore.setAttribute('aria-label', '恢复 ' + offer.title);
    restore.addEventListener('click', () => setRemoved(offer, false));
    item.append(element('span', '', offer.title), restore);
    return item;
  }));
}

function promotionImage(photo, backup, subject) {
  const figure = element('figure', 'offer-image');
  const image = element('img');
  const caption = element('figcaption');
  const apply = (entry) => {
    image.src = entry.src;
    image.alt = entry.label || subject;
    caption.replaceChildren(entry.url
      ? externalLink(entry.caption + ' ↗', entry.url, 'photo-source')
      : document.createTextNode(entry.caption));
  };
  image.loading = 'lazy';
  image.decoding = 'async';
  image.referrerPolicy = 'no-referrer';
  let current = photo;
  image.addEventListener('error', () => {
    if (current !== backup) {
      current = backup;
      apply(backup);
      return;
    }
    image.hidden = true;
    caption.textContent = '图片暂不可用';
  });
  apply(photo);
  figure.append(image, caption);
  return figure;
}

function offerCard(offer) {
  const brand = brands[offer.brand];
  const state = offerStatus(offer);
  const difference = savings(offer);
  const card = element('article', 'offer-card');
  card.style.setProperty('--accent', brand.color);
  const body = element('div', 'card-body');
  const tags = element('div', 'tags');
  tags.append(element('span', 'tag brand-tag', brand.label), element('span', 'tag', offer.type), element('span', 'tag status', state));
  const remove = element('button', 'remove-offer remove-offer-close', '×');
  remove.title = '移除活动';
  remove.type = 'button';
  remove.setAttribute('aria-label', '移除 ' + offer.title);
  remove.addEventListener('click', () => setRemoved(offer, true));
  body.append(tags, element('h3', '', offer.title), element('p', 'model', offer.model));

  const price = element('div', 'price');
  if (offer.price != null) {
    price.append(element('strong', '', (offer.fromPrice ? '起价 ' : '') + money.format(offer.price)));
    if (offer.original > offer.price) price.append(element('del', '', money.format(offer.original)));
    body.append(price);
  }
  if (difference > 0) {
    const rate = offer.original > 0 ? ' · ' + percentage.format(difference / offer.original) : '';
    body.append(element('p', 'savings', '优惠 ' + money.format(difference) + rate));
  }
  body.append(element('p', 'summary', offer.summary));
  if (offer.originalText) body.append(element('p', 'terms', offer.originalText));

  const details = element('dl', 'details');
  details.append(
    element('dt', '', '开始'), element('dd', '', offer.start || unlisted),
    element('dt', '', '结束'), element('dd', '', [offer.end || unlisted, offer.timing].filter(Boolean).join(' · ')),
    element('dt', '', '范围'), element('dd', '', offer.scope),
    element('dt', '', '来源'), element('dd', '', offer.publisher + ' · ' + (offer.dealer ? '经销商' : '品牌官方渠道'))
  );
  body.append(details);
  if (offer.terms) body.append(element('p', 'terms', offer.terms));
  const links = element('div', 'card-links');
  links.append(externalLink('查看克罗地亚语原文 ↗', offer.url, 'text-link'));
  if (offer.priceUrl) links.append(externalLink('核对价目表 ↗', offer.priceUrl, 'text-link'));
  const backup = promotionPhotos.brands[offer.brand];
  const exact = promotionPhotos.offers[JSON.stringify([offer.brand, offer.model])];
  const fromSource = typeof offer.remoteImage === 'string' && offer.remoteImage.startsWith('https://')
    ? { src: offer.remoteImage, caption: offer.imageCaption || '活动来源配图', url: offer.url } : null;
  card.append(promotionImage(exact || fromSource || backup, backup, offer.model));
  card.append(remove, body, links);
  return card;
}

function render() {
  const keyword = query.value.trim().toLowerCase();
  visibleOffers = allOffers.filter((offer) => {
    const state = offerStatus(offer);
    return !removedOffers.has(offerId(offer))
      && (!brandFilter.value || offer.brand === brandFilter.value)
      && (!typeFilter.value || offer.type === typeFilter.value)
      && (statusFilter.value !== 'current' || !['已结束', '历史快照'].includes(state))
      && (statusFilter.value !== 'expired' || state === '已结束')
      && (statusFilter.value !== 'archived' || offer.archived)
      && (!keyword || [brands[offer.brand].label, offer.title, offer.model, offer.summary].join(' ').toLowerCase().includes(keyword));
  });
  output.replaceChildren(...(visibleOffers.length ? visibleOffers.map(offerCard) : [element('p', 'empty', '没有符合筛选条件的活动。')]));
  byId('count').textContent = visibleOffers.length + ' 条活动';
  renderRemoved();
  exportButton.disabled = !visibleOffers.length;
  download.hidden = true;
  downloadStatus.textContent = '';
}

function renderBrands() {
  for (const [key, brand] of Object.entries(brands)) {
    brandFilter.add(new Option(brand.label, key));
    const link = externalLink('', brand.entry, 'brand-card');
    link.style.setProperty('--accent', brand.color);
    const text = element('div', 'brand-caption');
    text.append(element('strong', '', brand.label), element('small', '', '查看活动来源 ↗'));
    const photo = promotionPhotos.brands[key];
    const thumbnail = element('img');
    thumbnail.src = photo.src;
    thumbnail.alt = '';
    thumbnail.loading = 'lazy';
    thumbnail.decoding = 'async';
    link.append(thumbnail, text);
    byId('brand-links').append(link);
  }
  for (const type of new Set(allOffers.map((offer) => offer.type))) typeFilter.add(new Option(type));
}

const {promotionHeaders, promotionWidths} = window.dateExport;
const promotionDate = scan.checkedOn;
const currentPromotionSnapshot = {offers: allOffers};

function promotionRow(offer, recordDate) {
  return [offer.type, offer.title, recordDate, offer.start || '', offer.end || '', '克罗地亚',
    brands[offer.brand]?.label || offer.brand, offer.model, window.dateExport.offerContent(offer, 'EUR', savings(offer)),
    offer.screenshotUrl || '', offer.url];
}

window.dateExport.setup({
  anchor: exportButton,
  kind: 'promotions',
  getCurrent: () => [[promotionDate, currentPromotionSnapshot]],
  makeRows: (date, snapshot) => (snapshot.offers).map((offer) => promotionRow(offer, date)),
  headers: promotionHeaders,
  widths: promotionWidths,
  links: [9, 10],
  name: '克罗地亚摩托车促销'
});

exportButton.addEventListener('click', async () => {
  if (!visibleOffers.length) return;
  const selection = visibleOffers;
  const records = selection.map((offer) => promotionRow(offer, offer.checkedOn || promotionDate));
  exportButton.disabled = true;
  download.hidden = true;
  downloadStatus.textContent = '正在生成 Excel…';
  try {
    const blob = await window.createCatalogWorkbook(promotionHeaders, records, promotionWidths, [9, 10], '克罗地亚摩托车促销');
    if (downloadUrl) URL.revokeObjectURL(downloadUrl);
    downloadUrl = URL.createObjectURL(blob);
    download.href = downloadUrl;
    download.download = '克罗地亚两轮促销_' + scan.checkedOn + '.xlsx';
    download.hidden = false;
    downloadStatus.textContent = '已生成 ' + selection.length + ' 条活动。';
    download.click();
  } catch (error) {
    console.error(error);
    downloadStatus.textContent = 'Excel 生成失败，请刷新页面后重试。';
  } finally {
    exportButton.disabled = !visibleOffers.length;
  }
});

for (const filter of [brandFilter, typeFilter, statusFilter, query]) filter.addEventListener('input', render);
byId('checked-date').textContent = '最近扫描 ' + scan.checkedOn + ' · 下次计划 ' + window.dateExport.nextDate(scan.checkedOn, 30);
for (const source of scan.sources) {
  const state = source.status === 'ok' ? '本轮读取 ' + source.offers + ' 条' : '本轮读取失败，显示上次可核对记录';
  const item = element('li', '', brands[source.brand].label + ' · ' + state + ' ');
  item.append(externalLink('查看来源 ↗', source.url, 'text-link'));
  byId('scan-results').append(item);
}
for (const entry of scan.history.slice().reverse()) {
  byId('scan-history').append(element('li', '', entry.date + ' · ' + entry.sources + ' / 7 个来源组读取成功 · ' + entry.offers + ' 条保留活动'));
}
renderBrands();
render();
