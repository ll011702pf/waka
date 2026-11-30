'use client'

import { ArrowRight, X } from 'lucide-react'

export interface AskUserDialogProps {
  open: boolean
  question: string
  options: string[]
  submitting?: boolean
  onSelect: (answer: string) => Promise<void> | void
  onClose: () => void
}

const DEFAULT_OPTIONS = ['继续推进完整方案', '仅输出当前阶段摘要']

/**
 * 输入框上方内联人机确认选项条（非阻塞，主流 Agent 交互形态）
 */
export function AskUserDialog({
  open,
  question,
  options,
  submitting = false,
  onSelect,
  onClose,
}: AskUserDialogProps) {
  if (!open) return null

  const displayOptions = options.length > 0 ? options : DEFAULT_OPTIONS

  const handleChoose = async (value: string) => {
    const trimmed = value.trim()
    if (!trimmed || submitting) return
    await onSelect(trimmed)
  }

  return (
    <div className="mb-2 rounded-xl border border-gray-200 bg-white px-3.5 py-2.5 shadow-sm animate-in fade-in slide-in-from-bottom-2 duration-200">
      <div className="flex items-start justify-between gap-2 mb-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="relative flex size-2 shrink-0">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75" />
            <span className="relative inline-flex rounded-full size-2 bg-blue-500" />
          </span>
          <span className="text-xs font-medium text-gray-800 shrink-0">需要您的确认</span>
          {question && (
            <span className="text-xs text-gray-500 truncate" title={question}>
              · {question}
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="收起快捷选项"
          className="text-gray-400 hover:text-gray-600 p-0.5 rounded cursor-pointer shrink-0"
        >
          <X className="size-3.5" />
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {displayOptions.map((option, idx) => (
          <button
            key={`${option}-${idx}`}
            type="button"
            disabled={submitting}
            onClick={() => handleChoose(option)}
            className={
              idx === 0
                ? 'inline-flex items-center gap-1.5 rounded-lg bg-gray-900 hover:bg-gray-800 text-white text-xs font-medium px-3 py-1.5 transition-colors cursor-pointer disabled:opacity-50'
                : 'inline-flex items-center gap-1.5 rounded-lg border border-gray-200 bg-gray-50 hover:bg-gray-100 text-gray-700 text-xs font-medium px-3 py-1.5 transition-colors cursor-pointer disabled:opacity-50'
            }
          >
            <span>{option}</span>
            <ArrowRight className="size-3 opacity-70" />
          </button>
        ))}
        <span className="text-[11px] text-gray-400 ml-auto">
          也可直接在下方输入框回复
        </span>
      </div>
    </div>
  )
}
