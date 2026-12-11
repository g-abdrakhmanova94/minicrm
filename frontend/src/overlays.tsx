import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { X } from 'lucide-react'
import { api, isTicket, message, priorityLabel, type Client, type Entry, type Ticket, type Priority } from './types'

export type EditorState = { kind: 'clients'; entry?: Client } | { kind: 'tickets'; entry?: Ticket }

export function Overlay({ title, children, onDismiss, drawer = false, busy = false }: {
  title: string; children: ReactNode; onDismiss: () => void; drawer?: boolean; busy?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = ref.current
    if (!node) return
    const opener = document.activeElement
    node.showModal()
    node.focus()
    return () => {
      node.close()
      if (opener instanceof HTMLElement) opener.focus()
    }
  }, [])

  return <dialog ref={ref} tabIndex={-1} aria-labelledby="overlay-title" className={drawer ? 'drawer' : 'modal'}
    onCancel={event => { event.preventDefault(); if (!busy) onDismiss() }}
    onClick={event => { if (!busy && event.target === event.currentTarget) onDismiss() }}>
    <div className="overlay-body">
      <header className="overlay-head">
        <h2 id="overlay-title">{title}</h2>
        <button className="icon-btn" type="button" aria-label="Закрыть окно" onClick={onDismiss} disabled={busy}><X size={20}/></button>
      </header>
      {children}
    </div>
  </dialog>
}

export function Editor({ model, clients, onDismiss, onSaved }: {
  model: EditorState; clients: Client[]; onDismiss: () => void; onSaved: (entry: Entry) => void
}) {
  const entry = model.entry
  const ticket = entry && isTicket(entry) ? entry : undefined
  const client = entry && !isTicket(entry) ? entry : undefined
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const formLocked = useRef(false)
  const title = model.kind === 'clients'
    ? (entry ? 'Изменить клиента' : 'Новый клиент')
    : (entry ? 'Изменить обращение' : 'Новое обращение')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (formLocked.current) return
    formLocked.current = true
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    if (model.kind === 'clients') fields.company ||= ''
    setError('')
    setBusy(true)
    try {
      const result = await api<Entry>('/' + model.kind + (entry ? '/' + entry.id : ''), {
        method: entry ? 'PATCH' : 'POST',
        body: JSON.stringify(fields),
      })
      onSaved(result)
    } catch (error) {
      setError(message(error))
    } finally {
      formLocked.current = false
      setBusy(false)
    }
  }
  return <Overlay title={title} onDismiss={onDismiss} busy={busy}>
    <form onSubmit={submit} aria-busy={busy}>
      <fieldset className="form-fields" disabled={busy}>
        {model.kind === 'clients' ? <>
          <label>Имя клиента<input autoComplete="off" name="name" required maxLength={120} defaultValue={client?.name}/></label>
          <label>Электронная почта<input autoComplete="off" type="email" name="email" required maxLength={254} defaultValue={client?.email}/></label>
          <label>Организация<input name="company" maxLength={120} defaultValue={client?.company ?? ''}/></label>
        </> : <>
          {!ticket && <label>Клиент<select name="client_id" required defaultValue="">
            <option value="">Выберите клиента</option>
            {clients.map(item => <option value={item.id} key={item.id}>{item.name}{item.company ? ' · ' + item.company : ''}</option>)}
          </select></label>}
          <label>Тема обращения<input name="title" required maxLength={160} defaultValue={ticket?.title}/></label>
          <label>Описание<textarea name="description" rows={4} maxLength={4000} defaultValue={ticket?.description}/></label>
          <div className="form-pair">
            <label>Приоритет<select name="priority" defaultValue={ticket?.priority ?? 'normal'}>
              {(Object.keys(priorityLabel) as Priority[]).map(key => <option value={key} key={key}>{priorityLabel[key]}</option>)}
            </select></label>
            {ticket && <label>Статус<select name="status" defaultValue={ticket.status}>
              <option value="open">Открыто</option><option value="in_progress">В работе</option>
            </select></label>}
          </div>
        </>}
        {error && <p className="error" role="alert">{error}</p>}
      </fieldset>
      <footer className="overlay-actions">
        <button className="btn" type="button" onClick={onDismiss} disabled={busy}>Отмена</button>
        <button className="btn primary" disabled={busy}>{busy ? 'Сохранение…' : 'Сохранить'}</button>
      </footer>
    </form>
  </Overlay>
}