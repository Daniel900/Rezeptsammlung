import { parseIngredientLines } from './parseIngredients'

it('parses pasted ingredient lists with sections', () => {
  const rows = parseIngredientLines('- 250 g Mehl, gesiebt\n2 Eier\n1 Prise Salz\n\nFür den Belag:\n4 Äpfel\n1/2 TL Zimt\nZucker')
  expect(rows).toEqual([
    { section: '', quantity: '250', unit: 'g', name: 'Mehl', note: 'gesiebt' },
    { section: '', quantity: '2', unit: '', name: 'Eier', note: '' },
    { section: '', quantity: '1', unit: 'Prise', name: 'Salz', note: '' },
    { section: 'Für den Belag', quantity: '4', unit: '', name: 'Äpfel', note: '' },
    { section: 'Für den Belag', quantity: '1/2', unit: 'TL', name: 'Zimt', note: '' },
    { section: 'Für den Belag', quantity: '', unit: '', name: 'Zucker', note: '' },
  ])
})
