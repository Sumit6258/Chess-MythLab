// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useEffect, useRef, useState } from "react";

import { api } from "../services/api";
import type { JobsResponse } from "../types/api";
import { isActive } from "./logic";

const ACTIVE_POLL_MS = 2000;
const IDLE_POLL_MS = 10000;

/** Identifies the set of jobs and their states; any change means stored results may have changed too. */
export function jobsSignature(res: JobsResponse): string {
  return res.jobs.map((j) => `${j.id}:${j.status}`).join(",");
}

/**
 * Poll the job list: every 2 seconds while a job is active, every 10 seconds otherwise.
 * `onChange` runs whenever any job changes status. A short job can go from queued to
 * completed between two polls, so counting active jobs would miss it.
 */
export function useJobs(onChange: () => void) {
  const [jobs, setJobs] = useState<JobsResponse | null>(null);
  const signature = useRef("");
  const callback = useRef(onChange);
  callback.current = onChange;

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;
    const tick = () => {
      api
        .jobs()
        .then((res) => {
          if (stopped) return;
          setJobs(res);
          const next = jobsSignature(res);
          if (next !== signature.current) callback.current();
          signature.current = next;
          timer = setTimeout(tick, res.jobs.some(isActive) ? ACTIVE_POLL_MS : IDLE_POLL_MS);
        })
        .catch(() => {
          if (!stopped) timer = setTimeout(tick, IDLE_POLL_MS);
        });
    };
    tick();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);

  return [jobs, setJobs] as const;
}
