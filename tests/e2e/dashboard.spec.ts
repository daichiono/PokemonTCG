import { test, expect } from '../authenticated';
import { mkdirSync } from 'node:fs';
test('40-match dashboard, responsive navigation, all recipes, direct link reload',async({page},info)=>{
 const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('/');await expect(page.getByText('記録された対戦',{exact:true})).toBeVisible();
 await expect(page.locator('.summary').first()).toContainText('40');await expect(page.locator('.deck-card')).toHaveCount(5);
 await expect(page.locator('.match-row').first()).toContainText('序盤にシアノを引けず展開に苦戦');
 await expect(page.locator('.match-row').filter({hasText:'#38'})).toContainText('エネ十分、序盤キュレムで枯らされずドラパルト2体完成');
 await expect(page.locator('.deck-card').filter({hasText:'ルカリオZ'})).toContainText('50.0%');
 await expect(page.locator('.deck-card').filter({hasText:'ドラパルト'})).toContainText('50.0%');
 await expect(page.locator('.deck-card').filter({hasText:'レックウザ'})).toContainText('70.0%');
 await expect(page.locator('.matrix')).toContainText('62.5%');
 await expect(page.locator('.matrix thead th')).toHaveCount(6);
 await expect(page.locator('.matrix tbody tr')).toHaveCount(5);
 await expect(page.locator('main')).not.toContainText('スターミー');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
 if(info.project.name==='mobile') {await expect(page.locator('.bottom-nav')).toBeVisible();const scroll=page.locator('.matrix-panel .table-scroll');await scroll.evaluate(el=>el.scrollLeft=el.scrollWidth);expect(await scroll.evaluate(el=>el.scrollLeft)).toBeGreaterThan(0);await scroll.evaluate(el=>el.scrollLeft=0);}
 await page.locator('.chart svg').waitFor();await page.evaluate(()=>document.fonts.ready);await page.screenshot({path:`docs/screenshots/${info.project.name}-home.png`,fullPage:true,animations:'disabled'});
 await page.screenshot({path:`docs/screenshots/${info.project.name}-viewport.png`,animations:'disabled'});
 const nav=info.project.name==='mobile'?page.locator('.bottom-nav'):page.locator('.sidebar nav');
 await nav.getByRole('link',{name:'デッキ',exact:false}).click();await expect(page.locator('.deck-card')).toHaveCount(6);
 for(const id of ['water','old-water','slowking','lucario','rayquaza','dragapult']){await page.goto(`/decks/${id}`);await expect(page.getByRole('heading',{name:'60枚のデッキレシピ'})).toBeVisible();const total=await page.locator('.recipe-row b').evaluateAll(els=>els.filter(e=>e.textContent?.trim().startsWith('×')).reduce((n,e)=>n+Number(e.textContent?.replace('×','').trim()),0));expect(total).toBe(60);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);}
 await page.goto('/decks/lucario');await expect(page.locator('.heading')).toContainText('Ver2.2');await expect(page.locator('.notice')).toContainText('現行版の実戦成績：0勝 0敗');
 await expect(page.locator('.recipe-group').filter({hasText:'マキシマムベルト'})).not.toContainText('プライムキャッチャー');
 await expect(page.locator('.recipe-inventory .recipe-row').filter({hasText:'マキシマムベルト'})).toContainText('必要1 · 所持未確認 · 不足未確認');
 await expect(page.locator('.recipe-inventory .recipe-row').filter({hasText:'基本鋼'})).toContainText('必要6');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:`.wrangler/lucario-v22-${info.project.name}.png`,fullPage:true,animations:'disabled'});
 await page.goto('/decks/lucario/manage');await expect(page.getByRole('combobox',{name:'表示版',exact:true})).toContainText('2.2');
 await page.goto('/analysis');await page.getByRole('combobox',{name:'デッキ',exact:true}).selectOption('lucario');await page.getByRole('combobox',{name:'使用版',exact:true}).selectOption('lucario-v2.2');await expect(page.locator('main')).toContainText('0勝 0敗');
 await page.goto('/decks/water');await page.reload();await expect(page.getByRole('heading',{name:'メガスターミー＋イルカマン'})).toBeVisible();await page.screenshot({path:`docs/screenshots/${info.project.name}-recipe.png`,fullPage:true,animations:'disabled'});
 await nav.getByRole('link',{name:'対戦記録',exact:false}).click();await expect(page.locator('.match-row')).toHaveCount(5);await expect(page.locator('.history').filter({has:page.getByRole('heading',{name:'第35戦までの履歴集計'})})).toContainText('35戦＋個別5戦＝40戦');await page.goto('/guides');await expect(page.getByText(/第39戦（2026-12-19）に基づく考察/)).toBeVisible();await expect(page.getByText(/第40戦（2026-12-19）に基づく考察/)).toHaveCount(2);expect(errors).toEqual([]);
});
test.beforeAll(()=>mkdirSync('docs/screenshots',{recursive:true}));
