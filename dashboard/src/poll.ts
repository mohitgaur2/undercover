import { useEffect, useState } from "react";
import type { Status } from "./api";

export const POLL_MS = 2000;

export function unsettled(status: Status): boolean {
  return status === "waiting" || status === "in_progress";
}

export function usePoll(active: boolean): number {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(() => {
      setTick((t) => t + 1);
    }, POLL_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [active, tick]);
  return tick;
}
