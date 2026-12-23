import { decimal, formatMoney, type Currency } from '../money';
import { codes, states, type StateCode } from './brazil';

export type Metric = 'revenue' | 'orders' | 'customers';
export type SalesRow = {
  /** One two-letter Brazilian state abbreviation per row, including DF. */
  code: string;
  /** Brazilian reais (major units). Leave unavailable measurements null or absent. */
  revenue?: number | null;
  orders?: number | null;
  customers?: number | null;
};
export type Reading = Record<Metric,number | null> & { code: StateCode };
export type Ranked = Reading & { value: number; rank: number; share: number | null };
export const metrics: Metric[] = ['revenue','orders','customers'];
export const labels: Record<Metric,string> = { revenue:'Revenue', orders:'Orders', customers:'Customers' };

export function normalize(input: readonly SalesRow[]) {
  const byState = new Map<StateCode, Reading>();
  let issue = false;
  for (const item of input) {
    const code = String(item?.code ?? '').trim().toUpperCase() as StateCode;
    if (!codes.includes(code)) { issue = true; continue; }
    if (byState.has(code)) {
      // Adding duplicate rows would double-count customers. Ask for one row per state.
      issue = true;
      byState.set(code, { code, revenue:null, orders:null, customers:null });
      continue;
    }
    const measurement = (m:Metric) => {
      const n = item[m];
      if (n == null) return null;
      if (!Number.isFinite(n) || n < 0 || (m !== 'revenue' && !Number.isSafeInteger(n))) {
        issue = true;
        return null;
      }
      return n;
    };
    byState.set(code, { code, revenue:measurement('revenue'),orders:measurement('orders'),customers:measurement('customers') });
  }
  return { rows:Array.from(byState.values()), issue };
}

export function rank(rows: Reading[], metric: Metric): Ranked[] {
  const found = rows.flatMap(r => {
    const value = r[metric];
    return value == null ? [] : [{...r, value}];
  }).sort((a,b) => b.value - a.value || a.code.localeCompare(b.code));
  const total = found.reduce((sum,s) => sum + s.value, 0);
  return found.map((r,i) => ({
    ...r, rank:i+1,
    // Unique customer counts may overlap across states.
    share: total > 0 && metric !== 'customers' ? r.value / total : null
  }));
}

export function format(value:number | null, metric:Metric, compact=false, currency:Currency='BRL') {
  if (value === null) return '—';
  return metric === 'revenue'
    ? formatMoney(Math.round(value * 100), currency, 'BRL', compact)
    : value.toLocaleString('en-US');
}

export const atlasFormatter = (currency:Currency) =>
  (value:number|null, metric:Metric, compact=false) => format(value, metric, compact, currency);

export function percent(fraction:number) {
  if (fraction > 0 && fraction < .0005) return '<0.1%';
  if (fraction < 1 && fraction >= .9995) return '>99.9%';
  return (fraction * 100).toFixed(1)+'%';
}

export function csv(rows: Ranked[], currency:Currency='BRL') {
  // Only known geographic identifiers, state names, regions and validated numbers.
  return ['Rank,State,Code,Region,Revenue ('+currency+'),Orders,Customers',
    ...rows.map(r => [r.rank,states[r.code].name,r.code,states[r.code].region,
      r.revenue == null || currency==='BRL' ? r.revenue : decimal(Math.round(r.revenue*100),currency),
      r.orders,r.customers].join(','))].join('\r\n');
}

export function shortlist(list:Ranked[], at:number) {
  const start = Math.max(0,Math.min(at-2,list.length-5));
  return list.slice(start,start+5);
}
