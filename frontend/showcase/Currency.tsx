import {createContext, useContext, useState, type ReactNode} from 'react'
import {ChevronDown} from 'lucide-react'
import {amounts, currencies, currencyCodes, type Currency} from '../src/money'

const storageKey = 'olist.displayCurrency'
function readCurrency(): Currency {
  try {
    const saved = localStorage.getItem(storageKey)
    return currencyCodes.find(code => code === saved) ?? 'BRL'
  } catch {
    return 'BRL'
  }
}

const CurrencyContext = createContext<{currency:Currency, select:(code:Currency)=>void}>({
  currency:'BRL', select:()=>{}
})

export function CurrencyProvider({children}:{children:ReactNode}) {
  const [currency, setCurrency] = useState(readCurrency)
  function select(code: Currency) {
    setCurrency(code)
    try {
      localStorage.setItem(storageKey, code)
    } catch {
      // Private browsing or file URLs may block storage. React retains the choice in this tab.
    }
  }
  return <CurrencyContext.Provider value={{currency,select}}>{children}</CurrencyContext.Provider>
}

export function useCurrency() {
  const ctx = useContext(CurrencyContext)
  return {...ctx, symbol:currencies[ctx.currency].symbol, ...amounts(ctx.currency)}
}

export function CurrencyPicker() {
  const {currency,select} = useCurrency()
  return <div className="fx-picker">
    <label className="fx-control">
      <select aria-label="Display currency" value={currency} onChange={e=>select(e.target.value as Currency)}>
        {currencyCodes.map(code=><option key={code} value={code}>{code} ({currencies[code].symbol})</option>)}
      </select>
      <ChevronDown aria-hidden="true"/>
    </label>
    {currency!=='BRL'&&<div className="fx-note" role="status">Converted at a fixed indicative rate</div>}
  </div>
}
