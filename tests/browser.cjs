/** Optional release check. Run with Node, Playwright and a local Chromium. */
const assert = require('node:assert/strict');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

const input = path.resolve(process.argv[2] || 'examples/stone-bell.html');
const shots = process.env.VOCUT_SHOTS;

async function check(browser, width, height) {
  const page = await browser.newPage({
    viewport: { width, height }, offline: true, reducedMotion: 'reduce',
  });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', e => { if (e.type() === 'error') errors.push(e.text()); });
  page.on('request', r => { if (/^https?:/.test(r.url())) errors.push(r.url()); });
  await page.goto(pathToFileURL(input).href);
  const count = await page.locator('.beat').count();
  assert.ok(count > 0);
  assert.equal(await page.locator('dialog a').count(), count + 1);
  const go = async i => {
    const id = i === 0 ? 'cover' : 'scene-' + i;
    await page.waitForSelector('#' + id + '.active');
    const dims = await page.evaluate(() => ({
      width: document.documentElement.scrollWidth,
      images: [...document.images].every(img => img.complete && img.naturalWidth > 0),
      visible: document.querySelectorAll('section.active').length,
      top: document.querySelector('section.active').getBoundingClientRect().top,
      bar: document.querySelector('header').offsetHeight,
    }));
    assert.equal(dims.width, width, 'horizontal overflow in ' + id);
    assert.equal(dims.images, true, 'broken embedded image');
    assert.equal(dims.visible, 1);
    assert.ok(Math.abs(dims.top - dims.bar) <= 1, 'header obscures ' + id);
    // A page may scroll vertically. Its text must remain accessible and the
    // layout must not implicitly create extra columns on narrow screens.
    const problems = await page.locator('section.active').evaluate(section => {
      const issues = [];
      const scene = section.querySelector('.scene');
      const bounds = section.getBoundingClientRect();
      if (document.body.classList.contains('show')) {
        for (const button of document.querySelectorAll('.controls button:enabled')) {
          const r = button.getBoundingClientRect();
          if (!button.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)))
            issues.push('obscured ' + button.id);
        }
      }
      if (!scene) return issues;
      const boxes = [...scene.children].map(el => el.getBoundingClientRect());
      for (const [i, a] of boxes.entries()) {
        for (const b of boxes.slice(i + 1)) {
          if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 &&
              Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) issues.push('overlap');
        }
      }
      if (innerWidth <= 640 && scene.classList.contains('question') &&
          scene.querySelector('.copy')?.getBoundingClientRect().top <
          scene.querySelector('h2').getBoundingClientRect().bottom) issues.push('misplaced question');
      for (const el of scene.querySelectorAll('h2, p, dt, dd, li, blockquote, figcaption, .num')) {
        const r = el.getBoundingClientRect();
        if (r.left < -1 || r.right > innerWidth + 1 ||
            r.top < bounds.top - 1 || r.bottom > bounds.bottom + 1) issues.push(el.tagName);
        if (el.clientWidth && el.scrollWidth > el.clientWidth + 1) issues.push('wide ' + el.tagName);
      }
      if (document.body.classList.contains('show') &&
          bounds.bottom > document.documentElement.scrollHeight - document.querySelector('.controls').offsetHeight + 1)
        issues.push('behind controls');
      return issues;
    });
    assert.deepEqual(problems, [], width + 'px / ' + id + ' ' + problems.join(', '));
  };
  const capture = async name => {
    if (shots) await page.screenshot({ path: path.join(shots, width + '-' + name + '.png') });
  };
  await go(0);
  await capture('cover');
  assert.equal(await page.locator('#motion').isDisabled(), true);
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  const motion = page.locator('#motion');
  await motion.click();
  assert.equal(await motion.getAttribute('aria-pressed'), 'false');
  await motion.click();
  assert.equal(await motion.getAttribute('aria-pressed'), 'true');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.locator('.start').click();
  await go(1);
  for (let i = 1; i <= count; i++) {
    await page.locator('#scene-' + i).evaluate(el => el.scrollIntoView());
    await go(i);
    await capture(i);
  }
  const image = page.locator('.enlarge').first();
  if (await image.count()) {
    await image.click();
    await page.waitForSelector('.viewer[open]');
    await page.locator('#zoom').click();
    assert.equal(await page.locator('.canvas.full img').evaluate(el => el.width === el.naturalWidth), true);
    await capture('actual');
    await page.keyboard.press('Escape');
    await page.waitForSelector('.viewer', { state: 'hidden' });
  }
  await page.locator('#contents').click();
  await page.locator('dialog a').nth(1).click();
  await go(1);
  await page.locator('#present').click();
  await go(1);
  assert.equal(await page.locator('main section:visible').count(), 1);
  for (let i = 2; i <= count; i++) {
    await page.keyboard.press('ArrowRight');
    await go(i);
  }
  await capture('show');
  assert.equal(await page.locator('#next').isDisabled(), true);
  await page.locator('#prev').click();
  await go(count - 1);
  await page.keyboard.press('Home');
  await go(0);
  await page.locator('#next').click();
  await go(1);
  await page.keyboard.press('Escape');
  await go(1);
  assert.equal(await page.locator('main section:visible').count(), count + 1);
  assert.deepEqual(errors, []);
  await page.close();
  console.log(width + ' × ' + height + ' · ' + count + ' scenes · offline OK');
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.VOCUT_CHROME });
  try {
    for (const [w, h] of [[1280, 800], [390, 844], [320, 568], [844, 390]]) {
      await check(browser, w, h);
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
