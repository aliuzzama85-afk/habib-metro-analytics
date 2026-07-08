import { useState, useRef, useEffect } from 'react'
import { MessageSquare, X, Send, Bot, User, Loader2, Sparkles } from 'lucide-react'
import clsx from 'clsx'
import useAuth from '../../hooks/useAuth'
import { chatApi } from '../../api/chatApi'

const ROLE_SUGGESTIONS = {
  BRANCH_MANAGER: [
    'How is my branch performing this month?',
    'What is our current NPL ratio?',
    'Show me footfall trends for this week',
    'How many new accounts were opened recently?',
  ],
  REGIONAL_SUPERVISOR: [
    'Which branch has the highest deposits in my region?',
    'What is the regional complaint rate?',
    'Compare NPL ratios across my branches',
    'What are the footfall patterns in my region?',
  ],
  EXECUTIVE: [
    'What is the company-wide deposit growth?',
    'Which region is performing best?',
    'What is our overall NPL ratio?',
    'Summarize the last 30 days performance',
  ],
  ADMIN: [
    'What is the company-wide performance summary?',
    'Which branches have the highest complaints?',
    'What is the overall CASA ratio?',
    'Summarize deposit trends across all branches',
  ],
  ANALYST: [
    'What is the company-wide deposit growth?',
    'Which branches have the best CASA ratio?',
    'What are the footfall trends?',
    'Summarize the last 30 days performance',
  ],
}

const ROLE_GREETING = {
  BRANCH_MANAGER:      'I can help you understand your branch performance, footfall trends, and key metrics.',
  REGIONAL_SUPERVISOR: 'I can give you insights across all branches in your region.',
  EXECUTIVE:           'I have access to company-wide analytics and can answer any performance questions.',
  ADMIN:               'I have access to all branch data and can help with any analytics queries.',
  ANALYST:             'I can help you analyze performance trends and metrics across the bank.',
}

// ── lightweight markdown renderer (no extra packages) ────────────────────────
function renderInline(text) {
  const parts = []
  const regex = /(\*\*(.+?)\*\*|`(.+?)`)/g
  let last = 0, match
  while ((match = regex.exec(text)) !== null) {
    if (match.index > last) parts.push(text.slice(last, match.index))
    if (match[0].startsWith('**'))
      parts.push(<strong key={match.index} style={{ color: '#e8faf2', fontWeight: 600 }}>{match[2]}</strong>)
    else
      parts.push(<code key={match.index} style={{ background: 'rgba(0,0,0,0.35)', borderRadius: 3, padding: '0 3px', fontFamily: 'monospace' }}>{match[3]}</code>)
    last = match.index + match[0].length
  }
  if (last < text.length) parts.push(text.slice(last))
  return parts
}

function renderMarkdown(text) {
  const lines  = text.split('\n')
  const result = []
  let listItems = [], listType = null

  const flushList = () => {
    if (!listItems.length) return
    const Tag = listType === 'ol' ? 'ol' : 'ul'
    result.push(
      <Tag key={result.length} style={{ paddingLeft: 14, margin: '4px 0', listStyleType: listType === 'ol' ? 'decimal' : 'disc' }}>
        {listItems.map((item, i) => (
          <li key={i} style={{ marginBottom: 2 }}>{renderInline(item)}</li>
        ))}
      </Tag>
    )
    listItems = []; listType = null
  }

  for (const line of lines) {
    const bullet = line.match(/^[-*]\s+(.+)/)
    const num    = line.match(/^\d+\.\s+(.+)/)
    if (bullet) { listType = 'ul'; listItems.push(bullet[1]); continue }
    if (num)    { listType = 'ol'; listItems.push(num[1]);    continue }
    flushList()
    if (line.trim() === '') { result.push(<div key={result.length} style={{ height: 4 }} />); continue }
    result.push(<p key={result.length} style={{ margin: '1px 0' }}>{renderInline(line)}</p>)
  }
  flushList()
  return result
}

function Message({ msg }) {
  const isUser = msg.role === 'user'
  return (
    <div className={clsx('flex gap-2.5 mb-3', isUser ? 'flex-row-reverse' : 'flex-row')}>
      <div
        className="flex-shrink-0 w-6 h-6 rounded-full flex items-center justify-center"
        style={isUser
          ? { background: 'rgba(0,232,122,0.15)', border: '1px solid rgba(0,232,122,0.3)' }
          : { background: 'rgba(35,125,82,0.15)', border: '1px solid rgba(35,125,82,0.25)' }
        }
      >
        {isUser
          ? <User size={11} style={{ color: '#00e87a' }} />
          : <Bot size={11} style={{ color: '#a0c8b0' }} />
        }
      </div>
      <div
        className="max-w-[80%] px-3 py-2 rounded-xl text-xs leading-relaxed"
        style={isUser ? {
          background: 'linear-gradient(135deg, rgba(0,232,122,0.18), rgba(35,125,82,0.12))',
          border: '1px solid rgba(0,232,122,0.25)',
          borderTopRightRadius: 4,
          color: '#e8faf2',
        } : {
          background: 'rgba(7,20,12,0.8)',
          border: '1px solid rgba(35,125,82,0.18)',
          borderTopLeftRadius: 4,
          color: '#c8e4d4',
        }}
      >
        {isUser ? msg.content : renderMarkdown(msg.content)}
      </div>
    </div>
  )
}

export default function ChatPanel() {
  const { user } = useAuth()
  const [open, setOpen]       = useState(false)
  const [input, setInput]     = useState('')
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(false)
  const bottomRef = useRef(null)
  const inputRef  = useRef(null)

  const suggestions     = ROLE_SUGGESTIONS[user?.role] || ROLE_SUGGESTIONS.ANALYST
  const greeting        = ROLE_GREETING[user?.role]    || ROLE_GREETING.ANALYST
  const showSuggestions = history.length === 0

  useEffect(() => {
    if (open) setTimeout(() => inputRef.current?.focus(), 100)
  }, [open])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [history, loading])

  const sendMessage = async (text) => {
    const msg = text.trim()
    if (!msg || loading) return

    const userMsg    = { role: 'user', content: msg }
    const newHistory = [...history, userMsg]
    setHistory(newHistory)
    setInput('')
    setLoading(true)

    try {
      const historyForApi = newHistory.slice(-10).slice(0, -1).map(m => ({ role: m.role, content: m.content }))
      const data = await chatApi.sendMessage(msg, historyForApi)
      setHistory(h => [...h, { role: 'assistant', content: data.reply }])
    } catch (err) {
      const errMsg = err.response?.data?.detail || 'Something went wrong. Please try again.'
      setHistory(h => [...h, { role: 'assistant', content: errMsg }])
    } finally {
      setLoading(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage(input)
    }
  }

  return (
    <>
      {/* Floating trigger button */}
      <button
        onClick={() => setOpen(o => !o)}
        title="AI Assistant"
        className={clsx(
          'fixed bottom-6 right-6 z-50 rounded-full flex items-center justify-center transition-all duration-200',
          open && 'scale-90 opacity-0 pointer-events-none'
        )}
        style={{
          width: 52,
          height: 52,
          background: 'linear-gradient(135deg, #237d52, #1a5038)',
          border: '1px solid rgba(0,232,122,0.3)',
          boxShadow: '0 0 24px rgba(0,232,122,0.2), 0 8px 32px rgba(0,0,0,0.5)',
        }}
      >
        <Sparkles size={20} style={{ color: '#00e87a' }} />
      </button>

      {/* Chat panel */}
      <div
        className={clsx(
          'fixed bottom-6 right-6 z-50 flex flex-col rounded-2xl',
          'transition-all duration-200 origin-bottom-right',
          open ? 'scale-100 opacity-100' : 'scale-95 opacity-0 pointer-events-none',
        )}
        style={{
          width: 360,
          height: 520,
          background: 'rgba(2,10,5,0.97)',
          backdropFilter: 'blur(24px)',
          border: '1px solid rgba(35,125,82,0.3)',
          boxShadow: '0 24px 80px rgba(0,0,0,0.7), 0 0 40px rgba(0,232,122,0.05)',
        }}
      >
        {/* Header */}
        <div
          className="flex items-center justify-between px-4 py-3 rounded-t-2xl flex-shrink-0"
          style={{
            background: 'linear-gradient(135deg, rgba(35,125,82,0.3), rgba(26,80,56,0.2))',
            borderBottom: '1px solid rgba(0,232,122,0.12)',
          }}
        >
          <div className="flex items-center gap-2">
            <div
              className="w-7 h-7 rounded-lg flex items-center justify-center"
              style={{ background: 'rgba(0,232,122,0.15)', border: '1px solid rgba(0,232,122,0.3)' }}
            >
              <Bot size={14} style={{ color: '#00e87a' }} />
            </div>
            <div>
              <p className="font-display font-semibold text-xs text-vault-100 tracking-wide">Analytics Assistant</p>
              <p className="font-mono text-[9px] tracking-widest text-neon uppercase">Online · Llama 3.3 70B</p>
            </div>
          </div>
          <button
            onClick={() => setOpen(false)}
            className="p-1 rounded-lg text-vault-400 hover:text-vault-100 transition-colors"
            style={{ border: '1px solid rgba(35,125,82,0.2)' }}
          >
            <X size={14} />
          </button>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-4 py-4">
          {/* Greeting */}
          <div className="flex gap-2.5 mb-4">
            <div
              className="flex-shrink-0 w-6 h-6 rounded-full flex items-center justify-center"
              style={{ background: 'rgba(35,125,82,0.15)', border: '1px solid rgba(35,125,82,0.25)' }}
            >
              <Bot size={11} style={{ color: '#a0c8b0' }} />
            </div>
            <div
              className="max-w-[80%] px-3 py-2 rounded-xl text-xs leading-relaxed"
              style={{
                background: 'rgba(7,20,12,0.8)',
                border: '1px solid rgba(35,125,82,0.18)',
                borderTopLeftRadius: 4,
                color: '#c8e4d4',
              }}
            >
              Hello, {user?.full_name?.split(' ')[0]}! {greeting}
            </div>
          </div>

          {/* Suggestion chips */}
          {showSuggestions && (
            <div className="mb-4 flex flex-wrap gap-1.5">
              {suggestions.map(s => (
                <button
                  key={s}
                  onClick={() => sendMessage(s)}
                  className="text-[10px] px-2.5 py-1 rounded-full text-left transition-all duration-150"
                  style={{
                    background: 'rgba(0,232,122,0.06)',
                    border: '1px solid rgba(0,232,122,0.18)',
                    color: 'rgba(0,232,122,0.8)',
                  }}
                  onMouseEnter={e => {
                    e.currentTarget.style.background = 'rgba(0,232,122,0.12)'
                    e.currentTarget.style.borderColor = 'rgba(0,232,122,0.35)'
                    e.currentTarget.style.color = '#00e87a'
                  }}
                  onMouseLeave={e => {
                    e.currentTarget.style.background = 'rgba(0,232,122,0.06)'
                    e.currentTarget.style.borderColor = 'rgba(0,232,122,0.18)'
                    e.currentTarget.style.color = 'rgba(0,232,122,0.8)'
                  }}
                >
                  {s}
                </button>
              ))}
            </div>
          )}

          {/* Conversation */}
          {history.map((msg, i) => <Message key={i} msg={msg} />)}

          {/* Typing indicator */}
          {loading && (
            <div className="flex gap-2.5 mb-3">
              <div
                className="flex-shrink-0 w-6 h-6 rounded-full flex items-center justify-center"
                style={{ background: 'rgba(35,125,82,0.15)', border: '1px solid rgba(35,125,82,0.25)' }}
              >
                <Bot size={11} style={{ color: '#a0c8b0' }} />
              </div>
              <div
                className="px-3 py-2 rounded-xl flex items-center gap-1.5"
                style={{
                  background: 'rgba(7,20,12,0.8)',
                  border: '1px solid rgba(35,125,82,0.18)',
                  borderTopLeftRadius: 4,
                }}
              >
                <Loader2 size={12} className="animate-spin" style={{ color: '#00e87a' }} />
                <span className="font-mono text-[10px] text-vault-400">Thinking…</span>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Input area */}
        <div
          className="px-3 pb-3 pt-2.5 flex-shrink-0"
          style={{ borderTop: '1px solid rgba(35,125,82,0.15)' }}
        >
          <div
            className="flex items-end gap-2 rounded-xl px-3 py-2"
            style={{
              background: 'rgba(4,14,8,0.9)',
              border: '1px solid rgba(35,125,82,0.22)',
            }}
          >
            <textarea
              ref={inputRef}
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask about branch data, forecasts…"
              rows={1}
              className="flex-1 resize-none bg-transparent text-xs leading-relaxed outline-none"
              style={{ color: '#e8faf2', maxHeight: 80 }}
            />
            <button
              onClick={() => sendMessage(input)}
              disabled={!input.trim() || loading}
              className="flex-shrink-0 p-1.5 rounded-lg transition-all duration-150"
              style={input.trim() && !loading ? {
                background: 'linear-gradient(135deg, #237d52, #1a5038)',
                border: '1px solid rgba(0,232,122,0.3)',
                color: '#e8faf2',
              } : {
                background: 'rgba(35,125,82,0.1)',
                border: '1px solid rgba(35,125,82,0.15)',
                color: 'rgba(160,200,176,0.3)',
                cursor: 'not-allowed',
              }}
            >
              <Send size={13} />
            </button>
          </div>
          <p className="text-center font-mono text-[9px] tracking-widest text-vault-500 mt-2 uppercase">
            Powered by Groq · Llama 3.3 70B
          </p>
        </div>
      </div>
    </>
  )
}
