// Authenticated dashboard shell — premium command-center chrome (MVP §14).
// Renders the floating sidebar + command header around every dashboard route.
import { Shell } from "@/components/layout/shell";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <Shell>{children}</Shell>;
}
