import {test,expect,chromium} from '@playwright/test';
import {randomUUID} from 'node:crypto';

test('D4 access gate, two members, session revocation and online-only PWA',async({page,request,context,baseURL},info)=>{
  const origin=new URL(baseURL!).origin;
  const headers={origin};
  for(const path of ['snapshot','stats','cards','decks','versions','matches','guides','purchases','inventory','export','backup','matches/csv','matches/history-csv']){
    const denied=await request.get('/api/'+path);
    expect(denied.status(),path).toBe(401);
    expect(denied.headers()['cache-control']).toContain('no-store');
  }
  expect((await request.post('/api/matches',{headers,data:{}})).status()).toBe(401);
  expect((await request.get('/decks/water',{maxRedirects:0})).status()).toBe(302);
  expect((await request.get('/cdn-cgi/local/explorer/api/local/workers',{maxRedirects:0})).status()).not.toBe(200);
  expect((await request.get('/api/auth/session',{headers:{'Cf-Access-Jwt-Assertion':'forged'}})).status()).toBe(401);
  expect((await request.post('/api/auth/login',{headers,data:{member:'member3',password:'e2e-member-1-only-test-key'}})).status()).toBe(401);
  expect((await request.post('/api/auth/login',{headers:{origin:'https://other.invalid'},data:{member:'member1',password:'e2e-member-1-only-test-key'}})).status()).toBe(403);
  await page.goto('/');
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole('heading',{name:'ログイン'})).toBeVisible();
  await expect(page.getByRole('button',{name:'ログイン'})).toBeDisabled();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:'docs/screenshots/d4-'+info.project.name+'-login.png',fullPage:true});
  await page.getByLabel('アクセスキー').fill('invalid');
  await page.getByRole('button',{name:'ログイン'}).click();
  await expect(page.getByRole('alert')).toContainText('違います');
  await page.getByLabel('アクセスキー').fill('e2e-member-1-only-test-key');
  await page.getByRole('button',{name:'ログイン'}).click();
  await expect(page).toHaveURL(origin+'/');
  await expect(page.getByText('記録された対戦',{exact:true})).toBeVisible();
  await expect(page.getByText('メンバー1',{exact:true})).toBeVisible();
  await expect(page.locator('.matrix')).toContainText('スターミー');
  await expect(page.locator('.deck-card').filter({hasText:'イルカマン'})).toContainText('未対戦');
  const session=(await (await page.request.get('/api/auth/session')).json());expect(session.id).toBe('member1');
  const sessionCookie=(await context.cookies()).find(c=>c.name==='poketcg_session')!;
  expect(sessionCookie.httpOnly).toBe(true);expect(sessionCookie.sameSite).toBe('Strict');
  expect(sessionCookie.value).not.toBe('e2e-member-1-only-test-key');
  expect((await page.request.get('/api/backup')).headers()['cache-control']).toContain('no-store');
  expect((await page.request.patch('/api/inventory/provisional%3Awater%3A0%3A0',{headers:{origin:'https://other.invalid'},data:{owned:0,ordered:null,held:null}})).status()).toBe(403);
  expect((await page.request.post('/api/auth/logout',{data:{}})).status()).toBe(403);

  const manifest=await (await page.request.get('/manifest.webmanifest')).json();
  expect(manifest.display).toBe('standalone');expect(manifest.start_url).toBe('/');
  for(const icon of manifest.icons){
    const size=await page.evaluate(async(src)=>{const image=new Image();image.src=src;await image.decode();return image.naturalWidth+'x'+image.naturalHeight;},icon.src);
    expect(size).toBe(icon.sizes);
  }
  await page.evaluate(async()=>{await navigator.serviceWorker.ready;});
  await expect.poll(()=>page.evaluate(()=>!!navigator.serviceWorker.controller)).toBe(true);
  const cdp=await context.newCDPSession(page);
  const appManifest=await cdp.send('Page.getAppManifest');
  expect(appManifest.errors).toEqual([]);
  const installability=await cdp.send('Page.getInstallabilityErrors');
  expect(installability.installabilityErrors.filter(error=>error.errorId!=='in-incognito')).toEqual([]);
  await cdp.detach();
  expect(await page.evaluate(()=>caches.keys())).toEqual([]);
  await page.screenshot({path:'docs/screenshots/d4-'+info.project.name+'-dashboard.png',fullPage:false});

  await context.setOffline(true);
  await page.goto('/');
  await expect(page.getByRole('heading',{name:'ネットワークに接続してください'})).toBeVisible();
  expect(await page.evaluate(()=>caches.keys())).toEqual([]);
  await context.setOffline(false);
  await page.goto('/');
  await expect(page.getByText('記録された対戦',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'ログアウト'}).click();
  await expect(page).toHaveURL(/\/login$/);
  expect((await page.request.get('/api/snapshot')).status()).toBe(401);
  expect((await request.get('/api/snapshot',{headers:{cookie:'poketcg_session='+sessionCookie.value}})).status()).toBe(401);

  await page.getByLabel('メンバー').selectOption('member2');
  await page.getByLabel('アクセスキー').fill('e2e-member-2-only-test-key');
  await page.getByRole('button',{name:'ログイン'}).click();
  await expect(page.getByText('メンバー2',{exact:true})).toBeVisible();
  expect((await page.request.get('/api/snapshot')).status()).toBe(200);
  await page.getByRole('button',{name:'ログアウト'}).click();
  await expect(page).toHaveURL(/\/login$/);
});

test('PWA eligibility in an isolated non-incognito Edge profile',async({browserName,baseURL},info)=>{
  expect(browserName).toBe('chromium');
  const profile='.wrangler/pwa-profile-'+randomUUID();
  const context=await chromium.launchPersistentContext(profile,{channel:'msedge',headless:true,viewport:info.project.name==='mobile'?{width:375,height:812}:{width:1440,height:1100},isMobile:info.project.name==='mobile',hasTouch:info.project.name==='mobile'});
  try{
    const page=context.pages()[0]??await context.newPage();
    await page.goto(baseURL!+'/');
    await page.getByLabel('アクセスキー').fill('e2e-member-1-only-test-key');
    await page.getByRole('button',{name:'ログイン'}).click();
    await expect(page.getByText('記録された対戦',{exact:true})).toBeVisible();
    await page.evaluate(async()=>{await navigator.serviceWorker.ready;});
    await expect.poll(()=>page.evaluate(()=>!!navigator.serviceWorker.controller)).toBe(true);
    const cdp=await context.newCDPSession(page);
    expect((await cdp.send('Page.getAppManifest')).errors).toEqual([]);
    expect((await cdp.send('Page.getInstallabilityErrors')).installabilityErrors).toEqual([]);
    await cdp.detach();
  }finally{await context.close();}
});
