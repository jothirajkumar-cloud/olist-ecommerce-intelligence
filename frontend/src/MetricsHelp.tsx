import {CircleHelp} from 'lucide-react'

import {amounts,currencies,type Currency} from './money'

export function MetricsHelp({currency='BRL'}:{currency?:Currency}={}){
  const money=(cents:number)=>currency==='BRL'?'R$'+cents/100:amounts(currency).money(cents)
  const {symbol,name}=currencies[currency]
  return <details className="metric-help">
    <summary><CircleHelp aria-hidden="true"/>What do these numbers mean?</summary>
    <dl>
      <dt>Revenue</dt><dd>Sales value including delivery charges, before subtracting costs. Profit is what remains after costs. {symbol} means {name}.</dd>
      <dt>Orders</dt><dd>Each separate order counts once, even if it contains several items.</dd>
      <dt>Customers</dt><dd>Each distinct buyer counts once within the selection, even if they order again. A buyer who ordered in two states counts once in each state and only once in the combined total.</dd>
    </dl>
    <p>If one person places orders for {money(10000)} and {money(5000)}, that’s {money(15000)} in revenue, 2 orders and 1 customer.</p>
  </details>
}
