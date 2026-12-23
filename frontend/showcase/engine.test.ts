import {describe,it,expect} from 'vitest'
import {interpret,calculate,config} from './engine'
import type {Page} from './navigation'
for(const page of Object.keys(config) as Page[]){
  describe(page,()=>{
    it('provides exactly five examples',()=>expect(new Set(config[page].examples).size).toBe(5))
    for(const q of config[page].examples)it(q,()=>{const r=interpret(page,q);expect(r.card?.value||r.view).toBeTruthy()})
    it('rejects empty queries',()=>expect(()=>interpret(page,'')).toThrow())
    if(config[page].fields)it('does not calculate from placeholders',()=>expect(()=>calculate(page,{})).toThrow())
  })
}
it('checks data and input boundaries',()=>{
  expect(interpret('ask','8000 orders at 150 with 2% cancellations').card?.value).toBe('R$ 1,176,000.00')
  expect(interpret('predict',config.predict.examples[1]).card?.value).toBe('8,100 orders')
  expect(interpret('predict',config.predict.examples[2]).card?.value).toBe('R$ 129,600.00')
  expect(interpret('optimize',config.optimize.examples[3]).card?.value).toBe('Neither plan qualifies')
  expect(interpret('optimize',config.optimize.examples[4]).card?.value).toBe('The plans tie')
  expect(interpret('remember',config.remember.examples[2]).card?.value).toContain('2,913')
  for(const r of ['-1','101','','two','12.123'])expect(()=>calculate('simulate',{n:'20',a:'10',r})).toThrow()
  expect(calculate('simulate',{n:'20',a:'10',r:'0'}).card?.value).toBe('R$ 200.00')
})

it('accepts written percentages for a custom scenario',()=>{
  expect(interpret('ask','8,000 orders at 150 with 2 percentage cancellation').card?.value).toBe('R$ 1,176,000.00')
  expect(interpret('simulate','2350 orders at 120 with 4 percent cancellations').card?.value).toBe('R$ 270,720.00')
})
it('respects a custom limit typed before both plans',()=>{
  expect(interpret('optimize','Limit of 2%, 100 orders at 50 with 3% or 80 orders at 15 with 1%').card?.value).toBe('Plan B')
})
