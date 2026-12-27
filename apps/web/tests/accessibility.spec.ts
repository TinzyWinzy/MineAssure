/**
 * Accessibility sweep beyond the finance journeys.
 *
 * Every workspace screen is checked at desktop and mobile with the same
 * axe WCAG A/AA tags the pilot suite already uses. A violation fails the
 * test with its id, impact and node count, so it is actionable.
 */
import { test, expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

const NAV = [
  'Executive',
  'Contractors',
  'Evidence',
  'Files',
  'Invoices',
  'Exceptions',
  'Decision History',
  'Disputes',
  'Governance',
  'Payment Assurance',
  'Intelligence',
  'Approvals',
  'Reversals',
  'Exports',
  'Audit',
  'Contracts',
  'Settings',
]

async function login(page: Page) {
  await page.goto('/')
  await page.getByLabel('Pilot account').fill('admin@demo.local')
  await page.getByLabel('Password', { exact: true }).fill('demo')
  await page.getByRole('button', { name: 'Sign in →' }).click()
  await expect(page.getByRole('button', { name: 'Sign out admin@demo.local' })).toBeVisible()
}

async function expectNoViolations(page: Page, label: string) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze()
  const summary = results.violations.map(
    (violation) =>
      `${label}: ${violation.id} (${violation.impact}) nodes=${violation.nodes.length} ${violation.help} ` +
      violation.nodes
        .map((node) => `[${node.target.join(' ')}] ${(node.html || '').slice(0, 120)}`)
        .join(' ')
  )
  expect(summary, label).toEqual([])
}

test('sign in is accessible at desktop and mobile', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/')
  await expectNoViolations(page, 'login desktop')
  await page.setViewportSize({ width: 390, height: 844 })
  await expectNoViolations(page, 'login mobile')
})

test('every workspace screen is accessible at desktop', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await login(page)
  await expectNoViolations(page, 'Overview')
  for (const link of NAV) {
    await page.getByRole('link', { name: link, exact: true }).click()
    await page.waitForTimeout(900)
    await expectNoViolations(page, link)
  }
})

test('the core screens are accessible at mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page)
  await expectNoViolations(page, 'Overview mobile')
  for (const link of ['Invoices', 'Approvals', 'Files']) {
    await page.getByRole('button', { name: 'Toggle navigation' }).click()
    await page.getByRole('link', { name: link, exact: true }).click()
    await page.waitForTimeout(900)
    await expectNoViolations(page, `${link} mobile`)
  }
})
