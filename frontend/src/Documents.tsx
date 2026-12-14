import { CloudUpload, Download, FileText, Files, RefreshCw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, messageOf, type Document, type DocumentStatus, type Session } from './api'
import { ZONE } from './dates'
import { Empty, ErrorBox, Loading } from './ui'

const statuses: Record<DocumentStatus, string> = {
  queued: 'Đang chờ xử lý', processing: 'Đang xử lý', waiting: 'Chờ lập chỉ mục', ready: 'Đã lập chỉ mục', error: 'Xử lý lỗi',
}

function dateLabel(value: string) {
  return new Intl.DateTimeFormat('vi-VN', { timeZone: ZONE, dateStyle: 'short', timeStyle: 'short' }).format(new Date(value))
}

export function Documents({ session, gemini }: { session: Session; gemini: boolean }) {
  const [documents, setDocuments] = useState<Document[] | null>(null)
  const [error, setError] = useState('')
  const [uploading, setUploading] = useState(false)
  const [indexing, setIndexing] = useState<string | null>(null)
  const [retry, setRetry] = useState(0)
  const fileInput = useRef<HTMLInputElement>(null)
  const hasPending = documents?.some(({ status }) => status === 'processing' || status === 'queued') ?? false

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    async function load() {
      try {
        const rows = await api<Document[]>('/documents', { signal: controller.signal }, session)
        if (controller.signal.aborted) return
        setDocuments(rows)
        if (rows.some(({ status }) => status === 'processing' || status === 'queued')) timer = window.setTimeout(load, 1800)
      } catch (reason) {
        if (!controller.signal.aborted) setError(messageOf(reason))
      }
    }
    void load()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [retry, session])

  async function upload(file?: File) {
    if (!file || uploading) return
    setError('')
    if (file.size > 20 * 1024 * 1024) { setError('Tài liệu vượt quá 20 MB.'); return }
    setUploading(true)
    try {
      const body = new FormData()
      body.append('file', file)
      await api<Document>('/documents', { method: 'POST', body }, session)
      setRetry((count) => count + 1)
    } catch (reason) { setError(messageOf(reason)) } finally { setUploading(false) }
  }

  async function index(document: Document) {
    setIndexing(document.id); setError('')
    try {
      const updated = await api<Document>(`/documents/${document.id}/index`, { method: 'POST' }, session)
      setDocuments((items) => items?.map((item) => item.id === document.id ? updated : item) ?? null)
      setRetry((count) => count + 1)
    } catch (reason) { setError(messageOf(reason)) } finally { setIndexing(null) }
  }

  return <>
    <header className="view-header"><div className="date-label"><Files size={17} />Kho tài liệu cá nhân</div>
      <h1>Tài liệu</h1><p>Tải tài liệu lên để đọc lại và hỏi trợ lý bằng tiếng Việt.</p>
    </header>
    <section className="upload-panel" onDragOver={(event) => event.preventDefault()} onDrop={(event) => {
      event.preventDefault()
      void upload(event.dataTransfer.files[0])
    }}>
      <div className="section-icon"><CloudUpload size={23} /></div>
      <div><h2>Tải tài liệu lên</h2><p>PDF có chữ, DOC, DOCX, TXT, PPTX · tối đa 20 MB</p></div>
      <input ref={fileInput} type="file" accept=".pdf,.doc,.docx,.txt,.pptx" hidden aria-label="Chọn tài liệu"
        onChange={(event) => { void upload(event.target.files?.[0]); event.target.value = '' }} />
      <button className="button button-primary" disabled={uploading} onClick={() => fileInput.current?.click()}>
        <CloudUpload size={17} />{uploading ? 'Đang tải lên…' : 'Chọn file'}
      </button>
    </section>
    {error && <ErrorBox text={error} retry={() => { setError(''); setRetry((count) => count + 1) }} />}
    <section className="panel documents-panel" aria-label="Tài liệu của bạn">
      <div className="section-heading"><div className="section-icon"><FileText size={19} /></div><div>
        <h2>Tài liệu của bạn</h2>{documents && <p>{documents.length} tài liệu{hasPending ? ' · Đang xử lý' : ''}</p>}
      </div></div>
      {!documents && !error && <Loading />}
      {documents?.length === 0 && <Empty icon={<Files size={28} />} title="Chưa có tài liệu">File đã tải lên sẽ xuất hiện tại đây.</Empty>}
      {!!documents?.length && <div className="document-list">
        {documents.map((document) => <article className="document-row" key={document.id}>
          <div className="document-glyph"><FileText size={20} /></div>
          <div className="document-name"><strong>{document.filename}</strong><small>{dateLabel(document.uploaded_at)}</small>
            {document.error && <span className="document-error">{document.error}</span>}</div>
          <span className={`document-status status-${document.status}`}>{statuses[document.status]}</span>
          <div className="document-actions">
            {gemini && ['waiting', 'error'].includes(document.status) && <button className="icon-button" title="Lập chỉ mục lại"
              disabled={indexing !== null} onClick={() => void index(document)} aria-label={`Lập chỉ mục ${document.filename}`}>
              <RefreshCw size={17} className={indexing === document.id ? 'spin' : ''} /></button>}
            <a className="icon-button" href={`/api/documents/${document.id}/file`} title="Tải file gốc" aria-label={`Tải file ${document.filename}`}><Download size={17} /></a>
          </div>
        </article>)}
      </div>}
      {!gemini && <p className="document-hint">Cấu hình Gemini để lập chỉ mục các tài liệu đang chờ.</p>}
    </section>
  </>
}
