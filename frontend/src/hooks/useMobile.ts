import * as React from "react"

const MOBILE_BREAKPOINT = 768

export function useMediaBelow(breakpointPx: number): boolean {
  const [matches, setMatches] = React.useState<boolean>(() =>
    typeof window !== "undefined" ? window.innerWidth < breakpointPx : false,
  )

  React.useEffect(() => {
    const mql = window.matchMedia(`(max-width: ${breakpointPx - 1}px)`)
    const onChange = () => {
      setMatches(window.innerWidth < breakpointPx)
    }
    mql.addEventListener("change", onChange)
    setMatches(window.innerWidth < breakpointPx)
    return () => mql.removeEventListener("change", onChange)
  }, [breakpointPx])

  return matches
}

export function useIsMobile() {
  return useMediaBelow(MOBILE_BREAKPOINT)
}
