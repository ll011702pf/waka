'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import { Activity, Bot, ChevronDown, ChevronRight, RefreshCw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { ScrollArea } from '@/components/ui/scroll-area'
import { sessionApi, type SessionDebugInfo } from '@/lib/api/session'
import type { SSEEventData, StepEvent, ToolEvent, PlanEvent } from '@/lib/api/types'
import { toast } from 'sonner'

export interface SessionDebugDialogProps {
  sessionId?: string
  events?: SSEEventData[]
}

function formatNumber(n: number): string {
  return n.toLocaleString('zh-CN')
}

function MessageCard({
  index,
  msg,
}: {
  index: number
  msg: NonNullable<SessionDebugInfo['memories'][string]>[number]
}) {
  const [expanded, setExpanded] = useState(false)
  const role = msg.role || 'unknown'
  const roleColors: Record<string, string> = {
    system: 'bg-purple-100 text-purple-700',
    user: 'bg-blue-100 text-blue-700',
    assistant: 'bg-emerald-100 text-emerald-700',
    tool: 'bg-amber-100 text-amber-700',
  }
  const contentText =
    typeof msg.content === 'string'
      ? msg.content
      : msg.content != null
        ? JSON.stringify(msg.content, null, 2)
        : ''
  const toolNames = msg.tool_calls?.map((t) => t.function?.name).filter(Boolean) || []
  const preview = contentText.slice(0, 140).replace(/\s+/g, ' ')
  const isLong = contentText.length > 140 || Boolean(msg.reasoning_content) || toolNames.length > 0

  return (
    <div className="rounded-lg border border-gray-200 bg-white p-2.5 text-xs">
      <div
        className={`flex items-center justify-between gap-2 ${isLong ? 'cursor-pointer' : ''}`}
        onClick={() => isLong && setExpanded((v) => !v)}
      >
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-gray-400 font-mono">#{index + 1}</span>
          <span className={`px-1.5 py-0.5 rounded font-medium ${roleColors[role] || 'bg-gray-100 text-gray-700'}`}>
            {role}
          </span>
          {msg.function_name && (
            <span className="text-amber-700 font-mono truncate">{msg.function_name}</span>
          )}
          {toolNames.length > 0 && (
            <span className="text-emerald-700 font-mono truncate">
              → {toolNames.join(', ')}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2 flex-shrink-0 text-gray-400">
          <span>{contentText.length} 字符</span>
          {isLong && (expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />)}
        </div>
      </div>

      {!expanded && preview && (
        <p className="mt-1.5 text-gray-600 line-clamp-2 break-all">{preview}</p>
      )}

      {expanded && (
        <div className="mt-2 space-y-2 border-t border-gray-100 pt-2">
          {msg.reasoning_content && (
            <div>
              <div className="text-[11px] font-medium text-gray-500 mb-1">Reasoning:</div>
              <pre className="whitespace-pre-wrap break-words rounded bg-gray-50 p-2 font-mono text-[11px] text-gray-600">
                {msg.reasoning_content}
              </pre>
            </div>
          )}
          {msg.tool_calls && msg.tool_calls.length > 0 && (
            <div>
              <div className="text-[11px] font-medium text-gray-500 mb-1">Tool Calls:</div>
              <pre className="whitespace-pre-wrap break-words rounded bg-emerald-50 p-2 font-mono text-[11px] text-emerald-800">
                {JSON.stringify(msg.tool_calls, null, 2)}
              </pre>
            </div>
          )}
          {contentText && (
            <pre className="whitespace-pre-wrap break-words rounded bg-gray-50 p-2 font-mono text-[11px] text-gray-700">
              {contentText}
            </pre>
          )}
        </div>
      )}
    </div>
  )
}

export function SessionDebugDialog({ sessionId, events = [] }: SessionDebugDialogProps) {
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<SessionDebugInfo | null>(null)
  const [tab, setTab] = useState<'agents' | 'usages' | 'memories'>('agents')
  const [selectedAgent, setSelectedAgent] = useState<string>('react')

  const agentSummary = useMemo(() => {
    const usages = data?.usages || []
    const statsFor = (name: string) => {
      const list = usages.filter((u) => u.agent === name)
      return {
        calls: list.length,
        tokens: list.reduce((s, u) => s + (u.total_tokens || 0), 0),
        durationMs: list.reduce((s, u) => s + (u.duration_ms || 0), 0),
      }
    }

    // 从 events 提取最新计划步骤与每个步骤的状态
    const stepMap = new Map<string, { id: string; description: string; status: string }>()
    let planUpdates = 0
    const a2aTasks: Array<{ id: string; target: string; query: string; status: string }> = []

    for (const ev of events) {
      if (ev.type === 'plan') {
        planUpdates += 1
        const p = ev.data as PlanEvent
        for (const st of p.steps || []) {
          stepMap.set(st.id, {
            id: st.id,
            description: st.description,
            status: st.status || 'pending',
          })
        }
      } else if (ev.type === 'step') {
        const s = ev.data as StepEvent
        stepMap.set(s.id, {
          id: s.id,
          description: s.description,
          status: s.status || 'running',
        })
      } else if (ev.type === 'tool') {
        const t = ev.data as ToolEvent
        if (t.name === 'a2a' && t.status === 'calling') {
          const args = (t.function_args || {}) as Record<string, unknown>
          a2aTasks.push({
            id: String(t.tool_call_id || t.event_id || a2aTasks.length + 1),
            target: String(args.agent_id || args.name || t.function_name || 'A2A Agent'),
            query: String(args.query || args.message || JSON.stringify(args)),
            status: String(t.status || ''),
          })
        }
      }
    }

    const plannerStats = statsFor('planner')
    const reactStats = statsFor('react')
    const hasPlanner = plannerStats.calls > 0 || (data?.memories?.planner?.length || 0) > 0 || planUpdates > 0
    const hasReact = reactStats.calls > 0 || (data?.memories?.react?.length || 0) > 0 || stepMap.size > 0
    const activeCount = (hasPlanner ? 1 : 0) + (hasReact ? 1 : 0) + a2aTasks.length

    return {
      activeCount,
      plannerStats,
      reactStats,
      planUpdates,
      steps: Array.from(stepMap.values()),
      a2aTasks,
    }
  }, [data, events])

  const fetchDebug = useCallback(async () => {
    if (!sessionId) return
    setLoading(true)
    try {
      const res = await sessionApi.getSessionDebug(sessionId)
      setData(res)
      const agents = Object.keys(res.memories || {})
      if (agents.length > 0 && !agents.includes(selectedAgent)) {
        setSelectedAgent(agents[0])
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '获取调试信息失败')
    } finally {
      setLoading(false)
    }
  }, [sessionId, selectedAgent])

  useEffect(() => {
    if (open) {
      fetchDebug()
    }
  }, [open, fetchDebug])

  if (!sessionId) return null

  const agents = Object.keys(data?.memories || {})
  const currentMessages = data?.memories?.[selectedAgent] || []

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          className="cursor-pointer flex-shrink-0"
          title="Token 消耗与上下文"
          aria-label="Token 消耗与上下文"
        >
          <Activity size={16} />
        </Button>
      </DialogTrigger>
      <DialogContent className="max-w-3xl sm:max-w-3xl">
        <DialogHeader>
          <div className="flex items-center justify-between pr-6">
            <DialogTitle>Token 消耗与每轮上下文</DialogTitle>
            <Button
              variant="outline"
              size="sm"
              onClick={fetchDebug}
              disabled={loading}
              className="h-7 gap-1 text-xs cursor-pointer"
            >
              <RefreshCw size={12} className={loading ? 'animate-spin' : ''} />
              刷新
            </Button>
          </div>
        </DialogHeader>

        {/* 汇总卡片 */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <div className="rounded-lg border bg-gray-50 p-2.5">
            <div className="text-[11px] text-gray-500">总 Token（{data?.summary.total_calls ?? 0} 次调用）</div>
            <div className="text-base font-semibold text-gray-900 mt-0.5">
              {formatNumber(data?.summary.total_tokens ?? 0)}
            </div>
          </div>
          <div className="rounded-lg border bg-gray-50 p-2.5">
            <div className="text-[11px] text-gray-500">输入 Prompt</div>
            <div className="text-base font-semibold text-gray-900 mt-0.5">
              {formatNumber(data?.summary.prompt_tokens ?? 0)}
            </div>
          </div>
          <div className="rounded-lg border bg-gray-50 p-2.5">
            <div className="text-[11px] text-gray-500">输出 Completion</div>
            <div className="text-base font-semibold text-gray-900 mt-0.5">
              {formatNumber(data?.summary.completion_tokens ?? 0)}
            </div>
          </div>
          <div className="rounded-lg border bg-emerald-50 border-emerald-200 p-2.5">
            <div className="text-[11px] text-emerald-700">缓存命中（命中率）</div>
            <div className="text-base font-semibold text-emerald-800 mt-0.5">
              {formatNumber(data?.summary.cached_tokens ?? 0)}
              <span className="text-xs font-normal ml-1">
                ({data?.summary.cache_hit_rate ?? 0}%)
              </span>
            </div>
          </div>
        </div>

        {/* Tab 切换 */}
        <div className="flex items-center justify-between border-b pb-2">
          <div className="flex gap-1">
            <Button
              variant={tab === 'agents' ? 'default' : 'ghost'}
              size="sm"
              className="h-7 text-xs cursor-pointer"
              onClick={() => setTab('agents')}
            >
              Agent 分工 ({agentSummary.activeCount})
            </Button>
            <Button
              variant={tab === 'usages' ? 'default' : 'ghost'}
              size="sm"
              className="h-7 text-xs cursor-pointer"
              onClick={() => setTab('usages')}
            >
              每轮 Token 明细 ({data?.usages.length ?? 0})
            </Button>
            <Button
              variant={tab === 'memories' ? 'default' : 'ghost'}
              size="sm"
              className="h-7 text-xs cursor-pointer"
              onClick={() => setTab('memories')}
            >
              上下文消息 ({agents.reduce((n, k) => n + (data?.memories?.[k]?.length || 0), 0)})
            </Button>
          </div>

          {tab === 'memories' && agents.length > 0 && (
            <div className="flex gap-1">
              {agents.map((ag) => (
                <Button
                  key={ag}
                  variant={selectedAgent === ag ? 'secondary' : 'ghost'}
                  size="sm"
                  className="h-7 text-xs cursor-pointer"
                  onClick={() => setSelectedAgent(ag)}
                >
                  {ag} ({data?.memories?.[ag]?.length ?? 0})
                </Button>
              ))}
            </div>
          )}
        </div>

        <ScrollArea className="h-[420px] pr-2">
          {tab === 'agents' ? (
            <div className="space-y-3">
              {/* PlannerAgent */}
              <div className="rounded-lg border bg-white p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Bot size={15} className="text-indigo-600" />
                    <span className="font-semibold text-gray-900">PlannerAgent（规划智能体）</span>
                    <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700">
                      拆解任务 & 动态重规划
                    </span>
                  </div>
                  <span className="text-gray-500">
                    {agentSummary.plannerStats.calls} 次调用 · {formatNumber(agentSummary.plannerStats.tokens)} tokens · {(agentSummary.plannerStats.durationMs / 1000).toFixed(2)}s
                  </span>
                </div>
                <p className="mt-2 text-gray-600">
                  共生成/更新计划 {agentSummary.planUpdates} 次，拆解出 {agentSummary.steps.length} 个执行子任务交给 ReActAgent。
                </p>
              </div>

              {/* ReActAgent */}
              <div className="rounded-lg border bg-white p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Bot size={15} className="text-emerald-600" />
                    <span className="font-semibold text-gray-900">ReActAgent（执行智能体）</span>
                    <span className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700">
                      工具执行 & 结果汇总
                    </span>
                  </div>
                  <span className="text-gray-500">
                    {agentSummary.reactStats.calls} 次调用 · {formatNumber(agentSummary.reactStats.tokens)} tokens · {(agentSummary.reactStats.durationMs / 1000).toFixed(2)}s
                  </span>
                </div>
                {agentSummary.steps.length > 0 ? (
                  <div className="mt-2.5 space-y-1.5">
                    <div className="text-[11px] font-medium text-gray-500">接到的子任务列表：</div>
                    {agentSummary.steps.map((st, idx) => {
                      const statusColors: Record<string, string> = {
                        completed: 'bg-emerald-50 text-emerald-700',
                        running: 'bg-blue-50 text-blue-700',
                        failed: 'bg-red-50 text-red-700',
                        pending: 'bg-gray-100 text-gray-600',
                      }
                      return (
                        <div key={`${st.id}-${idx}`} className="flex items-start justify-between gap-2 rounded border border-gray-100 bg-gray-50 p-2">
                          <div className="text-gray-700">
                            <span className="font-mono text-gray-400 mr-1.5">#{st.id}</span>
                            {st.description}
                          </div>
                          <span className={`px-1.5 py-0.5 rounded flex-shrink-0 ${statusColors[st.status] || 'bg-gray-100 text-gray-600'}`}>
                            {st.status}
                          </span>
                        </div>
                      )
                    })}
                  </div>
                ) : (
                  <p className="mt-2 text-gray-500">暂无分配子任务</p>
                )}
              </div>

              {/* A2A 远程子 Agent（若有调用） */}
              {agentSummary.a2aTasks.length > 0 && (
                <div className="rounded-lg border bg-white p-3 text-xs">
                  <div className="flex items-center gap-2">
                    <Bot size={15} className="text-amber-600" />
                    <span className="font-semibold text-gray-900">A2A 远程子 Agent（{agentSummary.a2aTasks.length} 次委派）</span>
                  </div>
                  <div className="mt-2 space-y-1.5">
                    {agentSummary.a2aTasks.map((task) => (
                      <div key={task.id} className="rounded border border-amber-100 bg-amber-50/50 p-2">
                        <div className="font-medium text-amber-800">{task.target}</div>
                        <div className="mt-0.5 text-gray-700 break-all">{task.query}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : tab === 'usages' ? (
            data?.usages && data.usages.length > 0 ? (
              <div className="space-y-2">
                {data.usages.map((u, idx) => {
                  const hitRate = u.prompt_tokens > 0 ? Math.round((u.cached_tokens / u.prompt_tokens) * 100) : 0
                  return (
                    <div key={`${u.agent}-${u.turn}-${idx}`} className="rounded-lg border p-2.5 text-xs bg-white">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-gray-400">#{idx + 1}</span>
                          <span className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 font-medium">
                            {u.agent}
                          </span>
                          <span className="text-gray-500 font-mono">{u.model}</span>
                          <span className="text-gray-400">· 上下文 {u.message_count} 条</span>
                        </div>
                        <span className="text-gray-500">{(u.duration_ms / 1000).toFixed(2)}s</span>
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-gray-600">
                        <span>总计: <strong className="text-gray-900">{formatNumber(u.total_tokens)}</strong></span>
                        <span>输入: {formatNumber(u.prompt_tokens)}</span>
                        <span>输出: {formatNumber(u.completion_tokens)}</span>
                        <span className="text-emerald-700">
                          缓存命中: {formatNumber(u.cached_tokens)} ({hitRate}%)
                        </span>
                      </div>
                    </div>
                  )
                })}
              </div>
            ) : (
              <div className="py-12 text-center text-sm text-gray-500">
                暂无 Token 消耗记录（旧会话无历史用量，新发送任务后即可查看）
              </div>
            )
          ) : currentMessages.length > 0 ? (
            <div className="space-y-2">
              {currentMessages.map((msg, idx) => (
                <MessageCard key={idx} index={idx} msg={msg} />
              ))}
            </div>
          ) : (
            <div className="py-12 text-center text-sm text-gray-500">
              暂无上下文消息记录
            </div>
          )}
        </ScrollArea>
      </DialogContent>
    </Dialog>
  )
}
