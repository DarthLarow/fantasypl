import type { Metadata } from "next";
import { Hanken_Grotesk, Saira, Spline_Sans_Mono } from "next/font/google";
import "./globals.css";

// "Saira Expanded" (the design system's first choice for --font-display) is
// not published as its own family on Google Fonts / next/font/google — only
// "Saira" and its Condensed variants are. design/tokens.css already lists
// "Saira" as the next fallback in the same font-family declaration, so
// loading the base family here still matches that chain faithfully.
const sairaDisplay = Saira({
  weight: ["600", "700", "800"],
  variable: "--font-display",
  subsets: ["latin"],
});

const hankenGroteskBody = Hanken_Grotesk({
  variable: "--font-body",
  subsets: ["latin"],
});

const splineSansMono = Spline_Sans_Mono({
  variable: "--font-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "FantasyPL",
  description: "AI Fantasy Football Manager",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${sairaDisplay.variable} ${hankenGroteskBody.variable} ${splineSansMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
