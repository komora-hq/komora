import { expect, test } from '@playwright/test'

/**
 * Keycloak ends someone's sessions, as when they leave a company, and Komora's ends at once too.
 * Uses Olena from the sample data and the admin of the Keycloak that ./dev.sh runs.
 */
const KEYCLOAK = process.env.KEYCLOAK_URL ?? 'http://localhost:8009'
const ADMIN_PASSWORD = process.env.KEYCLOAK_ADMIN_PASSWORD ?? 'admin'

test('signing someone out in Keycloak signs them out of Komora', async ({ page, request }) => {
  await page.goto('/')
  await page.getByRole('link', { name: /Sign in with/ }).first().click() // The home page has two.
  await page.locator('#username').fill('olena@example.org')
  await page.locator('#password').fill('komora') // Public, see the README.
  await page.locator('[type=submit]').click()
  await expect(page.getByRole('button', { name: 'Your account' })).toBeVisible()

  const token = await request.post(`${KEYCLOAK}/realms/master/protocol/openid-connect/token`, {
    form: {
      grant_type: 'password',
      client_id: 'admin-cli',
      username: 'admin',
      password: ADMIN_PASSWORD,
    },
  })
  const headers = { Authorization: `Bearer ${(await token.json()).access_token}` }
  const users = await request.get(`${KEYCLOAK}/admin/realms/komora/users`, {
    headers,
    params: { email: 'olena@example.org', exact: 'true' },
  })
  const [{ id }] = (await users.json()) as { id: string }[]
  const ended = await request.post(`${KEYCLOAK}/admin/realms/komora/users/${id}/logout`, {
    headers,
  })
  expect(ended.ok()).toBe(true)

  await page.reload()
  await expect(page.getByRole('link', { name: /Sign in with/ })).toBeVisible()
})
