/** Clerk is enabled when a publishable key is configured. Without one the app runs as a local demo and the
 * backend (also without Clerk) treats every request as a local administrator. */
export const CLERK_ENABLED = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY);
