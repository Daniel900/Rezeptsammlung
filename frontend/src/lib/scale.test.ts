import { formatAmount, parseAmount, parseServings, scaleQuantity } from './scale'

describe('parseAmount', () => {
  it.each([
    ['2', 2],
    ['1,5', 1.5],
    ['1.5', 1.5],
    ['1/2', 0.5],
    ['1 1/2', 1.5],
    ['½', 0.5],
    ['2½', 2.5],
    ['etwas', null],
    ['', null],
    ['1/0', null],
  ])('%s -> %s', (input, expected) => {
    expect(parseAmount(input)).toBe(expected)
  })
})

describe('scaleQuantity', () => {
  it('scales plain numbers', () => expect(scaleQuantity('250', 2)).toBe('500'))
  it('uses nice fractions', () => expect(scaleQuantity('1', 0.5)).toBe('½'))
  it('scales mixed numbers', () => expect(scaleQuantity('1 1/2', 2)).toBe('3'))
  it('scales ranges', () => expect(scaleQuantity('2-3', 2)).toBe('4–6'))
  it('keeps text unchanged', () => expect(scaleQuantity('n. B.', 2)).toBe('n. B.'))
  it('formats decimals with locale', () => expect(scaleQuantity('12,5', 1.5, 'de')).toBe('18,8'))
  it('factor 1 keeps the original', () => expect(scaleQuantity('1,5', 1)).toBe('1,5'))
})

describe('formatAmount / parseServings', () => {
  it('rounds large values', () => expect(formatAmount(333.333)).toBe('333'))
  it('parses servings', () => {
    expect(parseServings('4 Portionen')).toBe(4)
    expect(parseServings('für 2,5 Personen')).toBe(2.5)
    expect(parseServings('ein Blech')).toBeNull()
  })
})
