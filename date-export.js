(() => {
  'use strict';

  const datePattern = /^\d{4}-\d{2}-\d{2}$/;
  const exportScript = new URL(document.currentScript.src);
  const archiveRoot = new URL('data/export-history/', exportScript);

  function nextDate(date, days) {
    const value = new Date(date + 'T00:00:00Z');
    value.setUTCDate(value.getUTCDate() + days);
    return value.toISOString().slice(0, 10);
  }

  async function readJson(url) {
    const response = await fetch(url, {cache: 'no-cache', signal: AbortSignal.timeout(12000)});
    if (!response.ok) throw new Error('HTTP ' + response.status);
    return response.json();
  }

  function offerContent(offer, currency, discount) {
    const format = new Intl.NumberFormat('en-US', {style: 'currency', currency, maximumFractionDigits: currency === 'HUF' ? 0 : 2});
    const amounts = [['原价', offer.original], ['促销价', offer.price], ['优惠', discount]]
      .filter(([, price]) => Number.isFinite(price))
      .map(([label, price]) => label + ' ' + format.format(price));
    return [
      amounts.join('，'),
      offer.translated === false && offer.summary ? '原文：' + offer.summary : offer.summary,
      offer.terms, offer.timing,
      offer.scope ? '参与范围：' + offer.scope : ''
    ].filter(Boolean).join('。');
  }

  function setup({anchor, kind, getCurrent, makeRows, headers, widths, links, name}) {
    const template = document.createElement('template');
    template.innerHTML = `
      <button type="button" class="date-export-trigger">按日期导出</button>
      <dialog class="date-export-dialog" aria-labelledby="date-export-title">
        <div class="date-export-heading">
          <h2 id="date-export-title">按日期导出 Excel</h2>
          <form method="dialog"><button type="submit">关闭</button></form>
        </div>
        <p>按采集日期选取，可将多期记录导出到同一个 Excel。</p>
        <div class="date-export-actions">
          <button type="button" data-select>全选</button>
          <button type="button" data-clear>取消全选</button>
        </div>
        <div class="date-export-list" role="group" aria-label="采集日期"></div>
        <p role="status" data-status></p>
        <div class="date-export-actions">
          <button type="button" data-export>导出所选日期</button>
          <a hidden data-download>手动下载 Excel</a>
        </div>
      </dialog>`;
    const trigger = template.content.querySelector('.date-export-trigger');
    const dialog = template.content.querySelector('dialog');
    const list = dialog.querySelector('.date-export-list');
    const status = dialog.querySelector('[data-status]');
    const submit = dialog.querySelector('[data-export]');
    const select = dialog.querySelector('[data-select]');
    const clear = dialog.querySelector('[data-clear]');
    const download = dialog.querySelector('[data-download]');
    let available = new Map();
    let downloadUrl;
    let busy = false;

    anchor.after(trigger);
    document.body.append(dialog);

    function markSelection() {
      const count = list.querySelectorAll('input:checked').length;
      submit.disabled = busy || !count;
      select.disabled = clear.disabled = busy || !available.size;
      status.textContent = '已选择 ' + count + ' 个日期';
    }

    async function loadDates() {
      available = new Map();
      if (kind) {
        try {
          const index = await readJson(new URL('index.json', archiveRoot));
          for (const date of index[kind] || []) {
            if (datePattern.test(date)) {
              const path = new URL(kind + '/' + date + '.json', archiveRoot);
              available.set(date, () => readJson(path));
            }
          }
        } catch {
          // The latest snapshot remains available before the archive is published.
        }
      }
      const current = await getCurrent();
      for (const [date, snapshot] of current) {
        if (datePattern.test(date)) available.set(date, async () => snapshot);
      }
      return [...available.keys()].sort().reverse();
    }

    trigger.addEventListener('click', async () => {
      if (busy) return;
      busy = true;
      submit.disabled = select.disabled = clear.disabled = true;
      download.hidden = true;
      list.replaceChildren();
      status.textContent = '正在读取日期…';
      dialog.showModal();
      try {
        const dates = await loadDates();
        for (const date of dates) {
          const label = document.createElement('label');
          const input = document.createElement('input');
          input.type = 'checkbox';
          input.value = date;
          input.checked = date === dates[0];
          label.append(input, date);
          list.append(label);
        }
      } catch (error) {
        console.error(error);
      } finally {
        busy = false;
        markSelection();
        if (!available.size) status.textContent = '暂无可导出的采集记录。';
      }
    });
    list.addEventListener('change', markSelection);

    for (const [control, checked] of [[select, true], [clear, false]]) {
      control.addEventListener('click', () => {
        for (const input of list.querySelectorAll('input')) input.checked = checked;
        markSelection();
      });
    }

    submit.addEventListener('click', async () => {
      const selected = [...list.querySelectorAll('input:checked')].map((input) => input.value);
      if (busy || !selected.length) return;
      busy = true;
      markSelection();
      const inputs = list.querySelectorAll('input');
      for (const input of inputs) input.disabled = true;
      status.textContent = '正在生成 Excel…';
      download.hidden = true;
      try {
        const records = [];
        for (const date of selected) {
          const snapshot = await available.get(date)().catch(() => {
            throw new Error('无法读取 ' + date + ' 的记录，请刷新后重试。');
          });
          for (const row of makeRows(date, snapshot)) records.push(row);
        }
        if (!records.length) {
          status.textContent = '所选日期没有可导出的记录。';
          return;
        }
        const file = await window.createCatalogWorkbook(headers, records, widths, links, name);
        if (downloadUrl) URL.revokeObjectURL(downloadUrl);
        downloadUrl = URL.createObjectURL(file);
        download.href = downloadUrl;
        const dates = selected.length === 1 ? selected[0] : selected.at(-1) + '_至_' + selected[0];
        download.download = name + '_' + dates + '.xlsx';
        download.hidden = false;
        status.textContent = '已导出 ' + selected.length + ' 个日期，共 ' + records.length + ' 条记录。';
        download.click();
      } catch (error) {
        console.error(error);
        status.textContent = error.message.startsWith('无法读取') ? error.message : 'Excel 生成失败，请重试。';
      } finally {
        busy = false;
        for (const input of inputs) input.disabled = false;
        submit.disabled = !selected.length;
        select.disabled = clear.disabled = !available.size;
      }
    });
  }

  const promotionHeaders = ['类别区分', '促销标题', '记录日期', '促销起始日期', '促销截止日期', '促销国家', '品牌', '促销车型', '具体促销内容', '促销页面截图', '促销链接'];
  const promotionWidths = [18, 40, 16, 17, 17, 15, 18, 36, 80, 25, 72];
  window.dateExport = {setup, nextDate, offerContent, promotionHeaders, promotionWidths};
})();
