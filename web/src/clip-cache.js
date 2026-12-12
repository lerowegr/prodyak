const cacheLimit = 40 * 1024 * 1024
const downloads = new Map()
let cachedBytes = 0

const backupOrigin = 'https://cdn.jsdelivr.net'
const backupRelease = `${backupOrigin}/gh/lerowegr/ct-budet-svobodno@5821e8ca9243ea897984fc8e01c4278ca511e3d2/episode/clips`
const bundledClips = new Set([
  '16aa3aa7509', '2b6aafbc4bc', '442b69de9d9', 'a8f5fe3a6d9', 'e7224148312',
  'tt-r20c2-01', 'tt-r20c3-01', 'tt-r20c4-01', 'tt-r20c5-01', 'tt-r20c6-01',
])

export const clipUrl = id => `/clips/${id}.mp4`
export const cachedClip = url => downloads.get(url)
export const backupClip = id => bundledClips.has(id) ? `${backupRelease}/${id}.mp4` : ''

export function preconnectBackup(youtube, backup) {
  const origin = youtube ? 'https://www.youtube.com' : backup && backupOrigin
  if (!origin || document.head.querySelector(`link[rel="preconnect"][href="${origin}"]`)) return
  const link = document.createElement('link')
  link.rel = 'preconnect'
  link.href = origin
  document.head.append(link)
}

export async function preloadClips(ids, signal) {
  for (const id of ids) {
    if (signal.aborted || cachedBytes >= cacheLimit) return
    const url = clipUrl(id)
    if (downloads.has(url)) continue

    const request = new AbortController()
    const cancel = () => request.abort()
    signal.addEventListener('abort', cancel, {once: true})
    const deadline = setTimeout(cancel, 20000)
    try {
      const response = await fetch(url, {signal: request.signal})
      const size = Number(response.headers.get('Content-Length'))
      if (response.status !== 200 || !size || size > cacheLimit - cachedBytes) continue
      const blob = await response.blob()
      if (!signal.aborted && blob.size === size) {
        downloads.set(url, URL.createObjectURL(blob))
        cachedBytes += size
      }
    } catch {
      // Playback can still stream the file or switch to its backup.
    } finally {
      cancel()
      clearTimeout(deadline)
      signal.removeEventListener('abort', cancel)
    }
  }
}
