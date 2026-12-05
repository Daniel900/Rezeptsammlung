import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import Icon, { type IconName } from './Icon'

function NavItem({ to, icon, label, end }: { to: string; icon: IconName; label: string; end?: boolean }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        `flex flex-col items-center gap-0.5 rounded-lg px-3 py-1.5 text-xs font-medium sm:flex-row sm:gap-2 sm:text-sm ${
          isActive ? 'text-brand-700 sm:bg-brand-50' : 'text-stone-500 hover:text-stone-800 sm:hover:bg-stone-100'
        }`
      }
    >
      <Icon name={icon} />
      <span>{label}</span>
    </NavLink>
  )
}

export default function Layout() {
  const { t } = useTranslation()
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const items = (
    <>
      <NavItem to="/" end icon="book" label={t('nav.recipes')} />
      <NavItem to="/recipes/new" icon="plus" label={t('nav.new')} />
      <NavItem to="/import" icon="sparkles" label={t('nav.import')} />
      {user?.role === 'admin' && <NavItem to="/admin" icon="shield" label={t('nav.admin')} />}
      <NavItem to="/settings" icon="settings" label={t('nav.settings')} />
    </>
  )

  return (
    <div className="min-h-dvh pb-20 sm:pb-0">
      <header className="no-print sticky top-0 z-20 border-b border-stone-200 bg-paper/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-4">
          <Link to="/" className="flex items-center gap-2 font-serif text-lg font-semibold text-stone-900">
            <img src="/icon.svg" alt="" className="h-7 w-7" />
            {t('app.name')}
          </Link>
          <nav className="ml-4 hidden items-center gap-1 sm:flex">{items}</nav>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden text-sm text-stone-500 md:inline">{user?.display_name}</span>
            <button
              className="btn-icon"
              title={t('nav.logout')}
              aria-label={t('nav.logout')}
              onClick={async () => {
                await logout()
                navigate('/login')
              }}
            >
              <Icon name="logout" />
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">
        <Outlet />
      </main>
      <nav
        className="no-print fixed inset-x-0 bottom-0 z-20 flex justify-around border-t border-stone-200 bg-white/95 pb-[env(safe-area-inset-bottom)] pt-1 backdrop-blur sm:hidden"
        aria-label={t('nav.main')}
      >
        {items}
      </nav>
    </div>
  )
}
