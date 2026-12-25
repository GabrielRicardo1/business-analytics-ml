// Sums over the cells in data.js. No DOM here, so node --test can load it.
(function (global) {
  // cell layout written by rfm.dashboard_data
  const SEG = 0, REGION = 1, RBAND = 2, REPEAT = 3, MQ = 4, CUSTOMERS = 5, REVENUE = 6, RECENCY = 7, FREQUENCY = 8;

  function cellsFor(data, region) {
    return region === 'all' ? data.cells : data.cells.filter((c) => c[REGION] === region);
  }

  function totals(cells) {
    let customers = 0, revenue = 0, repeat = 0;
    for (const c of cells) {
      customers += c[CUSTOMERS];
      revenue += c[REVENUE];
      if (c[REPEAT]) repeat += c[CUSTOMERS];
    }
    return { customers, revenue, repeat, repeatShare: customers ? repeat / customers : 0 };
  }

  function bySegment(data, cells) {
    const out = {};
    for (const s of data.segments) out[s] = { customers: 0, revenue: 0, recency: 0, frequency: 0 };
    for (const c of cells) {
      const o = out[c[SEG]];
      o.customers += c[CUSTOMERS];
      o.revenue += c[REVENUE];
      o.recency += c[RECENCY];
      o.frequency += c[FREQUENCY];
    }
    const all = totals(cells);
    for (const s of data.segments) {
      const o = out[s];
      o.recencyMean = o.customers ? o.recency / o.customers : 0;
      o.ticket = o.customers ? o.revenue / o.customers : 0;
      o.customersShare = all.customers ? o.customers / all.customers : 0;
      o.revenueShare = all.revenue ? o.revenue / all.revenue : 0;
    }
    return out;
  }

  // customers (or revenue) by recency band (rows) and monetary quartile (columns); `segment` picks a subset
  function grid(data, cells, segment, measure) {
    const col = measure === 'revenue' ? REVENUE : CUSTOMERS;
    const rows = data.r_bands.map(() => [0, 0, 0, 0]);
    for (const c of cells) {
      if (segment && c[SEG] !== segment) continue;
      rows[data.r_bands.indexOf(c[RBAND])][c[MQ] - 1] += c[col];
    }
    return rows;
  }

  function repurchase(data, cutoff, region) {
    const run = data.backtests.find((b) => b.cutoff === cutoff);
    const out = {};
    for (const s of data.segments) out[s] = { customers: 0, buyers: 0, rate: null };
    let customers = 0, buyers = 0;
    for (const [seg, reg, n, k] of run.rows) {
      if (region !== 'all' && reg !== region) continue;
      out[seg].customers += n;
      out[seg].buyers += k;
      customers += n;
      buyers += k;
    }
    for (const s of data.segments) if (out[s].customers) out[s].rate = out[s].buyers / out[s].customers;
    return { segments: out, customers, buyers, rate: customers ? buyers / customers : 0 };
  }

  // 95% Wilson interval for buyers / customers
  function wilson(buyers, customers, z = 1.96) {
    if (!customers) return null;
    const p = buyers / customers, z2 = z * z, n = customers;
    const center = (p + z2 / (2 * n)) / (1 + z2 / n);
    const half = (z / (1 + z2 / n)) * Math.sqrt(p * (1 - p) / n + z2 / (4 * n * n));
    return { low: Math.max(0, center - half), high: Math.min(1, center + half) };
  }

  // a segment's repurchase against the whole selection in the same cutoff:
  // 'above' or 'below' only when the selection's rate is outside the segment's 95% interval
  function compare(segment, baseRate) {
    if (!segment.customers) return null;
    const ci = wilson(segment.buyers, segment.customers);
    const verdict = baseRate < ci.low ? 'above' : baseRate > ci.high ? 'below' : 'same';
    return { verdict, low: ci.low, high: ci.high, ratio: baseRate ? segment.rate / baseRate : null };
  }

  const api = { cellsFor, totals, bySegment, grid, repurchase, wilson, compare };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else global.RFM = api;
})(typeof window !== 'undefined' ? window : globalThis);
