export const tabs = ['Detect','Ask','Investigate','Predict','Simulate','Optimize','Verify','Remember'] as const
export type Page = Lowercase<typeof tabs[number]>|'atlas'
export type Route=Page|'case-study'
export function readRoute():Route {
  const name = location.hash.slice(1).toLowerCase()
  if(!name||name==='case-study')return 'case-study'
  return name==='atlas'||tabs.some(t=>t.toLowerCase()===name) ? name as Page : 'detect'
}
export function go(page:Page) {
  location.hash=page
}
