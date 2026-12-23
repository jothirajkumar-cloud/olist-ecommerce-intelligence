import {JSDOM, VirtualConsole} from 'jsdom'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const read = path => readFileSync(new URL(path,import.meta.url),'utf8')
const html = read('../../index.html')
const errors = []
const consoleEvents = new VirtualConsole()
for (const kind of ['jsdomError','error']) consoleEvents.on(kind,err=>errors.push(String(err)))
const doc = new JSDOM(html,{
  url:'file:///index.html',runScripts:'dangerously', pretendToBeVisual:true,virtualConsole:consoleEvents,
  beforeParse(w) {
    w.fetch=()=>{errors.push('unexpected fetch');throw new Error('Unexpected fetch')}
    w.scrollTo=()=>{}
    w.matchMedia=()=>({matches:true,addEventListener(){},removeEventListener(){}})
  }
})
const page=doc.window.document
const wait=()=>new Promise(r=>setTimeout(r,40))
async function choose(name) {
  const button=[...page.querySelectorAll('button'), ...page.querySelectorAll('nav a')].find(b=>b.textContent.trim()===name)
  assert.ok(button,'Missing button '+name)
  button.click()
  await wait()
}
const visible = t => assert.ok(page.querySelector('#root').textContent.includes(t),'Missing '+t+' '+String(errors))
try {
  await wait()
  assert.equal(page.querySelectorAll('[src],link[rel=stylesheet]').length,0)
  assert.ok(html.includes('data:font/woff2;base64,'))
  assert.ok(!html.includes('/api/v1/'))
  const $=selector=>page.querySelector(selector)
  const $$=selector=>[...page.querySelectorAll(selector)]
  const input=async (selector,val)=>{
    const el=$(selector)
    const p=el.tagName==='TEXTAREA'?doc.window.HTMLTextAreaElement.prototype:doc.window.HTMLInputElement.prototype
    Object.getOwnPropertyDescriptor(p,'value').set.call(el,val)
    el.dispatchEvent(new doc.window.Event('input',{bubbles:true}))
    await wait()
  }
  async function navigate(key){
    doc.window.location.hash=key
    await wait();await wait()
    assert.ok($('.w-card'),key+JSON.stringify(errors))
  }
  async function currency(code){
    const select=$('.w-map .fx-control select')??$('.fx-control select')
    select.value=code
    select.dispatchEvent(new doc.window.Event('change',{bubbles:true}))
    await wait()
    assert.equal($('.fx-control select').value,code)
    assert.equal($('.fx-note')?.textContent,code==='BRL'?undefined:'Converted at a fixed indicative rate')
  }
  const empty=()=>{
    assert.ok(!$('.w-result'))
    assert.ok($$('.w-card input').every(el=>!/[0-9]/.test(el.placeholder)),'No numbers shown before selection')
    assert.ok(!$('.w-error'))
    assert.ok(!$('#root').textContent.includes('Edit numbers'))
    assert.equal($('.w-toggle').getAttribute('aria-expanded'),'false')
    assert.equal($$('.w-examples button').length,0)
    assert.ok($$('.w-card input,.w-card textarea').every(el=>el.value===''))
    assert.ok($('.w-card [type=submit]').disabled)
  }
  assert.ok($('.cs'),'Case Study opens first')
  assert.equal($$('.cs-links a').length,9)
  assert.ok($('a[href="#case-study"][aria-current="page"]'))
  assert.equal($('.fx-control select').value,'BRL')
  visible('Built by Jothi Rajkumar')
  for(const text of ['62.5%','37.4%','62.9%','53.3%','5.9%','8.11%','93,358','My separate analysis','0.053066','0.052538'])visible(text)
  for(const [i,placeholder] of ['GITHUB_URL','LINKEDIN_URL'].entries()){
    const href=$$('.fx-author a')[i].getAttribute('href')
    assert.ok(href===placeholder || new URL(href).protocol==='https:')
  }
  await currency('INR');visible('₹26,14,18,628.46')
  await currency('USD');visible('$3,010,275.12')
  await currency('BRL');visible('R$ 15,843,553.24')
  let count=0
  for(const key of ['detect','ask','investigate','predict','simulate','optimize','verify','remember','atlas']){
    await navigate(key)
    empty()
    if(['detect','investigate','predict','simulate','optimize','verify','remember'].includes(key)){
      await choose(key==='remember'?'Check capacity':'Enter numbers');empty()
      await choose('Ask a question');empty();assert.equal($('textarea').placeholder,'Type your question…')
    }
    for(let i=0;i<5;i++){
      await choose('Examples')
      const items=$$('.w-examples button')
      assert.equal(items.length,5)
      items[i].click();await wait();await wait()
      assert.ok(!$('.w-error'),items[i].textContent+' '+$('.w-error')?.textContent)
      if(key==='atlas'){
        assert.ok($('.sa-atlas'),'map render '+JSON.stringify(errors))
        $('.sa-dashboard').click();await wait()
      }else{
        assert.ok($('.w-result')?.textContent.length>12,key+' '+i+' '+JSON.stringify(errors))
        await choose('Clear')
      }
      empty();count++
    }
  }
  await navigate('ask')
  await input('textarea','8000 orders at 150 with 2% cancellations')
  assert.ok(!$('.w-result'));await choose('Ask');visible('R$ 1,176,000.00')
  await input('textarea','450 orders at 25 with 0% cancellations')
  assert.ok(!$('.w-result'));await choose('Ask');visible('R$ 11,250.00')
  await navigate('simulate')
  await input('[name=n]','8,000');await input('[name=a]','150');await choose('Calculate')
  assert.ok($('.w-error'));assert.ok(!$('.w-result'))
  await input('[name=r]','101');await choose('Calculate');assert.ok($('.w-error'))
  await input('[name=r]','2');assert.ok(!$('.w-result'));await choose('Calculate')
  visible('R$ 1,176,000.00');visible('R$ 24,000.00')
  await currency('INR');visible('Average order (₹)');visible('₹1,94,04,000.00')
  assert.equal($('[name=a]').value,'2475.00')
  assert.equal($('[name=n]').value,'8,000')
  await currency('USD');visible('Average order ($)');visible('$223,440.00')
  await choose('Save to Remember');await wait();visible('Saved decisions');visible('$223,440.00')
  await currency('INR');visible('₹1,94,04,000.00')
  await currency('BRL');visible('1,176,000')
  await choose('Approve');visible('Approved');await choose('Remove');visible('No decisions yet')
  await choose('Write a note');await input('textarea','Review freight');await choose('Save note');visible('Review freight')
  await navigate('verify');await choose('Enter numbers')
  await input('[name=expected]','105.5');await input('[name=actual]','105.50');await choose('Verify');visible('Exact match')
  await navigate('detect');await choose('Menu');assert.equal($('#workspaces').className,'expanded')
  assert.deepEqual(errors,[])
  console.log('PASS · '+count+' examples · 9 empty screens · case study · currency switching · validation · custom questions · clear · mobile menu · saved decisions · no unexpected requests')
} finally {doc.window.close()}
