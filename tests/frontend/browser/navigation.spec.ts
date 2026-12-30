import {test,expect} from '@playwright/test'

test.beforeEach(async({page,baseURL})=>{
 await page.route('**/*',route=>route.request().url().startsWith(baseURL+'/')?route.continue():route.abort())
 await page.goto('/')
 await page.locator('[name=login]').fill('first')
 await page.locator('[name=password]').fill('example password 938')
 await page.getByRole('button',{name:'Sign in',exact:true}).click()
 await expect(page.locator('main h1')).toContainText('Dashboard')
})

for(const width of [1440,390]){
 test('Owner navigation '+width,async({page})=>{
  const errors:string[]=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.setViewportSize({width,height:850})
  const links=page.locator('aside nav a')
  await expect(links).toHaveCount(9)
  const bar=await page.locator('.shell > aside').boundingBox()
  if(width===390){
   expect(bar!.y).toBeGreaterThan(700)
   expect(bar!.y+bar!.height).toBeCloseTo(850,0)
   expect((await links.first().boundingBox())!.height).toBeGreaterThanOrEqual(44)
  }else{
   expect(bar!.y).toBe(0)
   expect(bar!.width).toBe(210)
  }
  for(const link of await links.all()){
   const name=await link.getAttribute('aria-label')
   await link.click()
   await expect(page.locator('main h1')).toContainText(name!)
   for(const tab of await page.locator('.subpages a').all()){
    const href=await tab.getAttribute('href')
    await tab.click()
    await expect(page.locator('.subpages a.active')).toHaveAttribute('href',href!)
    await expect(page.locator('main h1')).toBeVisible()
   }
  }
  expect(errors).toEqual([])
  const logout=page.waitForResponse(r=>r.url().endsWith('/api/v1/auth/logout'))
  await page.locator('aside').getByText('Sign out').click()
  expect((await logout).request().method()).toBe('POST')
  expect((await logout).ok()).toBeTruthy()
  await expect(page.locator('[name=login]')).toBeVisible()
 })
}

test('Timeframe persists through stock navigation',async({page})=>{
 await page.getByRole('link',{name:'Stock Workspace',exact:true}).click()
 await page.getByLabel('Timeframe',{exact:true}).selectOption('15')
 await page.locator('.subpages').getByText('Backtest',{exact:true}).click()
 await expect(page).toHaveURL(/backtesting.*minutes=15/)
 await expect(page.getByLabel('Timeframe',{exact:true})).toHaveValue('15')
})

test('DEMO research, paper purchase, approved loss and activity',async({page,baseURL})=>{
 const trace=crypto.randomUUID().replaceAll('-','')
 const headers={'Origin':baseURL!,'X-TradeX':'local'}
 async function post(path:string,data:object){
  const response=await page.request.post('/api/v1/'+path,{headers,data})
  expect(response.status(),await response.text()).toBe(200)
  return response.json()
 }
 async function get(path:string){
  const response=await page.request.get('/api/v1/'+path)
  expect(response.status()).toBe(200)
  return response.json()
 }
 const search=page.getByLabel('Find stock')
 await search.fill('DEMO')
 await page.getByRole('button',{name:/Open exact symbol.*DEMO/}).click()
 await page.getByRole('button',{name:'Fetch candles',exact:true}).click()
 await expect(page.getByText('Historical OHLCV').first()).toBeVisible()
 const stock={symbol:'DEMO',journey:trace}
 await post('providers',{provider:'Groq',model:'fixture',key:'offline-only'})
 const ai=await post('research',{...stock,key:crypto.randomUUID()})
 expect(ai.correlation_id).toBe(trace)
 expect(JSON.stringify(ai)).toContain('Synthetic fixture report')
 await post('signals',stock)
 await post('backtest',stock)
 const order={wallet:'DEMO',action:'BUY',quantity:5,journey:trace,key:crypto.randomUUID()}
 expect((await post('paper',order)).message).toContain('FILLED')
 expect((await post('paper',order)).message).toContain('Duplicate')
 await page.getByRole('link',{name:'Portfolio',exact:true}).click()
 const position=(await get('guardian')).rows[0]
 expect(position.quantity).toBe(5)
 const sell={action:'sell',position:position.id,quantity:5,limit:90,key:crypto.randomUUID()}
 await post('guardian',sell)
 const pending=(await get('guardian')).rows[0]
 expect(pending.quantity).toBe(5)
 expect(pending.approval).toBeTruthy()
 await post('guardian',{position:position.id,action:'approve',approval:pending.approval.id,version:pending.version,key:crypto.randomUUID()})
 const history=(await get('guardian/history?position='+position.id)).rows[0]
 expect(history.quantity).toBe(5)
 expect(Number(history.pnl)).toBeLessThan(0)
 const rows=(await get('timeline?symbol=DEMO&trace='+trace)).rows
 expect(rows.map((r:{module:string})=>r.module)).toEqual(expect.arrayContaining(['M2','M3','M4','M5']))
})

test('Discover API and scanner filters',async({page})=>{
 const api=page.context().request
 for(const path of ['auth/me','schedule','watchlist','scanner/strategies']){
  const response=await api.get('/api/v1/'+path)
  expect(response.ok()).toBeTruthy()
  const data=await response.json()
  if(path==='auth/me')expect(data.controls).toEqual({
   trading:expect.any(Boolean),buying:expect.any(Boolean),selling:expect.any(Boolean),ai_analysis:expect.any(Boolean)
  })
  if(path==='scanner/strategies')expect(data.defaults).toMatchObject({longTrend:false,breakout:false})
 }
 await page.goto('/#/settings')
 await expect(page.getByLabel('Dhan permissions')).toContainText('Token write permission is unverified')
 await page.goto('/#/scanner')
 await page.getByRole('button',{name:'Fetch scanner settings'}).click()
 await page.getByLabel('EMA 50 > 200',{exact:true}).check()
 await page.getByLabel('Breakout',{exact:true}).check()
 await page.getByLabel('Min RSI',{exact:true}).fill('55')
 await page.getByText('Reset filters',{exact:true}).click()
 await expect(page.getByLabel('Min RSI',{exact:true})).toHaveValue('50')
 await expect(page.getByLabel('Breakout',{exact:true})).not.toBeChecked()
 await expect(page.getByText(/Controls unavailable/)).toHaveCount(0)
})

test('Command Center paper replay and linked exit',async({page})=>{
 const desk=page.locator('.cc')
 const click=(name:string)=>desk.getByRole('button',{name,exact:true}).click({timeout:25000})
 async function runUntilApproval(side:string){
  for(let step=0;step<30;step++){
   const response=page.waitForResponse(r=>r.url().endsWith('/api/v1/command/advance'))
   await click('Run next cycle')
   const cycle=await response
   expect(cycle.ok()).toBeTruthy()
   const state=await cycle.json()
   if(state.pending){
    expect(state.pending.side).toBe(side)
    return
   }
  }
  throw new Error('No '+side+' approval after 30 DEMO cycles')
 }
 await click('Advanced · Session setup')
 await click('Start paper session')
 await runUntilApproval('BUY')
 await click('Approve BUY')
 await expect(desk.getByText('Position journey',{exact:true})).toBeVisible()
 await click('Emergency Stop')
 await runUntilApproval('SELL')
 await click('Approve SELL')
 await expect(desk.locator('.cc-ticket')).toHaveCount(2)
 await page.getByText('Manual refresh tools',{exact:true}).click()
 await page.getByRole('button',{name:'Refresh view',exact:true}).click()
 await expect(desk.locator('.cc-timeline summary').filter({hasText:'Feedback'})).toBeVisible({timeout:10000})
})

test('Manual research and scheduled automatic M2 forwarding',async({page})=>{
 test.setTimeout(90000)
 await page.goto('/#/scanner')
 const scanner=page.locator(".scanner")
 const click=(name:string)=>scanner.getByRole('button',{name,exact:true}).click()
 await click('Fetch scanner settings')
 await scanner.getByPlaceholder('Search company or NSE symbol').fill('Alpha')
 await click('Search')
 await scanner.getByRole('button',{name:/AAA .* Alpha AAA/}).click()
 await click('Run scanner')
 await expect(async()=>{
  await click('Refresh results')
  await expect(scanner.getByLabel('Select AAA',{exact:true})).toBeVisible({timeout:1000})
 }).toPass({timeout:15000})
 await scanner.getByLabel('Select AAA',{exact:true}).check()
 await click('Analyse selected (1)')
 await expect(page.locator('.scanner tbody')).toContainText('Completed')
 await page.locator('.scanner tbody').getByRole('button',{name:'AAA',exact:true}).click()
 await expect(page.locator('.scanner')).toContainText('TECHNICAL / CONSIDER_LONG')
 await click('Reset filters')
 await page.getByText('Discovery methods, paper capital and scheduling',{exact:true}).click()
 await scanner.getByLabel('Daily scan IST').fill('10:15')
 await scanner.getByLabel('Unusual volume',{exact:true}).check()
 await scanner.getByLabel('Auto-forward top matches').check()
 await scanner.getByPlaceholder('Profile name').fill('Morning fixture')
 await click('Save profile')
 await expect(page.locator('.scanner')).toContainText('Profile saved')
 await expect.poll(async()=>{
   const result=await page.request.get('/api/v1/scanner/history')
   const runs=(await result.json()).rows
   return runs.find((r:{config:{scheduleAt:string}})=>r.config.scheduleAt==='10:15')?.forwarded
 },{timeout:45000,intervals:[1000,2000]}).toBe(3)
 await page.reload()
 await page.getByRole('button',{name:'Fetch existing session'}).click()
 await page.goto('/#/scanner')
 await click('Fetch scanner settings')
 await expect(page.locator('.scanner tbody')).toContainText('Completed')
 await expect(page.locator('.scanner tbody tr')).toHaveCount(3)
})

test('Paper autopilot persists its schedule and exposes missing Dhan access',async({page})=>{
 const desk=page.locator('.cc')
 const click=(name:string)=>desk.getByRole('button',{name,exact:true}).click()
 await desk.getByLabel('Autopilot NSE symbols').fill('INFY')
 await click('Enable autopilot')
 await expect(desk.getByText('Emergency Stop',{exact:true})).toBeVisible()
 await expect(desk.getByText('Run next cycle',{exact:true})).toHaveCount(0)
 await expect(desk.locator('.cc-auto')).toContainText('Reconnect Dhan',{timeout:35000})
 await desk.getByText('Decision log & JSON export',{exact:true}).click()
 await click('Load log')
 const event=page.waitForEvent('download')
 await click('Download JSON')
 expect((await event).suggestedFilename()).toMatch(/^tradex-paper-.*\.json$/)
 await click('Pause')
 await expect(desk.getByRole('status')).toHaveText('Paused')
 await click('Stop')
 await expect(desk.getByText('Enable autopilot',{exact:true})).toBeVisible()
 await page.goto('/#/paper-logs')
 const logs=page.locator('.paper-log')
 await logs.getByText('Load log',{exact:true}).click()
 await expect(logs).toContainText('Reconnect Dhan')
 await logs.getByLabel('Stock').fill('INFY')
 await logs.getByLabel('Errors and blockers only').check()
 await expect(logs).toContainText('Reconnect Dhan')
 await expect(logs.locator('details summary').getByText('Enabled',{exact:true})).toHaveCount(0)
 await logs.getByLabel('Stock').fill('TCS')
 await expect(logs.getByText('Download filtered JSON')).toBeDisabled()
})
