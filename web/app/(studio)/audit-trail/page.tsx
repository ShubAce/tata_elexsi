import type { Metadata } from "next";
import { AuditTrailView } from "@/components/audit-trail/view";

export const metadata: Metadata = { title: "Audit trail" };

export default function Page() {
  return <AuditTrailView />;
}
