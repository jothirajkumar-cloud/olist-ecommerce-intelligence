import {it,expect} from 'vitest'
import {all,atlas,oct,nov,delta,volume,orderValue,stats,lateRate} from './metrics'
import {states,codes,type StateCode} from '../src/sales-atlas/brazil'
import data from './evidence.json'

it('reconciles the 27 destination rows to the saved all-status query',()=>{
  expect(atlas.map(r=>r.code).sort()).toEqual([...codes].sort())
  expect(all).toEqual({orders:99441,cents:1584355324})
  expect(all.cents/all.orders/100).toBeCloseTo(159.33,2)
})
it('reconciles the South filter without summing customer counts',()=>{
  const south=atlas.filter(r=>states[r.code as StateCode].region==='South')
  expect(south).toHaveLength(3)
  expect(south.reduce((a,b)=>a+b.orders,0)).toBe(14148)
  expect(south.reduce((a,b)=>a+Math.round(b.revenue*100),0)).toBe(229697580)
})
it('reconciles the volume and order-value terms in cents',()=>{
  expect([delta,volume,orderValue]).toEqual([40983140,48391426,-7408286])
  expect(100*delta/oct.bookingsCents).toBeCloseTo(53.27,2)
  expect(nov.bookingsCents-data.novemberDeliveredCents).toBe(2577957)
})
it('uses measured deliveries as the denominator',()=>{
  expect(lateRate(oct)).toBeCloseTo(5.29,2)
  expect(lateRate(nov)).toBeCloseTo(14.31,2)
  expect(lateRate(nov)-lateRate(oct)).toBeCloseTo(9.02,2)
})
it('groups the five repeats by model and checks per-run latency and tokens',()=>{
  expect(data.questionId).toBe('q01_top_categories_revenue')
  expect(stats.map(s=>[s.model,s.count,s.executed,s.exact])).toEqual([['20B',3,3,3],['120B',2,2,2]])
  expect(stats[0].elapsed).toBeCloseTo(6.42855,5)
  expect(stats[1].elapsed).toBeCloseTo(5.86692,5)
  expect(stats[0].tokens).toBeCloseTo(2842.3,1)
  expect(stats[1].tokens).toBeCloseTo(2855.5,1)
  expect((1-stats[1].elapsed/stats[0].elapsed)*100).toBeCloseTo(8.7,1)
})
