import { useEffect, useState } from "react";

/** Load data when the component mounts or `load` changes. */
export function useData<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true;
    load().then(
      (value) => {
        if (current) setData(value);
      },
      () => {
        if (current) setFailed(true);
      },
    );
    return () => {
      current = false;
    };
  }, [load]);

  return { data, failed, setData };
}
