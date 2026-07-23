import type { MarketEmotion } from '../api/types'

const EMOTION_LABELS: Record<MarketEmotion, { label: string; color: string; bg: string }> = {
  ice: { label: '冰点', color: '#3b82f6', bg: '#dbeafe' },
  repair: { label: '修复', color: '#06b6d4', bg: '#cffafe' },
  advance: { label: '主升', color: '#d92f3d', bg: '#fff0f1' },
  climax: { label: '高潮', color: '#b91c1c', bg: '#fee2e2' },
  high_volatility: { label: '高位震荡', color: '#d97706', bg: '#fef3c7' },
  retreat: { label: '退潮', color: '#6b7280', bg: '#f3f4f6' },
  unknown: { label: '未知', color: '#6b7280', bg: '#f3f4f6' },
}

export function EmotionBadge({ emotion }: { emotion: MarketEmotion }) {
  const cfg = EMOTION_LABELS[emotion] ?? EMOTION_LABELS.unknown
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '6px',
        padding: '4px 10px',
        borderRadius: '6px',
        fontWeight: 700,
        fontSize: '13px',
        color: cfg.color,
        background: cfg.bg,
      }}
    >
      <span
        style={{
          width: '8px',
          height: '8px',
          borderRadius: '50%',
          background: cfg.color,
        }}
      />
      {cfg.label}
    </span>
  )
}

export function MetricCard({
  label,
  value,
  sub,
  tone = 'neutral',
}: {
  label: string
  value: string | number
  sub?: string
  tone?: 'rise' | 'fall' | 'neutral'
}) {
  const borderColor =
    tone === 'rise' ? 'var(--rise)' : tone === 'fall' ? 'var(--fall)' : '#cbd3df'
  return (
    <article
      className="metric-card"
      style={{ borderTopColor: borderColor }}
    >
      <span>{label}</span>
      <strong>{value}</strong>
      {sub && <small>{sub}</small>}
    </article>
  )
}

export function LoadingSpinner({ text = '加载中...' }: { text?: string }) {
  return (
    <div style={{ display: 'grid', placeItems: 'center', padding: '40px', color: 'var(--muted)' }}>
      <div style={{ fontSize: '14px' }}>{text}</div>
    </div>
  )
}

export function ErrorBox({ message }: { message: string }) {
  return (
    <div
      style={{
        padding: '16px',
        margin: '12px 0',
        borderRadius: '8px',
        background: 'var(--rise-soft)',
        color: 'var(--rise)',
        fontSize: '13px',
      }}
    >
      {message}
    </div>
  )
}
