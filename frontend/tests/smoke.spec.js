import {test,expect} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
test('login, accessibility, create and publish',async({page})=>{
  await page.goto('/');
  await expect(page.getByRole('heading',{name:'Publishing workspace'})).toBeVisible();
  const scan=await new AxeBuilder({page}).analyze();
  expect(scan.violations).toEqual([]);
  await page.getByLabel('Password').fill('local-demo-password');
  await page.getByRole('button',{name:'Sign in'}).click();
  await page.getByRole('button',{name:'Open page builder'}).click();
  await page.getByLabel('Page title').fill(`E2E article ${Date.now()}`);
  await page.getByLabel('HTML content').fill('<p>Test content.</p>');
  await page.getByRole('button',{name:'Save draft'}).click();
  await expect(page.getByText('Page saved and sanitized.')).toBeVisible();
  await page.getByRole('button',{name:'Submit for review'}).click();
  await page.getByRole('button',{name:'Approve',exact:true}).click();
  await page.getByRole('button',{name:'Publish',exact:true}).click();
  await expect(page.getByRole('link',{name:'Open published page'})).toBeVisible();
});
