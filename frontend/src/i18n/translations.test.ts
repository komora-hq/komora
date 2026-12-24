import { expect, test } from 'vitest'
import en from './en.json'
import uk from './uk.json'

function flatten(tree: object, path = ''): [string, string][] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === 'string' ? [[path + key, value]] : flatten(value, `${path}${key}.`),
  )
}

const PLURAL = /_(zero|one|two|few|many|other)$/
const withoutPlurals = (texts: [string, string][]) =>
  [...new Set(texts.map(([key]) => key.replace(PLURAL, '')))].sort()
const placeholders = (text: string) => (text.match(/{{\w+}}/g) ?? []).sort()

test('Ukrainian has the same texts as English', () => {
  expect(withoutPlurals(flatten(uk))).toEqual(withoutPlurals(flatten(en)))
})

test.each([
  ['en', en],
  ['uk', uk],
])('%s has every plural form it needs', (language, texts) => {
  const keys = flatten(texts).map(([key]) => key)
  const plurals = new Set(keys.filter((key) => PLURAL.test(key)).map((k) => k.replace(PLURAL, '')))
  const forms = new Intl.PluralRules(language).resolvedOptions().pluralCategories
  const needed = [...plurals].flatMap((key) => forms.map((form) => `${key}_${form}`))
  expect(plurals.size).toBeGreaterThan(0)
  expect(keys).toEqual(expect.arrayContaining(needed))
})

test('translations keep the values that are filled in', () => {
  const english = new Map(flatten(en))
  for (const [key, text] of flatten(uk)) {
    const original = english.get(key) ?? english.get(key.replace(PLURAL, '_other'))
    expect(placeholders(text), key).toEqual(placeholders(original!))
  }
})
