import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const PAGES = [
  'index.html',
  'compare.html',
  'shortlist.html',
  'homefinder.html',
  'ethnicity.html',
  'dossier.html',
];

test('all UK Property Suite pages load shared shell without legacy inline navs', () => {
  for (const page of PAGES) {
    const html = readFileSync(new URL(`../${page}`, import.meta.url), 'utf8');
    assert.match(html, /suite-shell\.css/, `${page} must include suite-shell.css`);
    assert.match(html, /suite-shell\.js/, `${page} must include suite-shell.js`);
    assert.match(html, /name="color-scheme"/, `${page} must declare color-scheme meta`);
    assert.doesNotMatch(
      html,
      /<nav aria-label="UK Property Suite" style=/,
      `${page} must not keep legacy inline suite nav`
    );
  }
});

test('buyer dossier has zero external CDNs', () => {
  const html = readFileSync(new URL('../dossier.html', import.meta.url), 'utf8');
  assert.doesNotMatch(html, /cdn\.jsdelivr\.net|fonts\.googleapis\.com|cdnjs\.cloudflare\.com|unpkg\.com/);
  assert.match(html, /Print \/ Save as PDF/);
});
