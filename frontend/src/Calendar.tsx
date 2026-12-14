import { CalendarDays, ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react'
import type { Task, TaskFields } from './api'
import { addDays, addMonths, calendarRange, capitalize, clock, fmtDay, fullDate, shortDay, slotOf, type CalendarMode } from './dates'
import { priorities } from './ui'

const labels: Record<CalendarMode, string> = { day: 'Ngày', week: 'Tuần', month: 'Tháng' }
const weekdays = ['Thứ hai', 'Thứ ba', 'Thứ tư', 'Thứ năm', 'Thứ sáu', 'Thứ bảy', 'Chủ nhật']
const slots = Array.from({ length: 96 }, (_, index) => index)
type Create = (value: Partial<TaskFields>) => void

function gridLabel(day: string, mode: CalendarMode) {
  if (mode === 'day') return capitalize(fullDate(day))
  if (mode === 'month') return capitalize(fmtDay(day, { month: 'long', year: 'numeric' }))
  const [first, next] = calendarRange(day, 'week')
  return `${shortDay(first)} – ${shortDay(addDays(next, -1))}/${next.slice(0, 4)}`
}

function TaskChip({ task, onEdit, style }: { task: Task; onEdit: (task: Task) => void; style?: CSSProperties }) {
  const time = task.all_day ? 'Cả ngày' : `${task.start_time} – ${task.end_time}`
  return <button type="button" onClick={() => onEdit(task)} style={style}
    title={`${task.title} · ${time} · ${priorities[task.priority]}`}
    className={`calendar-task priority-${task.priority}${task.completed ? ' completed' : ''}`}>
    {style && <small>{time}</small>}<span>{task.title}</span><span className="calendar-priority">{priorities[task.priority]}</span>
  </button>
}

type Positioned = { task: Task; start: number; end: number; column: number; width: number }

function positionTasks(tasks: Task[]): Positioned[] {
  const items = tasks.map((task) => ({ task, start: slotOf(task.start_time!), end: slotOf(task.end_time!) }))
    .sort((left, right) => left.start - right.start || right.end - left.end)
  const placed: Positioned[] = []
  let limit = 0
  let cluster: Positioned[] = []
  let columns: number[] = []
  const finish = () => placed.push(...cluster.map((item) => ({ ...item, width: columns.length })))
  for (const item of items) {
    if (item.start >= limit && cluster.length) { finish(); cluster = []; columns = [] }
    const empty = columns.findIndex((end) => end <= item.start)
    const column = empty === -1 ? columns.length : empty
    columns[column] = item.end
    cluster.push({ ...item, column, width: 0 })
    limit = Math.max(limit, item.end)
  }
  finish()
  return placed
}

function TimeColumn({ day, tasks, onCreate, onEdit }: { day: string; tasks: Task[]; onCreate: Create; onEdit: (task: Task) => void }) {
  const range = useRef<{ first: number; pointer: number } | null>(null)
  const touchPointer = useRef(false)
  const [highlight, setHighlight] = useState<[number, number] | null>(null)
  const [focused, setFocused] = useState(32)
  const lane = useRef<HTMLDivElement>(null)

  function create(first: number, last: number) {
    onCreate({ date: day, all_day: false, start_time: clock(Math.min(first, last)), end_time: clock(Math.max(first, last) + 1) })
  }

  function atPointer(event: PointerEvent<HTMLDivElement>) {
    const rect = event.currentTarget.getBoundingClientRect()
    return Math.max(0, Math.min(95, Math.floor((event.clientY - rect.top) / rect.height * 96)))
  }

  function onKey(event: KeyboardEvent<HTMLButtonElement>, slot: number) {
    if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
    event.preventDefault()
    const next = Math.max(0, Math.min(95, slot + (event.key === 'ArrowUp' ? -1 : 1)))
    lane.current?.querySelector<HTMLButtonElement>(`[data-slot="${next}"]`)?.focus()
  }

  return <div ref={lane} className="time-column"
    onPointerDown={(event) => {
      const slot = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-slot]')?.dataset.slot
      touchPointer.current = event.pointerType === 'touch'
      if (slot === undefined || event.button !== 0 || touchPointer.current) return
      range.current = { first: Number(slot), pointer: event.pointerId }
      event.currentTarget.setPointerCapture(event.pointerId)
      setHighlight([Number(slot), Number(slot)])
    }}
    onPointerMove={(event) => {
      if (range.current?.pointer !== event.pointerId) return
      const target = atPointer(event)
      setHighlight([Math.min(range.current.first, target), Math.max(range.current.first, target)])
    }}
    onPointerUp={(event) => {
      if (range.current?.pointer !== event.pointerId) return
      const first = range.current.first
      const target = atPointer(event)
      range.current = null
      setHighlight(null)
      create(first, target)
    }}
    onLostPointerCapture={() => { range.current = null; setHighlight(null) }}>
    {slots.map((slot) => <button type="button" key={slot} data-slot={slot} tabIndex={slot === focused ? 0 : -1}
      className={`time-slot${slot % 4 === 0 ? ' hour' : ''}${highlight && slot >= highlight[0] && slot <= highlight[1] ? ' selected' : ''}`}
      aria-label={`Tạo việc ${shortDay(day)} lúc ${clock(slot)}`} onFocus={() => setFocused(slot)} onKeyDown={(event) => onKey(event, slot)}
      onClick={(event) => { if (event.detail === 0 || touchPointer.current) create(slot, slot) }} />)}
    {positionTasks(tasks).map(({ task, start, end, width, column }) => <TaskChip key={task.id} task={task} onEdit={onEdit}
      style={{ top: `calc(var(--slot) * ${start} + 1px)`, height: `calc(var(--slot) * ${end - start} - 2px)`,
        left: `calc(${column / width * 100}% + 2px)`, width: `calc(${100 / width}% - 5px)` }} />)}
  </div>
}

export function Calendar({ day, currentDay, mode, tasks, onDay, onMode, onCreate, onEdit }: {
  day: string; currentDay: string; mode: CalendarMode; tasks: Task[]; onDay: (value: string) => void
  onMode: (value: CalendarMode) => void; onCreate: Create; onEdit: (task: Task) => void
}) {
  const [first] = calendarRange(day, mode)
  const visibleDays = Array.from({ length: { day: 1, week: 7, month: 42 }[mode] }, (_, index) => addDays(first, index))
  const daily = new Map(visibleDays.map((value) => [value, tasks.filter((task) => task.date === value)]))
  const timeline = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (timeline.current) timeline.current.scrollTop = (timeline.current.querySelector('.hour-label')?.clientHeight ?? 68) * 7
  }, [mode])

  function move(direction: number) {
    onDay(mode === 'month' ? addMonths(day, direction) : addDays(day, direction * (mode === 'week' ? 7 : 1)))
  }

  return <>
    <header className="view-header"><div className="date-label"><CalendarDays size={16} />Lịch cá nhân</div>
      <h1>Lịch</h1><p>Xem lịch và chọn khung giờ để thêm công việc.</p></header>
    <section className="panel calendar-panel" aria-label="Lịch công việc">
      <div className="calendar-toolbar">
        <div className="calendar-controls">
          <button className="button button-outline" onClick={() => onDay(currentDay)}>Hôm nay</button>
          <button className="icon-button" aria-label="Khoảng thời gian trước" onClick={() => move(-1)}><ChevronLeft size={19} /></button>
          <button className="icon-button" aria-label="Khoảng thời gian sau" onClick={() => move(1)}><ChevronRight size={19} /></button>
        </div>
        <h2>{gridLabel(day, mode)}</h2>
        <div className="segmented" aria-label="Chế độ lịch">{(Object.keys(labels) as CalendarMode[]).map((option) =>
          <button className={mode === option ? 'active' : ''} key={option} aria-pressed={mode === option} onClick={() => onMode(option)}>{labels[option]}</button>)}</div>
      </div>
      <div className="calendar-scroll">
        {mode === 'month' ? <div className="month-grid">
          {weekdays.map((label) => <div key={label} className="month-weekday">{label}</div>)}
          {visibleDays.map((date) => <div key={date} className={`month-cell${date.slice(0, 7) === day.slice(0, 7) ? '' : ' outside-month'}`}>
            <button className={`month-date${date === currentDay ? ' is-today' : ''}`} onClick={() => onCreate({ date, all_day: true })}
              aria-label={`Tạo việc ngày ${shortDay(date)}`}>{Number(date.slice(-2))}</button>
            {daily.get(date)!.map((task) => <TaskChip key={task.id} task={task} onEdit={onEdit} />)}
          </div>)}
        </div> : <div className={`time-grid ${mode}`} style={{ '--days': visibleDays.length } as CSSProperties}>
          <div className="grid-head"><div className="zone-label">UTC+7</div>
            {visibleDays.map((date) => <div key={date} className="grid-date"><span>{capitalize(fmtDay(date, { weekday: 'short' }))}</span>
              <strong className={date === currentDay ? 'is-today' : ''}>{Number(date.slice(-2))}</strong></div>)}
            <div className="all-day-label">Cả ngày</div>
            {visibleDays.map((date) => <div key={date} className="all-day-cell">
              {daily.get(date)!.filter((task) => task.all_day).map((task) => <TaskChip key={task.id} task={task} onEdit={onEdit} />)}
              <button className="all-day-add" aria-label={`Thêm việc cả ngày ${shortDay(date)}`} onClick={() => onCreate({ date, all_day: true })}><Plus size={15} /></button>
            </div>)}
          </div>
          <div ref={timeline} className="grid-timeline"><div className="hour-labels" aria-hidden="true">
            {Array.from({ length: 24 }, (_, index) => <div key={index} className="hour-label">{clock(index * 4)}</div>)}
          </div>{visibleDays.map((date) => <TimeColumn key={date} day={date} tasks={daily.get(date)!.filter((task) => !task.all_day)}
            onCreate={onCreate} onEdit={onEdit} />)}</div>
        </div>}
      </div>
      {mode !== 'month' && <div className="calendar-hint">Bấm hoặc kéo trên lưới để chọn khung giờ 15 phút.</div>}
    </section>
  </>
}
