export function formatBytes(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function formatDate(value: string) {
  return new Date(value).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
}

export function toneForStatus(value: string) {
  if (['indexed', 'uploaded', 'completed', 'healthy', 'online'].includes(value)) return 'good'
  if (['failed', 'unhealthy'].includes(value)) return 'bad'
  if (['queued', 'processing', 'pending', 'degraded'].includes(value)) return 'warn'
  return 'neutral'
}
