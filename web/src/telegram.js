const root = document.documentElement

export function telegramApp() {
  const tg = window.Telegram?.WebApp
  if (!tg) return null
  return tg.initData || tg.platform !== 'unknown' ? tg : null
}

/**
 * Telegram Mini App integration. Outside Telegram this is a no-op, so the same
 * build keeps working as a normal website and as an OBS browser source.
 */
export function initTelegram(path = location.pathname) {
  const tg = telegramApp()
  if (!tg) return null
  root.classList.add('tg-app')

  try { tg.ready() } catch {}
  try { if (!tg.isExpanded) tg.expand() } catch {}

  const syncHeight = () => {
    const height = tg.viewportStableHeight || tg.viewportHeight
    if (height) root.style.setProperty('--app-height', `${height}px`)
  }
  syncHeight()
  try {
    tg.onEvent('viewportChanged', event => {
      if (event?.isStateStable !== false) syncHeight()
    })
    tg.onEvent('activated', syncHeight)
  } catch {}

  const background = '#101013'
  try { tg.setHeaderColor(background) } catch {}
  try { tg.setBackgroundColor(background) } catch {}
  try { tg.setBottomBarColor(background) } catch {}

  const page = path.replace(/\/$/, '') || '/'
  if (page === '/host' || page.startsWith('/player/')) {
    try {
      tg.BackButton.show()
      tg.BackButton.onClick(() => {
        if (location.pathname !== '/') location.assign('/')
      })
    } catch {}
  } else {
    try { tg.BackButton.hide() } catch {}
  }
  return tg
}

export function notifyHaptic(type = 'success') {
  try { telegramApp()?.HapticFeedback?.notificationOccurred(type) } catch {}
}
