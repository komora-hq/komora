import { type Browser, expect, type Page } from '@playwright/test'

/** New people in a Komora that sends its emails to Mailpit, as ./dev.sh runs it. */
const MAILBOX = process.env.MAIL_URL ?? 'http://localhost:8025'
export const run = Date.now()
export const addressOf = (name: string) => `${name.toLowerCase()}-${run}@example.org`

/** Waits for an email and returns its text. */
export async function email(page: Page, to: string, subject: string | RegExp): Promise<string> {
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

export async function newPage(browser: Browser, options = {}): Promise<Page> {
  return (await browser.newContext(options)).newPage()
}

/** Creates an account in Keycloak, which first checks the address and then asks for a password. */
export async function createAccount(page: Page, name: string, button: string) {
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
