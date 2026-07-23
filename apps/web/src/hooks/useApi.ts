import { useCallback, useEffect, useState } from 'react'

type State<T> =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'error'; error: string }
  | { status: 'success'; data: T }

export function useApi<T>(
  fetcher: () => Promise<T>,
  deps: unknown[] = [],
): State<T> & { refetch: () => void } {
  const [state, setState] = useState<State<T>>({ status: 'idle' })

  const run = useCallback(() => {
    setState({ status: 'loading' })
    fetcher()
      .then((data) => setState({ status: 'success', data }))
      .catch((err: unknown) =>
        setState({ status: 'error', error: err instanceof Error ? err.message : String(err) }),
      )
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  useEffect(() => {
    run()
  }, [run])

  return { ...state, refetch: run }
}

export function useHealth() {
  return useApi(getHealth)
}

import { getHealth } from '../api/client'
