import { useEffect, useRef, useState, useCallback } from 'react'
import useAuthStore from '../store/authStore'

const BASE_DELAY = 1000
const MAX_DELAY = 30000

export default function useWebSocket(branchId) {
  const [data, setData] = useState(null)
  const [isConnected, setIsConnected] = useState(false)
  const [lastUpdate, setLastUpdate] = useState(null)
  const wsRef = useRef(null)
  const retryDelayRef = useRef(BASE_DELAY)
  const reconnectTimerRef = useRef(null)
  const mountedRef = useRef(true)

  const { accessToken, isAuthenticated } = useAuthStore()

  const connect = useCallback(() => {
    if (!branchId || !isAuthenticated || !accessToken) return
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const token = accessToken || localStorage.getItem('access_token')
    if (!token) return

    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const host = window.location.host
    const url = `${protocol}://${host}/ws/dashboard/${branchId}?token=${encodeURIComponent(token)}`

    const ws = new WebSocket(url)
    wsRef.current = ws

    ws.onopen = () => {
      if (!mountedRef.current) return
      setIsConnected(true)
      retryDelayRef.current = BASE_DELAY
    }

    ws.onmessage = (event) => {
      if (!mountedRef.current) return
      try {
        const msg = JSON.parse(event.data)
        if (msg.type === 'ping') return
        setData(msg)
        setLastUpdate(new Date())
      } catch {
        // ignore malformed messages
      }
    }

    ws.onerror = () => {
      if (!mountedRef.current) return
      setIsConnected(false)
    }

    ws.onclose = (event) => {
      if (!mountedRef.current) return
      setIsConnected(false)

      // Don't reconnect on auth failures
      if (event.code === 4001 || event.code === 4003) return

      reconnectTimerRef.current = setTimeout(() => {
        if (!mountedRef.current) return
        retryDelayRef.current = Math.min(retryDelayRef.current * 2, MAX_DELAY)
        connect()
      }, retryDelayRef.current)
    }
  }, [branchId, isAuthenticated, accessToken])

  useEffect(() => {
    mountedRef.current = true
    connect()

    return () => {
      mountedRef.current = false
      clearTimeout(reconnectTimerRef.current)
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
    }
  }, [connect])

  return { data, isConnected, lastUpdate }
}
