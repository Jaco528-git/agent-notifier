import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const PYTHON_EXE = process.env.AGENT_NOTIFIER_PYTHON || '__PYTHON_EXE__'
const POPUP_SCRIPT = process.env.AGENT_NOTIFIER_SCRIPT || '__NOTIFIER_SCRIPT__'
const NOTIFY_REASONS = new Set(['completed', 'max-tokens', 'blocked', 'error'])

export const name = 'agent-notifier'

function resolveScriptPath() {
  if (POPUP_SCRIPT && !POPUP_SCRIPT.startsWith('__')) return POPUP_SCRIPT
  return path.resolve(__dirname, '..', 'agent_notifier.py')
}

function resolvePythonExe() {
  if (PYTHON_EXE && !PYTHON_EXE.startsWith('__')) return PYTHON_EXE
  return 'python'
}

function extractText(content) {
  if (typeof content === 'string') return content.trim()
  if (!Array.isArray(content)) return ''
  return content
    .filter((block) => block && block.type === 'text' && typeof block.text === 'string')
    .map((block) => block.text.trim())
    .filter(Boolean)
    .join(' ')
}

function isSubagentSession(session) {
  const header = session?.header
  if (!header) return false
  return header.origin === 'subagent' || (typeof header.delegationDepth === 'number' && header.delegationDepth > 0)
}

function sendPopup(payload) {
  try {
    const child = spawn(resolvePythonExe(), ['-X', 'utf8', resolveScriptPath(), '--hook', 'dsh'], {
      detached: true,
      windowsHide: true,
      stdio: ['pipe', 'ignore', 'ignore'],
    })
    child.on('error', () => {})
    if (child.stdin) {
      child.stdin.on('error', () => {})
      child.stdin.end(JSON.stringify(payload))
    }
    child.unref()
  } catch {
    // Keep notification hook failure isolated from the host runtime.
  }
}

function parseToolArgs(raw) {
  if (raw && typeof raw === 'object') return raw
  if (typeof raw === 'string' && raw.trim().startsWith('{')) {
    try {
      const parsed = JSON.parse(raw)
      if (parsed && typeof parsed === 'object') return parsed
    } catch {
      // Ignore malformed arguments JSON.
    }
  }
  return {}
}

export function handleSessionEvent(session, event, lastTexts, notify = sendPopup) {
  if (!session || !event) return false
  const sid = String(session.id ?? '')
  const basePayload = {
    cwd: typeof session.header?.cwd === 'string' ? session.header.cwd : '',
    session_id: sid,
    session_title: typeof session.header?.title === 'string' ? session.header.title : '',
    is_subagent: isSubagentSession(session),
  }

  if (event.type === 'assistant/message') {
    const text = extractText(event.data?.message?.content)
    if (text) lastTexts.set(sid, text)
    return false
  }

  if (event.type === 'approval/asked') {
    const d = event.data || {}
    const req = d.request && typeof d.request === 'object' ? d.request : d
    notify({
      ...basePayload,
      event_kind: 'approval',
      tool_name: String(req.tool || req.toolName || req.name || req.kind || ''),
      command: String(req.command || req.cmd || ''),
      file_path: String(req.path || req.filePath || ''),
      message: String(req.summary || req.message || req.reason || req.title || ''),
    })
    return true
  }

  if (event.type === 'tool/call') {
    const d = event.data || {}
    const toolName = String(d.name || d.tool || '')
    if (toolName === 'ask_user_question') {
      notify({
        ...basePayload,
        event_kind: 'decision',
        tool_name: toolName,
        tool_input: parseToolArgs(d.arguments ?? d.input),
      })
      return true
    }
    return false
  }

  if (event.type !== 'turn/end') return false

  const lastMessage = lastTexts.get(sid) || ''
  lastTexts.delete(sid)

  const reason = event.data?.reason
  const kind = typeof reason?.kind === 'string' ? reason.kind : ''
  if (!NOTIFY_REASONS.has(kind)) return false

  const errMsg = kind === 'error'
    ? String(reason?.error?.message || reason?.error?.code || 'Task ended with an error.')
    : ''

  notify({
    ...basePayload,
    reason: kind,
    error: errMsg,
    last_assistant_message: lastMessage,
  })
  return true
}

export function apply(ctx) {
  const lastTexts = new Map()
  ctx.on('session/event', (session, event) => {
    handleSessionEvent(session, event, lastTexts)
  })
  ctx.on('session/disposed', (session) => {
    if (session?.id != null) lastTexts.delete(String(session.id))
  })
}
