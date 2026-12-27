import { ClerkProvider } from "@clerk/nextjs";
import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { ClerkTokenProvider } from "@/components/ApiProvider";
import Sidebar from "@/components/Sidebar";
import { unwrap, type Health, type Me } from "@/lib/api";
import { CLERK_ENABLED } from "@/lib/auth";
import { serverApi } from "@/lib/server-api";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "SME Credit Risk", template: "%s · SME Credit Risk" },
  description: "Decision support for SME credit assessment",
};

async function shellData(): Promise<{ health: Health | null; me: Me | null }> {
  const api = serverApi();
  const [health, me] = await Promise.allSettled([unwrap(api.GET("/health")), unwrap(api.GET("/me"))]);
  return { health: health.status === "fulfilled" ? health.value : null, me: me.status === "fulfilled" ? me.value : null };
}

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const { health, me } = await shellData();
  const shell = (
    <html lang="en">
      <body className={`${geistSans.variable} ${geistMono.variable} font-sans antialiased`}>
        <Sidebar health={health} me={me} />
        <div className="lg:pl-64">
          {health && !health.auth_enabled && (
            <div className="no-print border-b border-amber-200 bg-amber-50 px-6 py-1.5 text-center text-xs text-amber-900">
              Local demo: sign-in is turned off. Configure Clerk before anyone else uses this app.
            </div>
          )}
          <main className="mx-auto max-w-[1280px] px-4 py-8 sm:px-6 lg:px-10">{children}</main>
          <footer className="mx-auto max-w-[1280px] px-4 pb-8 text-xs text-slate-500 sm:px-6 lg:px-10">
            Decision aid only. Models trained on a simulated Sri Lankan SME loan book driven by real macro data; not yet validated on real
            bank data.
          </footer>
        </div>
      </body>
    </html>
  );
  return CLERK_ENABLED ? (
    <ClerkProvider>
      <ClerkTokenProvider>{shell}</ClerkTokenProvider>
    </ClerkProvider>
  ) : (
    shell
  );
}
