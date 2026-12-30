import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import { addressOf, createAccount } from './accounts.ts'

/**
 * What a site open to the public must tell people, and their right to their data.
 * The operator's name comes from dev.env. It adds and deletes an account, as ./dev.sh allows.
 */
const OPERATOR = process.env.KOMORA_OPERATOR ?? 'Example Housing Association'

test('everyone finds the privacy policy and the terms of use', async ({ page }) => {
  await page.goto('/')
  const footer = page.getByRole('contentinfo')
  await expect(footer).toContainText(OPERATOR)

  await footer.getByRole('link', { name: 'Privacy policy' }).click()
  await expect(page.getByRole('heading', { name: 'Privacy policy', level: 1 })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Your rights' })).toBeVisible()
  await expect(page.getByRole('main')).toContainText(`${OPERATOR} runs this site`)

  await footer.getByRole('link', { name: 'Terms of use' }).click()
  await expect(page.getByRole('heading', { name: 'Terms of use', level: 1 })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Lending and borrowing' })).toBeVisible()

  // Signing in is agreeing to them, so the sign-in buttons say so.
  await page.goto('/communities')
  await expect(page.getByText('By signing in, you accept the terms of use.')).toBeVisible()
})

test('people download their data, and delete their account', async ({ page }) => {
  test.setTimeout(240_000) // Waits for Keycloak's email.
  await page.goto('/')
  await createAccount(page, 'Dana', 'Create an account')
  await expect(page.getByRole('heading', { name: 'Your communities' })).toBeVisible()

  await page.goto('/settings')
  const downloading = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Download my data' }).click()
  const download = await downloading
  expect(download.suggestedFilename()).toBe('komora-data.json')
  const data = JSON.parse(await readFile((await download.path())!, 'utf8'))
  expect(data.account).toMatchObject({ name: 'Dana Koval', email: addressOf('Dana') })

  await expect(page.getByText('You signed in with Keycloak.')).toBeVisible()
  await page.getByRole('button', { name: 'Delete my account' }).click()
  await page.getByRole('button', { name: 'Delete for good' }).click()
  // Keycloak signs her out too, and sends her to the home page.
  await expect(page.getByRole('link', { name: /Sign in with/ }).first()).toBeVisible()
  await page.goto('/communities')
  await expect(page.getByRole('link', { name: /Sign in with/ })).toBeVisible()
})
