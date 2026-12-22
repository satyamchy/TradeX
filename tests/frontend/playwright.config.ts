import {defineConfig} from '@playwright/test'
const dir=process.env.REPORT_DIR
if(!dir) throw Error('Use run-tests.cmd e2e')
export default defineConfig({
 testDir:'./browser',workers:1,timeout:60000,outputDir:dir+'/artifacts',
 reporter:[['list'],['junit',{outputFile:dir+'/browser.xml'}]],
 use:{baseURL:'http://127.0.0.1:18764',launchOptions:{executablePath:process.env.CI?undefined:'C:/Program Files/Google/Chrome/Application/chrome.exe'},
 screenshot:'only-on-failure',trace:'retain-on-failure',serviceWorkers:'block'}
})
