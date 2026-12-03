import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "全球宏观情报与预测市场套利终端 | POLYMACRO",
  description:
    "实时聚合特朗普动态、Polymarket热门定价、中国重大政策、欧美主流财经快讯（路透/FT/彭博/The Information），量化追踪预测市场与真实金融资产的错价套利空间。",
  openGraph: {
    title: "全球宏观情报与预测市场套利终端 | POLYMACRO",
    description:
      "特朗普发言监控 · Polymarket 热门赔率 · 中国重大政策 · 欧美主流财经 · 跨市场套利错价雷达（全中文实时更新）",
    type: "website",
    locale: "zh_CN",
  },
  twitter: {
    card: "summary_large_image",
    title: "全球宏观情报与预测市场套利终端 | POLYMACRO",
    description:
      "实时对比 Polymarket 赔率与 Kalshi、CME 联邦基金期货、Deribit 期权曲面及全球资产定价偏差。",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN" className="dark">
      <body className="min-h-screen bg-[#070b12] text-slate-100 antialiased selection:bg-sky-500/30 selection:text-sky-200">
        {children}
      </body>
    </html>
  );
}
