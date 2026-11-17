import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * Calls `fetcher` immediately and then every `intervalMs` while `active(data)`
 * returns true. Returns { data, error, loading, refresh }.
 */
export default function usePolling(fetcher, intervalMs, active = () => true, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const timer = useRef(null)
  const alive = useRef(true)

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(async () => {
    clearTimeout(timer.current)
    try {
      const d = await fetcher()
      if (!alive.current) return
      setData(d)
      setError(null)
      if (active(d)) timer.current = setTimeout(run, intervalMs)
    } catch (e) {
      if (!alive.current) return
      setError(e)
      timer.current = setTimeout(run, intervalMs * 2)
    } finally {
      if (alive.current) setLoading(false)
    }
  }, deps)

  useEffect(() => {
    alive.current = true
    setLoading(true)
    run()
    return () => {
      alive.current = false
      clearTimeout(timer.current)
    }
  }, [run])

  return { data, error, loading, refresh: run }
}
