// Thin API client for the EchoVision FastAPI backend.
const BASE = import.meta.env.VITE_API_BASE || ''
const V1 = `${BASE}/api/v1`

async function parseError(res) {
  try {
    const body = await res.json()
    if (typeof body.detail === 'string') return body.detail
    return JSON.stringify(body.detail ?? body)
  } catch {
    return res.statusText || `HTTP ${res.status}`
  }
}

async function request(path, options = {}) {
  const res = await fetch(`${V1}${path}`, options)
  if (!res.ok) throw new Error(await parseError(res))
  if (res.status === 204) return null
  return res.json()
}

export const api = {
  health: () => request('/health'),
  config: () => request('/config'),
  jobs: () => request('/jobs'),
  job: (id) => request(`/jobs/${id}`),
  results: (id) => request(`/jobs/${id}/results`),
  deleteJob: (id) => request(`/jobs/${id}`, { method: 'DELETE' }),
  translationLanguages: () => request('/translation/languages'),
  translations: (id) => request(`/jobs/${id}/translations`),
  translate: (id, target) =>
    request(`/jobs/${id}/translations`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target }),
    }),
  feedback: (id, body) =>
    request(`/jobs/${id}/feedback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  videoUrl: (id) => `${V1}/jobs/${id}/video`,
  thumbnailUrl: (id) => `${V1}/jobs/${id}/thumbnail`,
  frameUrl: (id, name, annotated = true) => `${V1}/jobs/${id}/frames/${name}?annotated=${annotated}`,
  reportUrl: (id, format = 'pdf') => `${V1}/jobs/${id}/report?format=${format}`,

  // XHR so we can report upload progress.
  upload(file, options, onProgress) {
    return new Promise((resolve, reject) => {
      const form = new FormData()
      form.append('file', file)
      if (options) form.append('options', JSON.stringify(options))
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${V1}/videos`)
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total)
      xhr.onload = () => {
        let body = null
        try { body = JSON.parse(xhr.responseText) } catch { /* not JSON */ }
        if (xhr.status >= 200 && xhr.status < 300) resolve(body)
        else reject(new Error(typeof body?.detail === 'string' ? body.detail
          : body?.detail ? JSON.stringify(body.detail) : `Upload failed (HTTP ${xhr.status})`))
      }
      xhr.onerror = () => reject(new Error('Network error: is the backend running on port 8000?'))
      xhr.send(form)
    })
  },
}

const OPTIONS_KEY = 'echovision.analysisOptions'
export const loadOptions = () => {
  try { return JSON.parse(localStorage.getItem(OPTIONS_KEY)) || null } catch { return null }
}
export const saveOptions = (o) => localStorage.setItem(OPTIONS_KEY, JSON.stringify(o))
export const clearOptions = () => localStorage.removeItem(OPTIONS_KEY)
