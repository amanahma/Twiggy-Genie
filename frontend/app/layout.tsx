import type { Metadata } from "next";
import "./globals.css";
import Header from "./Header";
import GenieButton from "./GenieButton";

export const metadata: Metadata = {
  title: "Twiggy Genie",
  description: "Safe food ordering",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <Header />
        {children}
        <GenieButton />
      </body>
    </html>
  );
}
