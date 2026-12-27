import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "SME Credit Risk",
  description: "Decision support for SME credit assessment",
};

const NAV = [
  { href: "/assess/application", label: "New application" },
  { href: "/assess/behavioural", label: "Existing borrower" },
  { href: "/history", label: "Assessments" },
  { href: "/macro", label: "Macro data" },
  { href: "/models", label: "Models" },
];

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className={`${geistSans.variable} ${geistMono.variable} font-sans antialiased`}>
        <header className="no-print border-b border-slate-200 bg-white">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3">
            <Link href="/" className="font-semibold tracking-tight text-slate-900">
              SME Credit Risk <span className="ml-1 rounded bg-amber-100 px-1.5 py-0.5 text-xs font-medium text-amber-800">pilot</span>
            </Link>
            <nav className="flex gap-5 text-sm text-slate-600">
              {NAV.map((n) => (
                <Link key={n.href} href={n.href} className="hover:text-slate-900">
                  {n.label}
                </Link>
              ))}
            </nav>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
        <footer className="no-print mx-auto max-w-6xl px-6 pb-8 text-xs text-slate-500">
          Decision aid only. Models trained on a simulated Sri Lankan SME loan book driven by real macro data, not yet validated on
          real bank data.
        </footer>
      </body>
    </html>
  );
}
