// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useEffect, useRef, useState } from "react";

import { api } from "../services/api";
import type { Job } from "../types/api";

const POLL_MS = 1500;

/** Follow one job until it finishes; `onDone` runs once with the final job. */
export function useJobWatch(jobId: string | null, onDone: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const done = useRef(onDone);
  done.current = onDone;

  useEffect(() => {
    if (!jobId) {
      setJob(null);
      return;
    }
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = () => {
      api
        .job(jobId)
        .then((next) => {
          if (stopped) return;
          setJob(next);
          if (next.status === "queued" || next.status === "running") timer = setTimeout(tick, POLL_MS);
          else done.current(next);
        })
        .catch(() => {
          if (!stopped) timer = setTimeout(tick, POLL_MS * 4);
        });
    };
    tick();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [jobId]);

  return job;
}
