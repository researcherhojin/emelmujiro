import { test, expect } from '@playwright/test';

test.describe('Contact Page (Google Form)', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/contact');
  });

  test('displays contact page heading', async ({ page }) => {
    const heading = page.getByRole('heading', { level: 1 });
    await expect(heading).toBeVisible();
  });

  test('displays Google Form iframe', async ({ page }) => {
    const iframe = page.locator('iframe[src*="docs.google.com/forms"]');
    await expect(iframe).toBeVisible();
  });

  test('has open in new tab link', async ({ page }) => {
    const link = page.locator('a[href*="docs.google.com/forms"]');
    await expect(link).toBeVisible();
    await expect(link).toHaveAttribute('target', '_blank');
  });

  test('keeps the selected service in both email links after a reload', async ({ page }) => {
    await page.goto('/contact?service=llm-genai');
    await page.reload();
    const main = page.getByRole('main');
    const email = main.getByRole('link', { name: '이메일로 문의하기' });
    const sidebar = main.getByRole('link', { name: /contact@emelmujiro\.com/ });
    const subject = encodeURIComponent('AI Agent 개발');
    await expect(email).toHaveAttribute('href', `mailto:contact@emelmujiro.com?subject=${subject}`);
    await expect(sidebar).toHaveAttribute(
      'href',
      `mailto:contact@emelmujiro.com?subject=${subject}`
    );
  });

  test('displays contact info sidebar', async ({ page }) => {
    const email = page.getByRole('main').getByRole('link', { name: /contact@emelmujiro\.com/ });
    await expect(email).toBeVisible();
    await expect(email).toHaveAttribute('href', 'mailto:contact@emelmujiro.com');
  });
});
