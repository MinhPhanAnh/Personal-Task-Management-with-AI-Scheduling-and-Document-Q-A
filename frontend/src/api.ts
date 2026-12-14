export type Priority = 'none' | 'low' | 'high' | 'urgent'
export type TaskFields = {
  title: string
  description: string
  date: string | null
  priority: Priority
  all_day: boolean
  start_time: string | null
  end_time: string | null
}
export type Task = TaskFields & { id: string; completed: boolean; date: string }
export type Session = { email: string; csrf_token: string }
export type Config = { google_enabled: boolean; gemini_enabled: boolean; hosted: boolean }
export type DocumentStatus = 'queued' | 'processing' | 'waiting' | 'ready' | 'error'
export type Document = {
  id: string; filename: string; uploaded_at: string; status: DocumentStatus; error: string | null; size_bytes: number
}
export type Source = { document_id: string; filename: string; location: string }
export type Suggestion = { draft: TaskFields; source: Source }
export type RagResult = { answer: string; sources: Source[]; tasks: Suggestion[] }
export type DraftResult = { status: 'draft'; draft: TaskFields; drafts?: TaskFields[] } | { status: 'clarify'; question: string }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export const messageOf = (error: unknown) => error instanceof Error ? error.message : 'Có lỗi xảy ra. Hãy thử lại.'

export async function api<T>(path: string, options: RequestInit = {}, session?: Session): Promise<T> {
  const headers = new Headers(options.headers)
  if (typeof options.body === 'string') headers.set('Content-Type', 'application/json')
  if (session && options.method && options.method !== 'GET') headers.set('X-CSRF-Token', session.csrf_token)
  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...options, headers, credentials: 'same-origin' })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new Error('Không kết nối được với ứng dụng. Hãy thử lại.')
  }
  if (!response.ok) {
    if (response.status === 401 && session) window.dispatchEvent(new Event('planner:expired'))
    const payload = await response.json().catch(() => null)
    throw new ApiError(response.status, typeof payload?.detail === 'string' ? payload.detail : 'Máy chủ chưa sẵn sàng. Hãy thử lại.')
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}
