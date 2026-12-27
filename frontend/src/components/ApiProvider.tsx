"use client";

import { useAuth } from "@clerk/nextjs";
import { createContext, useContext, useMemo } from "react";
import { makeApi, type TokenGetter } from "@/lib/api";

const TokenContext = createContext<TokenGetter | undefined>(undefined);

/** Inside ClerkProvider: hands Clerk's getToken to client components so their API calls carry the session token. */
export function ClerkTokenProvider({ children }: { children: React.ReactNode }) {
  const { getToken } = useAuth();
  return <TokenContext.Provider value={getToken}>{children}</TokenContext.Provider>;
}

export function useApi() {
  const getToken = useContext(TokenContext);
  return useMemo(() => makeApi(getToken), [getToken]);
}
