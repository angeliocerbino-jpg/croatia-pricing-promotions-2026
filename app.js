'use strict';

const byId = (id) => document.getElementById(id);
const { rows, checkedOn, priceScan } = window.croatiaCatalog;
const categories = { all: '全部车型', SC: 'SC 踏板', MC: 'MC 跨骑', ADV: 'ADV 探险', NK: 'NK 街车', Sport: 'Sport 仿赛', CLC: 'CLC 巡航', 'Dual Sport': 'Dual Sport' };
const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'EUR', minimumFractionDigits: 0, maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 });
const number = new Intl.NumberFormat('zh-CN');
const storageKey = 'croatia-catalog-removed-v1';
const state = { category: 'all', removed: new Set() };
let downloadUrl;

try {
  const prior = JSON.parse(localStorage.getItem(storageKey) || '[]');
  if (Array.isArray(prior)) state.removed = new Set(prior);
} catch {
  // Removals still apply during this session.
}

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content != null) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function button(label, action, className = 'action-button') {
  const node = element('button', label, className);
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
}

function visibleRows() {
  return rows.filter((row) => !state.removed.has(row.id));
}

function categoryRows() {
  return visibleRows().filter((row) => {
    if (state.category === 'all') return true;
    if (state.category === 'MC') return row.vehicle.startsWith('MC ');
    return row.category === state.category;
  });
}

function matches() {
  const clean = (value) => value.toLowerCase().replace(/[\s-]/g, '');
  const query = clean(byId('query').value);
  const band = byId('band').value;
  const result = categoryRows().filter((row) =>
    (!band || row.band === band) && clean(row.model + ' ' + (row.quote?.version || '')).includes(query));
  const sort = byId('sort').value;
  if (sort === 'units') return result.sort((a, b) => b.units - a.units);
  if (sort === 'asc' || sort === 'desc') {
    result.sort((a, b) => {
      if (!a.quote || !b.quote) return Number(Boolean(b.quote)) - Number(Boolean(a.quote));
      return (sort === 'asc' ? 1 : -1) * (a.quote.price - b.quote.price);
    });
  }
  return result;
}

function renderControls() {
  const filters = Object.entries(categories).map(([id, label]) => {
    const node = button(label, () => {
      state.category = id;
      byId('band').value = '';
      renderControls();
      render();
    }, 'filter-button');
    node.setAttribute('aria-pressed', String(id === state.category));
    return node;
  });
  byId('categories').replaceChildren(...filters);
  const band = byId('band');
  const previous = band.value;
  const values = [...new Set(categoryRows().map((row) => row.band))];
  band.replaceChildren(new Option('全部排量', ''), ...values.map((value) => new Option(value)));
  if (values.includes(previous)) band.value = previous;
}

function updateRemoved(id, removed) {
  if (id === null) state.removed.clear();
  else if (removed) state.removed.add(id);
  else state.removed.delete(id);
  try {
    localStorage.setItem(storageKey, JSON.stringify([...state.removed]));
  } catch {
    // The in-memory selection still applies.
  }
  renderControls();
  renderComparisonModels();
  render();
}

function renderRemoved() {
  const removedRows = rows.filter((row) => state.removed.has(row.id));
  byId('removed').textContent = '已移除（' + removedRows.length + '）';
  byId('restore-all').disabled = !removedRows.length;
  byId('removed-list').replaceChildren(...(removedRows.length ? removedRows.map((row) => {
    const item = element('li', null, 'removed-row');
    item.append(element('span', row.model), button('恢复', () => updateRemoved(row.id, false)));
    return item;
  }) : [element('li', '暂无已移除车型。')]));
}

function externalLink(label, url) {
  const link = element('a', label);
  link.href = url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

function modelCard(row) {
  const own = row.brand === 'CFMOTO';
  const model = row.model.slice(row.brand.length).trim();
  const card = element('article', null, own ? 'model-card own-card' : 'model-card');
  const media = element('div', null, 'model-media');
  const photo = window.croatiaPhotos[row.id];
  const missing = element('span', '车型图片待核对', 'missing-photo');
  missing.hidden = Boolean(photo);
  if (photo) {
    const image = element('img');
    image.src = photo.file;
    image.alt = photo.label || row.model;
    image.width = 760;
    image.height = 490;
    image.loading = 'lazy';
    image.decoding = 'async';
    image.addEventListener('error', () => {
      image.hidden = true;
      missing.hidden = false;
    });
    media.append(image);
    if (photo.label) media.append(element('span', '参考图 · ' + photo.label, 'photo-caption'));
  }
  const remove = button('×', () => updateRemoved(row.id, true), 'card-remove');
  remove.setAttribute('aria-label', '移除 ' + row.model);
  remove.title = '移除车型';
  media.append(missing, remove);

  const body = element('div', null, 'model-body');
  body.append(element('p', row.brand, 'model-brand'), element('h4', model, 'model-title'));
  body.append(element('p', row.quote ? money.format(row.quote.price) : '待核对', row.quote ? 'model-price' : 'model-price unpriced'));
  if (row.quote) body.append(element('p', row.quote.version + ' · ' + row.quote.kind + ' · 核对 ' + (row.quote.checkedOn || checkedOn), 'model-version'));
  const stats = element('dl', null, 'model-stats');
  const metrics = [['登记量', number.format(row.units) + ' 台'], ['段内份额', percent.format(row.share)]];
  if (row.rank != null) metrics.push(['段内排名', '第 ' + row.rank + ' 名']);
  for (const [label, text] of metrics) {
    const metric = element('div');
    metric.append(element('dt', label), element('dd', text));
    stats.append(metric);
  }
  body.append(stats);

  const sources = element('div', null, 'model-sources');
  if (row.quote) sources.append(externalLink('报价来源 ↗', row.quote.url));
  if (photo?.source && photo.source !== row.quote?.url) sources.append(externalLink('图片来源 ↗', photo.source));
  if (row.note) {
    const details = element('details', null, 'model-note');
    details.append(element('summary', '车型备注'), element('p', row.note));
    body.append(details);
  }
  const actions = element('div', null, 'model-actions');
  const compare = button(own ? '设为春风车型' : '设为竞品', () => {
    const side = own ? 'own' : 'rival';
    byId(side + '-model').value = row.id;
    applyComparisonQuote(side);
    byId('compare').scrollIntoView({ block: 'start' });
    byId(side + '-model').focus({ preventScroll: true });
  }, 'action-button card-compare');
  actions.append(sources, compare);
  card.append(media, body, actions);
  return card;
}

function render() {
  const filtered = matches();
  const groupName = (row) => (row.category === 'SC' ? categories.SC : 'MC · ' + categories[row.category]) + ' · ' + row.band;
  const groups = new Map(rows.map((row) => [groupName(row), []]));
  for (const row of filtered) groups.get(groupName(row)).push(row);
  const segments = [...groups].filter(([, models]) => models.length).map(([label, models]) => {
    const section = element('section', null, 'segment');
    const title = element('h3', label);
    title.append(element('span', models.length + ' 个车型'));
    const cards = element('div', null, 'model-grid');
    cards.append(...models.map(modelCard));
    section.append(title, cards);
    return section;
  });
  byId('groups').replaceChildren(...(segments.length ? segments : [element('p', '没有符合筛选条件的车型。')]));
  byId('results').textContent = '显示 ' + filtered.length + ' 个车型';
  byId('export-filtered').disabled = !filtered.length;
  byId('export-all').disabled = !visibleRows().length;
  renderRemoved();
}

function updateComparison() {
  const own = byId('own-price').valueAsNumber;
  const rival = byId('rival-price').valueAsNumber;
  const newRival = byId('rival-new-price').valueAsNumber;
  const output = byId('compare-result');
  const target = byId('compare-target');
  const gap = byId('target-gap');
  target.textContent = '—';
  gap.textContent = '';
  if (!(own > 0 && rival > 0)) {
    output.textContent = '填入两个有效基准报价后显示价差。';
    return;
  }
  const difference = rival - own;
  output.textContent = difference === 0 ? '春风与竞品基准价相同。'
    : '春风比竞品' + (difference > 0 ? '低 ' : '高 ') + money.format(Math.abs(difference))
      + '（' + percent.format(Math.abs(difference) / rival) + '，以竞品为基准）。';
  if (!(newRival > 0)) return;
  const targetPrice = Math.round(newRival * (own / rival) * 100) / 100;
  if (!Number.isFinite(targetPrice)) return;
  target.textContent = money.format(targetPrice);
  gap.textContent = '目标价与竞品新报价相差 ' + money.format(Math.abs(newRival - targetPrice)) + '。';
}

function applyComparisonQuote(side) {
  const quote = rows.find((row) => row.id === byId(side + '-model').value)?.quote;
  byId(side + '-price').value = quote?.price ?? '';
  byId(side + '-version').textContent = quote ? quote.version + ' · ' + quote.kind + ' · 核对 ' + (quote.checkedOn || checkedOn) : '';
  if (side === 'rival') byId('rival-new-price').value = quote?.price ?? '';
  updateComparison();
}

function renderComparisonModels() {
  for (const [id, isOwn] of [['own', true], ['rival', false]]) {
    const select = byId(id + '-model');
    const previous = select.value;
    const options = visibleRows().filter((row) => (row.brand === 'CFMOTO') === isOwn);
    select.replaceChildren(new Option('请选择车型', ''), ...options.map((row) => new Option(row.model, row.id)));
    if (options.some((row) => row.id === previous)) select.value = previous;
    else if (previous) applyComparisonQuote(id);
  }
  updateComparison();
}

async function exportRows(selection, filename) {
  if (!selection.length) return;
  const data = selection.map((row) => priceExportRow(row, checkedOn));
  const download = byId('download');
  byId('export-status').textContent = '正在生成 Excel…';
  try {
    const blob = await window.createCatalogWorkbook(priceExportHeaders, data, priceExportWidths, [11], '克罗地亚车型报价');
    if (downloadUrl) URL.revokeObjectURL(downloadUrl);
    downloadUrl = URL.createObjectURL(blob);
    download.href = downloadUrl;
    download.download = filename + '.xlsx';
    download.hidden = false;
    byId('export-status').textContent = '已生成 ' + data.length + ' 个车型。';
    download.click();
  } catch (error) {
    console.error(error);
    byId('export-status').textContent = 'Excel 生成失败。';
  }
}

byId('coverage').textContent = rows.length + ' 个登记车型 · ' + rows.filter((row) => row.quote).length
  + ' 个有报价或参考价 · EUR' + (priceScan
    ? ' · 最近价格抓取 ' + priceScan.checkedOn + ' · 核对 ' + priceScan.matched + '/' + priceScan.total + ' 款 · 下次 ' + priceScan.nextDate
    : ' · 初始报价核对 ' + checkedOn);
for (const id of ['band', 'query', 'sort']) byId(id).addEventListener('input', render);
byId('removed').addEventListener('click', () => byId('removed-dialog').showModal());
byId('restore-all').addEventListener('click', () => updateRemoved(null, false));
const priceExportHeaders = ['车辆大类', '车型类别', '排量段', '登记车型', '登记量（台）', '段内份额', '段内车型排名', '当地价（EUR）', '报价版本', '报价口径', '来源', '报价链接', '核对日期', '备注'];
const priceExportWidths = [14, 14, 15, 29, 15, 14, 16, 16, 35, 20, 25, 76, 15, 43];

function priceExportRow(row, baselineDate) {
  return [row.vehicle, row.category === 'SC' ? '踏板' : row.category, row.band, row.model,
    row.units, percent.format(row.share), row.rank, row.quote?.price, row.quote?.version, row.quote?.kind,
    row.quote?.publisher, row.quote?.url, row.quote ? (row.quote.checkedOn || baselineDate) : null, row.note];
}

window.dateExport.setup({
  anchor: byId('export-all'),
  kind: 'prices',
  getCurrent: () => [[priceScan?.checkedOn || checkedOn, {rows, checkedOn}]],
  makeRows: (date, snapshot) => snapshot.rows.map((row) => [date, ...priceExportRow(row, snapshot.checkedOn)]),
  headers: ['采集日期', ...priceExportHeaders],
  widths: [16, ...priceExportWidths],
  links: [12],
  name: '克罗地亚车型报价'
});

byId('export-all').addEventListener('click', () => exportRows(visibleRows(), '克罗地亚车型报价_全部'));
byId('export-filtered').addEventListener('click', () => exportRows(matches(), '克罗地亚车型报价_筛选'));
byId('compare-date').textContent = '见各车型报价核对日';
for (const id of ['own', 'rival']) {
  byId(id + '-model').addEventListener('change', () => applyComparisonQuote(id));
  byId(id + '-price').addEventListener('input', () => {
    byId(id + '-version').textContent = '手动输入';
    updateComparison();
  });
}
byId('rival-new-price').addEventListener('input', updateComparison);
renderControls();
renderComparisonModels();
render();
