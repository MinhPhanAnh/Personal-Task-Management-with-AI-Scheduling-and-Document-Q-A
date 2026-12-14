export const ZONE = 'Asia/Ho_Chi_Minh'
const dateFormat = new Intl.DateTimeFormat('en-CA', { timeZone: ZONE, year: 'numeric', month: '2-digit', day: '2-digit' })

export function today() {
  const parts = Object.fromEntries(dateFormat.formatToParts(new Date()).map(({ type, value }) => [type, value]))
  return `${parts.year}-${parts.month}-${parts.day}`
}

export const toDate = (day: string) => new Date(`${day}T00:00:00Z`)
const isoDay = (date: Date) => date.toISOString().slice(0, 10)

export function addDays(day: string, count: number) {
  const date = toDate(day)
  date.setUTCDate(date.getUTCDate() + count)
  return isoDay(date)
}

export function addMonths(day: string, count: number) {
  const date = toDate(`${day.slice(0, 7)}-01`)
  date.setUTCMonth(date.getUTCMonth() + count)
  return isoDay(date)
}

export function weekStart(day: string) {
  return addDays(day, -((toDate(day).getUTCDay() + 6) % 7))
}

export const fmtDay = (day: string, options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat('vi-VN', { timeZone: 'UTC', ...options }).format(toDate(day))
export const fullDate = (day: string) => fmtDay(day, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
export const shortDay = (day: string) => fmtDay(day, { day: '2-digit', month: '2-digit' })
export const capitalize = (value: string) => value.charAt(0).toLocaleUpperCase('vi') + value.slice(1)
export const clock = (slot: number) => `${String(Math.floor(slot / 4)).padStart(2, '0')}:${String(slot % 4 * 15).padStart(2, '0')}`

export function slotOf(time: string) {
  const [hours, minutes] = time.split(':').map(Number)
  return hours * 4 + minutes / 15
}

export type CalendarMode = 'day' | 'week' | 'month'

export function calendarRange(day: string, mode: CalendarMode): [string, string] {
  if (mode === 'day') return [day, addDays(day, 1)]
  if (mode === 'week') return [weekStart(day), addDays(weekStart(day), 7)]
  const start = weekStart(`${day.slice(0, 7)}-01`)
  return [start, addDays(start, 42)]
}
