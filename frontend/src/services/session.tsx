// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Which kind of server this page talks to, and who is signed in.
//
// Local servers report mode "local": every feature is shown, exactly as in a
// local installation. Public servers report mode "public": administrative
// controls are hidden and features that need an account say so.

import { type ReactNode, createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import type { SessionInfo } from "../types/api";
import { API_BASE, api } from "./api";

export interface SessionState {
  /** null until the server has answered (or if it cannot be reached). */
  info: SessionInfo | null;
  isPublic: boolean;
  signedIn: boolean;
  /** Local mode, or signed in on a public server: may create datasets and jobs. */
  canCreate: boolean;
  refresh: () => void;
}

const LOCAL_DEFAULT: SessionState = {
  info: null,
  isPublic: false,
  signedIn: false,
  canCreate: true,
  refresh: () => undefined,
};

/** Exported so tests and previews can supply a session directly. */
export const SessionContext = createContext<SessionState>(LOCAL_DEFAULT);

export function deriveSession(info: SessionInfo | null, refresh: () => void, deployed = API_BASE !== ""): SessionState {
  // Until the server answers, a deployed build (one with an API address) is
  // treated as public, so administrative controls never flash on screen.
  const isPublic = info ? info.mode === "public" : deployed;
  const signedIn = Boolean(info?.signed_in);
  return { info, isPublic, signedIn, canCreate: !isPublic || signedIn, refresh };
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [info, setInfo] = useState<SessionInfo | null>(null);

  const refresh = useCallback(() => {
    api
      .session()
      .then(setInfo)
      .catch(() => setInfo(null));
  }, []);
  useEffect(refresh, [refresh]);

  const value = useMemo(() => deriveSession(info, refresh), [info, refresh]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionState {
  return useContext(SessionContext);
}
