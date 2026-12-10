import {ref, onMounted, onBeforeUnmount} from 'vue'

export function useSession(path) {
  const credentialKey = 'prodyak:' + path
  const hash = new URLSearchParams(location.hash.slice(1))
  let credential = hash.get('key') || sessionStorage.getItem(credentialKey) || ''
  if (hash.has('key')) {
    sessionStorage.setItem(credentialKey, credential)
    history.replaceState(null, '', location.pathname + location.search)
  }
  const state = ref(null), error = ref(''), online = ref(false), busy = ref(false)
  const protectedPage = path === '/host' || path.startsWith('/player/')
  const locked = ref(protectedPage && !credential)
  let socket, reconnect, fallback, disposed = false
  function headers() { return credential ? {Authorization: 'Bearer ' + credential} : {} }
  async function refresh() {
    try {
      const r = await fetch('/api/state', {headers:headers(), cache:'no-store'})
      if (r.status === 403) throw new Error('Проверьте код доступа')
      if (!r.ok) throw new Error('Сервер недоступен')
      const next = await r.json()
      if (protectedPage && (path === '/host' ? next.role !== 'host' : next.role !== Number(path.split('/')[2])-1)) {
        throw new Error('Откройте ссылку для своего места')
      }
      if (!state.value || next.rev >= state.value.rev) state.value = next
      locked.value = false
      online.value = true
    } catch (e) {
      online.value = false
      if (protectedPage && !state.value) locked.value = true
      error.value = e.message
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
      online.value = false
      reconnect = setTimeout(connect, 1200)
    }
  }
  async function act(op, data = {}) {
    if (busy.value || !state.value) return false
    busy.value = true
    error.value = ''
    try {
      const r = await fetch('/api/action', {method:'POST',
        headers:{...headers(), 'Content-Type':'application/json'},
        body: JSON.stringify({rev:state.value.rev, op, data})})
      if (!r.ok) throw new Error((await r.json()).detail)
      await refresh()
      return true
    } catch (e) {
      error.value = e.message
      await refresh()
      return false
    } finally { busy.value = false }
  }
  onMounted(() => {
    if (path === '/') return
    if (!locked.value) refresh()
    connect()
    fallback = setInterval(() => { if (!locked.value && socket.readyState !== WebSocket.OPEN) refresh() }, 2000)
  })
  onBeforeUnmount(() => {
    disposed = true
    clearTimeout(reconnect); clearInterval(fallback); socket?.close()
  })
  return {state,error,online,busy,locked,login,act}
}
