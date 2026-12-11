export async function api(path, { method = 'GET', data, params, file, download = false } = {}) {
  const query = params ? '?' + new URLSearchParams(params) : ''
  const headers = {}
  const token = sessionStorage.getItem('libraryToken')
  if (token) headers.Authorization = 'Bearer ' + token
  let body
  if (file) {
    body = new FormData()
    body.append('file', file)
  } else if (data) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(data)
  }
  const response = await fetch('/api/v1' + path + query, { method, headers, body })
  if (response.status === 401 && path !== '/auth/login') window.dispatchEvent(new Event('library-session-expired'))
  if (download && response.ok) return response.blob()
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(payload.error || '请求失败，请检查服务状态')
  return payload
}
