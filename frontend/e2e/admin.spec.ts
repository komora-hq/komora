import { expect, test } from '@playwright/test'

/**
 * What the person who runs Komora sees. Uses Olena from the sample data, whom ./dev.sh adds and
 * makes an admin, so run it against ./dev.sh. Screenshots go to SCREENSHOTS, if it is set.
 */
const shots = process.env.SCREENSHOTS

test('an admin looks at the settings, sign-in and AI answers', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /Sign in with/ }).first().click() // The home page has two.
  await page.locator('#username').fill('olena@example.org')
  await page.locator('#password').fill('komora') // Public, see the README.
  await page.locator('[type=submit]').click()

  await page.getByRole('button', { name: 'Your account' }).click()
  await page.getByRole('menuitem', { name: 'Server settings' }).click()
  await expect(page.getByRole('heading', { name: 'Mail server' })).toBeVisible()
  await expect(page.getByRole('textbox', { name: /^Server/ })).toHaveValue('localhost')
  await page.getByRole('button', { name: 'Send a test email' }).click()
  await expect(page.getByRole('status')).toContainText('Sent to olena@example.org')
  if (shots) await page.screenshot({ path: `${shots}/admin-settings.png`, fullPage: true })

  await page.getByRole('link', { name: 'Sign-in' }).click()
  await expect(page.getByText('From .env', { exact: true })).toBeVisible()
  await page.getByLabel('Microsoft, for one organization').check()
  await expect(page.getByText(/callback\/microsoft$/)).toBeVisible()
  if (shots) await page.screenshot({ path: `${shots}/admin-sign-in.png`, fullPage: true })

  await page.getByRole('link', { name: 'AI answers' }).click()
  await expect(page.getByText(/answers?\./)).toBeVisible()
  if (shots) await page.screenshot({ path: `${shots}/admin-ai.png`, fullPage: true })
})
