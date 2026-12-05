// Scaling of ingredient quantities written as text ("1/2", "1 1/2", "1,5", "2-3", "½").

const UNICODE_FRACTIONS: Record<string, number> = {
  '½': 0.5, '⅓': 1 / 3, '⅔': 2 / 3, '¼': 0.25, '¾': 0.75, '⅕': 0.2, '⅛': 0.125, '⅜': 0.375, '⅝': 0.625, '⅞': 0.875,
}

/** Parse a single amount, e.g. "1 1/2", "1,5", "½", "2½". Returns null when not numeric. */
export function parseAmount(raw: string): number | null {
  let s = raw.trim()
  if (!s) return null
  let total = 0
  for (const [ch, val] of Object.entries(UNICODE_FRACTIONS)) {
    if (s.endsWith(ch)) {
      total += val
      s = s.slice(0, -ch.length).trim()
      break
    }
  }
  if (!s) return total
  const mixed = s.match(/^(\d+)\s+(\d+)\/(\d+)$/)
  if (mixed) return total + Number(mixed[1]) + Number(mixed[2]) / Number(mixed[3])
  const frac = s.match(/^(\d+)\/(\d+)$/)
  if (frac) return Number(frac[2]) === 0 ? null : total + Number(frac[1]) / Number(frac[2])
  if (/^\d+([.,]\d+)?$/.test(s)) return total + Number(s.replace(',', '.'))
  return null
}

const NICE_FRACTIONS: [number, string][] = [
  [0.125, '⅛'], [0.25, '¼'], [1 / 3, '⅓'], [0.5, '½'], [2 / 3, '⅔'], [0.75, '¾'],
]

/** Format a number for display: nice fractions for kitchen amounts, else up to 2 decimals. */
export function formatAmount(value: number, locale = 'de'): string {
  if (!isFinite(value)) return ''
  const whole = Math.floor(value)
  const rest = value - whole
  if (value < 10) {
    if (rest < 0.04) return String(whole)
    if (rest > 0.96) return String(whole + 1)
    for (const [v, s] of NICE_FRACTIONS) {
      if (Math.abs(rest - v) < 0.04) return whole ? `${whole} ${s}` : s
    }
  }
  const rounded = value >= 100 ? Math.round(value) : Math.round(value * 10) / 10
  return rounded.toLocaleString(locale, { maximumFractionDigits: 2 })
}

/** Scale a quantity string by factor. Non-numeric quantities ("etwas", "n. B.") are returned unchanged. */
export function scaleQuantity(quantity: string, factor: number, locale = 'de'): string {
  if (factor === 1 || !quantity.trim()) return quantity
  const range = quantity.match(/^\s*(.+?)\s*[-–]\s*(.+?)\s*$/)
  if (range) {
    const a = parseAmount(range[1])
    const b = parseAmount(range[2])
    if (a !== null && b !== null) return `${formatAmount(a * factor, locale)}–${formatAmount(b * factor, locale)}`
  }
  const v = parseAmount(quantity)
  return v === null ? quantity : formatAmount(v * factor, locale)
}

/** Leading number of a servings text such as "4 Portionen" -> 4. */
export function parseServings(servings: string): number | null {
  const m = servings.match(/(\d+(?:[.,]\d+)?)/)
  if (!m) return null
  const n = Number(m[1].replace(',', '.'))
  return n > 0 ? n : null
}
