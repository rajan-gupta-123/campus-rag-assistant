import type { HubScope, Source } from './api'

export interface ChatTurn {
  id: string
  question: string
  createdAt?: number
  answer?: string
  sources?: Source[]
  responseTimeMs?: number
  error?: string
}

export function getChatStorageKey(userId: string, hub: HubScope): string {
  return `scholarvault.chat.${userId}.${hub}`
}

export function getFeedbackAskedKey(userId: string, hub: HubScope): string {
  return `scholarvault.feedback-asked.${userId}.${hub}`
}

export function loadChatHistory(storageKey: string): ChatTurn[] {
  try {
    const raw = window.sessionStorage.getItem(storageKey)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.filter(
      (item): item is ChatTurn =>
        typeof item === 'object' &&
        item !== null &&
        typeof item.id === 'string' &&
        typeof item.question === 'string',
    )
  } catch {
    return []
  }
}

export function saveChatHistory(storageKey: string, turns: ChatTurn[]): void {
  try {
    if (turns.length === 0) {
      window.sessionStorage.removeItem(storageKey)
    } else {
      window.sessionStorage.setItem(storageKey, JSON.stringify(turns))
    }
  } catch {
    // Ignore storage quota or privacy-mode errors.
  }
}

export function hasFeedbackBeenAsked(userId: string, hub: HubScope): boolean {
  try {
    return window.sessionStorage.getItem(getFeedbackAskedKey(userId, hub)) === '1'
  } catch {
    return false
  }
}

export function markFeedbackAsked(userId: string, hub: HubScope, asked = true): void {
  try {
    const key = getFeedbackAskedKey(userId, hub)
    if (asked) {
      window.sessionStorage.setItem(key, '1')
    } else {
      window.sessionStorage.removeItem(key)
    }
  } catch {
    // Ignore storage errors.
  }
}

export function hasAnsweredTurn(turns: ChatTurn[]): boolean {
  return turns.some((turn) => turn.answer !== undefined)
}

export function clearUserSessionStorage(): void {
  try {
    Object.keys(window.sessionStorage)
      .filter((key) =>
        key.startsWith('scholarvault.chat.') ||
        key.startsWith('scholarvault.session-uploads.') ||
        key.startsWith('scholarvault.feedback-asked.'),
      )
      .forEach((key) => window.sessionStorage.removeItem(key))
  } catch {
    // Ignore storage errors on sign-out.
  }
}
