'use strict';

// page: 'overview' or an instrument kind from by_kind, read from the URL hash (#mutual_fund)
const state = { data: null, page: 'overview', range: 0, charts: {}, txnLimit: 25, prefs: loadPrefs() };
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

function money(v) {
  if (v == null) return '—';
  const r = Math.round(v);
  return (r < 0 ? '−₹' : '₹') + INR.format(Math.abs(r));
}
function signedMoney(v) { return v == null ? '—' : (Math.round(v) > 0 ? '+' : '') + money(v); }
function compact(v, digits = 2) {
  if (v == null) return '—';
  const a = Math.abs(v), s = v < 0 ? '−' : '';
  const trim = (n, d) => String(Number(n.toFixed(d)));
  if (a >= 1e7) return `${s}₹${trim(a / 1e7, digits)}Cr`;
  if (a >= 1e5) return `${s}₹${trim(a / 1e5, digits)}L`;
  if (a >= 1e3) return `${s}₹${trim(a / 1e3, 1)}K`;
  return `${s}₹${Math.round(a)}`;
}
function signedCompact(v) { return v == null ? '—' : (Math.round(v) > 0 ? '+' : '') + compact(v); }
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
// '4.581 g', '2 pieces', '9,164.557 units'
function quantity(n, unit) { return `${UNITS.format(n)} ${unit === 'piece' && n !== 1 ? 'pieces' : unit}`; }
function gainClass(v) { return v > 0.5 ? 'up' : v < -0.5 ? 'down' : ''; }
// XIRR over short periods annualises noise, so under a year show the plain return.
function returnCell(xirr, gain, invested, days) {
  if (xirr == null && gain == null) return '—';
  if (days >= 365 && xirr != null) return pct(xirr * 100);
  return invested ? `${pct((gain / invested) * 100)} abs` : '—';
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
// group: optional { key(row), label(key, rows) } to insert a header row whenever the key changes.
function table(columns, rows, foot, group) {
  const cell = (tag, col, content) => h(tag, { class: col.num ? 'num' : null }, content);
  const body = [];
  rows.forEach((r, i) => {
    if (group && (i === 0 || group.key(rows[i - 1]) !== group.key(r))) {
      const members = rows.filter((x) => group.key(x) === group.key(r));
      body.push(h('tr', { class: 'group' }, h('th', { colspan: columns.length, scope: 'rowgroup' }, group.label(group.key(r), members))));
    }
    body.push(h('tr', null, columns.map((c) => cell('td', c, c.render(r)))));
  });
  return h('table', null,
    h('thead', null, h('tr', null, columns.map((c) => cell('th', c, c.label)))),
    h('tbody', null, body),
    foot ? h('tfoot', null, h('tr', null, columns.map((c) => cell('td', c, foot[c.key] ?? '')))) : null);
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
  delta.hidden = v.counts_in_returns === false;  // bank balances have no gain
  delta.className = `delta ${gainClass(v.unrealized)}`;
  delta.textContent = `${v.unrealized >= 0 ? '▲' : '▼'} ${signedMoney(v.unrealized)} (${pct(v.unrealized_pct)}) unrealised gain`;
  $(`${p}hero-meta`).textContent = meta;
}

function renderTiles(p, tiles) {
  $(`${p}tiles`).replaceChildren(...tiles.map(([label, value, note]) =>
    h('div', { class: 'card tile' }, h('div', { class: 'label' }, label), h('div', { class: 'value' }, value), h('div', { class: 'note' }, note))));
}

function returnTiles(v, first, asOf) {
  const annualised = daysBetween(first, asOf) >= 365 || !v.money_in;
  return [
    ['Invested', compact(v.cost), 'Cost of what you hold now'],
    annualised
      ? ['XIRR', rate(v.xirr), `Annualised return since ${fmtMonth(first)}`]
      : ['Return', pct((v.lifetime_gain / v.money_in) * 100), `Not annualised: under a year since ${fmtMonth(first)}`],
    ['Lifetime gain', signedCompact(v.lifetime_gain), `${compact(v.realized)} booked + ${compact(v.unrealized)} on paper`],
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
    h('div', { class: 'note' }, `Worth ${compact(t.value)} today · ${signedCompact(t.gain)} gain`))));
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
    if (!opts || !opts.text) return;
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
        ticks: { color: muted, maxTicksLimit: 6, font: { family: FONT, size: 12 }, callback: (v) => compact(v, 1) },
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

function legend(el, items) {
  el.replaceChildren(...items.map((it) => h('li', null, h('span', { class: it.rect ? 'key-rect' : 'key-line', style: { background: it.color } }), it.label)));
}

// t: { d, value, cost, bench }. Without returns (bank balances) only the value line is drawn.
function renderGrowth(p, t, valueLabel, returns = true) {
  const i0 = cutoffIndex(t.d, state.range);
  const labels = t.d.slice(i0);
  const value = t.value.slice(i0), cost = t.cost.slice(i0), bench = t.bench.slice(i0);
  const c = { value: css('--s1'), cost: css('--muted'), bench: css('--s2') };
  const hasBench = returns && bench.some((v) => v != null);

  legend($(`${p}growth-legend`), [
    { label: valueLabel, color: c.value },
    returns && { label: 'Invested', color: c.cost },
    hasBench && { label: 'Nifty 50, same cash flows', color: c.bench },
  ].filter(Boolean));

  const line = (label, data, color, extra) => ({
    label, data, borderColor: color, borderWidth: 2, pointRadius: 0, pointHoverRadius: 5,
    pointHoverBorderWidth: 2, pointHoverBorderColor: css('--surface'), pointHoverBackgroundColor: color,
    borderJoinStyle: 'round', borderCapStyle: 'round', fill: false, ...extra,
  });
  const datasets = [line(valueLabel, value, c.value, { fill: 'origin', backgroundColor: alpha(c.value, 0.1) })];
  if (returns) datasets.push(line('Invested', cost, c.cost));
  if (hasBench) datasets.push(line('Nifty 50, same cash flows', bench, c.bench));

  const options = baseOptions(labels, chartTooltip(
    (i) => fmtDate(labels[i]),
    (i) => [
      { color: c.value, value: money(value[i]), label: valueLabel },
      returns && { color: c.cost, value: money(cost[i]), label: 'Invested' },
      hasBench && { color: c.bench, value: money(bench[i]), label: 'Nifty 50, same flows' },
      returns && { value: signedMoney(value[i] - cost[i]), label: 'Gain on paper' },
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
    returns && { label: 'Gain', num: true, render: (r) => signedMoney(r.v - r.c) },
    hasBench && { label: 'Nifty 50, same flows', num: true, render: (r) => money(r.b) },
  ].filter(Boolean), rows.reverse()));
}

function renderFlows(p, monthly) {
  $(`${p}flows-card`).hidden = !monthly.length;
  if (!monthly.length) return;
  const months = monthly.map((m) => `${m.m}-01`);
  const i0 = cutoffIndex(months, state.range);
  const rows = monthly.slice(i0);
  const labels = months.slice(i0);
  const c = { in: css('--s1'), out: css('--s2') };
  legend($(`${p}flows-legend`), [{ label: 'Put in', color: c.in, rect: true }, { label: 'Taken out', color: c.out, rect: true }]);

  const bar = (label, data, color) => ({
    label, data, backgroundColor: color, hoverBackgroundColor: color, borderRadius: 4, borderSkipped: 'start',
    maxBarThickness: 24, categoryPercentage: 0.85, barPercentage: 0.9, stack: 'flows',
  });
  const options = baseOptions(labels, chartTooltip(
    (i) => fmtMonth(labels[i]),
    (i) => [
      { color: c.in, value: money(rows[i].in), label: 'Put in' },
      { color: c.out, value: money(rows[i].out), label: 'Taken out' },
      { value: signedMoney(rows[i].in - rows[i].out), label: 'Net' },
    ]));
  options.scales.x.stacked = true;
  options.scales.y.stacked = true;
  options.scales.y.grid.color = (ctx) => (ctx.tick.value === 0 ? css('--axis') : css('--grid'));
  draw(`${p}flows`, $(`${p}flows-chart`), {
    type: 'bar',
    data: { labels, datasets: [bar('Put in', rows.map((r) => r.in), c.in), bar('Taken out', rows.map((r) => -r.out), c.out)] },
    options,
  });

  const totalIn = rows.reduce((a, r) => a + r.in, 0), totalOut = rows.reduce((a, r) => a + r.out, 0);
  $(`${p}flows-caption`).textContent = `Per month: ${compact(totalIn)} in, ${compact(totalOut)} out over this period. Switches and same-day sell-and-rebuys are netted out.`;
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
  renderHero('', s, 'Total value', `${s.active_count} holdings · ${s.exited_count} closed · investing since ${fmtMonth(s.first_date)}`);
  renderTiles('', [
    ['Invested', compact(s.cost), 'Cost of what you hold now'],
    ['XIRR', rate(s.xirr), `Annualised return since ${fmtMonth(s.first_date)}`],
    ['Lifetime gain', signedCompact(s.lifetime_gain), `${compact(s.realized)} booked + ${compact(s.unrealized)} on paper`],
    ['Net money in', compact(s.net_invested), `${compact(s.money_in)} put in, ${compact(s.money_out)} taken out`],
  ]);
  renderInstruments(d);
  renderSignals(d);
  renderCompare('', { xirr: s.xirr, value: s.invest_value, gain: s.lifetime_gain }, d.benchmark, d.fd);
  renderGrowth('', d.timeline, 'Investments value');
  renderFlows('', d.monthly);
  $('asset-mix').replaceChildren(...assetMix(d.allocation.asset_class));
  $('liquidity-mix').replaceChildren(barList(d.allocation.liquidity, (c) => LIQUIDITY_LABELS[c.name] || c.name));
  renderTax(d);
}

function renderInstruments(d) {
  const s = d.summary;
  const counts = (k) => [k.active_count ? plural(k.active_count, 'holding') : 'All closed', k.exited_count ? `${k.exited_count} closed` : null]
    .filter(Boolean).join(' · ');
  const weight = (w) => h('span', { class: 'weight' },
    h('span', { class: 'track', 'aria-hidden': 'true' }, h('span', { style: { width: `${Math.min(100, w)}%` } })), pct(w));
  const el = table([
    { key: 'name', label: 'Instrument', render: (k) => [h('a', { class: 'row-link', href: `#${k.kind}` }, k.label), h('span', { class: 'small' }, counts(k))] },
    { key: 'value', label: 'Value', num: true, render: (k) => money(k.value) },
    { key: 'cost', label: 'Invested', num: true, render: (k) => (k.counts_in_returns ? money(k.cost) : '—') },
    { key: 'gain', label: 'Gain', num: true, render: (k) => (k.counts_in_returns ? withSmall(signedMoney(k.unrealized), pct(k.unrealized_pct), gainClass(k.unrealized)) : '—') },
    { key: 'xirr', label: 'Return', num: true, render: (k) => returnCell(k.xirr, k.lifetime_gain, k.money_in, daysBetween(k.first_date, d.as_of)) },
    { key: 'weight', label: 'Weight', num: true, render: (k) => weight(k.weight) },
  ], d.by_kind, {
    name: 'Total', value: money(s.value), cost: money(s.cost),
    gain: h('span', { class: gainClass(s.unrealized) }, signedMoney(s.unrealized)), xirr: rate(s.xirr), weight: '100%',
  });
  // The whole row opens the tab; the link inside keeps it reachable by keyboard.
  for (const row of el.tBodies[0].rows) {
    row.classList.add('link-row');
    row.addEventListener('click', (e) => { if (!e.target.closest('a')) row.querySelector('a').click(); });
  }
  $('instruments').replaceChildren(el);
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
  const missingCash = s.has_cash ? '' : ' Add bank balances in standard/cash to count them too.';
  if (!expense) {
    out.push({
      status: 'info',
      title: `${compact(s.liquid_value)} you can get within days`,
      detail: `Bank balances, liquid funds and FDs. Enter your monthly expenses above to see how many months that covers.${missingCash}`,
    });
  } else {
    const months = s.liquid_value / expense;
    out.push({
      status: months >= 6 ? 'good' : months >= 3 ? 'warning' : 'serious',
      title: `Emergency reserve covers ${months.toFixed(1)} months`,
      detail: `${compact(s.liquid_value)} in bank balances, liquid funds and FDs against ${money(expense)} a month.`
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
      detail: `Book it before ${fmtDate(tax.fy_end)} (${tax.days_left} days) by selling and rebuying. That saves about ${compact(tax.tax_saving)} of future tax. The plan is in the Tax section below.`,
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
  const harvest = [
    h('h3', null, `Tax-free long-term gains left in ${t.fy}`),
    h('div', { class: 'big' }, money(t.remaining)),
    h('div', { class: 'meter', role: 'img', 'aria-label': `${money(used)} of ${money(t.exemption)} used` }, h('div', { style: { width: `${(used / t.exemption) * 100}%` } })),
    h('div', { class: 'meter-scale' }, h('span', null, `${money(used)} booked so far`), h('span', null, `${money(t.exemption)} limit`)),
  ];
  if (t.plan.length) {
    harvest.push(h('div', { class: 'plan' },
      h('p', null, 'To use it, sell and buy back the same day:'),
      t.plan.map((p) => h('p', null, h('strong', null, `${UNITS.format(p.units)} units of ${p.name}`), ` (about ${money(p.amount)}), booking ${money(p.gain)} of gains`)),
      h('p', null, `That books gains at 0% tax and resets your cost higher, which saves about ${money(t.tax_saving)} of tax when you eventually sell. ${t.days_left} days left, until ${fmtDate(t.fy_end)}.`)));
    harvest.push(h('p', { class: 'fineprint' }, 'Units are sold oldest-first (FIFO), and all of these are over a year old. Check the exit load, and rebuy only after the sale is processed. An estimate, not tax advice.'));
  } else {
    harvest.push(h('p', { class: 'fineprint' }, t.remaining ? 'No long-term equity gains to book right now.' : 'The exemption is fully used for this financial year.'));
  }
  $('harvest').replaceChildren(...harvest);

  const u = t.unrealized;
  const rows = [
    ['Equity, long-term', money(u.equity_lt)],
    ['Equity, short-term (20% if sold)', money(u.equity_st)],
    ['Debt, gold and other assets', money(u.other)],
  ];
  if (u.exempt) rows.push(['Tax-free (EPF, PPF, NPS Tier I)', money(u.exempt)]);
  if (t.upcoming_lt.value) rows.push([`Equity turning long-term by ${fmtDate(t.upcoming_lt.next_date)} or within 60 days`, money(t.upcoming_lt.value)]);
  $('unrealized').replaceChildren(
    h('h3', null, 'Gains on paper'),
    h('dl', { class: 'kv' }, rows.map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v)))),
    h('p', { class: 'fineprint' }, 'Debt fund units bought after 1 Apr 2023 and FD interest are taxed at your slab rate however long you hold them.'));

  const dash = (v) => (v ? h('span', { class: gainClass(v) }, signedMoney(v)) : '—');
  $('tax-table').replaceChildren(table([
    { label: 'Financial year', render: (r) => r.fy },
    { label: 'Equity LTCG', num: true, render: (r) => dash(r.equity_lt) },
    { label: 'Equity STCG', num: true, render: (r) => dash(r.equity_st) },
    { label: 'Other, long-term', num: true, render: (r) => dash(r.other_lt) },
    { label: 'Other, short-term / slab', num: true, render: (r) => dash(r.other_st) },
    { label: 'Tax-saving (80C, 80CCD)', num: true, render: (r) => (r.deductions ? money(r.deductions) : '—') },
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

  $('k-compare').hidden = !returns || v.xirr == null;
  if (returns && v.xirr != null) {
    renderCompare('k-', { xirr: v.xirr, value: v.value, gain: v.lifetime_gain }, v.benchmark, v.fd);
  }
  $('k-growth-section').hidden = v.timeline.d.length < 2;
  $('k-growth-title').textContent = returns ? 'Value vs. invested' : 'Balance';
  $('k-growth-caption').textContent = returns
    ? `Weekly. The orange line puts the exact money you moved in and out of ${v.label} into a Nifty 50 index fund instead.`
    : 'Weekly, from the balances you recorded.';
  renderKindCharts(v);
  renderMix(v);
  renderYears(v);
  renderKindExited(d, v);
  renderKindTransactions(d, v);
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
    if (r.units == null) return r.note;
    return `${quantity(r.units, r.unit)} ${r.price != null ? `× ₹${PRICE.format(r.price)}` : '· valued at cost'}`;
  };
  const share = (r) => (v.value ? (r.value / v.value) * 100 : 0);
  const cols = [
    { key: 'name', label: 'Holding', render: (r) => withSmall(r.name, [r.category, r.plan || r.provider].filter(Boolean).join(' · ')) },
    { key: 'value', label: 'Value', num: true, render: (r) => withSmall(money(r.value), valueDetail(r)) },
    v.counts_in_returns && { key: 'cost', label: 'Invested', num: true, render: (r) => withSmall(money(r.cost), r.avg_cost != null ? `avg ₹${PRICE.format(r.avg_cost)}` : null) },
    v.counts_in_returns && { key: 'gain', label: 'Gain', num: true, render: (r) => withSmall(signedMoney(r.gain), pct(r.gain_pct), gainClass(r.gain)) },
    has('xirr') && { key: 'xirr', label: 'Return', num: true, render: (r) => (r.xirr == null ? '—' : returnCell(r.xirr, r.gain, r.cost, daysBetween(r.since, d.as_of))) },
    rows.length > 1 && { key: 'share', label: `Share of ${v.label}`, num: true, render: (r) => pct(share(r)) },
    has('lt_share') && { key: 'lt', label: 'Long-term', num: true, render: (r) => (r.lt_share == null ? '—' : pct(r.lt_share, 0)) },
    { key: 'since', label: 'Since', render: (r) => fmtMonth(r.since) },
  ].filter(Boolean);
  const foot = rows.length > 1 ? {
    name: 'Total', value: money(v.value), cost: money(v.cost),
    gain: h('span', { class: gainClass(v.unrealized) }, signedMoney(v.unrealized)),
    xirr: returnCell(v.xirr, v.lifetime_gain, v.money_in, daysBetween(v.first_date, d.as_of)), share: '100%',
  } : null;
  $('k-holdings').replaceChildren(rows.length ? table(cols, rows, foot) : h('p', { class: 'empty' }, `You hold no ${v.label} now. Closed holdings and past transactions are below.`));
  $('k-holdings-caption').textContent = has('lt_share') ? 'Long-term = share of units you could sell today at the lower long-term tax rate.' : '';
}

function renderYears(v) {
  const rows = v.by_fy;
  const any = (key) => rows.some((r) => r[key]);
  const dash = (x) => (x ? money(x) : '—');
  $('k-years').replaceChildren(table([
    { label: 'Financial year', render: (r) => withSmall(r.fy, r === rows[0] ? `to ${fmtDate(r.end)}` : null) },
    { label: v.counts_in_returns ? 'Value at year end' : 'Balance at year end', num: true, render: (r) => money(r.value) },
    any('money_in') && { label: 'Put in', num: true, render: (r) => dash(r.money_in) },
    any('money_out') && { label: 'Taken out', num: true, render: (r) => dash(r.money_out) },
    any('income') && { label: 'Interest & dividends', num: true, render: (r) => dash(r.income) },
    any('realized') && { label: 'Gains booked', num: true, render: (r) => (r.realized ? h('span', { class: gainClass(r.realized) }, signedMoney(r.realized)) : '—') },
    any('deductions') && { label: 'Tax-saving (80C, 80CCD)', num: true, render: (r) => dash(r.deductions) },
  ].filter(Boolean), rows));
}

function renderKindExited(d, v) {
  const rows = d.exited.filter((r) => r.kind === v.kind);
  $('k-exited-section').hidden = !rows.length;
  $('k-exited').replaceChildren(table([
    { label: 'Holding', render: (r) => withSmall(r.name, r.category) },
    { label: 'Held', render: (r) => withSmall(`${fmtMonth(r.first)} – ${fmtMonth(r.last)}`, duration(r.held_days)) },
    { label: 'Invested', num: true, render: (r) => money(r.invested) },
    { label: 'Got back', num: true, render: (r) => money(r.withdrawn) },
    { label: 'Gain', num: true, render: (r) => h('span', { class: gainClass(r.gain) }, signedMoney(r.gain)) },
    { label: 'Return', num: true, render: (r) => returnCell(r.xirr, r.gain, r.invested, r.held_days) },
  ], rows));
}

function renderKindTransactions(d, v) {
  const all = d.transactions.filter((t) => t.kind === v.kind);
  const q = $('k-txn-search').value.trim().toLowerCase();
  const rows = all.filter((t) => !q || `${t.name} ${TXN_LABELS[t.type] || t.type} ${t.note || ''}`.toLowerCase().includes(q));
  const has = (key) => all.some((t) => t[key] != null);
  // One unit gets a plain column ("Grams"); a mix, like jewellery in grams and watches in pieces, says it per row.
  const units = [...new Set(all.filter((t) => t.units != null).map((t) => t.unit))];
  const mixed = units.length > 1;
  $('k-transactions').replaceChildren(table([
    { label: 'Date', render: (r) => fmtDate(r.date) },
    { label: 'Holding', render: (r) => r.name },
    { label: 'Type', render: (r) => [h('span', { class: 'pill' }, TXN_LABELS[r.type] || r.type), r.note ? h('span', { class: 'small' }, r.note) : null] },
    has('units') && {
      label: mixed ? 'Quantity' : UNIT_COLUMNS[units[0]] || 'Units', num: true,
      render: (r) => (r.units == null ? '—' : mixed ? quantity(r.units, r.unit) : UNITS.format(r.units)),
    },
    has('price') && { label: 'Price', num: true, render: (r) => (r.price != null ? `₹${PRICE.format(r.price)}` : '—') },
    { label: 'Amount', num: true, render: (r) => (r.type === 'SPLIT' || r.type === 'BONUS' ? '—' : money(r.amount)) },
  ].filter(Boolean), rows.slice(0, state.txnLimit)));
  $('k-txn-more').hidden = rows.length <= state.txnLimit;
  $('k-txn-more').textContent = `Show more (${rows.length - state.txnLimit} left)`;
}

// ---------- Footer ----------
function renderFooter(d) {
  const lines = d.sources.map((s) => `${s.title}: ${s.files.join(', ')}`
    + `${s.period ? ` (${fmtDate(s.period[0])} – ${fmtDate(s.period[1])})` : ''}, imported ${fmtDate(s.imported_at.slice(0, 10))}.`);
  lines.push(`Data folder: ${d.data_dir}`);
  lines.push('Prices: mfapi.in (AMFI) for mutual funds, Yahoo Finance for stocks and ETFs, IBJA for gold, silver and platinum (without GST and making charges). The Nifty 50 comparison uses the UTI Nifty 50 Index Fund (Direct) NAV.');
  if (d.missing_kinds?.length) lines.push(`Not added yet: ${d.missing_kinds.join(', ')}.`);
  lines.push('Figures are estimates, not tax advice.');
  $('footer').replaceChildren(...lines.map((l) => h('p', null, l)));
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
  renderFooter(d);
  route();
}

async function load() {
  $('app').setAttribute('aria-busy', 'true');
  try {
    const res = await fetch('/api/portfolio');
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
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
