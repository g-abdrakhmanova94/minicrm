import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Archive, Building2, ChevronRight, CircleCheck, Folder, History, LayoutList, Pencil, Plus, RefreshCcw, Search, Ticket as TicketIcon, UsersRound } from 'lucide-react'
import { Editor, Overlay, type EditorState } from './overlays'
import { api, date, dateTime, isTicket, message, priorityLabel, statusLabel, type Client, type Entry, type Section, type Ticket, type TicketEvent, type TicketStatus } from './types'
import './style.css'

const navigation = [
  { id: 'overview', label: 'Обзор', icon: LayoutList },
  { id: 'tickets', label: 'Обращения', icon: TicketIcon },
  { id: 'clients', label: 'Клиенты', icon: UsersRound },
  { id: 'events', label: 'История', icon: History },
  { id: 'archive', label: 'Архив', icon: Archive },
] as const

function currentSection(): Section {
  return navigation.find(item => '#' + item.id === location.hash)?.id ?? 'overview'
}

function Badge({ status }: { status: TicketStatus }) {
  return <span className={'status ' + status}>{statusLabel[status]}</span>
}

function Events({ ticket }: { ticket: Ticket }) {
  const [events, setEvents] = useState<TicketEvent[] | null>(null)
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setEvents(null)
    setError('')
    api<TicketEvent[]>('/tickets/' + ticket.id + '/events', { signal: controller.signal })
      .then(setEvents)
      .catch(error => { if (!controller.signal.aborted) setError(message(error)) })
    return () => controller.abort()
  }, [ticket.id, attempt])

  if (error) return <p className="error" role="alert">{error} <button className="link" onClick={() => retry(attempt + 1)}>Повторить</button></p>
  if (!events) return <p role="status">Загрузка истории…</p>
  if (!events.length) return <p>Событий пока нет.</p>
  return <ol className="timeline">
    {events.map(event => <li key={event.id}>
      <strong>{event.event_type === 'created' ? 'Обращение зарегистрировано' : 'Обращение закрыто'}</strong>
      <time dateTime={event.created_at}>{dateTime(event.created_at)}</time>
    </li>)}
  </ol>
}

function App() {
  const [section, setSection] = useState(currentSection)
  const [data, setData] = useState<{ clients: Client[]; tickets: Ticket[]; archivedClients: Client[]; archivedTickets: Ticket[] }>()
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [notice, setNotice] = useState('')
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<TicketStatus | 'all'>('all')
  const [filteredTickets, setFilteredTickets] = useState<{ status: TicketStatus; tickets?: Ticket[]; error?: string }>()
  const [archiveKind, setArchiveKind] = useState<'tickets' | 'clients'>('tickets')
  const [editor, setEditor] = useState<EditorState>()
  const [selected, setSelected] = useState<Entry>()
  const [action, setAction] = useState<{ type: 'close' | 'archive'; entry: Entry }>()
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')
  const pendingAction = useRef(false)

  const clients = data?.clients ?? []
  const tickets = data?.tickets ?? []
  const archivedTickets = data?.archivedTickets ?? []
  const allClients = new Map([...clients, ...(data?.archivedClients ?? [])].map(client => [client.id, client]))
  const clientName = (id: number) => allClients.get(id)?.name ?? 'Клиент №' + id
  const pageTitle = navigation.find(item => item.id === section)?.label ?? 'Обзор'
  const clientsView = section === 'clients' || (section === 'archive' && archiveKind === 'clients')
  const activeStatus = section === 'tickets' && status !== 'all' ? status : null
  const filterResult = filteredTickets?.status === activeStatus ? filteredTickets : undefined
  const filterLoading = activeStatus !== null && !filterResult
  const registryLoading = loading || filterLoading
  const entries = section === 'overview' ? tickets.slice(0, 6)
    : section === 'clients' ? clients
    : section === 'events' ? [...tickets, ...archivedTickets].sort((a, b) => b.id - a.id)
    : section === 'archive' ? (clientsView ? data?.archivedClients ?? [] : archivedTickets)
    : activeStatus ? filterResult?.tickets ?? [] : tickets
  const search = query.trim().toLocaleLowerCase('ru')
  const visible = entries.filter(entry => {
    const values = isTicket(entry)
      ? [entry.title, entry.description, clientName(entry.client_id), String(entry.id)]
      : [entry.name, entry.email, entry.company, String(entry.id)]
    return values.some(value => value?.toLocaleLowerCase('ru').includes(search))
  })

  async function refresh() {
    setLoading(true)
    setLoadError('')
    try {
      const [clients, tickets, archivedClients, archivedTickets] = await Promise.all([
        api<Client[]>('/clients'), api<Ticket[]>('/tickets'),
        api<Client[]>('/clients?archived=true'), api<Ticket[]>('/tickets?archived=true'),
      ])
      setData({ clients, tickets, archivedClients, archivedTickets })
    } catch (error) {
      setLoadError(message(error))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refresh()
    const navigate = () => {
      setSection(currentSection())
      setQuery('')
      setStatus('all')
    }
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])

  useEffect(() => {
    if (!activeStatus) return
    const controller = new AbortController()
    setFilteredTickets(undefined)
    api<Ticket[]>('/tickets?status=' + activeStatus, { signal: controller.signal })
      .then(tickets => {
        if (!controller.signal.aborted) setFilteredTickets({ status: activeStatus, tickets })
      })
      .catch(error => {
        if (!controller.signal.aborted) setFilteredTickets({ status: activeStatus, error: message(error) })
      })
    return () => controller.abort()
  }, [activeStatus, data])

  useEffect(() => {
    if (!notice) return
    const timeout = window.setTimeout(() => setNotice(''), 5000)
    return () => window.clearTimeout(timeout)
  }, [notice])

  function showEditor(next: EditorState) {
    setNotice('')
    setEditor(next)
  }

  async function applyAction() {
    if (!action || pendingAction.current) return
    pendingAction.current = true
    setBusy(true)
    setActionError('')
    try {
      const kind = isTicket(action.entry) ? 'tickets' : 'clients'
      await api('/' + kind + '/' + action.entry.id + '/' + action.type, { method: 'POST' })
      setNotice(action.type === 'close' ? 'Обращение закрыто. Событие добавлено в историю.' : 'Запись перемещена в архив.')
      setAction(undefined)
      await refresh()
    } catch (error) {
      setActionError(message(error))
    } finally {
      pendingAction.current = false
      setBusy(false)
    }
  }

  function recordActions(entry: Entry) {
    const ticket = isTicket(entry) ? entry : undefined
    if (entry.archived_at || section === 'events') return null
    function confirm(type: 'close' | 'archive') {
      setNotice('')
      setActionError('')
      setAction({ type, entry })
    }
    return <div className="row-actions">
      {ticket?.status !== 'closed' && <button className="icon-btn" title="Изменить" aria-label="Изменить" onClick={() => {
        if (isTicket(entry)) showEditor({ kind: 'tickets', entry })
        else showEditor({ kind: 'clients', entry })
      }}><Pencil size={16}/></button>}
      {ticket && ticket.status !== 'closed' && <button className="icon-btn" title="Закрыть обращение" aria-label="Закрыть обращение" onClick={() => confirm('close')}><CircleCheck size={17}/></button>}
      <button className="icon-btn" title="В архив" aria-label="В архив" onClick={() => confirm('archive')}><Archive size={16}/></button>
    </div>
  }

  const showActions = section !== 'events' && section !== 'archive'
  const hasNewTicket = section === 'tickets' || section === 'overview'
  const stateText = registryLoading ? 'Загрузка записей…'
    : loadError || filterResult?.error ? 'Реестр недоступен.'
    : search || status !== 'all' ? 'По этому запросу ничего не найдено.'
    : section === 'archive' ? 'Архив пуст.'
    : section === 'events' ? 'История появится после регистрации обращения.'
    : clientsView ? 'Клиентов пока нет.' : 'Обращений пока нет.'

  return <>
    <a className="skip" href="#workspace" onClick={event => {
      event.preventDefault()
      document.getElementById('workspace')?.focus()
    }}>Перейти к содержимому</a>
    <div className="shell">
      <aside className="sidebar">
        <a className="brand" href="#overview"><Building2 size={20}/><span>MiniCRM</span></a>
        <nav aria-label="Разделы MiniCRM">
          <div className="nav-caption"><Folder size={15}/> Рабочая область</div>
          <ul>{navigation.map(({ id, label, icon: Icon }) => <li key={id}>
            <a href={'#' + id} aria-current={section === id ? 'page' : undefined}><Icon size={17}/><span>{label}</span></a>
          </li>)}</ul>
        </nav>
        <div className="access-note"><strong>Учебная доска</strong><span>Общий доступ. Используйте вымышленные данные.</span></div>
      </aside>

      <main id="workspace" className="workspace" tabIndex={-1}>
        <div className="topline">Рабочая область <ChevronRight size={14}/> <span>{pageTitle}</span></div>
        <div className="content">
          <header className="page-head">
            <h1>{pageTitle}</h1>
            <div className="page-actions">
              <button className="btn" onClick={refresh} disabled={loading}><RefreshCcw size={15}/> Обновить</button>
              {section === 'clients' && <button className="btn primary" onClick={() => showEditor({ kind: 'clients' })}><Plus size={17}/> Новый клиент</button>}
              {hasNewTicket && (data && !clients.length
                ? <a className="btn primary" href="#clients"><UsersRound size={17}/> Перейти к клиентам</a>
                : <button className="btn primary" disabled={!data} onClick={() => showEditor({ kind: 'tickets' })}><Plus size={17}/> Новое обращение</button>)}
            </div>
          </header>

          {loadError && <p className="error" role="alert">{loadError}{data && ' Показаны последние полученные данные.'}</p>}
          {filterResult?.error && !loadError && <p className="error" role="alert">{filterResult.error}</p>}
          <div role="status">{notice && <p className="success"><CircleCheck size={17}/>{notice}</p>}</div>

          {section === 'overview' && <>
            <dl className="summary">
              <div><dt>Клиенты</dt><dd>{data ? clients.length : '—'}</dd></div>
              <div><dt>Открыто</dt><dd>{data ? tickets.filter(ticket => ticket.status === 'open').length : '—'}</dd></div>
              <div><dt>В работе</dt><dd>{data ? tickets.filter(ticket => ticket.status === 'in_progress').length : '—'}</dd></div>
              <div><dt>Закрыто</dt><dd>{data ? tickets.filter(ticket => ticket.status === 'closed').length : '—'}</dd></div>
            </dl>
            <div className="section-head"><h2>Последние обращения</h2><a href="#tickets">Все обращения <ChevronRight size={15}/></a></div>
          </>}

          <section className="registry" aria-label={pageTitle} aria-busy={registryLoading}>
            {section === 'archive' && <div className="switch" aria-label="Тип архивных записей">
              <button aria-pressed={!clientsView} onClick={() => { setArchiveKind('tickets'); setQuery('') }}>Обращения</button>
              <button aria-pressed={clientsView} onClick={() => { setArchiveKind('clients'); setQuery('') }}>Клиенты</button>
            </div>}
            {section !== 'overview' && <div className="filters">
              <label className="search"><Search size={16}/><input aria-label="Поиск" placeholder={clientsView ? 'Имя, почта или организация' : 'Тема, номер или клиент'} value={query} onChange={event => setQuery(event.target.value)}/></label>
              {section === 'tickets' && <select aria-label="Статус" value={status} onChange={event => setStatus(event.target.value as typeof status)}>
                <option value="all">Все статусы</option>
                {(Object.keys(statusLabel) as TicketStatus[]).map(key => <option value={key} key={key}>{statusLabel[key]}</option>)}
              </select>}
            </div>}
            {loading && data && <div className="registry-footer" role="status">Обновление записей…</div>}
            {visible.length > 0 ? <div className="table-scroll">
              <table>
                <thead><tr>
                  <th scope="col">№</th><th scope="col">{clientsView ? 'Клиент' : 'Тема обращения'}</th>
                  <th scope="col">{clientsView ? 'Организация' : 'Клиент'}</th>
                  {!clientsView && <><th scope="col">Статус</th><th scope="col">Приоритет</th></>}
                  <th scope="col">{section === 'archive' ? 'В архиве с' : 'Создано'}</th>
                  {showActions && <th scope="col">Действия</th>}
                </tr></thead>
                <tbody>{visible.map(entry => {
                  const ticket = isTicket(entry)
                  const recordDate = entry.archived_at ?? entry.created_at
                  return <tr key={entry.id}>
                    <td className="record-id">№ {entry.id}</td>
                    <th scope="row" className="record-name"><button className="link" onClick={() => setSelected(entry)}>{ticket ? entry.title : entry.name}</button>
                      <span className="secondary">{ticket ? entry.description.replace(/\s+/g, ' ').trim() : entry.email}</span></th>
                    <td data-label={ticket ? 'Клиент' : 'Организация'}>{ticket ? clientName(entry.client_id) : entry.company || '—'}</td>
                    {ticket && <><td data-label="Статус"><Badge status={entry.status}/></td><td data-label="Приоритет" className={'priority ' + entry.priority}>{priorityLabel[entry.priority]}</td></>}
                    <td data-label={section === 'archive' ? 'В архиве с' : 'Создано'} className="record-date"><time dateTime={recordDate}>{date(recordDate)}</time></td>
                    {showActions && <td className="actions-cell">{recordActions(entry)}</td>}
                  </tr>
                })}</tbody>
              </table>
            </div> : <div className="empty" role="status">{stateText}
              {!loading && data && !clients.length && hasNewTicket && !search && status === 'all' && <p>Добавьте клиента, чтобы зарегистрировать обращение.</p>}
            </div>}
            {data && !registryLoading && !filterResult?.error && <footer className="registry-footer">Показано записей: {visible.length}</footer>}
          </section>
        </div>
      </main>
    </div>

    {selected && <Overlay drawer title={isTicket(selected) ? 'Обращение №' + selected.id : 'Клиент №' + selected.id} onDismiss={() => setSelected(undefined)}>
      <div className="record-detail">
        <h3>{isTicket(selected) ? selected.title : selected.name}</h3>
        {isTicket(selected) && <Badge status={selected.status}/>}
        {isTicket(selected) && selected.description && <p className="description">{selected.description}</p>}
        <dl>
          {isTicket(selected) ? <>
            <div><dt>Клиент</dt><dd>{clientName(selected.client_id)}</dd></div>
            <div><dt>Приоритет</dt><dd>{priorityLabel[selected.priority]}</dd></div>
          </> : <>
            <div><dt>Электронная почта</dt><dd>{selected.email}</dd></div>
            <div><dt>Организация</dt><dd>{selected.company || '—'}</dd></div>
          </>}
          <div><dt>Создано</dt><dd>{dateTime(selected.created_at)}</dd></div>
          {selected.archived_at && <div><dt>В архиве с</dt><dd>{dateTime(selected.archived_at)}</dd></div>}
        </dl>
        {isTicket(selected) && <><h3 className="history-title">История событий</h3><Events key={selected.id} ticket={selected}/></>}
      </div>
    </Overlay>}

    {editor && <Editor model={editor} clients={clients} onDismiss={() => setEditor(undefined)} onSaved={() => {
      setNotice(editor.entry ? 'Изменения сохранены.' : 'Запись создана.')
      setEditor(undefined)
      void refresh()
    }}/>}
    {action && <Overlay title={action.type === 'close' ? 'Закрыть обращение?' : 'Переместить запись в архив?'} busy={busy} onDismiss={() => setAction(undefined)}>
      <div className="confirm-body">
        <p>{isTicket(action.entry) ? action.entry.title : action.entry.name}</p>
        <p className="muted">{action.type === 'close' ? 'Запись останется в реестре. Закрытое обращение нельзя редактировать.' : 'Запись будет доступна в разделе «Архив».'}</p>
        {actionError && <p className="error" role="alert">{actionError}</p>}
      </div>
      <footer className="overlay-actions">
        <button className="btn" disabled={busy} onClick={() => setAction(undefined)}>Отмена</button>
        <button className="btn primary" disabled={busy} onClick={applyAction}>{busy ? 'Выполняется…' : action.type === 'close' ? 'Закрыть обращение' : 'В архив'}</button>
      </footer>
    </Overlay>}
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)
