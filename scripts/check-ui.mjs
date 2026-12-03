// Browser smoke checks against a running dev/preview server. No files or published data are edited.
// npm run test:ui -- http://localhost:5173
// Set PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH to use an existing system Chromium.
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { checkCompare } from './check-compare.mjs';

const origin = process.argv[2] ?? 'http://localhost:5173';
const base = `${origin.replace(/\/$/, '')}/crucible-dashboard`;
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || undefined,
});
const errors = [];
const externalRequests = new Set();
const page = await browser.newPage({ reducedMotion: 'reduce' });
page.setDefaultTimeout(15000);
page.on('pageerror', (error) => errors.push(error.message));
page.on('request', (request) => {
  const url = new URL(request.url());
  if (/^https?:$/.test(url.protocol) && url.origin !== new URL(origin).origin)
    externalRequests.add(url.origin);
});
const outcome = () => page.getByRole('combobox', { name: /^Outcome/ });
const state = () => page.getByRole('combobox', { name: /^State in/ });
const sort = () => page.getByRole('combobox', { name: /^Sort by/ });
const suite = () => page.getByRole('combobox', { name: /^Suite/ });

async function settled() {
  await page.waitForLoadState('networkidle');
  await page.waitForFunction(() => !document.querySelector('[aria-busy="true"]'));
}
async function followLink(link) {
  if (
    !(await link.isVisible()) &&
    (await page.getByRole('button', { name: 'Open menu', exact: true }).isVisible())
  )
    await page.getByRole('button', { name: 'Open menu', exact: true }).click();
  const href = await link.getAttribute('href');
  assert.ok(href, 'Navigation needs a link destination');
  const destination = new URL(href, page.url());
  // A cached page can still be idle before SvelteKit starts client navigation.
  // Wait for the destination first, then inspect its UI.
  await Promise.all([page.waitForURL((url) => url.pathname === destination.pathname), link.click()]);
  await settled();
}
async function noOverflow() {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
}
async function activeTabVisible() {
  const menu = page.getByRole('button', { name: 'Open menu', exact: true });
  const mobile = await menu.isVisible();
  if (mobile) await menu.click();
  assert.equal(
    await page.locator('nav.tabs [aria-current="page"]').evaluate((tab) => {
      const a = tab.getBoundingClientRect();
      const b = tab.parentElement.getBoundingClientRect();
      return a.left >= b.left - 1 && a.right <= b.right + 1;
    }),
    true,
    'The active nav tab must be visible',
  );
  if (mobile) await page.getByRole('button', { name: 'Close menu', exact: true }).click();
}

async function panelInfo(width) {
  await page.goto(base + '/');
  await settled();

  const panel = page.getByRole('region', { name: 'Leaderboard controls' });
  const info = panel.getByRole('button', { name: 'Learn more about how Crucible runs tasks' });
  const dialog = page.getByRole('dialog', { name: 'How Crucible runs tasks' });
  if (width < 640) {
    const trigger = await info.boundingBox();
    const section = await panel.getByRole('radiogroup', { name: 'Section' }).boundingBox();
    const filters = await panel.getByRole('button', { name: /^Filters/ }).boundingBox();
    assert.ok(trigger.y < section.y, 'The info button belongs at the top of the mobile panel');
    assert.ok(trigger.x >= section.x + section.width, 'The info button must clear the section picker');
    assert.ok(Math.abs(trigger.x + trigger.width - filters.x - filters.width) < 1);
  }

  for (const close of [
    () => dialog.getByRole('button', { name: 'Close', exact: true }).click(),
    () => dialog.getByRole('button', { name: 'Close (Esc)', exact: true }).click(),
    () => page.keyboard.press('Escape'),
    () => page.mouse.click(4, 4),
  ]) {
    await info.click();
    await dialog.waitFor();
    assert.equal(await page.locator('html').evaluate((el) => getComputedStyle(el).overflowY), 'hidden');
    await close();
    await dialog.waitFor({ state: 'hidden' });
    assert.equal(await page.locator('html').evaluate((el) => getComputedStyle(el).overflowY), 'visible');
    assert.equal(await info.evaluate((el) => el === document.activeElement), true);
  }

  const beforeScroll = await page.evaluate(() => scrollY);
  await page.mouse.move(4, 4);
  await page.mouse.wheel(0, 300);
  await page.waitForFunction((before) => scrollY > before, beforeScroll);
}

async function themeControls(width) {
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.goto(base + '/');
  await page.evaluate(() => localStorage.removeItem('crucible-theme'));
  await page.reload();
  await settled();
  await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark');
  await page.emulateMedia({ colorScheme: 'light' });
  await page.waitForFunction(() => document.documentElement.dataset.theme === 'light');
  const mobile = width < 1101;
  const open = () => page.getByRole('button', { name: 'Open menu', exact: true });
  const toggle = () => page.getByRole('button', { name: /^Switch to (light|dark) mode$/ });
  const assertPinned = async () => {
    const viewport = page.viewportSize();
    const { x, y, width, height } = await toggle().boundingBox();
    const menu = await page.getByRole('button', { name: /^(Open|Close) menu$/ }).boundingBox();
    if (viewport.width >= 768) {
      assert.equal(y, 16);
      assert.equal(menu.y, y);
    } else {
      assert.equal(viewport.height - y - height, 16);
      assert.equal(menu.y + menu.height, y + height);
    }
    assert.equal(viewport.width - menu.x - menu.width, 16);
    assert.equal(menu.x - x - width, 8);
  };
  if (mobile) {
    assert.equal(await toggle().isVisible(), true);
    assert.equal(await page.locator('#header-menu button').count(), 0);
    await assertPinned();
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    assert.ok(await page.evaluate(() => window.scrollY > 0));
    await assertPinned();
  }
  assert.equal(await toggle().getAttribute('title'), 'Switch to dark mode');
  await toggle().click();
  assert.equal(await toggle().getAttribute('aria-label'), 'Switch to light mode');
  assert.equal(
    await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()),
    '#16141b',
  );
  await page.reload();
  await settled();
  assert.equal(await toggle().getAttribute('aria-label'), 'Switch to light mode');
  // Keyboard activation has the same single-click behavior.
  await toggle().focus();
  await page.keyboard.press('Enter');
  assert.equal(await toggle().getAttribute('aria-label'), 'Switch to dark mode');
  await page.emulateMedia({ colorScheme: 'dark' });
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'light');
  await page.reload();
  await settled();
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'light');
  if (mobile) {
    await open().click();
    await assertPinned();
    const overlay = await page.locator('header').boundingBox();
    assert.equal(overlay.y, 0);
    assert.equal(overlay.height, 900);
    assert.equal(await page.locator('main').getAttribute('inert'), '');
    const targets = await page
      .locator('header nav a')
      .evaluateAll((es) =>
        es.map((e) => ({ height: e.getBoundingClientRect().height, right: e.getBoundingClientRect().right })),
      );
    assert.ok(targets.every((t) => t.height >= 56));
    assert.ok(Math.max(...targets.map((t) => t.right)) - Math.min(...targets.map((t) => t.right)) < 1);
    await toggle().focus();
    await page.keyboard.press('Tab');
    const close = page.getByRole('button', { name: 'Close menu', exact: true });
    assert.equal(await close.evaluate((e) => e === document.activeElement), true);
    await page.keyboard.press('Escape');
    assert.equal(await open().getAttribute('aria-expanded'), 'false');
    assert.equal(await open().evaluate((e) => e === document.activeElement), true);
    await open().click();
    await followLink(page.getByRole('link', { name: 'Tasks', exact: true }));
    assert.equal(await open().getAttribute('aria-expanded'), 'false');
  } else {
    const centers = await page.locator('header .brand, header nav a').evaluateAll((es) =>
      es.map((e) => {
        const range = document.createRange();
        range.selectNodeContents(e);
        const box = range.getBoundingClientRect();
        return box.y + box.height / 2;
      }),
    );
    assert.ok(Math.max(...centers) - Math.min(...centers) < 3, 'Header text is vertically centered');
    const underline = await page
      .locator('nav [aria-current="page"]')
      .evaluate((e) => getComputedStyle(e, '::after').height);
    assert.equal(underline, '2px');
  }
  await noOverflow();
  if (mobile) {
    await page.setViewportSize({ width, height: 400 });
    await open().click();
    await page.getByRole('link', { name: 'About', exact: true }).scrollIntoViewIfNeeded();
    assert.ok(await page.locator('header').evaluate((e) => e.scrollTop > 0));
    await assertPinned();
    await page.keyboard.press('Escape');
    assert.notEqual(await page.evaluate(() => document.body.style.overflow), 'hidden');
    await page.setViewportSize({ width, height: 900 });
  }
}

async function leaderboardControls(width) {
  const chart = page.getByRole('group', { name: /scores, highest first/ });
  const bars = chart.getByRole('link', { name: /^(Filter results by|Open model page for)/ });
  const names = chart.getByRole('link', { name: /^Model page for/ });
  const scroller = page.getByRole('region', { name: 'Leaderboard chart, scroll horizontally' });
  const overflows = await scroller.evaluate((el) => el.scrollWidth > el.clientWidth);
  const model = overflows ? bars.last() : bars.first();
  if (overflows) {
    await model.focus();
    assert.ok(await scroller.evaluate((el) => el.scrollLeft > 0));
    await noOverflow();
  }
  assert.equal(await page.getByRole('navigation', { name: /pagination/ }).count(), 0);

  const leaderboard =
    width < 640
      ? page.getByRole('list', { name: /^Leaderboard,/ }).locator(':scope > li')
      : page.getByRole('table', { name: /^Leaderboard,/ }).locator('tbody tr');
  const results = [leaderboard];
  if (width >= 640) {
    results.push(
      page.getByRole('table', { name: /^Score of each model/ }).locator('tbody tr'),
      page.getByRole('table', { name: /^Mean score per area/ }).locator('tbody tr'),
    );
  }
  const counts = await Promise.all(results.map((result) => result.count()));
  const barCount = await bars.count();
  const initialUrl = page.url();
  const destination = new URL(await model.getAttribute('href'), initialUrl);
  const activate = () => (width < 640 ? model.locator('.hit').click() : model.press('Enter'));

  await activate();
  assert.equal(page.url(), initialUrl);
  await model.getByText('Open', { exact: true }).waitFor();
  await page.getByRole('status').filter({ hasText: 'Select the same bar again' }).waitFor();
  assert.equal(await bars.count(), barCount);
  for (const [i, result] of results.entries()) {
    const count = await result.count();
    assert.ok(count > 0 && count < counts[i], 'Results below should follow the selected bar');
  }

  await page.getByRole('button', { name: 'Show all models' }).click();
  assert.deepEqual(await Promise.all(results.map((result) => result.count())), counts);
  await activate();
  await model.getByText('Open', { exact: true }).waitFor();
  await Promise.all([page.waitForURL((url) => url.pathname === destination.pathname), activate()]);

  await page.goto(base + '/');
  await settled();
  const name = overflows ? names.last() : names.first();
  assert.equal(new URL(await name.getAttribute('href'), page.url()).pathname, destination.pathname);
  await Promise.all([page.waitForURL((url) => url.pathname === destination.pathname), name.click()]);

  await page.goto(base + '/');
  await settled();
  const panel = page.getByRole('region', { name: 'Leaderboard controls' });
  if (width < 640) await panel.getByRole('button', { name: /^Filters/ }).click();
  const modelFilters = panel.getByRole('group', { name: 'Models', exact: true });
  await modelFilters.getByRole('button', { name: /^Local \(/ }).click();
  await settled();
  assert.ok((await bars.count()) < barCount);
  for (const [i, result] of results.entries()) {
    assert.ok((await result.count()) < counts[i], 'Each result should follow the Local filter');
  }
  await panel.getByRole('button', { name: 'Reset filters' }).click();
  assert.equal(await bars.count(), barCount);
  assert.deepEqual(await Promise.all(results.map((result) => result.count())), counts);
}

async function json(path) {
  const response = await page.request.get(`${base}/data/${path}`);
  assert.equal(response.ok(), true, path);
  return response.json();
}
// Find a real repeated run with output so this check survives changing data and UUIDs.
const meta = await json('meta.json');
const months = await json('recent/index.json');
let repeat;
findRepeat: for (const month of months.months) {
  const recent = await json(`recent/${month.id}.json`);
  for (const item of recent.runs) {
    const run = await json(`runs/${item.run_uuid}.json`);
    if (!run.output) continue;
    for (const sibling of run.suites?.[meta.current_suite]?.siblings ?? []) {
      if (sibling.run_uuid === run.run_uuid) continue;
      const other = await json(`runs/${sibling.run_uuid}.json`);
      if (other.output) {
        repeat = { run, other };
        break findRepeat;
      }
    }
  }
}
assert.ok(repeat, 'The smoke data needs a repeated run with model outputs');

try {
  await page.setViewportSize({ width: 768, height: 900 });
  await themeControls(768);
  for (const width of [1400, 375]) {
    await page.setViewportSize({ width, height: 900 });
    await themeControls(width);
    await panelInfo(width);
    for (const route of ['/', '/task/', '/model/', '/compare/', '/todo/', '/runs/', '/about/']) {
      await page.goto(base + route);
      await settled();
      await page.locator('main h1').waitFor();
      assert.equal(await page.locator('main h1').count(), 1, `${width}px ${route}`);
      await noOverflow();
      await activeTabVisible();
      if (route === '/') await leaderboardControls(width);
    }

    // One selected radio is a tab stop; arrows move focus and update the section and URL.
    await page.goto(base + '/task/');
    await settled();
    const selected = page.getByRole('radio', { checked: true });
    await selected.focus();
    await page.keyboard.press('ArrowRight');
    await page.waitForFunction(() => new URL(location.href).searchParams.get('mode') === 'chat');
    assert.equal(
      await page.getByRole('radio', { checked: true }).evaluate((e) => e === document.activeElement),
      true,
    );
    await followLink(page.locator('main a[href*="/task/"]').first());
    assert.equal(await page.getByRole('heading', { name: 'Task not found', exact: true }).count(), 0);
    await noOverflow();

    // Shared filters survive reload, control-panel changes, and a run-page round trip.
    await page.goto(base + '/runs/?outcome=failed&state=invalid&sort=oldest');
    await settled();
    assert.equal(await outcome().inputValue(), 'error');
    assert.equal(await state().inputValue(), 'invalid');
    assert.equal(await sort().inputValue(), 'oldest');
    await state().selectOption('all');
    await outcome().selectOption('timeout');
    assert.equal(new URL(page.url()).searchParams.get('outcome'), 'timeout');
    await page.reload();
    await settled();
    assert.equal(await outcome().inputValue(), 'timeout');
    const suites = await suite()
      .locator('option')
      .evaluateAll((options) => options.map((o) => o.value));
    if (suites.length > 1) {
      await suite().selectOption(suites[1]);
      await settled();
      assert.equal(await outcome().inputValue(), 'timeout');
      assert.equal(new URL(page.url()).searchParams.get('sort'), 'oldest');
    }
    const run = page.locator('main a[href*="/run/"]').first();
    await followLink(run);
    await noOverflow();
    await followLink(page.getByRole('link', { name: '← Back', exact: true }));
    assert.equal(await outcome().inputValue(), 'timeout');
    assert.equal(await sort().inputValue(), 'oldest');

    // Switching repeats must display the new run's output, never the previously opened text.
    await page.goto(`${base}/run/${repeat.run.run_uuid}/`);
    await settled();
    const output = () => page.locator('details.output');
    await output().locator('summary').click();
    await output().locator('pre').waitFor();
    const firstOutput = await page.request.get(`${base}/data/${repeat.run.output}`).then((r) => r.text());
    assert.equal(await output().locator('pre').textContent(), firstOutput || '(empty)');
    const related = page.getByRole('region', { name: 'Related runs' });
    const sameSetup = related.getByRole('checkbox', { name: 'Same setup only' });
    if (await sameSetup.isVisible()) await sameSetup.check();
    assert.ok((await related.getByRole('listitem').count()) <= 5, 'The related-run preview stays bounded');
    await followLink(
      related.getByRole('link', { name: `Run ${repeat.other.run_uuid.slice(0, 8)}`, exact: true }),
    );
    assert.equal(await output().getAttribute('open'), null);
    await output().locator('summary').click();
    await output().locator('pre').waitFor();
    const secondOutput = await page.request.get(`${base}/data/${repeat.other.output}`).then((r) => r.text());
    assert.equal(await output().locator('pre').textContent(), secondOutput || '(empty)');

    // A real two-sided comparison exercises summary, charts and reliability after extraction.
    // Mark each fetched run's checks in this browser only, so swapping columns can detect stale results.
    await page.route('**/data/runs/*.json', async (route) => {
      const response = await route.fetch();
      const run = await response.json();
      for (const score of run.scores ?? []) {
        score.items = [{ label: `Checks for ${run.run_uuid}`, passed: true }];
      }
      await route.fulfill({ response, json: run });
    });
    await page.goto(base + '/compare/?mode=chat');
    await settled();
    for (let n = 0; n < 2; n++) {
      const pick = page.getByLabel('Add a setup');
      const options = await pick
        .locator('option')
        .evaluateAll((os) => os.filter((o) => o.value).map((o) => ({ value: o.value, text: o.textContent })));
      const choice = options.find((o) => /deepseek-v4.1-flash|qwen3.8-27b/.test(o.text)) ?? options[0];
      assert.ok(choice, 'A comparison setup must be available');
      await pick.selectOption(choice.value);
      await page.waitForFunction(
        (count) => new URL(location.href).searchParams.get('s')?.split(',').length === count,
        n + 1,
      );
      await settled();
    }
    await page.getByRole('heading', { name: 'Summary', exact: true }).waitFor();
    await page.getByRole('heading', { name: 'Reliability', exact: true }).waitFor();
    await page.getByRole('button', { name: 'Show checks', exact: true }).first().click();
    await page
      .locator('tr.detail, div.panel')
      .getByRole('link', { name: /^Run [0-9a-f]{8}$/ })
      .first()
      .waitFor();
    // Keep an expanded task while the first comparison side is replaced. Checks must follow the UUIDs.
    const extra = await page
      .getByLabel('Add a setup')
      .locator('option')
      .evaluateAll((os) => os.find((o) => o.value && /claude-sonnet/.test(o.textContent))?.value);
    assert.ok(extra, 'A third scored setup must be available');
    await page.getByLabel('Add a setup').selectOption(extra);
    await page.waitForFunction(() => new URL(location.href).searchParams.get('s')?.split(',').length === 3);
    await settled();
    await page
      .getByRole('button', { name: /^Remove .* from the comparison$/ })
      .first()
      .click();
    await page.waitForFunction(() => new URL(location.href).searchParams.get('s')?.split(',').length === 2);
    await settled();
    const checkLinks = page.locator('tr.detail, div.panel').getByRole('link', { name: /^Run [0-9a-f]{8}$/ });
    await checkLinks.nth(1).waitFor();
    assert.equal(await checkLinks.count(), 2, 'The expanded task stays open with the new sides');
    const selectedIds = new URL(page.url()).searchParams.get('s').split(',');
    for (const link of await checkLinks.all()) {
      const href = await link.getAttribute('href');
      const uuid = new URL(href, base).pathname.split('/').filter(Boolean).at(-1);
      const run = await json(`runs/${uuid}.json`);
      assert.ok(selectedIds.includes(run.setup), 'An expanded check must belong to a selected setup');
      const column = link.locator('..').locator('..');
      assert.ok(
        (await column.innerText()).includes(`Checks for ${uuid}`),
        'Checks must match the linked run',
      );
    }
    await page.unroute('**/data/runs/*.json');
    await noOverflow();
    await followLink(page.getByRole('link', { name: 'Models', exact: true }));
    await activeTabVisible();
    await followLink(page.locator('main a[href*="/model/"]').first());
    // Maker -> model detail.
    const model = page.locator('main a[href*="/model/"]').filter({ hasText: /./ });
    const detail = await model.evaluateAll((links) =>
      links
        .map((a) => a.getAttribute('href'))
        .find((h) => h.split('?')[0].split('/').filter(Boolean).length === 4),
    );
    assert.ok(detail, 'A maker must link to a model detail page');
    await page.goto(new URL(detail, base).href);
    await settled();
    assert.equal(
      await page.getByRole('heading', { name: 'Models', level: 1, exact: true }).count(),
      0,
      'A known model URL must open its details',
    );
    await noOverflow();
    await page.emulateMedia({ colorScheme: 'dark' });
    await noOverflow();
    await page.emulateMedia({ colorScheme: 'light' });
    console.log(`Passed page and navigation flows at ${width}px`);
  }

  // Changing back to the current suite while an older suite is loading must cancel the old choice.
  await page.goto(base + '/');
  await settled();
  const currentSuite = await suite().inputValue();
  const oldSuite = await suite()
    .locator('option')
    .evaluateAll((os) => os.map((o) => o.value))
    .then((ids) => ids.find((id) => id !== currentSuite));
  if (oldSuite) {
    await page.route(`**/data/${oldSuite}/index.json`, async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 500));
      await route.continue();
    });
    await suite().selectOption(oldSuite);
    await suite().selectOption(currentSuite);
    await settled();
    assert.equal(await suite().inputValue(), currentSuite);
    assert.equal(new URL(page.url()).searchParams.has('suite'), false);
  }
  assert.deepEqual([...externalRequests], [], 'Dashboard flows must not request third-party resources');
  assert.deepEqual(errors, [], 'No browser runtime errors');
  console.log('Passed suite race check; no browser runtime errors');
} finally {
  await browser.close();
}

await checkCompare(origin);
