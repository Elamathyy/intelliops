const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const {pathToFileURL} = require('node:url')
const path = require('node:path')

let server
async function start(){
  const {spawn}=require('node:child_process')
  server=spawn(process.env.PYTHON||'python',['-m','uvicorn','app:app','--port','0'],{cwd:__dirname,stdio:['ignore','ignore','pipe']})
  const url=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('API startup timeout')),90000)
    timer.unref()
    server.on('error',reject)
    server.on('exit',()=>reject(Error('API stopped')))
    server.stderr.on('data',chunk=>{
      const match=String(chunk).match(/http:\/\/127\.0\.0\.1:\d+/)
      if(match){clearTimeout(timer);resolve(match[0])}
      else process.stderr.write(chunk)
    })
  })
  const response=await fetch(url+'/demo')
  assert(response.ok)
  return response.json()
}

async function run() {
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL})
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1100}})
    page.setDefaultTimeout(15000)
    const capture = async name => {
      if(process.env.FRAMES) await page.screenshot({path:path.join(process.env.FRAMES,name+'.png')})
    }

    await page.goto(pathToFileURL(path.join(__dirname, 'index.html')).href)
    assert.match(await page.innerText('#view'), /4,42,196/)
    await capture('overview')
    const offline=await page.evaluate(()=>analyse(sampleCSV).forecast)
    const api = await start()
    assert.equal(api.forecast.length,offline.length)
    for(const [i,[day,value]] of api.forecast.entries()){
      assert.equal(day,offline[i][0])
      assert(Math.abs(value-offline[i][1])<=1)
    }
    await page.click('#all')
    await capture('products')
    await page.fill('#search', 'Audio')
    assert.equal(await page.locator('#results tbody tr').count(), 1)
    await page.click('text=Forecast lab')
    assert.match(await page.innerText('#view'), /373.71/)
    assert.equal(await page.locator('tbody tr').count(), 16)
    await capture('lab')
    await page.click('text=Break-even')
    await page.locator('input[type=range]').first().press('End')
    assert.equal(await page.innerText('#scenario'), '₹1,72,679')
    await capture('price')
    await page.click('#clear')
    assert.equal(await page.innerText('#scenario'), '₹1,15,119')
    await page.setViewportSize({width:1440,height:1000})
    await page.click('text=Bike demand')
    assert.match(await page.innerText('#scores'), /17.0%/)
    assert.match(await page.innerText('#detail'), /6,209/)
    await capture('bike')
    if (process.env.PREVIEW) await page.screenshot({path:process.env.PREVIEW,fullPage:true})
    await page.selectOption('#quarter','2')
    assert.equal(await page.locator('#bars button').count(),13)
    await page.locator('#bars button').first().click()
    await page.click('#next')
    assert.match(await page.innerText('#weekTitle'), /Week 15 /)
    await capture('quarter')
    await page.setViewportSize({width:390,height:844})
    for (const tab of await page.locator('nav button').all()) {
      await tab.click()
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= 390))
    }
    const download = async selector => {
      const [file] = await Promise.all([page.waitForEvent('download'), page.click(selector)])
      return file.path()
    }
    const study = require('node:fs').readFileSync(await download('#export'),'utf8')
    assert.equal(study.trim().split('\n').length,365)
    await page.click('text=Overview')
    await page.setInputFiles('#file', await download('footer a'))
    await page.waitForSelector('#lab')
    const csv = require('node:fs').readFileSync(await download('#export'),'utf8')
    assert.equal(csv.trim().split('\n').length,8)
    await page.setInputFiles('#file',{name:'bad.csv',mimeType:'text/csv',buffer:Buffer.from('oops')})
    await page.waitForSelector('#status')
    await page.click('#reset')
    assert.match(await page.innerText('#source'), /Synthetic/)
    console.log('Offline checks passed')
  } finally {
    if(server) server.kill()
    await browser.close()
  }
}

run().catch(error => { console.error(error); process.exitCode = 1 })

