import React from "react";

export const metadata = {
  title: "CFO-Memory · Cash-Flow & Working-Capital Copilot",
  description: "13-week cash outlook and experiential memory for MSMEs",
};

export default function RootLayout({children}: {children: React.ReactNode}) {
  return (
    <html lang="en">
      <body style={{margin: 0, backgroundColor: "#0A0A0A", color: "#FAFAFA", fontFamily: "system-ui, sans-serif"}}>
        {children}
      </body>
    </html>
  );
}
