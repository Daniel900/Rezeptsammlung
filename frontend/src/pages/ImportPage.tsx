import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import Icon from '../components/Icon'
import { ErrorBox, Spinner } from '../components/ui'
import { del, get, post } from '../lib/api'
import type { ImportJob } from '../lib/types'

interface Quota {
  daily_page_limit: number
  pages_used_24h: number
  max_files: number
  max_pages: number
  max_upload_mb: number
}

const ACCEPT = 'image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif,application/pdf,.pdf'

export default function ImportPage() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [files, setFiles] = useState<File[]>([])
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [quota, setQuota] = useState<Quota | null>(null)
  const [jobs, setJobs] = useState<ImportJob[]>([])
  const fileRef = useRef<HTMLInputElement>(null)
  const cameraRef = useRef<HTMLInputElement>(null)

  const load = () => {
    get<Quota>('/api/imports/quota').then(setQuota).catch(() => {})
    get<ImportJob[]>('/api/imports').then(setJobs).catch(() => {})
  }
  useEffect(load, [])

  const addFiles = (list: FileList | null) => {
    if (!list) return
    // Copy now: the FileList is live and gets emptied when the input is reset.
    const added = Array.from(list)
    setFiles((prev) => [...prev, ...added])
  }
  const totalMb = files.reduce((s, f) => s + f.size, 0) / 1024 / 1024
  const tooBig = quota ? totalMb > quota.max_upload_mb : false
  const tooMany = quota ? files.length > quota.max_files : false

  async function start() {
    setBusy(true)
    setError(null)
    const fd = new FormData()
    files.forEach((f) => fd.append('files', f, f.name))
    try {
      const job = await post<ImportJob>('/api/imports', fd)
      navigate(`/import/${job.id}`)
    } catch (e) {
      setError(e)
      setBusy(false)
    }
  }

  const move = (i: number, d: number) =>
    setFiles((prev) => {
      const j = i + d
      if (j < 0 || j >= prev.length) return prev
      const next = [...prev]
      ;[next[i], next[j]] = [next[j], next[i]]
      return next
    })

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-3xl font-semibold">{t('import.title')}</h1>
        <p className="mt-1 text-stone-600">{t('import.intro')}</p>
      </div>

      <div
        className={`card flex flex-col items-center gap-4 border-2 border-dashed px-6 py-10 text-center transition ${
          dragging ? 'border-brand-600 bg-brand-50' : 'border-stone-300'
        }`}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          addFiles(e.dataTransfer.files)
        }}
      >
        <Icon name="upload" className="h-10 w-10 text-brand-600" />
        <p className="hidden text-stone-600 sm:block">{t('import.drop')}</p>
        <div className="flex flex-wrap justify-center gap-2">
          <button type="button" className="btn-primary sm:hidden" onClick={() => cameraRef.current?.click()}>
            <Icon name="camera" className="h-4 w-4" /> {t('import.takePhoto')}
          </button>
          <button type="button" className="btn-secondary" onClick={() => fileRef.current?.click()}>
            <Icon name="file" className="h-4 w-4" /> {t('import.chooseFiles')}
          </button>
        </div>
        <input
          ref={fileRef}
          type="file"
          multiple
          accept={ACCEPT}
          className="hidden"
          onChange={(e) => {
            addFiles(e.target.files)
            e.target.value = ''
          }}
        />
        <input
          ref={cameraRef}
          type="file"
          accept="image/*"
          capture="environment"
          className="hidden"
          onChange={(e) => {
            addFiles(e.target.files)
            e.target.value = ''
          }}
        />
        <p className="text-xs text-stone-500">
          {t('import.formats')}
          {quota && ` · ${t('import.limits', { files: quota.max_files, pages: quota.max_pages, mb: quota.max_upload_mb })}`}
        </p>
      </div>

      {files.length > 0 && (
        <section className="card p-4">
          <h2 className="mb-1 font-sans text-sm font-semibold">{t('import.selected', { n: files.length })}</h2>
          <p className="mb-3 text-xs text-stone-500">{t('import.orderHint')}</p>
          <ul className="divide-y divide-stone-100">
            {files.map((f, i) => (
              <li key={`${f.name}-${i}`} className="flex items-center gap-2 py-2 text-sm">
                <span className="w-6 text-right text-stone-400">{i + 1}.</span>
                <Icon name={f.type === 'application/pdf' ? 'file' : 'image'} className="h-4 w-4 text-stone-400" />
                <span className="min-w-0 flex-1 truncate">{f.name}</span>
                <span className="text-xs text-stone-400">{(f.size / 1024 / 1024).toFixed(1)} MB</span>
                <button className="btn-icon h-8 w-8" disabled={i === 0} onClick={() => move(i, -1)} aria-label={t('common.moveUp')}>
                  <Icon name="up" className="h-4 w-4" />
                </button>
                <button className="btn-icon h-8 w-8" disabled={i === files.length - 1} onClick={() => move(i, 1)} aria-label={t('common.moveDown')}>
                  <Icon name="down" className="h-4 w-4" />
                </button>
                <button
                  className="btn-icon h-8 w-8"
                  onClick={() => setFiles(files.filter((_, j) => j !== i))}
                  aria-label={t('common.remove')}
                >
                  <Icon name="x" className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
          {(tooBig || tooMany) && <div className="alert-error mt-3">{t('errors.payload_too_large')}</div>}
          <ErrorBox error={error} />
          <div className="mt-4 flex justify-end">
            <button className="btn-primary" disabled={busy || tooBig || tooMany} onClick={() => void start()}>
              {busy ? <Spinner className="h-4 w-4" /> : <Icon name="sparkles" className="h-4 w-4" />}
              {busy ? t('import.uploading') : t('import.start')}
            </button>
          </div>
        </section>
      )}

      {quota && quota.daily_page_limit > 0 && (
        <p className="text-xs text-stone-500">
          {t('import.quota', { used: quota.pages_used_24h, limit: quota.daily_page_limit })}
        </p>
      )}

      <div className="rounded-xl border border-stone-200 bg-white/60 p-4 text-sm text-stone-600">
        <p className="mb-1 font-semibold text-stone-800">{t('import.tipsTitle')}</p>
        <ul className="list-disc space-y-0.5 pl-5">
          <li>{t('import.tip1')}</li>
          <li>{t('import.tip2')}</li>
          <li>{t('import.tip3')}</li>
        </ul>
      </div>

      {jobs.length > 0 && (
        <section>
          <h2 className="mb-2 text-xl font-semibold">{t('import.recent')}</h2>
          <ul className="card divide-y divide-stone-100">
            {jobs.map((j) => (
              <li key={j.id} className="flex items-center gap-3 px-4 py-3 text-sm">
                <Link to={`/import/${j.id}`} className="min-w-0 flex-1 hover:text-brand-800">
                  <div className="truncate font-medium">{j.source_names.join(', ')}</div>
                  <div className="text-xs text-stone-500">
                    {new Date(j.created_at).toLocaleString(i18n.language)} · {t('import.pagesCount', { n: j.pages_total })}
                  </div>
                </Link>
                <span className="chip">{t(`import.status.${j.status}`)}</span>
                {j.status !== 'running' && (
                  <button
                    className="btn-icon"
                    aria-label={t('common.delete')}
                    onClick={async () => {
                      await del(`/api/imports/${j.id}`)
                      load()
                    }}
                  >
                    <Icon name="trash" className="h-4 w-4" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
