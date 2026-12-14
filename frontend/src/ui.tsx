import { CalendarDays, Check, CircleAlert, LoaderCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Priority, Task } from './api'

export const priorities: Record<Priority, string> = {
  none: 'Không quan trọng', low: 'Ít quan trọng', high: 'Quan trọng', urgent: 'Rất quan trọng',
}

export function Brand() {
  return <div className="brand"><div className="brand-icon"><CalendarDays size={20} strokeWidth={2.25} /></div><span>Nhịp ngày</span></div>
}

export function PriorityTag({ value }: { value: Priority }) {
  return <span className={`priority priority-${value}`}><i />{priorities[value]}</span>
}

export function Loading({ text = 'Đang tải…' }: { text?: string }) {
  return <div className="notice" role="status"><LoaderCircle className="spin" size={19} />{text}</div>
}

export function ErrorBox({ text, retry }: { text: string; retry?: () => void }) {
  return <div className="error-box" role="alert"><CircleAlert size={17} /><span>{text}</span>
    {retry && <button className="link-button" onClick={retry}>Thử lại</button>}</div>
}

export function Empty({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return <div className="empty"><div className="empty-icon">{icon}</div><strong>{title}</strong>{children && <div>{children}</div>}</div>
}

export function TaskRow({ task, onOpen, onToggle, pending }: {
  task: Task; onOpen: () => void; onToggle: () => void; pending: boolean
}) {
  return <div className={`task-row${task.completed ? ' completed' : ''}`}>
    <button type="button" className="check-button" onClick={onToggle} disabled={pending} role="checkbox"
      aria-checked={task.completed} aria-label={`Hoàn thành ${task.title}`}>
      {task.completed && <Check size={14} strokeWidth={2.6} />}
    </button>
    <button className="task-text" onClick={onOpen} type="button">
      <span>{task.title}</span>
      {task.description && <small>{task.description}</small>}
    </button>
    <PriorityTag value={task.priority} />
  </div>
}
