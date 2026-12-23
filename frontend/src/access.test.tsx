// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest'
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {Access,SignOut,useAccount} from './Access'
import {AtlasPage} from './AtlasPage'
import {api} from './service'
import {MetricsHelp} from './MetricsHelp'

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
const owner={authenticated:true,username:'Tester',sample:false,expiresIn:3600}
const guest={authenticated:false,sample:false}
const ok=(value:unknown)=>Response.json(value)
const fail=(status:number)=>new Response(null,{status})
function Private(){return <><h2>Private report</h2><SignOut/></>}
function pressLogin(){
  fireEvent.change(screen.getByLabelText('Username'),{target:{value:'Tester'}})
  fireEvent.change(screen.getByLabelText('Password'),{target:{value:'local fixture value'}})
  fireEvent.click(screen.getByRole('button',{name:'Sign in'}))
}
it('does not load the private view before sign-in and removes it at logout',async()=>{
  const fetch=vi.fn().mockResolvedValueOnce(ok(guest)).mockResolvedValueOnce(ok(owner)).mockResolvedValueOnce(fail(204))
  vi.stubGlobal('fetch',fetch)
  render(<Access><Private/></Access>)
  expect(screen.queryByText('Private report')).toBeNull()
  await screen.findByLabelText('Username')
  expect(fetch).toHaveBeenCalledOnce()
  pressLogin()
  await screen.findByText('Private report')
  expect(fetch.mock.calls[1]).toEqual(['/api/session',expect.objectContaining({
    method:'POST',credentials:'same-origin',headers:expect.objectContaining({'X-Workspace-Request':'1'})
  })])
  fireEvent.click(screen.getByRole('button',{name:'Sign out'}))
  expect(screen.queryByText('Private report')).toBeNull()
  await screen.findByLabelText('Username')
  expect(fetch.mock.calls[2][1].method).toBe('DELETE')
})
it('handles incorrect details, clears the password and explains rate limiting',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValueOnce(ok(guest)).mockResolvedValueOnce(fail(401)).mockResolvedValueOnce(fail(429)))
  render(<Access><Private/></Access>)
  const input=await screen.findByLabelText<HTMLInputElement>('Password')
  fireEvent.click(screen.getByRole('button',{name:'Show password'}))
  expect(input.type).toBe('text')
  pressLogin()
  expect((await screen.findByRole('alert')).textContent).toMatch(/Check your username/)
  expect(input.type).toBe('password')
  expect(input.value).toBe('')
  pressLogin()
  expect((await screen.findByRole('alert')).textContent).toMatch(/Wait a minute/)
  expect(screen.queryByText('Private report')).toBeNull()
})
it('stays closed if a session check returns invalid data and allows retry',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValueOnce(ok({authenticated:true})).mockResolvedValueOnce(ok(guest)))
  render(<Access><Private/></Access>)
  await screen.findByText('Server unavailable')
  expect(screen.queryByText('Private report')).toBeNull()
  fireEvent.click(screen.getByText('Try again'))
  await screen.findByLabelText('Username')
})
it('locks the view on an expired API session',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValueOnce(ok(owner)).mockResolvedValueOnce(fail(401)))
  render(<Access><Private/></Access>)
  await screen.findByText('Private report')
  await act(async()=>{await expect(api('/overview')).rejects.toThrow('Sign in to continue.')})
  await screen.findByText(/Your session ended/)
  expect(screen.queryByText('Private report')).toBeNull()
})
it('locks even if the session ends without another API call',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValueOnce(ok({...owner,expiresIn:0})))
  render(<Access><Private/></Access>)
  await screen.findByText(/Your session ended/)
  expect(screen.queryByText('Private report')).toBeNull()
})
it('hides private contents during failed sign-out and lets the owner retry',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValueOnce(ok(owner)).mockResolvedValueOnce(fail(503)).mockResolvedValueOnce(fail(204)))
  render(<Access><Private/></Access>)
  fireEvent.click(await screen.findByRole('button',{name:'Sign out'}))
  await screen.findByText('Sign-out incomplete')
  expect(screen.queryByText('Private report')).toBeNull()
  fireEvent.click(screen.getByText('Retry sign-out'))
  await screen.findByLabelText('Username')
})
it.each([true,false])('keeps atlas practice mode separate from connected mode (sample=%s)',async sample=>{
  const overview={state_sales:[{state:'SP',revenue_brl:150,orders:2,unique_customers:1}],
    filter_options:{date_ranges:[],regions:[],categories:[]}}
  const fetch=vi.fn().mockResolvedValueOnce(ok({...owner,sample})).mockResolvedValueOnce(ok(overview))
  vi.stubGlobal('fetch',fetch)
  function Connected(){return <AtlasPage sample={useAccount()?.sample}/>}
  render(<MemoryRouter><Access><Connected/></Access></MemoryRouter>)
  await screen.findByRole('heading',{name:'São Paulo',level:2})
  expect(fetch.mock.calls[0][0]).toBe('/api/session')
  expect(fetch.mock.calls[1][0]).toMatch(/^\/api\/v1\/overview/)
  expect(!!screen.queryByText('Sample data')).toBe(sample)
  expect(!!screen.queryByRole('button',{name:'Dashboard'})).toBe(!sample)
  expect(screen.getByRole('button',{name:'Sign out'})).toBeTruthy()
})
it('explains the difference between an order and a distinct buyer',()=>{
  render(<MetricsHelp/>)
  fireEvent.click(screen.getByText('What do these numbers mean?'))
  expect(screen.getByText(/R\$150 in revenue, 2 orders and 1 customer/)).toBeTruthy()
})
