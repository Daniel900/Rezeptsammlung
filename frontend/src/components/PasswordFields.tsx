import { useState } from 'react'
import { useTranslation } from 'react-i18next'

export const MIN_PASSWORD = 10

/** New password + confirmation with live hints. Reports (password, isValid) upwards. */
export default function PasswordFields({
  onChange,
  label,
}: {
  onChange: (password: string, valid: boolean) => void
  label?: string
}) {
  const { t } = useTranslation()
  const [pw, setPw] = useState('')
  const [pw2, setPw2] = useState('')

  const update = (a: string, b: string) => {
    setPw(a)
    setPw2(b)
    onChange(a, a.length >= MIN_PASSWORD && a === b)
  }

  return (
    <>
      <div>
        <label className="label" htmlFor="new-password">
          {label ?? t('auth.newPassword')}
        </label>
        <input
          id="new-password"
          type="password"
          className="input"
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD}
          maxLength={256}
          value={pw}
          onChange={(e) => update(e.target.value, pw2)}
        />
        <p className={`mt-1 text-xs ${pw && pw.length < MIN_PASSWORD ? 'text-red-700' : 'text-stone-500'}`}>
          {t('auth.passwordHint', { n: MIN_PASSWORD })}
        </p>
      </div>
      <div>
        <label className="label" htmlFor="new-password-2">
          {t('auth.repeatPassword')}
        </label>
        <input
          id="new-password-2"
          type="password"
          className="input"
          autoComplete="new-password"
          required
          value={pw2}
          onChange={(e) => update(pw, e.target.value)}
        />
        {pw2 && pw !== pw2 && <p className="mt-1 text-xs text-red-700">{t('auth.passwordMismatch')}</p>}
      </div>
    </>
  )
}
