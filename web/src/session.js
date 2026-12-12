import {ref, onMounted, onBeforeUnmount} from 'vue'

async function fetchWithTimeout(url, options) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 4500)
  try {
    return await fetch(url, {...options, signal:controller.signal})
  } finally {
    clearTimeout(timer)
  }
}

function startParam() {
  const raw = window.Telegram?.WebApp?.initDataUnsafe?.start_param
    || new URLSearchParams(location.search).get('tgWebAppStartParam')
    || ''
  const value = raw.replace(/^(?:key|host|seat[123]?|player[123]?)[_-]/i, '')
  return /^[A-Za-z0-9_-]{16,}$/.test(value) ? value : ''
}

function initialCredential(storageKey) {
  const query = new URLSearchParams(location.search)
  const hash = new URLSearchParams(location.hash.slice(1))
  const key = hash.get('key') || query.get('key') || ''
  let credential = key || startParam() || sessionStorage.getItem(storageKey) || ''
  if (key) {
    hash.delete('key')
    query.delete('key')
    const search = query.toString()
    const fragment = hash.toString()
    history.replaceState(null, '', location.pathname
      + (search ? '?' + search : '')
      + (fragment ? '#' + fragment : ''))
  }
  if (credential) sessionStorage.setItem(storageKey, credential)
  return credential
}

export function useSession(path) {
  const credentialKey = 'prodyak:' + path
  let credential = initialCredential(credentialKey)
  const state = ref(null), error = ref(''), online = ref(false), busy = ref(false)
  const protectedPage = path === '/host' || path.startsWith('/player/')
  const locked = ref(protectedPage && !credential)
  let socket, reconnect, fallback, disposed = false
  let reading = 0
  function headers() { return credential ? {Authorization: 'Bearer ' + credential} : {} }
  async function refresh() {
    const readingCredential = credential
    reading += 1
    try {
      const r = await fetchWithTimeout('/api/state', {headers:headers(), cache:'no-store'})
      if (readingCredential !== credential) return
      if (r.status === 403) throw new Error('Проверьте код доступа')
      if (!r.ok) throw new Error('Сервер недоступен')
      const next = await r.json()
      if (protectedPage && (path === '/host' ? next.role !== 'host' : next.role !== Number(path.split('/')[2])-1)) {
        throw new Error('Откройте ссылку для своего места')
      }
      if (!state.value || next.rev > state.value.rev || next.role !== state.value.role) state.value = next
      locked.value = false
      online.value = true
    } catch (e) {
      if (readingCredential !== credential) return
      online.value = false
      if (!state.value) {
        if (protectedPage && e.name !== 'AbortError' && !(e instanceof TypeError)) locked.value = true
        error.value = e instanceof TypeError || e.name === 'AbortError' ? 'Связь с сервером прервалась' : e.message
      }
    } finally {
      reading -= 1
    }
  }
  async function login(key) {
    credential = key.trim()
    sessionStorage.setItem(credentialKey, credential)
    error.value = ''
    await refresh()
  }
  function connect() {
    socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws')
    socket.onmessage = event => {
      if (!locked.value && (JSON.parse(event.data).rev !== state.value?.rev || !online.value)) refresh()
    }
    socket.onclose = () => {
      if (disposed) return
      reconnect = setTimeout(connect, 1200)
    }
  }
  async function act(op, data = {}) {
    if (busy.value || !state.value) return false
    busy.value = true
    error.value = ''
    const request_id = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      value => value.toString(16).padStart(2, '0')).join('')
    const options = {method:'POST', headers:{...headers(), 'Content-Type':'application/json'},
      body: JSON.stringify({rev:state.value.rev, op, data, request_id})}
    try {
      let r = await fetchWithTimeout('/api/action', options).catch(() => null)
      if (!r || r.status >= 500) r = await fetchWithTimeout('/api/action', options)
      if (!r.ok) {
        const detail = await r.json().catch(() => null)
        throw new Error(detail?.detail || 'Сервер не подтвердил команду')
      }
      await refresh()
      return true
    } catch (e) {
      error.value = e instanceof TypeError || e.name === 'AbortError'
        ? 'Связь прервалась. Проверьте текущее состояние игры.' : e.message
      await refresh()
      return false
    } finally { busy.value = false }
  }
  function wake() {
    if (disposed || document.visibilityState === 'hidden') return
    if (!locked.value) refresh()
    if (!socket || socket.readyState === WebSocket.CLOSED) {
      clearTimeout(reconnect)
      connect()
    }
  }
  onMounted(() => {
    if (path === '/') return
    if (!locked.value) refresh()
    connect()
    // Poll even with an open socket: proxies can leave a connection open without delivering events.
    fallback = setInterval(() => { if (!locked.value && !reading) refresh() }, 1000)
    document.addEventListener('visibilitychange', wake)
    window.addEventListener('online', wake)
    window.addEventListener('pageshow', wake)
  })
  onBeforeUnmount(() => {
    disposed = true
    clearTimeout(reconnect); clearInterval(fallback); socket?.close()
    document.removeEventListener('visibilitychange', wake)
    window.removeEventListener('online', wake)
    window.removeEventListener('pageshow', wake)
  })
  return {state,error,online,busy,locked,login,act}
}
