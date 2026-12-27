import { auth } from "@clerk/nextjs/server";
import { makeApi } from "./api";
import { CLERK_ENABLED } from "./auth";

/** API client for server components: forwards the signed-in banker's Clerk session token to the backend. */
export function serverApi() {
  return makeApi(CLERK_ENABLED ? async () => (await auth()).getToken() : undefined);
}
