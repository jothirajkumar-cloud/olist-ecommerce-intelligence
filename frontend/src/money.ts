// Prices in the historical dataset are always BRL. Rates are fixed, expressed
// in hundredths of the target currency per BRL to avoid binary rate errors.
export const currencies = {
  BRL: { rate: 100, symbol: 'R$', locale: 'en-US', name: 'Brazilian reais' },
  INR: { rate: 1650, symbol: '₹', locale: 'en-IN', name: 'Indian rupees' },
  USD: { rate: 19, symbol: '$', locale: 'en-US', name: 'US dollars' }
} as const
export type Currency = keyof typeof currencies
export const currencyCodes = Object.keys(currencies) as Currency[]

/** Convert minor units exactly once. Average order values may contain fractions of a cent. */
function minor(amount: number, target: Currency, source: Currency): bigint {
  const a = Math.abs(amount)
  const from = currencies[source].rate
  const to = currencies[target].rate
  const n = Number.isSafeInteger(a)
    ? (BigInt(a) * BigInt(to) * 2n + BigInt(from)) / BigInt(2 * from)
    : BigInt(Math.round(a * to / from))
  return amount < 0 ? -n : n
}

/** Unadorned decimal value for numeric inputs and CSV export. */
export function decimal(amount: number, target: Currency, source: Currency = 'BRL') {
  const cents = minor(amount, target, source)
  const digits = (cents < 0 ? -cents : cents).toString().padStart(3, '0')
  return (cents < 0 ? '-' : '') + digits.slice(0, -2) + '.' + digits.slice(-2)
}

const formats = new Map<string, Intl.NumberFormat>()
function formatter(currency: Currency, compact: boolean) {
  const key = currency + (compact ? '-compact' : '')
  let fmt = formats.get(key)
  if (!fmt) {
    fmt = new Intl.NumberFormat(currencies[currency].locale, compact
      ? {notation:'compact', maximumFractionDigits:2}
      : {minimumFractionDigits:2, maximumFractionDigits:2})
    formats.set(key, fmt)
  }
  return fmt
}

export function formatMoney(amount: number, target: Currency, source: Currency = 'BRL', compact = false) {
  const value = decimal(amount, target, source)
  const prefix = currencies[target].symbol + (target === 'BRL' ? ' ' : '')
  // Keep the decimal string intact for very large converted scenarios.
  const fmt = formatter(target, compact && Math.abs(Number(value)) >= 10000)
  return (value.startsWith('-') ? '−' : '') + prefix + fmt.format(value.replace(/^-/, '') as unknown as number)
}

export function amounts(target: Currency, source: Currency = 'BRL') {
  const money = (cents: number) => formatMoney(cents, target, source)
  const signedMoney = (cents: number) => (cents > 0 ? '+' : cents < 0 ? '−' : '') + money(Math.abs(cents))
  return {money, signedMoney}
}
