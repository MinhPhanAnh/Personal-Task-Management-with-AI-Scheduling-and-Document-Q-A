import { CalendarDays, Check, Clock3, X } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { messageOf, type Task, type TaskFields } from './api'
import { clock } from './dates'
import { ErrorBox, priorities } from './ui'

const slots = Array.from({ length: 97 }, (_, index) => clock(index))

export function TaskDialog({ value, task, draftOnly, onClose, onSave, onDelete }: {
  value: TaskFields; task?: Task; draftOnly: boolean; onClose: () => void
  onSave: (value: TaskFields) => Promise<void>; onDelete: () => Promise<void>
}) {
  const [fields, setFields] = useState(value)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => { dialog.current?.showModal() }, [])

  function update<K extends keyof TaskFields>(field: K, next: TaskFields[K]) {
    setFields((previous) => ({ ...previous, [field]: next }))
    setError('')
  }

  async function run(action: () => Promise<void>) {
    setError('')
    setBusy(true)
    try { await action() } catch (reason) { setError(messageOf(reason)) } finally { setBusy(false) }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!fields.title.trim()) { setError('Hãy nhập tên công việc.'); return }
    if (!fields.all_day && fields.start_time && fields.end_time && fields.start_time >= fields.end_time) {
      setError('Giờ kết thúc phải sau giờ bắt đầu ít nhất 15 phút.')
      return
    }
    void run(() => onSave({ ...fields, start_time: fields.all_day ? null : fields.start_time,
      end_time: fields.all_day ? null : fields.end_time }))
  }

  return <dialog ref={dialog} className="task-dialog" aria-labelledby="task-dialog-title"
    onCancel={(event) => { event.preventDefault(); if (!busy) onClose() }}>
    <form onSubmit={submit}>
      <div className="dialog-heading"><div className="section-icon"><CalendarDays size={20} /></div>
        <h2 id="task-dialog-title">{draftOnly ? 'Chỉnh sửa bản nháp' : task ? 'Chỉnh sửa công việc' : 'Công việc mới'}</h2>
        <button type="button" className="icon-button" onClick={onClose} disabled={busy} aria-label="Đóng biểu mẫu"><X size={19} /></button>
      </div>
      <div className="dialog-fields">
        <label>Tên công việc<input required autoFocus maxLength={160} value={fields.title}
          onChange={(event) => update('title', event.target.value)} placeholder="Nhập tên công việc" /></label>
        <label>Mô tả<textarea rows={3} maxLength={4000} value={fields.description}
          onChange={(event) => update('description', event.target.value)} placeholder="Thêm ghi chú nếu cần" /></label>
        <div className="field-grid">
          <label>Mức quan trọng<select value={fields.priority} onChange={(event) => update('priority', event.target.value as TaskFields['priority'])}>
            {Object.entries(priorities).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
          </select></label>
          <label>Ngày<input aria-label="Ngày" required type="date" min="1900-01-01" max="9998-12-31" value={fields.date ?? ''}
            onChange={(event) => update('date', event.target.value || null)} /></label>
        </div>
        <label className="toggle-line"><input type="checkbox" checked={fields.all_day}
          onChange={(event) => update('all_day', event.target.checked)} />Cả ngày</label>
        {!fields.all_day && <div className="field-grid">
          <label>Giờ bắt đầu<select required value={fields.start_time ?? ''} onChange={(event) => update('start_time', event.target.value || null)}>
            <option value="">Chọn giờ</option>{slots.slice(0, -1).map((time) => <option key={time}>{time}</option>)}
          </select></label>
          <label>Giờ kết thúc<select required value={fields.end_time ?? ''} onChange={(event) => update('end_time', event.target.value || null)}>
            <option value="">Chọn giờ</option>{slots.slice(1).map((time) => <option key={time}>{time}</option>)}
          </select></label>
          <small className="field-hint"><Clock3 size={13} /> Múi giờ Việt Nam · mỗi khung 15 phút</small>
        </div>}
        {error && <ErrorBox text={error} />}
        {confirmDelete && <div className="delete-prompt" role="alert">Xóa công việc này khỏi lịch?
          <button className="button danger" type="button" disabled={busy} onClick={() => void run(onDelete)}>Xóa công việc</button></div>}
      </div>
      <div className="dialog-actions">
        {task && <button className="link-button danger-text" type="button" disabled={busy} onClick={() => setConfirmDelete(!confirmDelete)}>Xóa</button>}
        <button className="button button-outline" type="button" disabled={busy} onClick={onClose}>Hủy</button>
        <button className="button button-primary" disabled={busy}><Check size={17} />
          {busy ? 'Đang xử lý…' : draftOnly ? 'Cập nhật bản nháp' : 'Lưu công việc'}
        </button>
      </div>
    </form>
  </dialog>
}
