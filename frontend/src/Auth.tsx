import { ArrowRight, CalendarCheck2, FileSearch, Sparkles } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { api, messageOf, type Config, type Session } from './api'
import { Brand, ErrorBox } from './ui'

export function Auth({ config, onSignedIn, initialError }: { config: Config; onSignedIn: (value: Session) => void; initialError: string }) {
  const [registering, setRegistering] = useState(false)
  const [error, setError] = useState(initialError)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    setError(''); setBusy(true)
    try {
      onSignedIn(await api<Session>(`/auth/${registering ? 'register' : 'login'}`, { method: 'POST', body: JSON.stringify(data) }))
    } catch (reason) { setError(messageOf(reason)) } finally { setBusy(false) }
  }

  async function google() {
    setError(''); setBusy(true)
    try {
      const { url } = await api<{ url: string }>('/auth/google/start', { method: 'POST' })
      window.location.assign(url)
    } catch (reason) { setError(messageOf(reason)); setBusy(false) }
  }

  return <main className="auth-page">
    <div className="auth-aside">
      <Brand />
      <div className="auth-message"><h1>Mỗi ngày,<br />một kế hoạch rõ ràng.</h1>
        <div><CalendarCheck2 size={22} /><span>Sắp xếp công việc và theo dõi tiến độ</span></div>
        <div><Sparkles size={22} /><span>Tạo lịch từ mô tả bằng tiếng Việt</span></div>
        <div><FileSearch size={22} /><span>Hỏi tài liệu và xem nguồn trích dẫn</span></div>
      </div>
    </div>
    <div className="auth-main"><div className="auth-card">
      <div className="mobile-brand"><Brand /></div>
      <h2>{registering ? 'Tạo tài khoản' : 'Đăng nhập'}</h2>
      <p>{registering ? 'Bắt đầu quản lý công việc với Nhịp ngày.' : 'Mở lịch và tài liệu của bạn.'}</p>
      {error && <ErrorBox text={error} />}
      <form onSubmit={(event) => void submit(event)}>
        <label>Email<input type="email" name="email" autoComplete="email" placeholder="ban@example.com" required /></label>
        <label>Mật khẩu<input type="password" name="password" minLength={8} maxLength={128} required placeholder="Tối thiểu 8 ký tự"
          autoComplete={registering ? 'new-password' : 'current-password'} /></label>
        <button className="button button-primary auth-submit" disabled={busy}>{busy ? 'Đang xử lý…' : registering ? 'Đăng ký' : 'Đăng nhập'}<ArrowRight size={17} /></button>
      </form>
      {config.google_enabled && <button className="button button-outline auth-google" disabled={busy} onClick={() => void google()}>Tiếp tục với Google</button>}
      <p className="auth-switch">{registering ? 'Đã có tài khoản?' : 'Chưa có tài khoản?'}{' '}
        <button className="link-button" disabled={busy} onClick={() => { setRegistering(!registering); setError('') }}>
          {registering ? 'Đăng nhập' : 'Đăng ký'}
        </button></p>
    </div></div>
  </main>
}
