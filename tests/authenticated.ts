import {test as base,expect} from '@playwright/test';
export const test=base.extend<{authenticated:void}>({
  authenticated:[async({page,request,baseURL},use)=>{
    const data={member:'member1',password:'e2e-member-1-only-test-key'};
    const headers={origin:new URL(baseURL!).origin};
    await expect((await page.request.post('/api/auth/login',{headers,data})).ok()).toBe(true);
    await expect((await request.post('/api/auth/login',{headers,data})).ok()).toBe(true);
    await use();
  },{auto:true}]
});
export {expect};
