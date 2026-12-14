import { CalendarDays, CalendarRange, FileStack, LogOut, Plus, Sparkles, Sun } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ApiError, api, messageOf, type Config, type Session, type Task, type TaskFields } from './api'
import { Assistant } from './Assistant'
import { Auth } from './Auth'
import { Calendar } from './Calendar'
import { addDays, calendarRange, today, type CalendarMode } from './dates'
import { Documents } from './Documents'
import { TaskDialog } from './TaskDialog'
import { Today } from './Today'
import { Brand, ErrorBox, Loading } from './ui'

type Page = 'today' | 'calendar' | 'documents'
type Dialog = { fields: TaskFields; task?: Task; onUpdateDraft?: (fields: TaskFields) => void }
const pages = [
  { id: 'today', label: 'Hôm nay', icon: Sun },
  { id: 'calendar', label: 'Lịch', icon: CalendarRange },
  { id: 'documents', label: 'Tài liệu', icon: FileStack },
] as const
const blank: TaskFields = { title: '', description: '', date: null, priority: 'none', all_day: false, start_time: null, end_time: null }

function currentPage(): Page {
  const value = window.location.hash.slice(1)
  return value === 'calendar' || value === 'documents' ? value : 'today'
}

function Planner({ session, config, onLogout }: { session: Session; config: Config; onLogout: () => void }) {
  const [page, setPage] = useState(currentPage)
  const [currentDay, setCurrentDay] = useState(today)
  const [day, setDay] = useState(today)
  const [mode, setMode] = useState<CalendarMode>('week')
  const [assistantOpen, setAssistantOpen] = useState(() => window.matchMedia('(min-width: 1140px)').matches)
  const [dialog, setDialog] = useState<Dialog | null>(null)
  const [data, setData] = useState<{ key: string; list: Task[] } | null>(null)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  const [mutationError, setMutationError] = useState('')
  const [updating, setUpdating] = useState<ReadonlySet<string>>(new Set())
  const [signingOut, setSigningOut] = useState(false)
  const [start, end] = page === 'calendar' ? calendarRange(day, mode) : [currentDay, addDays(currentDay, 7)]
  const key = `${start}/${end}`
  const tasks = data?.key === key ? data.list : []
  const waiting = !error && data?.key !== key

  useEffect(() => {
    const listener = () => setPage(currentPage())
    window.addEventListener('hashchange', listener)
    const timer = window.setInterval(() => setCurrentDay(today()), 30_000)
    return () => { window.removeEventListener('hashchange', listener); window.clearInterval(timer) }
  }, [])

  useEffect(() => {
    if (page === 'documents') return
    const controller = new AbortController()
    setError('')
    void api<Task[]>(`/tasks?start=${start}&end=${end}`, { signal: controller.signal }, session).then((list) => {
      if (!controller.signal.aborted) setData({ key, list })
    }).catch((reason: unknown) => {
      if (!controller.signal.aborted) setError(messageOf(reason))
    })
    return () => controller.abort()
  }, [page, key, start, end, revision, session])

  function refresh() { setRevision((value) => value + 1) }

  function navigate(next: Page) {
    setPage(next)
    window.location.hash = next
    setMutationError('')
  }

  function create(initial: Partial<TaskFields> = {}) {
    setDialog({ fields: { ...blank, date: page === 'calendar' ? day : currentDay, ...initial } })
  }

  function edit(task: Task) {
    const { id: _id, completed: _completed, ...fields } = task
    setDialog({ fields, task })
  }

  async function save(fields: TaskFields) {
    if (dialog?.onUpdateDraft) {
      dialog.onUpdateDraft(fields)
      setDialog(null)
      return
    }
    const task = dialog?.task
    const saved = await api<Task>(task ? `/tasks/${task.id}` : '/tasks', {
      method: task ? 'PUT' : 'POST', body: JSON.stringify(fields),
    }, session)
    setDialog(null)
    if (page === 'calendar' || saved.date !== currentDay) {
      setDay(saved.date)
      navigate('calendar')
    } else { navigate('today') }
    refresh()
  }

  async function saveDrafts(drafts: TaskFields[]) {
    const created = await api<Task[]>('/tasks/batch', {
      method: 'POST', body: JSON.stringify(drafts),
    }, session)
    const dates = created.map(({ date }) => date).sort()
    setDay(dates[0])
    if (mode !== 'month') {
      setMode(dates[dates.length - 1] < calendarRange(dates[0], 'week')[1] ? 'week' : 'month')
    }
    navigate('calendar')
    refresh()
  }

  async function deleteTask() {
    if (!dialog?.task) return
    await api(`/tasks/${dialog.task.id}`, { method: 'DELETE' }, session)
    setDialog(null); refresh()
  }

  async function toggle(task: Task) {
    setMutationError('')
    setUpdating((values) => new Set([...values, task.id]))
    try {
      const updated = await api<Task>(`/tasks/${task.id}/completion`, {
        method: 'PATCH', body: JSON.stringify({ completed: !task.completed }),
      }, session)
      setData((current) => current && { ...current, list: current.list.map((item) => item.id === task.id ? updated : item) })
      refresh()
    } catch (reason) { setMutationError(messageOf(reason)) } finally {
      setUpdating((values) => { const next = new Set(values); next.delete(task.id); return next })
    }
  }

  async function logout() {
    setSigningOut(true); setMutationError('')
    try { await api('/auth/logout', { method: 'POST' }, session); onLogout() }
    catch (reason) { setMutationError(messageOf(reason)) } finally { setSigningOut(false) }
  }

  return <div className={`workspace${assistantOpen ? ' assistant-open' : ''}`}>
    <aside className="sidebar"><Brand />
      <nav aria-label="Điều hướng chính">{pages.map(({ id, label, icon: Icon }) =>
        <a key={id} href={`#${id}`} className={page === id ? 'active' : ''} aria-current={page === id ? 'page' : undefined}
          onClick={(event) => { event.preventDefault(); navigate(id) }}><Icon size={19} />{label}</a>)}</nav>
      <div className="profile"><div className="avatar" aria-hidden="true">{session.email.slice(0, 1).toLocaleUpperCase('vi')}</div>
        <div><strong>{session.email.split('@')[0]}</strong><small title={session.email}>{session.email}</small></div>
        <button className="icon-button" title="Đăng xuất" aria-label="Đăng xuất" disabled={signingOut} onClick={() => void logout()}><LogOut size={17} /></button></div>
    </aside>
    <div className="work-area">
      <header className="topbar"><span className="desktop-crumb"><CalendarDays size={17} />{pages.find(({ id }) => id === page)?.label}</span>
        <div className="mobile-brand"><Brand /></div>
        <div className="top-actions">
          <button className="button button-outline assistant-toggle" aria-pressed={assistantOpen} onClick={() => setAssistantOpen(!assistantOpen)}><Sparkles size={16} /><span>Trợ lý</span></button>
          <button className="button button-primary new-task" onClick={() => create()}><Plus size={18} /><span>Công việc mới</span></button>
          <button className="icon-button mobile-logout" title="Đăng xuất" aria-label="Đăng xuất" disabled={signingOut} onClick={() => void logout()}><LogOut size={17} /></button>
        </div>
      </header>
      <main className={`main-content page-${page}`}>
        {mutationError && <ErrorBox text={mutationError} />}
        {page !== 'documents' && error && <ErrorBox text={error} retry={refresh} />}
        {page === 'today' && (waiting ? <Loading /> : !error || data?.key === key ?
          <Today day={currentDay} tasks={tasks} onCreate={() => create()} onEdit={edit} onToggle={(task) => void toggle(task)} updating={updating} /> : null)}
        {page === 'calendar' && <>
          {waiting && <div className="calendar-loading"><Loading text="Đang tải công việc…" /></div>}
          <Calendar day={day} currentDay={currentDay} mode={mode} tasks={tasks} onDay={setDay} onMode={setMode} onCreate={create} onEdit={edit} />
        </>}
        {page === 'documents' && <Documents session={session} gemini={config.gemini_enabled} />}
      </main>
    </div>
    {assistantOpen && <button className="assistant-shade" aria-label="Đóng khung trợ lý" onClick={() => setAssistantOpen(false)} />}
    <Assistant session={session} enabled={config.gemini_enabled} open={assistantOpen}
      onClose={() => setAssistantOpen(false)}
      onDraft={(fields, onUpdateDraft) => setDialog({ fields, onUpdateDraft })}
      onSaveDrafts={saveDrafts} />
    {dialog && <TaskDialog value={dialog.fields} task={dialog.task} draftOnly={Boolean(dialog.onUpdateDraft)}
      onClose={() => setDialog(null)} onSave={save} onDelete={deleteTask} />}
  </div>
}

const oauthError = new URLSearchParams(window.location.search).get('oauth_error') ?? ''
if (oauthError) window.history.replaceState(null, '', `${window.location.pathname}${window.location.hash}`)

export function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [config, setConfig] = useState<Config | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [expired, setExpired] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const clearSession = () => { setSession(null); setExpired(true) }
    window.addEventListener('planner:expired', clearSession)
    const options = { signal: controller.signal }
    void Promise.all([api<Config>('/auth/config', options), api<Session>('/auth/me', options).catch((reason: unknown) => {
      if (reason instanceof ApiError && reason.status === 401) return null
      throw reason
    })]).then(([settings, user]) => {
      if (!controller.signal.aborted) { setSession(user); setConfig(settings) }
    }).catch((reason: unknown) => { if (!controller.signal.aborted) setError(messageOf(reason)) })
    return () => { controller.abort(); window.removeEventListener('planner:expired', clearSession) }
  }, [attempt])

  if (error) return <main className="startup"><Brand /><ErrorBox text={error} retry={() => { setError(''); setAttempt(attempt + 1) }} /></main>
  if (!config) return <main className="startup"><Brand /><Loading text="Đang mở Nhịp ngày…" /></main>
  if (!session) return <Auth config={config} onSignedIn={(user) => { setExpired(false); setSession(user) }}
    initialError={expired ? 'Phiên đã hết hạn. Hãy đăng nhập lại.' : oauthError} />
  return <Planner session={session} config={config} onLogout={() => setSession(null)} />
}
