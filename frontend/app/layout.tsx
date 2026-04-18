import "./globals.css";
import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "CPA Assistant",
  description: "Compliance → advisory.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased">
        <nav className="bg-white border-b border-slate-200 px-6 py-3 flex items-center gap-6">
          <span className="font-bold text-slate-800">CPA Assistant</span>
          <Link href="/intake" className="text-sm text-slate-600 hover:text-slate-900">Intake</Link>
          <Link href="/dependencies" className="text-sm text-slate-600 hover:text-slate-900">Dependencies</Link>
          <Link href="/reports" className="text-sm text-slate-600 hover:text-slate-900">Reports</Link>
        </nav>
        {children}
      </body>
    </html>
  );
}
