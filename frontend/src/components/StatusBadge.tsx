export function StatusBadge({
  children,
  tone = 'neutral',
}: {
  children: string
  tone?: string
}) {
  return (
    <span className={`badge badge-${tone}`}>
      <span aria-hidden="true" />
      {children}
    </span>
  )
}
