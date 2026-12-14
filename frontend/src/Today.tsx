import { CalendarCheck2, CalendarDays, CheckCircle2, Clock3, Flag, ListTodo, Plus } from 'lucide-react'
import type { Task } from './api'
import { capitalize, fullDate, shortDay } from './dates'
import { Empty, PriorityTag, TaskRow } from './ui'

export function Today({ day, tasks, onCreate, onEdit, onToggle, updating }: {
  day: string; tasks: Task[]; onCreate: () => void; onEdit: (task: Task) => void
  onToggle: (task: Task) => void; updating: ReadonlySet<string>
}) {
  const daily = tasks.filter((task) => task.date === day)
  const allDay = daily.filter((task) => task.all_day)
  const timed = daily.filter((task) => !task.all_day)
  const upcoming = tasks.filter((task) => !task.completed && ['high', 'urgent'].includes(task.priority))
  const complete = daily.filter((task) => task.completed).length
  const remaining = daily.length - complete

  function row(task: Task) {
    return <TaskRow key={task.id} task={task} onOpen={() => onEdit(task)} onToggle={() => onToggle(task)} pending={updating.has(task.id)} />
  }

  return <>
    <section className="today-header">
      <div className="date-label"><CalendarDays size={16} />{capitalize(fullDate(day))}</div>
      <h1>Hôm nay</h1>
      <p>{remaining > 0 ? `Bạn còn ${remaining} công việc trong lịch hôm nay.` : 'Lịch làm việc và những việc cần ưu tiên của bạn.'}</p>
    </section>
    <div className="summary-grid">
      <div className="summary-card"><div className="summary-icon violet"><ListTodo size={19} /></div><div><span>Hôm nay</span><strong>{daily.length}</strong></div></div>
      <div className="summary-card"><div className="summary-icon coral"><Clock3 size={19} /></div><div><span>Cần hoàn thành</span><strong>{remaining}</strong></div></div>
      <div className="summary-card"><div className="summary-icon mint"><CheckCircle2 size={19} /></div><div><span>Đã hoàn thành</span><strong>{complete}</strong></div></div>
    </div>
    <section className="panel daily-panel" aria-labelledby="daily-title">
      <div className="section-heading">
        <div className="section-icon"><CalendarDays size={19} /></div>
        <div><h2 id="daily-title">Lịch trình hôm nay</h2><p>Việc cả ngày và theo giờ</p></div>
        <button className="button button-outline add-small" onClick={onCreate}><Plus size={16} />Thêm việc</button>
      </div>
      <div className="schedule-group"><h3>Cả ngày</h3>{allDay.length ? allDay.map(row) : <p className="quiet">Chưa có việc cả ngày.</p>}</div>
      <div className="schedule-group"><h3>Theo giờ</h3>{timed.length ? timed.map((task) =>
        <div key={task.id} className="timed-row"><time>{task.start_time}<small>{task.end_time}</small></time>{row(task)}</div>)
        : <Empty icon={<CalendarCheck2 size={28} />} title="Chưa có việc theo giờ">
          <button className="link-button" onClick={onCreate}>Lên lịch công việc</button>
        </Empty>}</div>
    </section>
    <section className="panel upcoming-panel" aria-labelledby="upcoming-title">
      <div className="section-heading"><div className="section-icon warm"><Flag size={18} /></div>
        <div><h2 id="upcoming-title">Quan trọng sắp tới</h2><p>Trong 7 ngày, tính từ hôm nay</p></div></div>
      {upcoming.length ? upcoming.map((task) => <button className="upcoming-row" key={task.id} onClick={() => onEdit(task)}>
        <span>{shortDay(task.date)}</span><strong>{task.title}</strong><PriorityTag value={task.priority} /></button>)
        : <p className="quiet upcoming-empty">Chưa có việc quan trọng nào sắp tới.</p>}
    </section>
  </>
}
