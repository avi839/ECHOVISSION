// Shared motion primitives (scroll reveals, stagger, count-up, spotlight, marquee, hero bars).
// All of them respect the user's "reduce motion" OS setting via Framer Motion's hook.
import { Children, useEffect, useRef, useState } from 'react'
import { animate, motion, useInView, useReducedMotion, useScroll, useTransform } from 'framer-motion'

export const EASE = [0.22, 1, 0.36, 1]

export function Reveal({ children, delay = 0, y = 24, className = '', as = 'div' }) {
  const reduce = useReducedMotion()
  const M = motion[as]
  return (
    <M className={className}
      initial={reduce ? false : { opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: '-60px' }}
      transition={{ duration: 0.7, ease: EASE, delay }}>
      {children}
    </M>
  )
}

export function Stagger({ children, className = '', gap = 0.06, y = 16 }) {
  const reduce = useReducedMotion()
  return (
    <motion.div className={className} initial={reduce ? false : 'hidden'} whileInView="show"
      viewport={{ once: true, margin: '-40px' }}
      variants={{ show: { transition: { staggerChildren: gap } } }}>
      {Children.map(children, (c) => c && (
        <motion.div variants={{ hidden: { opacity: 0, y }, show: { opacity: 1, y: 0, transition: { duration: 0.55, ease: EASE } } }}
          className="h-full">
          {c}
        </motion.div>
      ))}
    </motion.div>
  )
}

export function CountUp({ value, duration = 1.2, decimals = 0, suffix = '' }) {
  const ref = useRef(null)
  const inView = useInView(ref, { once: true })
  const reduce = useReducedMotion()
  const [shown, setShown] = useState(reduce ? value : 0)
  useEffect(() => {
    if (!inView) return
    if (reduce) { setShown(value); return }
    const c = animate(0, value, { duration, ease: EASE, onUpdate: setShown })
    return () => c.stop()
  }, [inView, value, duration, reduce])
  return <span ref={ref}>{Number(shown).toFixed(decimals)}{suffix}</span>
}

// Radial highlight that follows the cursor inside the element.
export function Spotlight({ children, className = '', as: Tag = 'div', ...rest }) {
  const onMove = (e) => {
    const r = e.currentTarget.getBoundingClientRect()
    e.currentTarget.style.setProperty('--x', `${e.clientX - r.left}px`)
    e.currentTarget.style.setProperty('--y', `${e.clientY - r.top}px`)
  }
  return <Tag onMouseMove={onMove} className={`spotlight ${className}`} {...rest}>{children}</Tag>
}

export function Marquee({ items, reverse = false, duration = 45, render }) {
  const row = [...items, ...items]
  return (
    <div className="group/marquee marquee-mask overflow-hidden">
      <div className={`flex w-max gap-3 ${reverse ? 'animate-marquee-reverse' : 'animate-marquee'}`}
        style={{ '--marquee-duration': `${duration}s` }}>
        {row.map((it, i) => <div key={i} aria-hidden={i >= items.length}>{render(it)}</div>)}
      </div>
    </div>
  )
}

// Animated vertical bars behind the hero, echoing an audio level meter.
// They rise on load, then drift slowly; scrolling adds a small parallax.
const BARS = [0.42, 0.68, 0.5, 0.86, 0.6, 0.95, 0.74, 0.9, 0.55]
export function HeroBars() {
  const reduce = useReducedMotion()
  const { scrollY } = useScroll()
  const y = useTransform(scrollY, [0, 600], [0, 90])
  return (
    <motion.div aria-hidden style={reduce ? undefined : { y }}
      className="pointer-events-none absolute inset-y-0 right-0 hidden w-[58%] items-end justify-end gap-[2.2%] pr-[3%] lg:flex">
      {BARS.map((h, i) => (
        <motion.div key={i}
          className="w-[7.5%] rounded-t-sm bg-gradient-to-b from-ink-700/45 via-ink-800/35 to-transparent"
          initial={reduce ? false : { height: '0%', opacity: 0 }}
          animate={reduce ? { height: `${h * 85}%` } : {
            height: [`${h * 85}%`, `${Math.max(20, h * 85 - 10 - (i % 3) * 4)}%`, `${h * 85}%`],
            opacity: 1,
          }}
          transition={reduce ? undefined : {
            height: { duration: 7 + (i % 4), repeat: Infinity, ease: 'easeInOut', delay: 1.2 + i * 0.08 },
            opacity: { duration: 0.8, delay: 0.1 + i * 0.07 },
          }}
          style={{ height: `${h * 85}%` }}
        />
      ))}
    </motion.div>
  )
}

export function BottomGlow({ className = '' }) {
  return (
    <div aria-hidden className={`pointer-events-none absolute bottom-0 left-1/2 h-40 w-[70%] -translate-x-1/2 translate-y-1/2 animate-glow rounded-[100%] bg-brand-400/25 blur-3xl ${className}`} />
  )
}

export function PageTitle({ eyebrow, title, children, actions }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <Reveal y={14}>
        {eyebrow && <div className="eyebrow mb-2">{eyebrow}</div>}
        <h1 className="text-3xl font-bold tracking-tight text-white md:text-4xl">{title}</h1>
        {children && <p className="mt-2 max-w-2xl text-ink-400">{children}</p>}
      </Reveal>
      {actions && <Reveal y={14} delay={0.08}>{actions}</Reveal>}
    </div>
  )
}
