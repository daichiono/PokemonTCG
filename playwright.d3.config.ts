import {defineConfig} from '@playwright/test';
import {randomUUID} from 'node:crypto';
export default defineConfig({
 testDir:'tests/d3',workers:1,fullyParallel:false,
 use:{baseURL:'http://127.0.0.1:8789',channel:'msedge',headless:true},
 webServer:{command:'node scripts/e2e-server.mjs',url:'http://127.0.0.1:8789',reuseExistingServer:false,env:{POKETCG_E2E_STATE:'.wrangler/d3-test-'+randomUUID(),POKETCG_E2E_PORT:'8789'}},
 projects:[{name:'pc',use:{viewport:{width:1440,height:1100}}},{name:'mobile',use:{viewport:{width:375,height:812},isMobile:true,hasTouch:true,deviceScaleFactor:1}}]
});
