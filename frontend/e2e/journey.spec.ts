import { type Browser, expect, type Page, test } from '@playwright/test'

/**
 * The first things two neighbours do, from signing up in Keycloak to sharing a community.
 * It creates accounts, so run it against a Komora that you can throw away, such as ./dev.sh.
 */
const run = Date.now()

async function visitor(browser: Browser, options = {}): Promise<Page> {
  return (await browser.newContext(options)).newPage()
}

async function register(page: Page, firstName: string) {
  await page.getByRole('link', { name: /Keycloak/ }).click()
  await page.locator('a[href*="registration"]').click()
  await page.locator('#email').fill(`${firstName.toLowerCase()}-${run}@example.org`)
  await page.locator('#password').fill('correct horse battery')
  await page.locator('#password-confirm').fill('correct horse battery')
  await page.locator('#firstName').fill(firstName)
  await page.locator('#lastName').fill('Koval')
  await page.locator('[type=submit]').click()
}

test('two neighbours meet in a community', async ({ browser }) => {
  const olena = await visitor(browser, { permissions: ['clipboard-read', 'clipboard-write'] })
  let invite = ''

  await test.step('Olena signs up and starts a community', async () => {
    await olena.goto('/')
    await register(olena, 'Olena')
    await expect(olena.getByRole('heading', { name: 'Your communities' })).toBeVisible()
    await olena.getByLabel('Name').fill(`Building ${run}`)
    await olena.getByRole('button', { name: 'Create community' }).click()
    await expect(olena).toHaveURL(new RegExp(`/c/building-${run}$`))
    await expect(olena.getByText('Olena Koval (you)')).toBeVisible()
  })

  await test.step('She creates an invite link and copies it', async () => {
    await olena.getByRole('button', { name: 'Create link' }).click()
    await olena.getByRole('button', { name: 'Copy' }).click()
    await expect(olena.getByRole('button', { name: 'Copied' })).toBeVisible()
    invite = await olena.evaluate(() => navigator.clipboard.readText())
    expect(invite).toMatch(/\/join\/[\w-]{20,}$/)
  })

  const taras = await visitor(browser, { locale: 'uk-UA' })

  await test.step('Taras opens it in Ukrainian, signs up and joins', async () => {
    await taras.goto(invite)
    await expect(taras.getByRole('heading', { name: `Building ${run}` })).toBeVisible()
    await expect(taras.getByText('1 людина')).toBeVisible()
    await register(taras, 'Taras')
    await expect(taras).toHaveURL(invite)
    await taras.getByRole('button', { name: 'Долучитися' }).click()
    await expect(taras.getByText('Taras Koval (ви)')).toBeVisible()
    await expect(taras.getByText('2 людини')).toBeVisible()
    await expect(taras.getByRole('heading', { name: 'Запросіть людей' })).toHaveCount(0)
  })

  await test.step('Olena turns the link off, and it stops working', async () => {
    await olena.reload()
    await expect(olena.getByText('1 person joined')).toBeVisible()
    await olena.getByRole('button', { name: 'Turn off' }).click()
    await olena.getByRole('alertdialog').getByRole('button', { name: 'Turn off' }).click()
    await expect(olena.getByLabel('Invite link')).toHaveCount(0)
    const late = await visitor(browser)
    await late.goto(invite)
    await expect(late.getByRole('heading', { name: /no longer works/ })).toBeVisible()
  })

  await test.step('Olena signs out of Komora and Keycloak', async () => {
    await olena.getByRole('button', { name: 'Your account' }).click()
    await olena.getByRole('menuitem', { name: 'Sign out' }).click()
    await olena.getByRole('link', { name: /Keycloak/ }).click()
    await expect(olena.locator('#password')).toBeVisible()
  })
})
