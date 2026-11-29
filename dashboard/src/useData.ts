import { useEffect, useState } from "react";

/** How often the live pages ask the backend for news. */
export const POLL_MS = 2000;

/** Load data when the component mounts or `load` changes, and again every `pollMs` if given. */
export function useData<T>(load: () => Promise<T>, pollMs = 0) {
  const [data, setData] = useState<T>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true;
    const fetchData = () => {
      load().then(
        (value) => {
          if (!current) return;
          setData(value);
          setFailed(false);
        },
        () => {
          if (current) setFailed(true);
        },
      );
    };
    fetchData();
    const timer = pollMs ? setInterval(fetchData, pollMs) : undefined;
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [load, pollMs]);

  return { data, failed, setData };
}
