import {currencies, decimal, formatMoney, type Currency} from '../src/money'
import type {Page} from './navigation'
import {parsed} from './forms'
import type {V} from './engine'

export type InputUnits = Partial<Record<string, Currency>>

export function priceField(page: Page, key: string, values: V) {
  switch(page) {
    case 'predict': return values.metric === 'bookings' && (key === 'latest' || key === 'prior')
    case 'investigate': return key === 'old' || key === 'new'
    case 'simulate': return key === 'a'
    case 'optimize': return key === 'aA' || key === 'aB'
    default: return false
  }
}

// Retain each original keystroke and its denomination. Rendering a different
// currency must never feed a rounded preview back into an untouched input.
export function displayValues(page: Page, v: V, units: InputUnits, target: Currency): V {
  const out = {...v}
  for (const [key, raw] of Object.entries(v)) {
    const source = units[key]
    if (!source || source === target || !priceField(page,key,v) || !raw.trim()) continue
    const n = parsed(raw)
    if (Number.isFinite(n) && n >= 0 && n <= 1e10 * currencies[source].rate / 100 && +n.toFixed(2) === n)
      out[key] = decimal(Math.round(n*100), target, source)
  }
  return out
}

export function inputUnit(page: Page, v: V, units: InputUnits, fallback: Currency) {
  const used = new Set(Object.keys(v).filter(k=>v[k].trim() && priceField(page,k,v) &&
    (k!=='prior' || v.method==='both')).map(k=>units[k] ?? fallback))
  return used.size === 1 ? [...used][0] : fallback
}

const currencyTokens = /r\$|₹|\$|\b(?:inr|brl|usd)\b/gi
export function questionUnit(text: string, fallback: Currency) {
  const markers = text.match(currencyTokens) ?? []
  const units = new Set(markers.map((token):Currency=>{
    switch (token.toUpperCase()) {
      case 'R$': case 'BRL': return 'BRL'
      case '₹': case 'INR': return 'INR'
      default: return 'USD'
    }
  }))
  if (units.size > 1) throw new Error('Use one currency for all amounts in a question.')
  return [...units][0] ?? fallback
}

// The question parser recognizes a common currency marker. Its unit has
// already been recorded by questionUnit, so this never changes a numeric value.
export const normalizeMarkers = (text:string) =>
  text.replace(/(?:r\$|₹|\$|\b(?:inr|brl|usd)\b)\s*(?=[\d.])/gi, 'R$ ')

export function questionFor(page: Page, text: string, source: Currency, target: Currency) {
  if (!text || page === 'remember' || page === 'atlas') return text
  let from:Currency
  try {from=questionUnit(text,source)} catch {return text}
  if (from === target) return text
  const mark = (raw:string) => {
    const n=parsed(raw)
    if (!Number.isFinite(n) || n<0 || n>1e12 || +n.toFixed(2)!==n) return raw
    return formatMoney(Math.round(n*100),target,from)
  }
  // Keep order counts, percentages, years and model names as written.
  const explicit = /(?:r\$|₹|\$|\b(?:inr|brl|usd)\b)\s*([\d,]*\d(?:\.\d+)?)/gi
  if (explicit.test(text)) return text.replace(explicit,(_,n)=>mark(n))
  const comparison = (page==='detect'||page==='investigate'||page==='verify') &&
    /bookings?|sales|revenue|amount|price|money/i.test(text) && !/orders?|states?|model|benchmark/i.test(text) &&
    (text.match(/\b\d[\d,]*(?:\.\d+)?/g)||[]).length===2
  if (comparison || (page==='predict' && /bookings?|sales|revenue/i.test(text)))
    return text.replace(/\b\d[\d,]*(?:\.\d+)?/g,(n,offset,s)=>
      /^20(?:16|17|18)$/.test(n)||/^\s*(%|per\s*cent)/i.test(s.slice(offset+n.length))?n:mark(n))
  if (/orders?|aov|average|each/i.test(text))
    return text.replace(/((?:\bat\b|average(?: order)?(?: value| price)?|aov|\beach\b|×|\bx\b)\s*(?:of|is|=|:)?\s*)([\d,]*\d(?:\.\d+)?)/gi,
      (_,before,n)=>before+mark(n))
  return text
}
