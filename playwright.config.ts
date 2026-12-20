import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir:'tests/e2e', fullyParallel:false, workers:1,
  use:{baseURL:'http://127.0.0.1:8788',channel:'msedge',headless:true},
  webServer:{command:'node scripts/e2e-server.mjs',url:'http://127.0.0.1:8788',reuseExistingServer:true},
  projects:[{name:'pc',use:{viewport:{width:1440,height:1100}}},{name:'mobile',use:{viewport:{width:375,height:812},isMobile:true,hasTouch:true,deviceScaleFactor:1}}],
});
