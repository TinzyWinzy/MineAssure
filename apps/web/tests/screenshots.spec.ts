/**
 * Captures the guidebook screenshots from the running local stack.
 *
 * Run alone against a freshly seeded demo database so the images show the
 * documented fixture and not records created by other end-to-end tests.
 * Output goes to docs/screenshots/.
 */
import { test, expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'

const OUTPUT = resolve(process.cwd(), '../../docs/screenshots')

async function login(page: Page, persona: string) {
  await page.goto('/')
  await page.getByLabel('Pilot account').fill(`${persona}@demo.local`)
  await page.getByLabel('Password', { exact: true }).fill('demo')
  await page.getByRole('button', { name: 'Sign in →' }).click()
  await expect(page.getByRole('button', { name: `Sign out ${persona}@demo.local` })).toBeVisible()
  // Explicitly select the documented pilot site so earlier tests that create
  // additional sites cannot change which site this screenshot run captures.
  await page.getByLabel('Mine site').selectOption({ label: 'Mopane Pilot Site' })
}

async function capture(page: Page, name: string, fullPage = true) {
  // Give a post-navigation fetch time to render. Screenshot capture, not a
  // correctness assertion, so a bounded settle is acceptable here.
  await page.waitForTimeout(1200)
  await page.screenshot({ path: resolve(OUTPUT, `${name}.png`), fullPage })
}

test.beforeAll(async () => {
  await mkdir(OUTPUT, { recursive: true })
})

test('capture the current interface', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/')
  await expect(page.getByLabel('Pilot account')).toBeVisible()
  await capture(page, 'login-desktop', false)

  await page.setViewportSize({ width: 390, height: 844 })
  await capture(page, 'login-mobile', false)
  await page.setViewportSize({ width: 1440, height: 900 })

  await login(page, 'admin')
  await capture(page, 'overview-desktop', false)

  await page.setViewportSize({ width: 390, height: 844 })
  await capture(page, 'overview-mobile', false)
  await page.setViewportSize({ width: 1440, height: 900 })

  for (const [link, name] of [
    ['Contractors', 'contractors-desktop'],
    ['Evidence', 'evidence-desktop'],
    ['Files', 'files-desktop'],
    ['Invoices', 'invoices-desktop'],
    ['Exceptions', 'exceptions-desktop'],
    ['Disputes', 'disputes-desktop'],
    ['Governance', 'governance-desktop'],
    ['Payment Assurance', 'payment-assurance-desktop'],
    ['Approvals', 'approvals-desktop'],
    ['Exports', 'exports-desktop'],
    ['Audit', 'audit-desktop'],
    ['Contracts', 'contracts-desktop'],
    ['Settings', 'settings-desktop'],
  ] as const) {
    await page.getByRole('link', { name: link, exact: true }).click()
    await page.waitForLoadState('networkidle')
    await capture(page, name)
  }

  await page.getByRole('link', { name: 'Invoices', exact: true }).click()
  await page.getByRole('button', { name: 'ACME-2026-041', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'ACME-2026-041', exact: true })).toBeVisible()
  await capture(page, 'invoice-desktop')

  await page.getByRole('button', { name: 'Sign out admin@demo.local' }).click()
  await login(page, 'finance')
  await page.getByRole('link', { name: 'Invoices', exact: true }).click()
  await page.getByRole('button', { name: 'ACME-2026-041', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'ACME-2026-041', exact: true })).toBeVisible()
  await capture(page, 'invoice-finance-desktop')
})
