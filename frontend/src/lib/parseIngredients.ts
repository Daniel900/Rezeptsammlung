import type { Ingredient } from './types'

const UNITS = [
  'g', 'kg', 'mg', 'ml', 'cl', 'dl', 'l', 'el', 'tl', 'msp', 'prise', 'prisen', 'pck', 'pck.', 'päckchen', 'packung',
  'stk', 'stk.', 'stück', 'scheibe', 'scheiben', 'zehe', 'zehen', 'bund', 'dose', 'dosen', 'becher', 'tasse', 'tassen',
  'glas', 'handvoll', 'cup', 'cups', 'tbsp', 'tsp', 'oz', 'lb', 'lbs', 'pinch', 'clove', 'cloves', 'can', 'slice', 'slices',
]

/** Turn pasted lines like "250 g Mehl, gesiebt" into ingredient rows. Lines ending with ":" become sections. */
export function parseIngredientLines(text: string, section = ''): Ingredient[] {
  const out: Ingredient[] = []
  let current = section
  for (let line of text.split(/\r?\n/)) {
    line = line.replace(/^\s*[-*•·]\s*/, '').trim()
    if (!line) continue
    if (line.endsWith(':') && line.length < 80) {
      current = line.slice(0, -1).trim()
      continue
    }
    const m = line.match(/^((?:\d+\s*\/\s*\d+|\d+(?:[.,]\d+)?|[½⅓⅔¼¾⅛])(?:\s*(?:[-–]|bis)\s*(?:\d+(?:[.,]\d+)?|[½⅓⅔¼¾]))?(?:\s+\d+\/\d+)?)\s*(.*)$/)
    let quantity = ''
    let rest = line
    if (m) {
      quantity = m[1].replace(/\s+/g, ' ').trim()
      rest = m[2]
    }
    let unit = ''
    const unitMatch = rest.match(/^(\S+)\s+(.*)$/)
    if (unitMatch && UNITS.includes(unitMatch[1].toLowerCase())) {
      unit = unitMatch[1]
      rest = unitMatch[2]
    }
    let name = rest
    let note = ''
    const comma = rest.indexOf(',')
    if (comma > 0) {
      name = rest.slice(0, comma).trim()
      note = rest.slice(comma + 1).trim()
    }
    if (!name) continue
    out.push({ section: current, quantity: quantity.slice(0, 50), unit: unit.slice(0, 50), name: name.slice(0, 200), note: note.slice(0, 200) })
  }
  return out
}
