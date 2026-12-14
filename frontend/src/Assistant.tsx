import { ArrowUp, CalendarPlus, ChevronRight, FileSearch, FileText, Send, Sparkles, X } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, messageOf, type DraftResult, type RagResult, type Session, type Source, type TaskFields } from './api'
import { ErrorBox, Loading, PriorityTag } from './ui'

type Mode = 'draft' | 'ask'
type Reply = { text: string; draft?: TaskFields; rag?: RagResult; error?: boolean }
type Turn = { text: string; reply?: Reply }

const examples: Record<Mode, string> = {
  draft: 'Ngày mai 9h đến 9h30 ôn chương 3, rất quan trọng',
  ask: 'Tài liệu có đề cập đến những đầu việc nào?',
}

function SourceLink({ source }: { source: Source }) {
  return <a className="source-link" href={`/api/documents/${source.document_id}/file`}>
    <FileText size={14} /><span>{source.filename}<small>{source.location}</small></span><ChevronRight size={14} />
  </a>
}

export function Assistant({ session, enabled, open, onClose, onDraft }: {
  session: Session; enabled: boolean; open: boolean; onClose: () => void; onDraft: (draft: TaskFields) => void
}) {
  const [mode, setMode] = useState<Mode>('draft')
  const [turns, setTurns] = useState<Record<Mode, Turn[]>>({ draft: [], ask: [] })
  const [texts, setTexts] = useState<Record<Mode, string>>({ draft: '', ask: '' })
  const [busy, setBusy] = useState<Mode | null>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const textarea = useRef<HTMLTextAreaElement>(null)
  const history = turns[mode]
  const text = texts[mode]

  useEffect(() => {
    if (open && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight
  }, [history, busy, open])

  function setText(value: string) { setTexts((all) => ({ ...all, [mode]: value })) }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const content = text.trim()
    if (!enabled || busy || !content) return
    const previous: string[] = []
    for (const turn of history.slice(-4).reverse()) {
      if (turn.reply?.draft) break
      if (!turn.reply?.error) previous.unshift(turn.text)
    }
    setBusy(mode); setText('')
    setTurns((all) => ({ ...all, [mode]: [...all[mode], { text: content }] }))
    let reply: Reply
    try {
      if (mode === 'draft') {
        const answer = await api<DraftResult>('/assistant/draft', { method: 'POST', body: JSON.stringify({ text: content, previous }) }, session)
        reply = answer.status === 'draft' ? { text: 'Bạn có thể kiểm tra và chỉnh sửa bản nháp trước khi lưu.', draft: answer.draft }
          : { text: answer.question }
      } else {
        const answer = await api<RagResult>('/assistant/ask', { method: 'POST', body: JSON.stringify({ text: content }) }, session)
        reply = { text: answer.answer, rag: answer }
      }
    } catch (reason) { reply = { text: messageOf(reason), error: true } }
    setTurns((all) => ({ ...all, [mode]: [...all[mode].slice(0, -1), { text: content, reply }] }))
    setBusy(null)
  }

  return <aside className="assistant" hidden={!open} aria-label="Trợ lý Gemini">
    <div className="assistant-heading"><div className="assistant-mark"><Sparkles size={22} /></div>
      <div><h2>Trợ lý Gemini</h2><p>Trợ lý công việc tiếng Việt</p></div>
      <button className="icon-button" onClick={onClose} aria-label="Đóng trợ lý"><X size={19} /></button>
    </div>
    <div className="assistant-tabs" aria-label="Chọn thao tác của trợ lý">
      <button className={mode === 'draft' ? 'active' : ''} aria-pressed={mode === 'draft'} onClick={() => setMode('draft')} title="Tạo việc từ mô tả"><CalendarPlus size={15} />Tạo việc</button>
      <button className={mode === 'ask' ? 'active' : ''} aria-pressed={mode === 'ask'} onClick={() => setMode('ask')}><FileSearch size={15} />Hỏi tài liệu</button>
    </div>
    <div ref={scroll} className="chat-history" aria-live="polite" aria-label="Hội thoại">
      {history.length === 0 && <div className="chat-intro">
        <div className="chat-intro-icon">{mode === 'draft' ? <Sparkles size={24} /> : <FileSearch size={24} />}</div>
        <h3>{mode === 'draft' ? 'Tạo việc từ mô tả' : 'Hỏi tài liệu'}</h3>
        <p>{mode === 'draft' ? 'Mô tả việc cần làm. Gemini sẽ điền bản nháp để bạn kiểm tra.' : 'Đặt câu hỏi về tài liệu đã lập chỉ mục để nhận câu trả lời kèm nguồn.'}</p>
        {enabled && <button className="example" onClick={() => { setText(examples[mode]); textarea.current?.focus() }}>
          {examples[mode]}<ArrowUp size={15} />
        </button>}
      </div>}
      {!enabled && <div className="ai-disabled"><strong>AI chưa được bật</strong>
        <p>Điền <code>GEMINI_API_KEY</code> vào file <code>.env</code>, rồi chạy lại <code>docker compose up -d</code>.</p>
      </div>}
      {history.map((turn, index) => <div className="chat-turn" key={index}>
        <p className="chat-user">{turn.text}</p>
        {turn.reply?.error ? <ErrorBox text={turn.reply.text} /> : turn.reply && <div className="chat-reply">
          <p>{turn.reply.text}</p>
          {turn.reply.draft && <div className="assistant-draft"><strong>{turn.reply.draft.title}</strong>
            <small>{turn.reply.draft.date}{turn.reply.draft.all_day ? ' · Cả ngày' : ` · ${turn.reply.draft.start_time} – ${turn.reply.draft.end_time}`}</small>
            <PriorityTag value={turn.reply.draft.priority} />
            <button className="button button-outline" onClick={() => onDraft(turn.reply!.draft!)}>Mở bản nháp<ChevronRight size={16} /></button>
          </div>}
          {turn.reply.rag && <>
            {turn.reply.rag.sources.length > 0 && <div className="chat-sources"><h4>Nguồn trích dẫn</h4>
              {turn.reply.rag.sources.map((source) => <SourceLink key={`${source.document_id}:${source.location}`} source={source} />)}</div>}
            {turn.reply.rag.tasks.length > 0 && <div className="chat-sources"><h4>Đầu việc đề xuất</h4>
              {turn.reply.rag.tasks.map((task, taskIndex) => <div className="assistant-draft" key={taskIndex}>
                <strong>{task.draft.title}</strong><SourceLink source={task.source} />
                <button className="button button-outline" onClick={() => onDraft(task.draft)}><CalendarPlus size={16} />Mở biểu mẫu</button>
              </div>)}</div>}
          </>}
        </div>}
      </div>)}
      {busy === mode && <Loading text="Gemini đang xử lý…" />}
    </div>
    <form className="chat-composer" onSubmit={(event) => void submit(event)}>
      <div className="chat-input"><textarea ref={textarea} aria-label={mode === 'draft' ? 'Mô tả công việc' : 'Câu hỏi về tài liệu'} rows={2} maxLength={2400}
        disabled={!enabled} value={text} onChange={(event) => setText(event.target.value)}
        placeholder={mode === 'draft' ? 'Nhập mô tả công việc…' : 'Nhập câu hỏi về tài liệu…'}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault(); event.currentTarget.form?.requestSubmit()
          }
        }} />
        <button className="send-button" type="submit" disabled={!enabled || busy !== null || !text.trim()} aria-label="Gửi tin nhắn"><Send size={17} /></button>
      </div>
    </form>
  </aside>
}
