import { useCallback, useEffect, useState } from "react";

export function useLoad(loader, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const load = useCallback(async () => {
    try {
      const data = await loader();
      setState({ data, error: null, loading: false });
      return data;
    } catch (error) {
      setState((previous) => ({ ...previous, error: error.message, loading: false }));
      return null;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    setState((previous) => ({ ...previous, loading: true }));
    load();
  }, [load]);

  return { ...state, reload: load };
}
