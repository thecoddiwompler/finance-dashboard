'use strict';

// page: 'overview' or an instrument kind from by_kind, read from the URL hash (#mutual_fund)
// hidden: {chart key: Set of series labels switched off in its legend}; txnMonth: 'YYYY-MM' picked on a tab's bar chart
// masked: amounts hidden behind the eye button, for looking at this with people around
const state = { data: null, page: 'overview', range: 0, charts: {}, hidden: {}, txnLimit: 25, txnMonth: null, prefs: loadPrefs(),
  masked: loadMasked() };
const $ = (id) => document.getElementById(id);
const FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif';

// ---------- Formatting ----------
const INR = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
const UNITS = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 });
const PRICE = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const TXN_LABELS = {
  BUY: 'Buy', SELL: 'Sell', SWITCH_IN: 'Switch in', SWITCH_OUT: 'Switch out', DEPOSIT: 'Deposit',
  WITHDRAWAL: 'Withdrawal', DIVIDEND: 'Income', DIVIDEND_REINVEST: 'Dividend reinvested', INTEREST: 'Interest',
  BONUS: 'Bonus', SPLIT: 'Split',
};
const CLASS_LABELS = { equity: 'Equity', debt: 'Debt', cash: 'Cash', gold: 'Gold', real_estate: 'Real estate', other: 'Other' };
// Fixed per asset class, in palette order, so a colour always means the same thing.
const CLASS_COLORS = { equity: '--s1', debt: '--s2', cash: '--s3', gold: '--s4', real_estate: '--s5', other: '--muted' };
const LIQUIDITY_LABELS = { liquid: 'Within days', market: 'Sellable at market price', locked: 'Locked in' };
const UNIT_COLUMNS = { units: 'Units', g: 'Grams', piece: 'Pieces' };
// Kinds whose provider is worth a breakdown, and what to call it
const PROVIDER_TITLES = { mutual_fund: 'By fund house', nps: 'By pension fund manager', epf: 'By employer', fixed_deposit: 'By bank', other: 'By provider' };

// While masked, every rupee figure and quantity reads ₹••• or •••; percentages, arrows and dates stay.
const MASK = '•••';
function money(v) {
  if (v == null) return '—';
  if (state.masked) return `₹${MASK}`;
  const r = Math.round(v);
  return (r < 0 ? '−₹' : '₹') + INR.format(Math.abs(r));
}
function signedMoney(v) { return v == null ? '—' : (Math.round(v) > 0 ? '+' : '') + money(v); }
function compact(v, digits = 2) {
  if (v == null) return '—';
  if (state.masked) return `₹${MASK}`;
  const a = Math.abs(v), s = v < 0 ? '−' : '';
  const trim = (n, d) => String(Number(n.toFixed(d)));
  if (a >= 1e7) return `${s}₹${trim(a / 1e7, digits)}Cr`;
  if (a >= 1e5) return `${s}₹${trim(a / 1e5, digits)}L`;
  if (a >= 1e3) return `${s}₹${trim(a / 1e3, 1)}K`;
  return `${s}₹${Math.round(a)}`;
}
function pct(v, digits = 1) { return v == null ? '—' : `${v.toFixed(digits)}%`; }
function rate(v) { return v == null ? '—' : pct(v * 100); }
function parseDate(iso) { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d || 1); }
function fmtDate(iso) { if (!iso) return '—'; const d = parseDate(iso); return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`; }
function fmtMonth(iso) { const d = parseDate(iso); return `${MONTHS[d.getMonth()]} ${d.getFullYear()}`; }
function shortMonth(iso) { const d = parseDate(iso); return `${MONTHS[d.getMonth()]} '${String(d.getFullYear()).slice(2)}`; }
function daysBetween(a, b) { return Math.round((parseDate(b) - parseDate(a)) / 864e5); }
function duration(days) {
  if (days < 60) return `${days} days`;
  if (days < 730) return `${Math.round(days / 30.44)} months`;
  return `${(days / 365.25).toFixed(1)} years`;
}
function plural(n, word) { return `${n} ${word}${n === 1 ? '' : 's'}`; }
// In capitals, but an acronym's plural keeps its small s: 'Stocks & ETFs' → 'STOCKS & ETFs'
function caps(label) { return label.replace(/\S+/g, (w) => (/^[A-Z]{2,}s$/.test(w) ? w : w.toUpperCase())); }
// 74 → '6 years 2 months'
function yearsMonths(n) {
  return [Math.floor(n / 12) && plural(Math.floor(n / 12), 'year'), n % 12 && plural(n % 12, 'month')].filter(Boolean).join(' ') || '0 months';
}
// '4.581 g', '2 pieces', '9,164.557 units'
function quantity(n, unit) { return `${units(n)} ${unit === 'piece' && n !== 1 ? 'pieces' : unit}`; }
function units(n) { return state.masked ? MASK : UNITS.format(n); }
function price(v) { return state.masked ? `₹${MASK}` : `₹${PRICE.format(v)}`; }
// Notes written by the importers can carry amounts too (EPF pension, a restated trade's price)
function noteText(s) { return state.masked && s ? s.replace(/₹\s?[\d,.]+(?:\s?(?:Cr|L|K))?/g, `₹${MASK}`) : s; }
function gainClass(v) { return v > 0.5 ? 'up' : v < -0.5 ? 'down' : ''; }
function rateClass(v) { return v > 0.0005 ? 'up' : v < -0.0005 ? 'down' : ''; }
// A gain or loss shows its direction as colour plus an arrow, never colour alone, and no sign: ▲ ₹9.22L, ▼ ₹3.6K.
function gain(v, fmt = compact) {
  if (v == null) return '—';
  const dir = gainClass(v);
  return h('span', { class: `gain ${dir}` }, `${{ up: '▲ ', down: '▼ ' }[dir] || ''}${fmt(Math.abs(v))}`);
}
// The same for a table cell, with the percentage underneath
function gainCell(v, percent) {
  return [gain(v, money), percent == null ? null : h('span', { class: 'small' }, pct(Math.abs(percent)))];
}
// A rate of return in its direction's colour: 8.9% in green
function rateText(v, suffix = '') { return v == null ? '—' : h('span', { class: rateClass(v) }, `${pct(v * 100)}${suffix}`); }
// XIRR over short periods annualises noise, so under a year show the plain return.
function returnCell(xirr, earned, invested, days) {
  if (xirr == null && earned == null) return '—';
  if (days >= 365 && xirr != null) return rateText(xirr);
  return invested ? rateText(earned / invested) : '—';
}

// ---------- DOM helpers ----------
function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'style') Object.assign(el.style, v);
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c != null && c !== false) el.append(c instanceof Node ? c : String(c));
  }
  return el;
}
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
function alpha(hex, a) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
}
// columns: { label, render(row), num?, key? (its footer cell), sort?(row) → number or text to sort by }.
// opts: { foot: {key: content} }. A column with `sort` gets a heading button: the first click
// puts numbers high to low and text A to Z, the next click reverses it.
function table(columns, rows, opts = {}) {
  const cell = (tag, col, content) => h(tag, { class: col.num ? 'num' : null }, content);
  const tbody = h('tbody');
  const fill = (list) => tbody.replaceChildren(...list.map((r) =>
    h('tr', null, columns.map((c) => cell('td', c, c.render(r))))));
  fill(rows);
  const heads = columns.map((c) => {
    if (!c.sort) return cell('th', c, c.label);
    const th = cell('th', c, h('button', { class: 'sort', type: 'button' }, c.label));
    th.firstChild.addEventListener('click', () => {
      const numeric = rows.some((r) => typeof c.sort(r) === 'number');
      const first = numeric ? 'descending' : 'ascending';
      const order = th.getAttribute('aria-sort') === first ? (numeric ? 'ascending' : 'descending') : first;
      for (const other of heads) other.removeAttribute('aria-sort');
      th.setAttribute('aria-sort', order);
      const key = (r) => c.sort(r) ?? (numeric ? -Infinity : '');
      const compare = (a, b) => {
        const x = key(a), y = key(b);
        return numeric ? (x > y) - (x < y) : String(x).localeCompare(String(y));
      };
      fill(rows.slice().sort((a, b) => compare(a, b) * (order === 'ascending' ? 1 : -1)));
    });
    return th;
  });
  return h('table', null, h('thead', null, h('tr', null, heads)), tbody,
    opts.foot ? h('tfoot', null, h('tr', null, columns.map((c) => cell('td', c, opts.foot[c.key] ?? '')))) : null);
}
function withSmall(main, small, cls) {
  return [h('span', { class: cls }, main), small ? h('span', { class: 'small' }, small) : null];
}

// ---------- Tooltip (shared by canvas charts and HTML bars) ----------
const tip = $('tip');
function showTip(x, y, title, rows) {
  tip.replaceChildren(
    h('div', { class: 'tip-title' }, title),
    ...rows.map((r) => h('div', { class: 'tip-row' },
      h('span', { class: 'key-line', style: { background: r.color || 'transparent' } }),
      h('strong', null, r.value),
      h('span', null, r.label))));
  const box = tip.getBoundingClientRect();
  let left = x + 16;
  if (left + box.width > window.innerWidth - 8) left = x - box.width - 16;
  const top = Math.min(Math.max(8, y - box.height / 2), window.innerHeight - box.height - 8);
  tip.style.left = `${Math.max(8, left)}px`;
  tip.style.top = `${top}px`;
  tip.style.opacity = '1';
}
function hideTip() { tip.style.opacity = '0'; }
function hoverable(el, title, rows) {
  el.tabIndex = 0;
  el.addEventListener('pointermove', (e) => showTip(e.clientX, e.clientY, title, rows()));
  el.addEventListener('pointerleave', hideTip);
  el.addEventListener('focus', () => { const r = el.getBoundingClientRect(); showTip(r.right, r.top + r.height / 2, title, rows()); });
  el.addEventListener('blur', hideTip);
  return el;
}

// ---------- Preferences (per browser) ----------
function loadMasked() {
  try { return localStorage.getItem('md.masked') === '1'; } catch (e) { return false; }
}
function showMasked() {
  const btn = $('mask');
  btn.setAttribute('aria-pressed', String(state.masked));
  btn.title = state.masked ? 'Show amounts' : 'Hide amounts';
  // SVG elements have no .hidden property, so set the attribute itself
  btn.querySelector('.eye-open').toggleAttribute('hidden', state.masked);
  btn.querySelector('.eye-shut').toggleAttribute('hidden', !state.masked);
}
function loadPrefs() {
  try { return JSON.parse(localStorage.getItem('md.prefs')) || {}; } catch (e) { return {}; }
}
function savePrefs() {
  try { localStorage.setItem('md.prefs', JSON.stringify(state.prefs)); } catch (e) { /* private mode */ }
}

// ---------- Navigation ----------
function kindView() { return state.data?.by_kind?.find((k) => k.kind === state.page); }

function pageFromHash() {
  const key = decodeURIComponent(location.hash.slice(1));
  return state.data?.by_kind?.some((k) => k.kind === key) ? key : 'overview';
}

function renderNav(d) {
  const pages = [{ kind: 'overview', label: 'Overview' }, ...d.by_kind];
  $('tabs').replaceChildren(...pages.map((p) =>
    h('a', { href: `#${p.kind}`, 'aria-current': p.kind === state.page ? 'page' : null }, p.label)));
  $('tabs').hidden = false;
  $('tabs').querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

function route() {
  const d = state.data;
  if (!d || d.empty) return;
  const page = pageFromHash();
  if (page !== state.page) {
    state.page = page;
    state.txnLimit = 25;
    state.txnMonth = null;
    $('k-txn-search').value = '';
    window.scrollTo(0, 0);
  }
  renderNav(d);
  $('page-overview').hidden = page !== 'overview';
  $('page-kind').hidden = page === 'overview';
  const v = kindView();
  document.title = v ? `${v.label} · Money Dashboard` : 'Money Dashboard';
  hideTip();
  renderPage();
}

function renderPage() {
  const d = state.data;
  if (state.page === 'overview') renderOverview(d);
  else renderKind(d, kindView());
}

// ---------- Shared blocks (p is the id prefix: '' on the overview, 'k-' on an instrument tab) ----------
function renderHero(p, v, label, meta) {
  $(`${p}hero-label`).textContent = label;
  $(`${p}hero-value`).textContent = money(v.value);
  const delta = $(`${p}hero-delta`);
  delta.hidden = v.counts_in_returns === false;  // cash has no gain
  delta.className = 'delta';
  delta.replaceChildren(gain(v.unrealized, money), h('span', { class: gainClass(v.unrealized) },
    ` (${pct(Math.abs(v.unrealized_pct ?? 0))}) unrealised ${v.unrealized < -0.5 ? 'loss' : 'gain'}`));
  $(`${p}hero-meta`).textContent = meta;
}

// part: which piece of the total value's makeup the tile stands for, if any
function renderTiles(p, tiles) {
  $(`${p}tiles`).replaceChildren(...tiles.map(([label, value, note, part]) => {
    const tile = h('div', { class: 'card tile', 'data-part': part },
      h('div', { class: 'label' }, label), h('div', { class: 'value' }, value), h('div', { class: 'note' }, note));
    return part ? linked(tile, part) : tile;
  }));
}

function returnTiles(v, first, asOf) {
  const annualised = daysBetween(first, asOf) >= 365 || !v.money_in;
  return [
    ['Invested', compact(v.cost), 'Cost of what you hold now'],
    annualised
      ? ['XIRR', rateText(v.xirr), `Annualised return since ${fmtMonth(first)}`]
      : ['Return', rateText(v.lifetime_gain / v.money_in), `Not annualised: under a year since ${fmtMonth(first)}`],
    ['Lifetime gain', gain(v.lifetime_gain), `${compact(v.realized)} booked + ${compact(v.unrealized)} on paper`],
    ['Net money in', compact(v.net_invested), `${compact(v.money_in)} put in, ${compact(v.money_out)} taken out`],
  ];
}

function renderCompare(p, you, b, fd) {
  const tiles = [
    { cls: 'you', label: 'You', ...you },
    b && { label: 'Same cash flows in Nifty 50', xirr: b.xirr, value: b.value, gain: b.gain },
    fd && { label: `Same cash flows in a ${pct(fd.rate * 100, 0)} FD`, xirr: fd.rate, value: fd.value, gain: fd.gain },
  ].filter(Boolean);
  $(`${p}compare`).replaceChildren(...tiles.map((t) => h('div', { class: `card tile ${t.cls || ''}` },
    h('div', { class: 'label' }, t.label),
    h('div', { class: 'value' }, `${rate(t.xirr)} XIRR`),
    h('div', { class: 'note' }, `Worth ${compact(t.value)} today · `, gain(t.gain), t.gain < -0.5 ? ' loss' : ' gain'))));
}

function cutoffIndex(dates, months) {
  if (!months) return 0;
  const end = parseDate(dates[dates.length - 1]);
  const start = new Date(end.getFullYear(), end.getMonth() - months, end.getDate());
  const i = dates.findIndex((iso) => parseDate(iso) >= start);
  return i < 0 ? 0 : i;
}

const crosshair = {
  id: 'crosshair',
  beforeDatasetsDraw(chart) {
    const active = chart.getActiveElements();
    if (!active.length) return;
    const x = Math.round(active[0].element.x) + 0.5;
    const { top, bottom } = chart.chartArea;
    const ctx = chart.ctx;
    ctx.save();
    ctx.strokeStyle = css('--axis');
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, top);
    ctx.lineTo(x, bottom);
    ctx.stroke();
    ctx.restore();
  },
};

// Labels the end of the series the story is about; the legend and tooltip carry the rest.
const endLabel = {
  id: 'endLabel',
  afterDatasetsDraw(chart, _args, opts) {
    if (!opts || !opts.text || !chart.isDatasetVisible(0)) return;
    const point = chart.getDatasetMeta(0).data.at(-1);
    if (!point) return;
    const ends = chart.data.datasets.map((_, i) => chart.getDatasetMeta(i).data.at(-1)?.y ?? point.y);
    const ctx = chart.ctx;
    ctx.save();
    ctx.beginPath();
    ctx.arc(point.x, point.y, 4, 0, Math.PI * 2);
    ctx.fillStyle = opts.color;
    ctx.strokeStyle = css('--surface');
    ctx.lineWidth = 2;
    ctx.fill();
    ctx.stroke();
    ctx.font = `600 12px ${FONT}`;
    ctx.fillStyle = css('--ink');
    ctx.textAlign = 'right';
    ctx.textBaseline = 'bottom';
    ctx.fillText(opts.text, point.x, Math.min(...ends) - 10);
    ctx.restore();
  },
};

function baseOptions(labels, tooltip) {
  const muted = css('--muted');
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 250 },
    interaction: { mode: 'index', intersect: false },
    layout: { padding: { top: 24 } },
    plugins: { legend: { display: false }, tooltip: { enabled: false, external: tooltip } },
    scales: {
      x: {
        grid: { display: false },
        border: { color: css('--axis') },
        ticks: { color: muted, maxRotation: 0, autoSkip: true, maxTicksLimit: 7, font: { family: FONT, size: 12 }, callback: (_, i) => shortMonth(labels[i]) },
      },
      y: {
        beginAtZero: true,
        grid: { color: css('--grid'), lineWidth: 1 },
        border: { display: false },
        ticks: { display: !state.masked, color: muted, maxTicksLimit: 6, font: { family: FONT, size: 12 }, callback: (v) => compact(v, 1) },
      },
    },
  };
}

function chartTooltip(title, rows) {
  return ({ chart, tooltip }) => {
    if (tooltip.opacity === 0 || !tooltip.dataPoints?.length) return hideTip();
    const i = tooltip.dataPoints[0].dataIndex;
    const box = chart.canvas.getBoundingClientRect();
    showTip(box.left + tooltip.caretX, box.top + Math.min(tooltip.caretY, chart.chartArea.bottom), title(i), rows(i));
  };
}

// Legend entries double as switches: click one to hide or show its series. The choice sticks across redraws.
function legend(el, key, items) {
  const hidden = (state.hidden[key] ??= new Set());
  el.replaceChildren(...items.map((it) => h('li', null, h('button', {
    type: 'button', class: 'legend-item', 'aria-pressed': String(!hidden.has(it.label)),
    title: 'Show or hide this series',
    onclick: (e) => {
      const show = hidden.has(it.label);
      if (show) hidden.delete(it.label); else hidden.add(it.label);
      e.currentTarget.setAttribute('aria-pressed', String(show));
      const chart = state.charts[key];
      const i = chart ? chart.data.datasets.findIndex((ds) => ds.label === it.label) : -1;
      if (i >= 0) { chart.setDatasetVisibility(i, show); chart.update(); }
    },
  }, h('span', { class: it.rect ? 'key-rect' : 'key-line', style: { background: it.color } }), it.label))));
  return (label) => !hidden.has(label);
}

// t: { d, value, cost, bench }. Without returns (cash) only the value line is drawn.
function renderGrowth(p, t, valueLabel, returns = true) {
  const i0 = cutoffIndex(t.d, state.range);
  const labels = t.d.slice(i0);
  const value = t.value.slice(i0), cost = t.cost.slice(i0), bench = t.bench.slice(i0);
  const c = { value: css('--s1'), cost: css('--muted'), bench: css('--s2'), up: css('--up-text'), down: css('--down-text') };
  const hasBench = returns && bench.some((v) => v != null);
  const BENCH = 'Nifty 50, same cash flows';

  const shown = legend($(`${p}growth-legend`), `${p}growth`, [
    { label: valueLabel, color: c.value },
    returns && { label: 'Invested', color: c.cost },
    hasBench && { label: BENCH, color: c.bench },
  ].filter(Boolean));

  const line = (label, data, color, extra) => ({
    label, data, borderColor: color, borderWidth: 2, pointRadius: 0, pointHoverRadius: 5,
    pointHoverBorderWidth: 2, pointHoverBorderColor: css('--surface'), pointHoverBackgroundColor: color,
    borderJoinStyle: 'round', borderCapStyle: 'round', fill: false, hidden: !shown(label), ...extra,
  });
  // With returns, the band between value and invested is the gain on paper: green above, red below.
  const fill = returns ? { fill: { target: 1, above: alpha(c.up, 0.16), below: alpha(c.down, 0.16) } }
    : { fill: 'origin', backgroundColor: alpha(c.value, 0.1) };
  const datasets = [line(valueLabel, value, c.value, fill)];
  if (returns) datasets.push(line('Invested', cost, c.cost));
  if (hasBench) datasets.push(line(BENCH, bench, c.bench));

  const options = baseOptions(labels, chartTooltip(
    (i) => fmtDate(labels[i]),
    (i) => [
      shown(valueLabel) && { color: c.value, value: money(value[i]), label: valueLabel },
      returns && shown('Invested') && { color: c.cost, value: money(cost[i]), label: 'Invested' },
      hasBench && shown(BENCH) && { color: c.bench, value: money(bench[i]), label: 'Nifty 50, same flows' },
      returns && { value: gain(value[i] - cost[i], money), label: value[i] < cost[i] ? 'Loss on paper' : 'Gain on paper' },
    ].filter(Boolean)));
  options.plugins.endLabel = { text: compact(value.at(-1)), color: c.value };
  draw(`${p}growth`, $(`${p}growth-chart`), { type: 'line', data: { labels, datasets }, options, plugins: [crosshair, endLabel] });

  // Table view: one row per month (last point in each).
  const rows = [];
  labels.forEach((iso, i) => {
    if (i === labels.length - 1 || labels[i + 1].slice(0, 7) !== iso.slice(0, 7)) rows.push({ iso, v: value[i], c: cost[i], b: bench[i] });
  });
  $(`${p}growth-table`).replaceChildren(table([
    { label: 'Date', render: (r) => fmtDate(r.iso) },
    { label: 'Value', num: true, render: (r) => money(r.v) },
    returns && { label: 'Invested', num: true, render: (r) => money(r.c) },
    returns && { label: 'Gain', num: true, render: (r) => gain(r.v - r.c, money) },
    hasBench && { label: 'Nifty 50, same flows', num: true, render: (r) => money(r.b) },
  ].filter(Boolean), rows.reverse()));
}

// On an instrument tab (p 'k-'), clicking a month lists its transactions; clicking it again clears that.
function renderFlows(p, monthly) {
  $(`${p}flows-card`).hidden = !monthly.length;
  if (!monthly.length) return;
  const months = monthly.map((m) => `${m.m}-01`);
  const i0 = cutoffIndex(months, state.range);
  const rows = monthly.slice(i0);
  const labels = months.slice(i0);
  const c = { in: css('--s1'), out: css('--s2') };
  const picking = p === 'k-';
  const shown = legend($(`${p}flows-legend`), `${p}flows`,
    [{ label: 'Put in', color: c.in, rect: true }, { label: 'Taken out', color: c.out, rect: true }]);

  // A picked month stays in full colour and the rest fade, so the choice is visible on the chart.
  const tint = (color) => rows.map((r) => (picking && state.txnMonth && r.m !== state.txnMonth ? alpha(color, 0.3) : color));
  const bar = (label, data, color) => ({
    label, data, backgroundColor: tint(color), hoverBackgroundColor: color, borderRadius: 4, borderSkipped: 'start',
    maxBarThickness: 24, categoryPercentage: 0.85, barPercentage: 0.9, stack: 'flows', hidden: !shown(label),
  });
  const options = baseOptions(labels, chartTooltip(
    (i) => fmtMonth(labels[i]),
    (i) => [
      shown('Put in') && { color: c.in, value: money(rows[i].in), label: 'Put in' },
      shown('Taken out') && { color: c.out, value: money(rows[i].out), label: 'Taken out' },
      { value: signedMoney(rows[i].in - rows[i].out), label: 'Net' },
    ].filter(Boolean)));
  options.scales.x.stacked = true;
  options.scales.y.stacked = true;
  options.scales.y.grid.color = (ctx) => (ctx.tick.value === 0 ? css('--axis') : css('--grid'));
  if (picking) {
    // Redrawing replaces this chart, so wait until Chart.js has finished handling the click.
    options.onClick = (_e, active) => { if (active.length) setTimeout(pickMonth, 0, rows[active[0].index].m); };
    options.onHover = (e, active) => { e.native.target.style.cursor = active.length ? 'pointer' : 'default'; };
  }
  draw(`${p}flows`, $(`${p}flows-chart`), {
    type: 'bar',
    data: { labels, datasets: [bar('Put in', rows.map((r) => r.in), c.in), bar('Taken out', rows.map((r) => -r.out), c.out)] },
    options,
  });

  const totalIn = rows.reduce((a, r) => a + r.in, 0), totalOut = rows.reduce((a, r) => a + r.out, 0);
  $(`${p}flows-caption`).textContent = `Per month: ${compact(totalIn)} in, ${compact(totalOut)} out over this period. Switches and same-day sell-and-rebuys are netted out.`
    + (picking ? ' Click a month to list its transactions.' : '');
  $(`${p}flows-table`).replaceChildren(table([
    { label: 'Month', render: (r) => fmtMonth(`${r.m}-01`) },
    { label: 'Put in', num: true, render: (r) => (r.in ? money(r.in) : '—') },
    { label: 'Taken out', num: true, render: (r) => (r.out ? money(r.out) : '—') },
    { label: 'Net', num: true, render: (r) => signedMoney(r.in - r.out) },
  ], rows.slice().reverse()));
}

function draw(key, canvas, config) {
  if (!canvas) return;
  if (!window.Chart) {
    canvas.replaceWith(h('p', { class: 'caption' }, 'Charts need Chart.js from cdnjs.cloudflare.com, which did not load. The table view below has the same data.'));
    return;
  }
  state.charts[key]?.destroy();
  state.charts[key] = new Chart(canvas, config);
}

function barList(items, label) {
  const max = Math.max(...items.map((c) => c.weight), 1);
  return h('div', { class: 'bars' }, items.map((c) => h('div', { class: 'bar-row' },
    h('div', { class: 'bar-label' }, h('span', null, label(c)), h('span', null, `${pct(c.weight)} · ${compact(c.value)}`)),
    h('div', { class: 'bar-track' }, hoverable(h('div', { class: 'bar', style: { width: `${(c.weight / max) * 100}%` } }),
      label(c), () => [{ color: css('--s1'), value: money(c.value), label: pct(c.weight) }])))));
}

function assetMix(classes) {
  const color = (name) => css(CLASS_COLORS[name] || '--muted');
  const label = (name) => CLASS_LABELS[name] || name;
  const stack = h('div', { class: 'stack', role: 'img', 'aria-label': classes.map((c) => `${label(c.name)} ${pct(c.weight)}`).join(', ') },
    classes.map((c) => hoverable(h('div', { class: 'seg', style: { width: `${c.weight}%`, background: color(c.name) } }),
      label(c.name), () => [{ color: color(c.name), value: money(c.value), label: pct(c.weight) }])));
  const list = h('ul', { class: 'mix-legend' }, classes.map((c) => h('li', null,
    h('span', { class: 'key-rect', style: { background: color(c.name) } }),
    h('span', null, label(c.name)),
    h('span', { class: 'pct' }, pct(c.weight)),
    h('span', { class: 'amt' }, compact(c.value)))));
  return [stack, list];
}

// ---------- Overview ----------
function renderSubtitle(d) {
  const fetched = d.prices_fetched_at ? ` · prices checked ${timeAgo(d.prices_fetched_at * 1000)}` : '';
  $('subtitle').classList.remove('error');
  $('subtitle').textContent = `${d.kinds.map((k) => k.label).join(', ')} · valued on ${fmtDate(d.as_of)}${fetched}`;
}

function renderNotice(d) {
  const notice = $('notice');
  if (d.empty) {
    notice.replaceChildren(`Nothing imported yet. Fill in ${d.data_dir}/standard/, run `,
      h('code', null, 'python -m finance import'), ', then reload.');
  } else if (d.stale.length) {
    notice.replaceChildren(`Files in standard/ changed since the last import (${d.stale.join(', ')}). Run `,
      h('code', null, 'python -m finance import'), ', then reload.');
  }
  notice.hidden = !(d.empty || d.stale.length);
}

function timeAgo(ms) {
  const mins = Math.round((Date.now() - ms) / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  if (mins < 48 * 60) return `${Math.round(mins / 60)} h ago`;
  return `${Math.round(mins / 1440)} days ago`;
}

function renderOverview(d) {
  const s = d.summary;
  $('hero-value').textContent = money(s.value);
  renderTiles('', [
    ['Invested*', compact(s.invest_cost), 'Cost of what you hold now'],
    ['XIRR*', rateText(s.xirr), `Annualised return since ${fmtMonth(s.first_date)}`],
    ['Lifetime gain*', gain(s.lifetime_gain), `${compact(s.realized)} booked + ${compact(s.unrealized)} on paper`, 'gain'],
    ['Net money in*', compact(s.net_invested), `${compact(s.money_in)} put in, ${compact(s.money_out)} taken out`, 'in'],
  ]);
  renderMakeup(s);
  renderKindTiles(d);
  renderSignals(d);
  renderCompare('', { xirr: s.xirr, value: s.invest_value, gain: s.lifetime_gain }, d.benchmark, d.fd);
  renderGrowth('', d.timeline, 'Investments value');
  renderFlows('', d.monthly);
  $('asset-mix').replaceChildren(...assetMix(d.allocation.asset_class));
  $('liquidity-mix').replaceChildren(barList(d.allocation.liquidity, (c) => LIQUIDITY_LABELS[c.name] || c.name));
  renderTax(d);
}

// Total value = net money in + lifetime gain + cash, drawn as one bar under it, so the * tiles (which
// leave cash out) visibly add up to the total. A loss is hatched over the end of the money put in.
function renderMakeup(s) {
  const box = $('makeup');
  box.hidden = !(s.net_invested > 0 && s.invest_value > 0);
  if (box.hidden) return;
  const earned = s.lifetime_gain, loss = earned < 0, cash = s.value - s.invest_value;
  const parts = [
    { part: 'in', label: 'Net money in', value: s.net_invested },
    !loss && { part: 'gain', label: 'Lifetime gain', value: earned },
    { part: 'cash', label: 'Cash', value: cash },
  ].filter((x) => x && x.value >= 0.5);
  const scale = parts.reduce((sum, x) => sum + x.value, 0);
  const share = (v) => pct((v / scale) * 100);
  const color = (el) => getComputedStyle(el).getPropertyValue('--part').trim();
  const lost = { part: 'gain', label: 'Lifetime loss', value: -earned };

  const grow = !box.dataset.drawn;  // only the first time, not on every repaint
  box.dataset.drawn = '1';
  box.classList.toggle('loss', loss);
  document.querySelector('#tiles [data-part="gain"]')?.classList.toggle('loss', loss);
  const bar = h('div', { class: `makeup-bar${grow ? ' grow' : ''}`, role: 'img',
    'aria-label': parts.map((x) => `${x.label} ${share(x.value)}`).join(', ') },
  parts.map((x) => {
    const seg = h('div', { class: 'part', 'data-part': x.part, style: { flexGrow: String(x.value) } },
      loss && x.part === 'in' ? h('span', { class: 'lost', style: { width: `${(lost.value / x.value) * 100}%` } }) : null);
    return linked(hoverable(seg, x.label, () => [
      { color: color(seg), value: money(x.value), label: share(x.value) },
      loss && x.part === 'in' && { color: css('--down-text'), value: money(lost.value), label: 'lost' },
    ].filter(Boolean)), x.part);
  }));
  const legend = h('ul', { class: 'makeup-legend' }, (loss ? [parts[0], lost, ...parts.slice(1)] : parts).map((x) =>
    linked(h('li', { 'data-part': x.part }, h('span', { class: 'key-rect' }), h('span', null, x.label),
      h('span', { class: 'pct' }, share(x.value))), x.part)));
  box.replaceChildren(bar, legend);
}

// Pointing at a part of the makeup, its legend entry or its tile lights up all three
function linked(el, part) {
  const light = (on) => {
    $('makeup').classList.toggle('focus', on);
    for (const other of document.querySelectorAll('#makeup [data-part], #tiles [data-part]')) {
      other.classList.toggle('on', on && other.dataset.part === part);
    }
  };
  el.addEventListener('pointerenter', () => light(true));
  el.addEventListener('pointerleave', () => light(false));
  el.addEventListener('focus', () => light(true));
  el.addEventListener('blur', () => light(false));
  return el;
}

// The instrument's main asset class, which colours its dot as in the asset mix
function mainClass(k) {
  return k.allocation.asset_class.reduce((top, c) => (c.value > top.value ? c : top), { name: null, value: 0 }).name;
}

// Largest first, so the tiles read as a ranking of where the money sits
function renderKindTiles(d) {
  $('kind-tiles').replaceChildren(...d.by_kind.slice().sort((a, b) => b.value - a.value).map((k) => {
    const color = css(CLASS_COLORS[mainClass(k)] || '--muted');
    // XIRR, or the plain return under a year (annualising a few months is noise), as in the tables
    const annualised = daysBetween(k.first_date, d.as_of) >= 365;
    const ret = k.xirr == null || !k.money_in ? null : h('span', { class: 'kind-tile-xirr' },
      h('span', { class: 'kind-tile-pct' }, annualised ? 'XIRR ' : 'Return '),
      rateText(annualised ? k.xirr : k.lifetime_gain / k.money_in));
    return h('a', { class: 'kind-tile', href: `#${k.kind}` },
      h('div', { class: 'kind-tile-head' },
        h('span', { class: 'dot', style: { background: color, boxShadow: `0 0 0 3px ${alpha(color, 0.22)}` }, 'aria-hidden': 'true' }),
        h('span', { class: 'kind-tile-label' }, caps(k.label)),
        h('span', { class: 'kind-tile-weight' }, pct(k.weight))),
      h('div', { class: 'kind-tile-value' }, money(k.value)),
      h('div', { class: 'kind-tile-gain' }, k.counts_in_returns
        ? [gain(k.unrealized), h('span', { class: 'kind-tile-pct' }, pct(Math.abs(k.unrealized_pct ?? 0))), ret]
        : h('span', { class: 'kind-tile-pct' }, 'No gain or loss')),
      h('div', { class: 'kind-tile-bar', 'aria-hidden': 'true' },
        h('span', { style: { width: `${Math.min(100, k.weight)}%`, background: color } })));
  }));
}

// ---------- Health signals ----------
const STATUS = {
  serious: { icon: '!!', label: 'Needs attention', rank: 0 },
  warning: { icon: '!', label: 'Watch', rank: 1 },
  info: { icon: 'i', label: 'Opportunity', rank: 2 },
  good: { icon: '✓', label: 'On track', rank: 3 },
};

function healthSignals(d, prefs) {
  const s = d.summary, b = d.benchmark, fd = d.fd, disc = d.discipline, tax = d.tax;
  const out = [];

  if (b && s.xirr != null && b.xirr != null) {
    const diff = (s.xirr - b.xirr) * 100;
    out.push({
      status: diff >= -0.5 ? 'good' : diff >= -2 ? 'warning' : 'serious',
      title: diff >= 0.5 ? `Ahead of Nifty 50 by ${diff.toFixed(1)} pts` : diff > -0.5 ? 'Keeping pace with Nifty 50' : `Behind Nifty 50 by ${(-diff).toFixed(1)} pts`,
      detail: `Your XIRR is ${pct(s.xirr * 100)}, versus ${pct(b.xirr * 100)} if the same deposits and withdrawals had gone into a Nifty 50 index fund.`,
    });
  }

  if (s.xirr != null) {
    const extra = s.invest_value - fd.value;
    out.push({
      status: s.xirr >= fd.rate + 0.02 ? 'good' : s.xirr >= fd.rate ? 'warning' : 'serious',
      title: extra >= 0 ? `${compact(extra)} ahead of a 7% FD` : `${compact(-extra)} behind a 7% FD`,
      detail: `The same money in a fixed deposit at ${pct(fd.rate * 100, 0)} would be worth ${compact(fd.value)} today, before tax. FD interest is taxed every year at your slab.`,
    });
  }

  const n = disc.months_invested_12;
  out.push({
    status: n >= 10 ? 'good' : 'warning',
    title: `Invested in ${n} of the last 12 months`,
    detail: `${compact(disc.invested_12)} added over 12 months (about ${compact(disc.avg_monthly_12)} a month). Last investment ${fmtDate(s.last_investment)}.`
      + (n < 10 ? ' A monthly SIP takes timing out of the equation.' : ''),
  });

  const expense = Number(prefs.monthlyExpense) || 0;
  const missingCash = s.has_cash ? '' : ' Add your cash in standard/cash to count it too.';
  if (!expense) {
    out.push({
      status: 'info',
      title: `${compact(s.liquid_value)} you can get within days`,
      detail: `Cash, liquid funds and FDs. Enter your monthly expenses above to see how many months that covers.${missingCash}`,
    });
  } else {
    const months = s.liquid_value / expense;
    out.push({
      status: months >= 6 ? 'good' : months >= 3 ? 'warning' : 'serious',
      title: `Emergency reserve covers ${months.toFixed(1)} months`,
      detail: `${compact(s.liquid_value)} in cash, liquid funds and FDs against ${money(expense)} a month.`
        + (months < 6 ? ` Add ${compact(6 * expense - s.liquid_value)} to reach six months.` : '') + missingCash,
    });
  }

  const equity = (d.allocation.asset_class.find((a) => a.name === 'equity') || { weight: 0 }).weight;
  const target = prefs.targetEquity === '' || prefs.targetEquity == null ? null : Number(prefs.targetEquity);
  if (target == null || Number.isNaN(target)) {
    out.push({
      status: 'info',
      title: `${pct(equity, 0)} of everything is in equity`,
      detail: 'Set a target equity share above to see how far you have drifted and what it takes to rebalance.',
    });
  } else {
    const drift = equity - target;
    const size = Math.abs(drift);
    out.push({
      status: size <= 5 ? 'good' : size <= 10 ? 'warning' : 'serious',
      title: size <= 5 ? 'Asset mix on target' : `Equity ${drift > 0 ? 'over' : 'under'} target by ${size.toFixed(1)} pts`,
      detail: `${pct(equity)} equity against your ${target}% target.`
        + (size > 5 ? ` Moving about ${compact((size / 100) * s.value)} ${drift > 0 ? 'out of' : 'into'} equity rebalances it.` : ''),
    });
  }

  if (s.direct_share != null) {
    const direct = s.direct_share;
    out.push({
      status: direct >= 99.5 ? 'good' : 'warning',
      title: direct >= 99.5 ? 'All mutual funds in direct plans' : `${pct(100 - direct, 0)} of mutual funds in regular plans`,
      detail: direct >= 99.5
        ? 'No distributor commission. Regular plans typically cost 0.5–1.5% a year more.'
        : 'Regular plans pay a yearly commission; the direct version of the same fund is usually 0.5–1.5% a year cheaper.',
    });
  }

  if (s.equity_sold) {
    const recentShort = s.last_short_term_sale && daysBetween(s.last_short_term_sale, d.today) < 365;
    const shortShare = (s.equity_sold_short_term / s.equity_sold) * 100;
    out.push({
      status: recentShort ? 'warning' : 'good',
      title: recentShort ? 'Short-term equity sale this year' : 'No short-term equity sales in the past year',
      detail: s.last_short_term_sale
        ? `${pct(shortShare, 0)} of the equity you have sold (${compact(s.equity_sold_short_term)}) was held under a year and taxed at the higher STCG rate. The last one was on ${fmtDate(s.last_short_term_sale)}.`
        : 'Every equity sale so far was held for more than a year.',
    });
  }

  if (tax.harvestable > 0) {
    out.push({
      status: 'info',
      title: `${compact(tax.harvestable)} of tax-free gains left this year`,
      detail: `Book it before ${fmtDate(tax.fy_end)} (${tax.days_left} days) by selling and rebuying. That saves about ${compact(tax.tax_saving)} of future tax.`,
    });
  } else if (tax.remaining === 0) {
    out.push({ status: 'good', title: `Tax-free LTCG limit used for ${tax.fy}`, detail: 'You have booked the full ₹1.25L of long-term gains this year.' });
  }

  return out.sort((a, b2) => STATUS[a.status].rank - STATUS[b2.status].rank);
}

function renderSignals(d) {
  $('signals').replaceChildren(...healthSignals(d, state.prefs).map((sig) => {
    const st = STATUS[sig.status];
    return h('li', { class: 'signal' },
      h('span', { class: `badge ${sig.status}`, 'aria-hidden': 'true' }, st.icon),
      h('span', { class: 'status' }, st.label),
      h('span', { class: 'title' }, sig.title),
      h('span', { class: 'detail' }, sig.detail));
  }));
}

// ---------- Tax ----------
function renderTax(d) {
  const t = d.tax;
  $('tax-title').textContent = `Tax · ${t.fy}`;
  const used = Math.min(t.exemption, Math.max(0, t.ltcg_realized));
  $('harvest').replaceChildren(
    h('div', { class: 'harvest-head' }, h('h3', null, `Tax-free long-term gains left in ${t.fy}`), h('div', { class: 'big' }, money(t.remaining))),
    h('div', { class: 'meter', role: 'img', 'aria-label': `${money(used)} of ${money(t.exemption)} used` }, h('div', { style: { width: `${(used / t.exemption) * 100}%` } })),
    h('div', { class: 'meter-scale' }, h('span', null, `${money(used)} booked so far`), h('span', null, `${money(t.exemption)} limit`)));

  const u = t.unrealized;
  const stats = [
    ['Equity, long-term', gain(u.equity_lt, money)],
    ['Equity, short-term', gain(u.equity_st, money)],
    ['Debt, gold and others', gain(u.other, money)],
    u.exempt && ['Tax-free (EPF, PPF, NPS)', gain(u.exempt, money)],
    t.upcoming_lt.value && ['Turning long-term within 60 days', money(t.upcoming_lt.value)],
  ].filter(Boolean);
  $('unrealized').replaceChildren(
    h('h3', null, 'Gains on paper'),
    h('dl', { class: 'stats' }, stats.map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v)))));

  const dash = (v) => (v ? gain(v, money) : '—');
  $('tax-table').replaceChildren(table([
    { label: 'Financial year', render: (r) => withSmall(r.fy, `${r.regime === 'new' ? 'New' : 'Old'} regime`) },
    { label: 'Equity LTCG', num: true, render: (r) => dash(r.equity_lt) },
    { label: 'Equity STCG', num: true, render: (r) => dash(r.equity_st) },
    { label: 'Other, long-term', num: true, render: (r) => dash(r.other_lt) },
    { label: 'Other, short-term / slab', num: true, render: (r) => dash(r.other_st) },
    { label: 'Tax saving', num: true, render: (r) => (r.deductions ? money(r.deductions) : '—') },
  ], t.by_fy));
}

// ---------- One instrument type ----------
function renderKind(d, v) {
  const returns = v.counts_in_returns;
  const closed = v.exited_count ? ` · ${v.exited_count} closed` : '';
  renderHero('k-', v, `${v.label} · value`,
    `${v.active_count ? plural(v.active_count, 'holding') : 'Nothing held now'}${closed} · since ${fmtMonth(v.first_date)} · ${pct(v.weight)} of your portfolio`);
  renderTiles('k-', returns && v.xirr != null
    ? returnTiles(v, v.first_date, d.as_of)
    : [['Accounts', String(v.active_count), 'With a balance now'], ['Share of net worth', pct(v.weight), `${compact(v.value)} of ${compact(d.summary.value)}`]]);

  renderKindHoldings(d, v);
  renderKindPension(v);

  $('k-compare').hidden = !returns || v.xirr == null;
  if (returns && v.xirr != null) {
    renderCompare('k-', { xirr: v.xirr, value: v.value, gain: v.lifetime_gain }, v.benchmark, v.fd);
  }
  $('k-growth-section').hidden = v.timeline.d.length < 2;
  $('k-growth-title').textContent = returns ? 'Value vs. invested' : 'Balance';
  $('k-growth-caption').textContent = returns
    ? `Weekly. Green shading is gain on paper, red a loss. The orange line puts the exact money you moved in and out of ${v.label} into a Nifty 50 index fund instead.`
    : 'Weekly, from the balances you recorded.';
  renderKindCharts(v);
  renderMix(v);
  renderYears(v);
  renderKindExited(d, v);
  renderKindTransactions(d, v);
}

// EPS: paid in by your employers and kept out of every value. Ten years of service earn a monthly
// pension from 58; leave before that and it pays out a lump sum instead. The bar is that road to ten
// years, one piece per employer (oldest faintest), since service adds up across jobs.
const EPS_PENSION_MONTHS = 120;
function renderKindPension(v) {
  const eps = v.pension;
  $('k-pension-section').hidden = !eps;
  if (!eps) return;
  const left = EPS_PENSION_MONTHS - eps.months;
  const scale = Math.max(EPS_PENSION_MONTHS, eps.months);
  const n = eps.accounts.length;
  const color = (k) => alpha(css('--s1'), 0.4 + (0.6 * (k + 1)) / n);
  const period = (a) => (a.first ? `${fmtMonth(a.first)} – ${fmtMonth(a.last)}` : '');
  const stat = (label, value, note) => h('div', null,
    h('div', { class: 'label' }, label), h('div', { class: 'value' }, value), h('div', { class: 'note' }, note));
  $('k-pension').replaceChildren(
    h('div', { class: 'pension-stats' },
      stat('Paid in', money(eps.paid), eps.first ? `Since ${fmtMonth(eps.first)}` : ''),
      stat('Service', yearsMonths(eps.months),
        left > 0 ? `${yearsMonths(left)} more for a monthly pension` : 'Enough for a monthly pension from 58')),
    h('div', null,
      h('div', { class: 'service-bar', role: 'img', 'aria-label': `${yearsMonths(eps.months)} of 10 years` },
        eps.accounts.filter((a) => a.months).map((a) => {
          const k = eps.accounts.indexOf(a);
          return hoverable(h('div', { class: 'seg', style: { width: `${(a.months / scale) * 100}%`, background: color(k) } }),
            a.name, () => [{ color: color(k), value: yearsMonths(a.months), label: period(a) }, { value: money(a.paid), label: 'paid in' }]);
        }),
        left > 0 ? h('div', { class: 'rest' }) : null),
      h('div', { class: 'meter-scale' }, h('span', null, '0'), h('span', null, '10 years'))),
    h('ul', { class: 'service-legend' }, eps.accounts.map((a, k) => h('li', null,
      h('span', { class: 'key-rect', style: { background: color(k) } }),
      h('span', null, a.name, h('span', { class: 'small' }, period(a))),
      h('span', { class: 'amt' }, money(a.paid))))));
}

function renderKindCharts(v) {
  if (v.timeline.d.length < 2) return;
  renderGrowth('k-', v.timeline, v.counts_in_returns ? 'Value' : 'Balance', v.counts_in_returns);
  renderFlows('k-', v.monthly);
}

function renderMix(v) {
  const a = v.allocation;
  const cards = [
    a.asset_class.length > 1 && ['Asset mix', assetMix(a.asset_class)],
    a.category.length > 1 && ['By category', barList(a.category, (c) => c.name)],
    PROVIDER_TITLES[v.kind] && a.provider.length > 1 && [PROVIDER_TITLES[v.kind], barList(a.provider, (c) => c.name)],
    a.liquidity.length > 1 && ['How quickly you can get it', barList(a.liquidity, (c) => LIQUIDITY_LABELS[c.name] || c.name)],
  ].filter(Boolean);
  $('k-mix').replaceChildren(...cards.map(([title, content]) => h('div', { class: 'card' }, h('h3', null, title), h('div', null, content))));
  $('k-mix').hidden = !cards.length;
}

function renderKindHoldings(d, v) {
  const rows = d.holdings.filter((r) => r.kind === v.kind);
  const has = (key) => rows.some((r) => r[key] != null);
  const valueDetail = (r) => {
    if (r.units == null) return noteText(r.note);
    return `${quantity(r.units, r.unit)} ${r.price != null ? `× ${price(r.price)}` : '· valued at cost'}`;
  };
  const share = (r) => (v.value ? (r.value / v.value) * 100 : 0);
  const many = rows.length > 1;   // sorting one row is no use
  const sortBy = (fn) => (many ? fn : null);
  const cols = [
    { key: 'name', label: 'Holding', sort: sortBy((r) => r.name), render: (r) => withSmall(r.name, [r.category, r.plan || r.provider].filter(Boolean).join(' · ')) },
    { key: 'value', label: 'Value', num: true, sort: sortBy((r) => r.value), render: (r) => withSmall(money(r.value), valueDetail(r)) },
    v.counts_in_returns && { key: 'cost', label: 'Invested', num: true, sort: sortBy((r) => r.cost), render: (r) => withSmall(money(r.cost), r.avg_cost != null ? `avg ${price(r.avg_cost)}` : null) },
    v.counts_in_returns && { key: 'gain', label: 'Gain', num: true, sort: sortBy((r) => r.gain), render: (r) => gainCell(r.gain, r.gain_pct) },
    has('xirr') && { key: 'xirr', label: 'Return*', num: true, sort: sortBy((r) => r.xirr), render: (r) => (r.xirr == null ? '—' : returnCell(r.xirr, r.gain, r.cost, daysBetween(r.since, d.as_of))) },
    many && { key: 'share', label: 'Share', num: true, sort: (r) => r.value, render: (r) => pct(share(r)) },
    has('lt_share') && {
      key: 'lt', label: 'Long-term gain', num: true, sort: sortBy((r) => r.lt_gain),
      render: (r) => (r.lt_share == null ? '—' : withSmall(r.lt_gain == null ? '—' : gain(r.lt_gain, money), `${pct(r.lt_share, 0)} of units`)),
    },
    { key: 'since', label: 'Since', sort: sortBy((r) => r.since), render: (r) => fmtMonth(r.since) },
  ].filter(Boolean);
  const foot = many ? {
    name: 'Total', value: money(v.value), cost: money(v.cost), gain: gain(v.unrealized, money),
    xirr: returnCell(v.xirr, v.lifetime_gain, v.money_in, daysBetween(v.first_date, d.as_of)), share: '100%',
    lt: has('lt_gain') ? gain(rows.reduce((a, r) => a + (r.lt_gain ?? 0), 0), money) : null,
  } : null;
  $('k-holdings').replaceChildren(rows.length ? table(cols, rows, { foot }) : h('p', { class: 'empty' }, `You hold no ${v.label} now. Closed holdings and past transactions are below.`));
  $('k-holdings-note').hidden = !rows.length || !has('xirr');   // the note explains the Return* column
}

function renderYears(v) {
  const rows = v.by_fy;
  const any = (key) => rows.some((r) => r[key]);
  const dash = (x) => (x ? money(x) : '—');
  const saving = any('deductions');
  $('k-years-caption').textContent = 'Value on each 31 March; the current year is to date. Money in and out is netted per day, as above.'
    + (saving ? ' Tax saving follows each year’s tax regime, set in settings.toml in your data folder.' : '');
  $('k-years').replaceChildren(table([
    { label: 'Financial year', render: (r) => withSmall(r.fy, r === rows[0] ? `to ${fmtDate(r.end)}` : null) },
    { label: v.counts_in_returns ? 'Value at year end' : 'Balance at year end', num: true, render: (r) => money(r.value) },
    any('money_in') && { label: 'Put in', num: true, render: (r) => dash(r.money_in) },
    any('money_out') && { label: 'Taken out', num: true, render: (r) => dash(r.money_out) },
    any('income') && { label: 'Interest & dividends', num: true, render: (r) => dash(r.income) },
    any('realized') && { label: 'Gains booked', num: true, render: (r) => (r.realized ? gain(r.realized, money) : '—') },
    saving && { label: 'Tax saving', num: true, render: (r) => dash(r.deductions) },
  ].filter(Boolean), rows));
}

function renderKindExited(d, v) {
  const rows = d.exited.filter((r) => r.kind === v.kind);
  $('k-exited-section').hidden = !rows.length;
  const sortBy = (fn) => (rows.length > 1 ? fn : null);
  $('k-exited').replaceChildren(table([
    { label: 'Holding', sort: sortBy((r) => r.name), render: (r) => withSmall(r.name, r.category) },
    { label: 'Held', sort: sortBy((r) => r.held_days), render: (r) => withSmall(`${fmtMonth(r.first)} – ${fmtMonth(r.last)}`, duration(r.held_days)) },
    { label: 'Invested', num: true, sort: sortBy((r) => r.invested), render: (r) => money(r.invested) },
    { label: 'Got back', num: true, sort: sortBy((r) => r.withdrawn), render: (r) => withSmall(money(r.withdrawn), r.moved ? 'Moved, not sold' : null) },
    { label: 'Gain', num: true, sort: sortBy((r) => r.gain), render: (r) => withSmall(gain(r.gain, money), r.moved ? 'Carried over, not booked' : null) },
    { label: 'Return*', num: true, sort: sortBy((r) => r.xirr), render: (r) => returnCell(r.xirr, r.gain, r.invested, r.held_days) },
  ], rows));
}

// A month picked on the bar chart (or the same one again, to clear it) filters the transactions below.
function pickMonth(month, scroll = true) {
  state.txnMonth = state.txnMonth === month ? null : month;
  state.txnLimit = 25;
  const v = kindView();
  renderFlows('k-', v.monthly);
  renderKindTransactions(state.data, v);
  if (state.txnMonth && scroll) $('k-txn-section').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function renderKindTransactions(d, v) {
  const all = d.transactions.filter((t) => t.kind === v.kind);
  const q = $('k-txn-search').value.trim().toLowerCase();
  const month = state.txnMonth;
  const rows = all.filter((t) => (!month || t.date.startsWith(month))
    && (!q || `${t.name} ${TXN_LABELS[t.type] || t.type} ${t.note || ''}`.toLowerCase().includes(q)));
  $('k-txn-month').hidden = !month;
  if (month) $('k-txn-month').textContent = `${fmtMonth(`${month}-01`)} ✕`;
  const has = (key) => all.some((t) => t[key] != null);
  // One unit gets a plain column ("Grams"); a mix, like jewellery in grams and watches in pieces, says it per row.
  const unitKinds = [...new Set(all.filter((t) => t.units != null).map((t) => t.unit))];
  const mixed = unitKinds.length > 1;
  $('k-transactions').replaceChildren(table([
    { label: 'Date', render: (r) => fmtDate(r.date) },
    { label: 'Holding', render: (r) => r.name },
    { label: 'Type', render: (r) => [h('span', { class: 'pill' }, TXN_LABELS[r.type] || r.type), r.note ? h('span', { class: 'small' }, noteText(r.note)) : null] },
    has('units') && {
      label: mixed ? 'Quantity' : UNIT_COLUMNS[unitKinds[0]] || 'Units', num: true,
      render: (r) => (r.units == null ? '—' : mixed ? quantity(r.units, r.unit) : units(r.units)),
    },
    has('price') && { label: 'Price', num: true, render: (r) => (r.price != null ? price(r.price) : '—') },
    { label: 'Amount', num: true, render: (r) => (r.type === 'SPLIT' || r.type === 'BONUS' ? '—' : money(r.amount)) },
  ].filter(Boolean), rows.slice(0, state.txnLimit)));
  $('k-txn-more').hidden = rows.length <= state.txnLimit;
  $('k-txn-more').textContent = `Show more (${rows.length - state.txnLimit} left)`;
}

// ---------- Orchestration ----------
function render() {
  const d = state.data;
  renderNotice(d);
  if (d.empty) {
    $('subtitle').textContent = `No holdings yet · data folder ${d.data_dir}`;
    return;
  }
  renderSubtitle(d);
  route();
}

async function load() {
  $('app').setAttribute('aria-busy', 'true');
  try {
    const res = await fetch('/api/portfolio');
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || `${res.status} ${res.statusText}`);
    state.data = await res.json();
    render();
  } catch (err) {
    $('subtitle').textContent = `Could not load your data: ${err.message}`;
    $('subtitle').classList.add('error');
  } finally {
    $('app').setAttribute('aria-busy', 'false');
  }
}

function setupControls() {
  const form = $('prefs');
  for (const input of form.elements) {
    if (state.prefs[input.name] != null) input.value = state.prefs[input.name];
    input.addEventListener('input', () => {
      state.prefs[input.name] = input.value;
      savePrefs();
      if (state.data && !state.data.empty) renderSignals(state.data);
    });
  }

  window.addEventListener('hashchange', route);

  // Both pages have a range control; they share one setting.
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('.range button[data-range]');
    if (!btn) return;
    state.range = Number(btn.dataset.range);
    for (const b of document.querySelectorAll('.range button')) b.setAttribute('aria-pressed', String(b.dataset.range === btn.dataset.range));
    if (!state.data || state.data.empty) return;
    if (state.page === 'overview') { renderGrowth('', state.data.timeline, 'Investments value'); renderFlows('', state.data.monthly); }
    else renderKindCharts(kindView());
  });

  $('k-txn-search').addEventListener('input', () => { state.txnLimit = 25; renderKindTransactions(state.data, kindView()); });
  $('k-txn-month').addEventListener('click', () => pickMonth(state.txnMonth, false));
  $('k-txn-more').addEventListener('click', () => { state.txnLimit += 50; renderKindTransactions(state.data, kindView()); });

  $('refresh').addEventListener('click', async () => {
    const btn = $('refresh');
    btn.disabled = true;
    btn.textContent = 'Refreshing…';
    $('app').setAttribute('aria-busy', 'true');
    try {
      const res = await fetch('/api/refresh', { method: 'POST' });
      const body = await res.json();
      await load();
      const failed = Object.keys(body.errors || {}).length;
      if (failed) $('subtitle').textContent += ` · ${failed} price feed(s) failed, showing cached prices`;
    } catch (err) {
      $('subtitle').textContent = `Refresh failed: ${err.message}`;
    } finally {
      btn.disabled = false;
      btn.textContent = 'Refresh prices';
      $('app').setAttribute('aria-busy', 'false');
    }
  });

  const media = window.matchMedia('(prefers-color-scheme: dark)');
  const repaint = () => { if (state.data && !state.data.empty) renderPage(); };  // charts read colours once
  showMasked();
  $('mask').addEventListener('click', () => {
    state.masked = !state.masked;
    try { localStorage.setItem('md.masked', state.masked ? '1' : '0'); } catch (e) { /* private mode */ }
    showMasked();
    hideTip();
    repaint();
  });
  $('theme').addEventListener('click', () => {
    const current = document.documentElement.dataset.theme || (media.matches ? 'dark' : 'light');
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('md.theme', next); } catch (e) { /* private mode */ }
    repaint();
  });
  media.addEventListener('change', () => { if (!document.documentElement.dataset.theme) repaint(); });
  window.addEventListener('scroll', hideTip, { passive: true });
}

if (window.Chart) {
  Chart.defaults.font.family = FONT;
}
setupControls();
load();
