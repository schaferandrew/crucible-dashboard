import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const origin = process.argv[2] ?? 'http://localhost:4173';
const form = 'https://github.com/schaferandrew/crucible-dashboard/issues/new?template=submit-results.yml';
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || undefined,
});

try {
  for (const width of [1400, 375]) {
    const page = await browser.newPage({ viewport: { width, height: 900 }, colorScheme: 'light' });
    await page.route(form, (route) => route.fulfill({ body: 'GitHub issue form' }));
    await page.goto(new URL('/crucible-dashboard/about/', origin).href);
    const submit = page.getByRole('link', { name: 'Submit results on GitHub' });
    await submit.scrollIntoViewIfNeeded();
    assert.equal(await submit.getAttribute('href'), form);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: `test-results/community-submission/${width}.png` });
    await Promise.all([page.waitForURL(form), submit.click()]);
    await page.close();
  }
  console.log('Passed desktop and mobile navigation from About to the GitHub issue form');
} finally {
  await browser.close();
}
