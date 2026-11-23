// Hero background: layered, glowing sound waves that drift and "breathe".
// Drawn on a <canvas> with requestAnimationFrame. It pauses when scrolled out of view
// or when the tab is hidden (saves CPU for analyses), and draws one still frame when
// the OS asks for reduced motion.
import { useEffect, useRef } from 'react'
import { useReducedMotion } from 'framer-motion'

const YELLOW = '#faff69'
const VIOLET = '#a78bfa'
// amp: fraction of canvas height; freq: cycles across the width; speed: rad/s
const WAVES = [
  { color: YELLOW, alpha: 0.95, width: 2.4, glow: 18, amp: 0.26, freq: 2.2, speed: 1.1, phase: 0.0, breath: 0.55, fill: true },
  { color: YELLOW, alpha: 0.45, width: 1.6, glow: 0, amp: 0.2, freq: 3.1, speed: -0.8, phase: 1.3, breath: 0.7 },
  { color: VIOLET, alpha: 0.7, width: 1.8, glow: 12, amp: 0.22, freq: 1.6, speed: 0.6, phase: 2.4, breath: 0.45 },
  { color: VIOLET, alpha: 0.3, width: 1.2, glow: 0, amp: 0.16, freq: 4.2, speed: -1.3, phase: 3.7, breath: 0.9 },
  { color: YELLOW, alpha: 0.18, width: 1.0, glow: 0, amp: 0.12, freq: 5.3, speed: 1.6, phase: 5.1, breath: 1.1 },
]

export default function HeroWave({ className = '' }) {
  const ref = useRef(null)
  const reduce = useReducedMotion()

  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas.getContext('2d')
    const dpr = Math.min(2, window.devicePixelRatio || 1)
    let w = 0
    let h = 0
    let raf = 0
    let visible = true
    const start = performance.now()

    const yAt = (wv, u, t, amp) => {
      const env = Math.pow(Math.sin(Math.PI * u), 2.2) // taper to zero at both ends
      const wobble = 0.85 + 0.15 * Math.sin(u * 9 + t * 0.7)
      return h / 2 + amp * env * wobble * Math.sin(u * Math.PI * 2 * wv.freq + t * wv.speed + wv.phase)
    }

    const draw = (t) => {
      ctx.clearRect(0, 0, w, h)
      for (const wv of WAVES) {
        const amp = h * wv.amp * (0.78 + 0.22 * Math.sin(t * wv.breath + wv.phase))
        ctx.beginPath()
        for (let x = 0; x <= w; x += 3) {
          const y = yAt(wv, x / w, t, amp)
          if (x === 0) ctx.moveTo(x, y)
          else ctx.lineTo(x, y)
        }
        ctx.globalAlpha = wv.alpha
        ctx.lineWidth = wv.width
        ctx.strokeStyle = wv.color
        ctx.shadowColor = wv.color
        ctx.shadowBlur = wv.glow
        ctx.stroke()
        if (wv.fill) {
          // soft "waveform body" between the main wave and its mirror image
          ctx.beginPath()
          for (let x = 0; x <= w; x += 4) ctx.lineTo(x, yAt(wv, x / w, t, amp))
          for (let x = w; x >= 0; x -= 4) ctx.lineTo(x, h - yAt(wv, x / w, t, amp))
          ctx.closePath()
          ctx.shadowBlur = 0
          ctx.globalAlpha = 0.06
          ctx.fillStyle = wv.color
          ctx.fill()
        }
      }
      ctx.globalAlpha = 1
      ctx.shadowBlur = 0
    }

    const loop = (now) => {
      draw((now - start) / 1000)
      raf = requestAnimationFrame(loop)
    }
    const play = () => { if (!reduce && visible && !raf) raf = requestAnimationFrame(loop) }
    const pause = () => { cancelAnimationFrame(raf); raf = 0 }

    const resize = () => {
      const r = canvas.getBoundingClientRect()
      w = r.width
      h = r.height
      canvas.width = Math.round(w * dpr)
      canvas.height = Math.round(h * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      draw(reduce ? 1.2 : (performance.now() - start) / 1000)
    }
    const ro = new ResizeObserver(resize)
    ro.observe(canvas)
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; visible ? play() : pause() })
    io.observe(canvas)
    resize()
    play()
    return () => { pause(); ro.disconnect(); io.disconnect() }
  }, [reduce])

  return <canvas ref={ref} aria-hidden className={`block h-full w-full ${className}`} />
}
