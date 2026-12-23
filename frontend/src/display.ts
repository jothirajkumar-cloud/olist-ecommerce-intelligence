export const symbols={BRL:'R$',INR:'₹',USD:'$'}
export type Currency=keyof typeof symbols
export function formatAmount(value:number|string,currency:Currency){
 if(String(value).trim()===''||!Number.isFinite(Number(value)))return '—'
 const formatter=new Intl.NumberFormat(currency==='INR'?'en-IN':'en-US',{
   style:'currency',currency,minimumFractionDigits:2,maximumFractionDigits:2
 })
 return formatter.formatToParts(value as number).map(part=>part.type==='currency'?symbols[currency]+(currency==='BRL'?' ':''):part.value).join('')
}

export function reportDate(value?:string|null){
 if(!value)return 'Unavailable'
 const iso=value.slice(0,10)
 const day=new Date(iso+'T00:00:00Z')
 return Number.isFinite(day.getTime())?day.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}):value
}
export const money=(n?:number|null)=>n==null?'—':formatAmount(n,'BRL')
export const count=(n:number)=>n.toLocaleString('en-US')
export const pct=(n?:number|null)=>n==null||!Number.isFinite(n)?'—':n>0&&n<0.005?'<0.01%':n.toFixed(2)+'%'
