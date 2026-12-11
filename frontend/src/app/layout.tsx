import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Source_Serif_4 } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";

const sans = Inter({ variable: "--font-app-sans", subsets: ["latin"] });
const serif = Source_Serif_4({ variable: "--font-app-serif", subsets: ["latin"] });
const mono = JetBrains_Mono({ variable: "--font-app-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: {
    default: "CampusAid — University Information & Student Services",
    template: "%s · CampusAid",
  },
  description:
    "Ask questions about university regulations and get answers grounded in official documents, with sources. Submit and track inquiries and transcript requests.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${sans.variable} ${serif.variable} ${mono.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
