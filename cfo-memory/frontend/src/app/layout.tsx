import React from "react";
import "./globals.css";

export const metadata = {
  title: "CFO-Memory · Cash-Flow & Working-Capital Copilot",
  description:
    "13-week cash trough forecasting, Hindsight experiential memory, and human-approved survival playbooks for MSMEs.",
};

export default function RootLayout({children}: {children: React.ReactNode}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
