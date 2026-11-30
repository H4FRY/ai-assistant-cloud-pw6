import {
  Activity, AudioLines, BookOpen, Check, ChevronRight, Code2, Copy, Gauge,
  History, Menu, MessageSquare, Plus, RefreshCw, Send, ShieldCheck, Sparkles,
  Trash2, WandSparkles, X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { ApiError, api, errorMessage, tenants } from './api'
import type { Conversation, Subscription, Tenant } from './api'
import './App.css'

const suggestions = [
  { icon: Code2, title: 'Помочь с кодом', detail: 'Понять или улучшить решение', prompt: 'Покажи, как убрать дубликаты из списка в Python, сохранив порядок.' },
  { icon: WandSparkles, title: 'Написать текст', detail: 'От черновика до публикации', prompt: 'Напиши короткое приветственное письмо новому участнику команды.' },
  { icon: BookOpen, title: 'Объяснить тему', detail: 'Разобраться в сложном простыми словами', prompt: 'Объясни простыми словами, что такое Docker-контейнер.' },
]

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const maxMessage = 4000
const dateFormat = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'short', timeStyle: 'short' })
const resetFormat = new Intl.DateTimeFormat('ru-RU', {
  hour: '2-digit', minute: '2-digit', timeZone: 'UTC', timeZoneName: 'short',
})

function App() {
  const [tenant, setTenant] = useState<Tenant>('A')
  const [checkId, setCheckId] = useState('')

  return <Workspace key={tenant} tenant={tenant} changeTenant={setTenant} checkId={checkId} changeCheckId={setCheckId} />
}

interface WorkspaceProps {
  tenant: Tenant
  changeTenant: (tenant: Tenant) => void
  checkId: string
  changeCheckId: (id: string) => void
}

function Workspace({ tenant, changeTenant, checkId, changeCheckId }: WorkspaceProps) {
  const [history, setHistory] = useState<Conversation[]>([])
  const [plan, setPlan] = useState<Subscription>()
  const [model, setModel] = useState('')
  const [selected, setSelected] = useState<Conversation>()
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState('')
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [actionError, setActionError] = useState('')
  const [reload, setReload] = useState(0)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [copied, setCopied] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const busy = Boolean(pending) || deleting
  const textarea = useRef<HTMLTextAreaElement>(null)
  const deleteDialog = useRef<HTMLDialogElement>(null)
  const readRequest = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      api.history(tenant, controller.signal),
      api.subscription(tenant, controller.signal),
    ]).then(([records, subscription]) => {
      if (controller.signal.aborted) return
      setHistory(records)
      setPlan(subscription)
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setLoadError(errorMessage(error))
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    api.health(controller.signal).then(({ model }) => {
      if (!controller.signal.aborted) setModel(model)
    }).catch(() => {
      if (!controller.signal.aborted) setModel('')
    })
    return () => {
      controller.abort()
      readRequest.current?.abort()
    }
  }, [tenant, reload])

  function refresh() {
    setLoadError('')
    setLoading(true)
    setReload((value) => value + 1)
  }

  async function refreshPlan() {
    try {
      setPlan(await api.subscription(tenant))
    } catch {
      setPlan(undefined)
    }
  }

  function startNew() {
    readRequest.current?.abort()
    setSelected(undefined)
    setDraft('')
    setActionError('')
    setCopied(false)
    setSidebarOpen(false)
    textarea.current?.focus()
  }

  async function openRecord(id: string) {
    readRequest.current?.abort()
    const controller = new AbortController()
    readRequest.current = controller
    setActionError('')
    setCopied(false)
    setSidebarOpen(false)
    try {
      const record = await api.read(tenant, id, controller.signal)
      if (!controller.signal.aborted) setSelected(record)
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof ApiError && error.status === 404) {
        setHistory((records) => records.filter((record) => record.id !== id))
        setSelected((record) => record?.id === id ? undefined : record)
      }
      setActionError(errorMessage(error))
    }
  }

  async function submit(event?: FormEvent) {
    event?.preventDefault()
    const message = draft.trim()
    if (!message || busy || loading) return

    readRequest.current?.abort()
    setPending(message)
    setSelected(undefined)
    setActionError('')
    setCopied(false)
    try {
      const record = await api.send(tenant, message)
      setSelected(record)
      setHistory((records) => [record, ...records])
      setDraft('')
    } catch (error) {
      setActionError(errorMessage(error))
    } finally {
      await refreshPlan()
      setPending('')
    }
  }

  function handleComposerKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void submit()
    }
  }

  async function copyId() {
    if (!selected) return
    try {
      await navigator.clipboard.writeText(selected.id)
      setCopied(true)
    } catch {
      setActionError(`ID записи: ${selected.id}`)
    }
  }

  async function deleteSelected() {
    if (!selected || busy) return
    const { id } = selected
    readRequest.current?.abort()
    setDeleting(true)
    setActionError('')
    try {
      await api.delete(tenant, id)
      setHistory((records) => records.filter((record) => record.id !== id))
      setSelected(undefined)
      deleteDialog.current?.close()
    } catch (error) {
      deleteDialog.current?.close()
      setActionError(errorMessage(error))
    } finally {
      setDeleting(false)
    }
  }

  const account = tenants[tenant]

  return (
    <div className="workspace">
      {sidebarOpen && <button className="backdrop" onClick={() => setSidebarOpen(false)} aria-label="Закрыть меню" />}
      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`} aria-label="Навигация">
        <div className="brand">
          <div className="brand-mark"><AudioLines size={23} strokeWidth={2.4} /></div>
          <div><strong>Assistant<span> Cloud</span></strong><small>Рабочее пространство</small></div>
          <button className="icon-button sidebar-close" type="button" aria-label="Закрыть меню" onClick={() => setSidebarOpen(false)}><X size={19} /></button>
        </div>

        <div className="tenant-picker">
          <div className="sidebar-label">Тестовый аккаунт</div>
          <div className="tenant-toggle" role="group" aria-label="Выбрать тестовый аккаунт">
            {(['A', 'B'] as const).map((id) => (
              <button key={id} type="button" aria-pressed={tenant === id} disabled={busy}
                className={tenant === id ? 'current' : ''} onClick={() => changeTenant(id)}>
                {id === 'A' ? 'Alpha' : 'Beta'}
              </button>
            ))}
          </div>
          <div className="tenant-caption">
            <span className="tenant-avatar">{tenant}</span>
            <span>{account.name}</span>
            <span className="tenant-plan">{account.plan}</span>
          </div>
        </div>

        <button className="new-chat" type="button" disabled={busy} onClick={startNew}>
          <Plus size={19} /> Новый запрос
        </button>

        <div className="history-heading">
          <span className="sidebar-label"><History size={15} /> История запросов</span>
          <button type="button" className="icon-button muted-icon" disabled={busy || loading} onClick={refresh} aria-label="Обновить историю и тариф" title="Обновить историю и тариф">
            <RefreshCw size={15} />
          </button>
        </div>
        <div className="history-list">
          {loading && <p className="history-empty">Загружаем историю…</p>}
          {!loading && loadError && <p className="history-empty">История недоступна</p>}
          {!loading && !loadError && history.length === 0 && <p className="history-empty">Здесь появятся ваши запросы</p>}
          {history.map((record) => (
            <button type="button" key={record.id} disabled={busy} onClick={() => void openRecord(record.id)}
              className={`history-item ${selected?.id === record.id ? 'history-selected' : ''}`}
              aria-current={selected?.id === record.id ? 'true' : undefined} title={record.message}>
              <MessageSquare size={16} /><span>{record.message}</span>
            </button>
          ))}
        </div>

        <div className="sidebar-footer">
          <div className={`connection ${model ? 'connected' : ''}`}><span />{model ? 'API подключён' : loading ? 'Подключение к API' : 'API недоступен'}</div>
          {model && <span className="model-name">{model}</span>}
        </div>
      </aside>

      <header className="topbar">
        <div className="breadcrumb">
          <button className="icon-button menu-button" type="button" aria-label="Открыть меню" aria-expanded={sidebarOpen} onClick={() => setSidebarOpen(true)}><Menu size={21} /></button>
          <span>Пространство</span><ChevronRight size={15} /><strong>AI-ассистент</strong>
        </div>
        <a className="docs-link" href="/api/docs" target="_blank" rel="noreferrer"><Code2 size={17} /> API</a>
      </header>

      <main className="main">
        <section className="chat-area" aria-label="Чат">
          <div className="chat-scroll">
            {selected || pending ? (
              <div className="transcript" aria-live="polite">
                <article className="message user-message">
                  <div className="message-label"><span className="message-avatar tenant-avatar">{tenant}</span><strong>{account.name}</strong>
                    {selected && <time dateTime={selected.created_at}>{dateFormat.format(new Date(selected.created_at))}</time>}
                  </div>
                  <p>{selected?.message ?? pending}</p>
                </article>
                <article className="message assistant-message">
                  <div className="message-label"><span className="message-avatar assistant-avatar"><Sparkles size={17} /></span><strong>AI-ассистент</strong></div>
                  {selected ? <p>{selected.response}</p> : <p className="generating">Генерирую ответ…</p>}
                </article>
                {selected && (
                  <div className="record-actions">
                    <button className="quiet-button" type="button" onClick={() => void copyId()}>
                      {copied ? <Check size={16} /> : <Copy size={16} />}{copied ? 'ID скопирован' : 'Копировать ID'}
                    </button>
                    <button className="quiet-button" type="button" disabled={busy} onClick={() => deleteDialog.current?.showModal()}>
                      <Trash2 size={16} /> Удалить
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <div className="welcome">
                <div className="welcome-mark"><Sparkles size={27} strokeWidth={1.65} /></div>
                <h1>Чем помочь сегодня<span>?</span></h1>
                <p>Задайте вопрос или выберите один из примеров.</p>
                <div className="suggestions">
                  {suggestions.map(({ icon: Icon, title, detail, prompt }) => (
                    <button type="button" key={title} className="suggestion" onClick={() => { setDraft(prompt); textarea.current?.focus() }}>
                      <span className="suggestion-icon"><Icon size={19} strokeWidth={1.8} /></span>
                      <strong>{title}</strong><span className="suggestion-detail">{detail}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="composer-area">
            {loadError && <div className="error-banner" role="alert"><span>{loadError}</span><button type="button" onClick={refresh} disabled={loading || busy}>Повторить</button></div>}
            {actionError && <div className="error-banner" role="alert">{actionError}</div>}
            <form className="composer" onSubmit={(event) => void submit(event)}>
              <textarea ref={textarea} rows={2} maxLength={maxMessage} value={draft} disabled={busy}
                aria-label="Сообщение для ассистента" placeholder="Напишите сообщение…"
                onChange={(event) => setDraft(event.target.value)} onKeyDown={handleComposerKey} />
              <div className="composer-tools">
                <span><Sparkles size={15} /> {model || 'Ollama'}</span>
                <button className="send-button" type="submit" disabled={!draft.trim() || busy || loading} aria-label="Отправить сообщение" title="Отправить сообщение"><Send size={18} /></button>
              </div>
            </form>
            <p className="composer-hint"><kbd>Enter</kbd> отправить <span>·</span> <kbd>Shift + Enter</kbd> новая строка</p>
          </div>
        </section>

        <aside className="details" aria-label="Тариф и проверка доступа">
          <section className="detail-card">
            <div className="detail-title"><span className="detail-icon"><Gauge size={19} /></span><h2>Дневной лимит</h2></div>
            {plan ? <>
              <div className="plan-row"><span>Текущий тариф</span><strong className={`plan-badge plan-${tenant}`}>{plan.plan}</strong></div>
              <div className="usage-value"><strong>{plan.used}</strong><span> / {plan.daily_limit}</span></div>
              <progress value={plan.used + plan.in_flight} max={plan.daily_limit} aria-label="Использовано и зарезервировано запросов" />
              <p className="remaining">Доступно запросов: <strong>{plan.remaining}</strong></p>
              {plan.in_flight > 0 && <p className="remaining">В обработке: {plan.in_flight}</p>}
              <div className="reset"><Activity size={15} /> Сброс в {resetFormat.format(new Date(plan.resets_at))}</div>
            </> : <p className="detail-copy">{loading ? 'Загружаем тариф…' : 'Данные о тарифе недоступны.'}</p>}
          </section>
          <IsolationCheck tenant={tenant} id={checkId} changeId={changeCheckId} />
        </aside>
      </main>

      <dialog className="confirm-dialog" ref={deleteDialog} aria-labelledby="delete-title" onCancel={(event) => { if (deleting) event.preventDefault() }}>
        <h2 id="delete-title">Удалить запись?</h2>
        <p>Запись исчезнет из истории. Потраченный запрос останется в счётчике.</p>
        <div className="dialog-actions">
          <button className="quiet-button" type="button" disabled={deleting} onClick={() => deleteDialog.current?.close()}>Отмена</button>
          <button className="danger-button" type="button" disabled={deleting} onClick={() => void deleteSelected()}>{deleting ? 'Удаляем…' : 'Удалить запись'}</button>
        </div>
      </dialog>
    </div>
  )
}

function IsolationCheck({ tenant, id, changeId }: { tenant: Tenant; id: string; changeId: (value: string) => void }) {
  const [result, setResult] = useState<{ text: string; status?: number }>()
  const [checking, setChecking] = useState(false)
  const request = useRef<AbortController | null>(null)

  useEffect(() => () => request.current?.abort(), [])

  async function check(event: FormEvent) {
    event.preventDefault()
    const value = id.trim()
    if (checking) return
    if (!uuid.test(value)) {
      setResult({ text: 'Введите ID записи в формате UUID.' })
      return
    }

    const controller = new AbortController()
    request.current = controller
    setChecking(true)
    setResult(undefined)
    try {
      await api.read(tenant, value, controller.signal)
      if (!controller.signal.aborted) setResult({ status: 200, text: 'Запись доступна этому аккаунту.' })
    } catch (error) {
      if (controller.signal.aborted) return
      setResult(error instanceof ApiError && error.status === 404
        ? { status: 404, text: 'Запись не найдена для этого аккаунта.' }
        : { status: error instanceof ApiError ? error.status : undefined, text: errorMessage(error) })
    } finally {
      if (!controller.signal.aborted) setChecking(false)
    }
  }

  return (
    <section className="detail-card isolation">
      <div className="detail-title"><span className="detail-icon"><ShieldCheck size={19} /></span><h2>Проверка доступа</h2></div>
      <p className="detail-copy">Скопируйте ID из истории и проверьте его от имени любого тестового аккаунта.</p>
      <form onSubmit={(event) => void check(event)}>
        <label htmlFor="record-id">ID записи</label>
        <input id="record-id" type="text" placeholder="Вставьте UUID" value={id} spellCheck={false} autoComplete="off"
          disabled={checking} onChange={(event) => { changeId(event.target.value); setResult(undefined) }} />
        <button className="check-button" type="submit" disabled={!id.trim() || checking}>{checking ? 'Проверяем…' : `Проверить от имени ${tenant}`}</button>
      </form>
      {result && <div className="check-result" role="status">{result.status && <code>HTTP {result.status}</code>}<span>{result.text}</span></div>}
    </section>
  )
}

export default App
