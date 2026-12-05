export interface User {
  id: string
  email: string
  display_name: string
  role: 'admin' | 'user'
  locale: 'de' | 'en'
}

export interface UserPublic {
  id: string
  display_name: string
  email: string
}

export interface Ingredient {
  section: string
  quantity: string
  unit: string
  name: string
  note: string
}

export interface Step {
  section: string
  text: string
}

export type Visibility = 'private' | 'users'

export interface RecipeInput {
  title: string
  description: string
  servings: string
  prep_time_minutes: number | null
  cook_time_minutes: number | null
  tags: string[]
  notes: string
  source_note: string
  visibility?: Visibility | null
  ingredients: Ingredient[]
  steps: Step[]
}

export interface Recipe extends RecipeInput {
  id: string
  visibility: Visibility
  has_photo: boolean
  owner: UserPublic
  created_at: string
  updated_at: string
  can_edit: boolean
  can_manage: boolean
}

export interface RecipeSummary {
  id: string
  title: string
  tags: string[]
  visibility: Visibility
  has_photo: boolean
  owner_name: string
  is_mine: boolean
  updated_at: string
  total_time_minutes: number | null
}

export interface PublicRecipe {
  title: string
  description: string
  servings: string
  prep_time_minutes: number | null
  cook_time_minutes: number | null
  tags: string[]
  notes: string
  has_photo: boolean
  ingredients: Ingredient[]
  steps: Step[]
  owner_name: string
}

export interface ShareLink {
  id: string
  created_at: string
  expires_at: string | null
  revoked_at: string | null
  url: string | null
}

export interface Sharing {
  visibility: Visibility
  shares: { user: UserPublic; permission: 'view' | 'edit' }[]
  links: ShareLink[]
}

export interface DraftRecipe extends RecipeInput {
  uncertain?: string[]
}

export interface ImportItem {
  id: string
  position: number
  source_pages: number[]
  recipe: DraftRecipe
  status: 'pending' | 'saved' | 'discarded'
  edited: boolean
  saved_recipe_id: string | null
  possible_duplicate_of: { id: string; title: string }[]
}

export interface ImportJob {
  id: string
  status: 'queued' | 'running' | 'done' | 'failed'
  error: string | null
  source_names: string[]
  pages_total: number
  pages_done: number
  created_at: string
  finished_at: string | null
  pages: { page_no: number; source_name: string; status: string; error: string | null }[]
  items: ImportItem[]
}

export interface Invite {
  id: string
  email: string | null
  role: string
  created_at: string
  expires_at: string
  used_at: string | null
  revoked_at: string | null
  url: string | null
}

export interface AdminUser extends User {
  is_active: boolean
  created_at: string
}

export const emptyRecipe = (): RecipeInput => ({
  title: '',
  description: '',
  servings: '',
  prep_time_minutes: null,
  cook_time_minutes: null,
  tags: [],
  notes: '',
  source_note: '',
  ingredients: [],
  steps: [],
})
