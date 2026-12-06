import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Sidebar } from "@/components/layout/sidebar";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "RobustSQL | Evaluation Console",
  description: "Text-to-SQL robustness benchmarking and model comparison",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-[#f7f8fa]">
        <Sidebar />
        <main className="lg:pl-[248px]">
          <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-6 lg:px-8">
            <div className="text-[13px] font-medium text-slate-600">Workspace / RobustSQL Research</div>
            <div className="flex items-center gap-2 rounded-md border border-slate-200 px-3 py-1.5 text-[12px] text-slate-600">
              <span className="h-2 w-2 rounded-full bg-slate-400" />
              Local evaluation environment
            </div>
          </header>
          {children}
        </main>
      </body>
    </html>
  );
}
