import { fireEvent, render, screen } from '@testing-library/react'
import '../i18n'
import RecipeDisplay from './RecipeDisplay'

const recipe = {
  title: '<img src=x onerror=alert(1)>',
  description: '',
  servings: '4 Portionen',
  prep_time_minutes: 10,
  cook_time_minutes: null,
  tags: ['kuchen'],
  notes: '',
  ingredients: [{ section: 'Teig', quantity: '200', unit: 'g', name: 'Mehl', note: '' }],
  steps: [{ section: '', text: 'Rühren.' }],
}

it('renders untrusted text as text, never as HTML', () => {
  const { container } = render(<RecipeDisplay recipe={recipe} />)
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(recipe.title)
  expect(container.querySelector('img')).toBeNull()
})

it('scales ingredient quantities with the servings buttons', () => {
  render(<RecipeDisplay recipe={recipe} />)
  expect(screen.getByText(/200/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /Mehr Portionen|More servings/ }))
  expect(screen.getByText(/250/)).toBeInTheDocument()
})
