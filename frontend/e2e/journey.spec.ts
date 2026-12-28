import { type Browser, expect, type Page, test } from '@playwright/test'

/**
 * What two neighbours do in Komora, from creating their accounts to answering a request.
 * It adds people and things, so run it against a Komora that you can throw away, such as ./dev.sh.
 */
const MAILBOX = process.env.MAIL_URL ?? 'http://localhost:8025'
const run = Date.now()
const addressOf = (name: string) => `${name.toLowerCase()}-${run}@example.org`

/** Waits for an email and returns its text. */
async function email(page: Page, to: string, subject: string | RegExp): Promise<string> {
  let id = ''
  await expect
    .poll(
      async () => {
        const query = new URLSearchParams({ query: `to:${addressOf(to)}` })
        const found = await page.request.get(`${MAILBOX}/api/v1/search?${query}`)
        const { messages } = (await found.json()) as { messages: { ID: string; Subject: string }[] }
        id = messages.find((message) => message.Subject.match(subject))?.ID ?? ''
        return id
      },
      { message: `an email to ${to} about ${subject}`, timeout: 150_000 },
    )
    .not.toBe('')
  const message = await page.request.get(`${MAILBOX}/api/v1/message/${id}`)
  return ((await message.json()) as { Text: string }).Text
}

async function newPage(browser: Browser, options = {}): Promise<Page> {
  return (await browser.newContext(options)).newPage()
}

/** Creates an account in Keycloak, which first checks the address and then asks for a password. */
async function createAccount(page: Page, name: string, button: string) {
  await page.getByRole('link', { name: button }).first().click() // The home page has two.
  await page.locator('#email').fill(addressOf(name))
  await page.locator('#firstName').fill(name)
  await page.locator('#lastName').fill('Koval')
  await page.locator('[type=submit]').click()
  await expect(page).toHaveURL(/VERIFY_EMAIL/)
  const [link] = (await email(page, name, /email|пошт/i)).match(/https?:\S+/)!
  await page.goto(link)
  await page.locator('#password-new').fill('correct horse battery')
  await page.locator('#password-confirm').fill('correct horse battery')
  await page.locator('[type=submit]').click()
}

/** Picks the day that many days from now, which may be in the next month. */
async function pickDay(page: Page, days: number, nextMonth: string) {
  const day = new Date()
  day.setDate(day.getDate() + days)
  const locale = await page.evaluate(() => navigator.language)
  const label = new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'long' }).format(day)
  const calendar = page.getByRole('grid')
  await calendar.waitFor()
  const button = calendar.getByRole('button', { name: new RegExp(`\\b${label}`) })
  if (!(await button.count())) await page.getByRole('button', { name: nextMonth }).click()
  await button.click()
}

test('two neighbours share things', async ({ browser }) => {
  test.setTimeout(360_000) // Komora waits a minute before it writes an email.
  const olena = await newPage(browser, { permissions: ['clipboard-read', 'clipboard-write'] })
  const community = `Building ${run}`
  let invite = ''

  // There may be no AI service here, so these are its answers.
  await olena.route('**/api/session', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), photo_suggestions: true } })
  })
  await olena.route('**/api/items/suggestion', (route) =>
    route.fulfill({
      json: {
        id: '01a2a9b8-1855-736d-86be-e478bb343c34',
        title: 'Ladder',
        description: 'It folds up.',
        category_id: 'tools',
        reported: false,
      },
    }),
  )
  await olena.route('**/api/suggestions/*/report', (route) => route.fulfill({ status: 204 }))

  await test.step('Olena creates an account and a community', async () => {
    await olena.goto('/')
    await createAccount(olena, 'Olena', 'Create an account')
    await expect(olena.getByRole('heading', { name: 'Your communities' })).toBeVisible()
    await olena.getByLabel('Name').fill(community)
    await olena.getByRole('button', { name: 'Create community' }).click()
    await expect(olena).toHaveURL(new RegExp(`/c/building-${run}$`))
  })

  await test.step('She adds her ladder, with a photo', async () => {
    await olena.getByRole('link', { name: 'Add a thing' }).click()
    // There is no chat, so first she says how people reach her.
    await olena.getByLabel('Telegram username').fill('@olena_e2e')
    await olena.getByRole('button', { name: 'Save' }).click()
    await expect(olena.getByLabel('Telegram username')).toHaveCount(0)
    const photo = await olena.screenshot({ type: 'jpeg' })
    await olena
      .getByLabel('Add photos')
      .setInputFiles({ name: 'ladder.jpg', mimeType: 'image/jpeg', buffer: photo })
    await expect(olena.getByRole('button', { name: 'Remove photo 1' })).toBeVisible()
    await olena
      .getByLabel('Add photos')
      .setInputFiles({ name: 'mistake.jpg', mimeType: 'image/jpeg', buffer: photo })
    const deleted = olena.waitForResponse((response) => response.request().method() === 'DELETE')
    await olena.getByRole('button', { name: 'Remove photo 2' }).click()
    expect((await deleted).status()).toBe(204)
    await olena.getByLabel('Name').fill('Драбина, 5 м')
    await olena.getByRole('button', { name: 'Fill in from photos' }).click()
    await expect(olena.getByLabel('Description')).toHaveValue('It folds up.')
    await expect(olena.getByLabel('Category')).toHaveValue('tools')
    await expect(olena.getByLabel('Name')).toHaveValue('Драбина, 5 м')
    await expect(olena.getByRole('img', { name: 'Filled in by AI' })).toHaveCount(2)
  })

  await test.step('It does not fold up, so she reports that', async () => {
    await olena.getByRole('button', { name: 'Report a mistake' }).click()
    const report = olena.getByRole('dialog')
    await report.getByRole('checkbox', { name: 'Description' }).check()
    await report.getByLabel('What should it say?').fill('It does not fold up.')
    await report.getByRole('button', { name: 'Send report' }).click()
    await expect(report).toBeHidden()
    await expect(olena.getByRole('button', { name: 'Reported, thank you' })).toBeDisabled()
    await olena.getByLabel('Description').fill('')
    await expect(olena.getByRole('checkbox', { name: community })).toBeChecked()
    await olena.getByRole('button', { name: 'Add', exact: true }).click()
    await expect(olena.getByRole('heading', { name: 'Драбина, 5 м' })).toBeVisible()
    const shown = olena.getByRole('img', { name: 'Photo 1 of Драбина, 5 м' })
    await expect(shown).toHaveJSProperty('naturalWidth', 1280)
  })

  await test.step('She creates an invite link and copies it', async () => {
    await olena.getByRole('link', { name: community }).click()
    await olena.getByRole('link', { name: 'People', exact: true }).click()
    await expect(olena.getByText('Olena Koval (you)')).toBeVisible()
    await olena.getByRole('button', { name: 'Create link' }).click()
    await olena.getByRole('button', { name: 'Copy' }).click()
    await expect(olena.getByRole('button', { name: 'Copied' })).toBeVisible()
    invite = await olena.evaluate(() => navigator.clipboard.readText())
    expect(invite).toMatch(/\/join\/[\w-]{20,}$/)
  })

  const taras = await newPage(browser, { locale: 'uk-UA' })

  await test.step('Taras opens it in Ukrainian, creates an account and joins', async () => {
    await taras.goto(invite)
    await expect(taras.getByRole('heading', { name: community })).toBeVisible()
    await expect(taras.getByText('1 людина')).toBeVisible()
    await createAccount(taras, 'Taras', 'Створити обліковий запис')
    await expect(taras).toHaveURL(invite)
    await taras.getByRole('button', { name: 'Долучитися' }).click()
    await expect(taras).toHaveURL(new RegExp(`/c/building-${run}$`))
  })

  await test.step('He finds the ladder and asks for it', async () => {
    await taras.getByRole('searchbox').fill('шукаю пилку')
    await expect(taras.getByText('Такого ще ніхто не додав.')).toBeVisible()
    await taras.getByRole('searchbox').fill('драбину')
    await expect(taras.getByText('1 річ')).toBeVisible()
    await taras.getByRole('link', { name: /Драбина/ }).click()
    await taras.getByLabel('Телефон').fill('+380 55 555 01 02')
    await taras.getByRole('button', { name: 'Зберегти' }).click()
    await expect(taras.getByLabel('Телефон')).toHaveCount(0)
    await pickDay(taras, 0, 'Перейти до наступного місяця')
    await pickDay(taras, 2, 'Перейти до наступного місяця')
    await taras.getByLabel('Примітка').fill('Треба пофарбувати стелю.')
    await taras.getByRole('button', { name: /Попросити на/ }).click()
    await expect(taras.getByText('Чекає на відповідь', { exact: true })).toBeVisible()
    await expect(taras.getByText('Треба пофарбувати стелю.')).toBeVisible()
  })

  await test.step('Olena gets an email, reads the note and agrees', async () => {
    const link = (await email(olena, 'Olena', 'Драбина, 5 м')).match(/https?:\S+\/loans\/\S+/)![0]
    await olena.goto(link)
    await expect(olena.getByText('Taras Koval would like to borrow it.')).toBeVisible()
    await expect(olena.getByText('Треба пофарбувати стелю.')).toBeVisible()
    await expect(olena.getByRole('link', { name: '+380 55 555 01 02' })).toBeVisible()
    await olena.getByRole('button', { name: 'Accept' }).click()
    await expect(olena.getByText('Agreed', { exact: true })).toBeVisible()
  })

  await test.step('Taras sees it in his notifications', async () => {
    await taras.goto('/notifications')
    await expect(taras.getByText('Нове', { exact: true })).toHaveCount(1)
    await taras.getByRole('link', { name: /Драбина/ }).first().click()
    await expect(taras.getByText('Домовлено', { exact: true })).toBeVisible()
    await expect(taras.getByRole('link', { name: 'Сповіщення' })).not.toContainText('нов')
  })

  await test.step('The ladder comes back', async () => {
    await olena.getByRole('button', { name: 'Mark as returned' }).click()
    await expect(olena.getByText('Returned', { exact: true })).toBeVisible()
    await olena.getByRole('heading').getByRole('link', { name: 'Драбина, 5 м' }).click()
    await expect(olena.getByText('Free now')).toBeVisible()
  })

  await test.step('Taras needs something that nobody has added', async () => {
    await taras.goto(`/c/building-${run}`)
    await taras.getByRole('searchbox').fill('Проєктор')
    await taras.getByRole('link', { name: 'Запитати спільноту' }).click()
    await expect(taras.getByLabel('Назвіть це кількома словами')).toHaveValue('Проєктор')
    await taras.getByRole('button', { name: 'Запитати всіх' }).click()
    await expect(taras.getByRole('heading', { name: 'Проєктор' })).toBeVisible()
  })

  await test.step('Olena adds it, and it is kept for him', async () => {
    await olena.goto('/notifications')
    await olena.getByRole('link', { name: /Проєктор/ }).click()
    await olena.getByRole('link', { name: 'Add it' }).click()
    await olena.getByLabel('Category').selectOption('Electronics')
    await olena.getByRole('button', { name: 'Add', exact: true }).click()
    await expect(olena.getByRole('heading', { name: 'Offers' })).toBeVisible()
    // Taras still has the page of his request open, which notices it by itself.
    await expect(taras.getByText(/Притримають для вас до/)).toBeVisible({ timeout: 70_000 })
  })

  await test.step('She looks at one category, then at everything again', async () => {
    await olena.goto(`/c/building-${run}`)
    await olena.getByRole('button', { name: 'Tools' }).click()
    await expect(olena.getByText('1 thing', { exact: true })).toBeVisible()
    await olena.getByRole('button', { name: 'Clear categories' }).click()
    await expect(olena.getByText('2 things')).toBeVisible()
    await expect(olena).toHaveURL(new RegExp(`/c/building-${run}$`))
  })

  await test.step('Olena turns the link off, and it stops working', async () => {
    await olena.goto(`/c/building-${run}/people`)
    await expect(olena.getByText('1 person joined')).toBeVisible()
    await olena.getByRole('button', { name: 'Turn off' }).click()
    await olena.getByRole('alertdialog').getByRole('button', { name: 'Turn off' }).click()
    await expect(olena.getByLabel('Invite link')).toHaveCount(0)
    const late = await newPage(browser)
    await late.goto(invite)
    await expect(late.getByRole('heading', { name: /no longer works/ })).toBeVisible()
  })

  await test.step('She is on the board of who lends the most', async () => {
    const board = olena.getByRole('region', { name: 'Who lends the most' })
    await expect(board.getByRole('listitem')).toHaveText([/Olena Koval\s*lent 1 time/])
    if (process.env.SCREENSHOTS) {
      await olena.screenshot({ path: `${process.env.SCREENSHOTS}/people.png`, fullPage: true })
    }
  })

  await test.step('She makes Taras an admin, and renames the community', async () => {
    await olena.getByRole('button', { name: 'What to do with Taras Koval' }).click()
    await olena.getByRole('menuitem', { name: 'Make admin' }).click()
    await expect(olena.getByRole('listitem').filter({ hasText: 'Taras' })).toContainText('Admin')
    await olena.getByLabel('Name', { exact: true }).fill(`Home ${run}`)
    await olena.getByRole('button', { name: 'Rename' }).click()
    await expect(olena.getByRole('heading', { name: `Home ${run}` })).toBeVisible()
    await expect(olena.getByText(/first hand the community over/)).toBeVisible()
  })

  await test.step('Taras leaves, and his request closes', async () => {
    await taras.goto(`/c/building-${run}/people`)
    await taras.getByRole('button', { name: 'Вийти зі спільноти' }).click()
    await taras.getByRole('alertdialog').getByRole('button', { name: 'Вийти зі спільноти' }).click()
    await expect(taras.getByRole('heading', { name: 'Ваші спільноти' })).toBeVisible()
    await olena.reload()
    await expect(olena.getByText('Taras Koval')).toHaveCount(0)
    await olena.getByRole('link', { name: 'Requests' }).click()
    await expect(olena.getByText('Проєктор')).toHaveCount(0)
  })

  await test.step('The logo leads to the page about Komora, and back to her communities', async () => {
    await olena.getByRole('link', { name: 'Komora', exact: true }).click()
    await expect(olena.getByRole('heading', { name: 'How it works' })).toBeVisible()
    await olena.getByRole('link', { name: 'Open your communities' }).first().click()
    await expect(olena.getByRole('heading', { name: 'Your communities' })).toBeVisible()
  })

  await test.step('She signs out of Komora and Keycloak', async () => {
    await olena.getByRole('button', { name: 'Your account' }).click()
    await olena.getByRole('menuitem', { name: 'Sign out' }).click()
    await olena.getByRole('link', { name: /Keycloak/ }).first().click()
    await expect(olena.locator('#password')).toBeVisible()
  })
})
