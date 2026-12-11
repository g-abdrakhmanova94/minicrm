export type Section = 'overview' | 'tickets' | 'clients' | 'events' | 'archive'
export type TicketStatus = 'open' | 'in_progress' | 'closed'
export type Priority = 'low' | 'normal' | 'high'

interface RecordFields {
  id: number
  created_at: string
  archived_at: string | null
}

export interface Client extends RecordFields {
  name: string
  email: string
  company: string | null
}

export interface Ticket extends RecordFields {
  title: string
  client_id: number
  description: string
  status: TicketStatus
  priority: Priority
  closed_at: string | null
}

export interface TicketEvent {
  id: number
  event_type: 'created' | 'closed'
  created_at: string
}

export type Entry = Client | Ticket
export const isTicket = (entry: Entry): entry is Ticket => 'client_id' in entry
export const statusLabel: Record<TicketStatus, string> = {
  open: 'Открыто', in_progress: 'В работе', closed: 'Закрыто',
}
export const priorityLabel: Record<Priority, string> = {
  low: 'Низкий', normal: 'Обычный', high: 'Высокий',
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api' + path, { headers: { 'Content-Type': 'application/json' }, ...options })
  const data = await response.json().catch(() => null)
  if (response.ok && data !== null) return data
  const detail = data?.detail
  if (typeof detail === 'string') throw new Error(detail)
  if (Array.isArray(detail)) throw new Error('Проверьте значения в полях формы.')
  throw new Error('Сервер не ответил. Повторите попытку.')
}

export function message(error: unknown) {
  return error instanceof Error && error.name !== 'TypeError'
    ? error.message
    : 'Не удалось связаться с сервером. Повторите попытку.'
}

export function date(value: string) {
  return new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium' }).format(new Date(value))
}

export function dateTime(value: string) {
  return new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}