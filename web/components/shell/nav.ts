import {
  Activity,
  Blocks,
  Languages,
  LayoutDashboard,
  Radar,
  ScanSearch,
  WandSparkles,
  Waypoints,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  /** one line: what the page is for (sidebar tooltip, command palette, landing page) */
  blurb: string;
  /** the change request this page carries out; the sidebar tags the item with its id while that change is open */
  change?: "C1" | "C2" | "C3";
}
export interface NavGroup {
  group: string;
  items: NavItem[];
}

/** Single source of truth for the Studio's pages (sidebar, breadcrumb, command palette, landing). */
export const NAV: NavGroup[] = [
  {
    group: "Portfolio",
    items: [
      { href: "/cockpit", label: "Cockpit", icon: LayoutDashboard, blurb: "45 label variants compiled from master data, rules and approved text: status at a glance" },
      { href: "/knowledge-graph", label: "Knowledge graph", icon: Waypoints, blurb: "Every label element traced to its clause, source and approval" },
    ],
  },
  {
    group: "Change control",
    items: [
      { href: "/reg-watch", label: "Reg-Watch", icon: Radar, blurb: "Regulatory notice → impact → approval → recompile & verify", change: "C1" },
      { href: "/prompt", label: "Prompt-to-Label", icon: WandSparkles, blurb: "Plain-language requests become governed change requests", change: "C2" },
    ],
  },
  {
    group: "Assurance",
    items: [
      { href: "/inspector", label: "Label Inspector", icon: ScanSearch, blurb: "Check any artwork against the rules: an annotated proof in seconds" },
      { href: "/translation-qa", label: "Translation QA", icon: Languages, blurb: "Termbase, placeholder and text-fit checks on every translation", change: "C3" },
      { href: "/validation", label: "Validation", icon: Activity, blurb: "How well the checker catches seeded defects, against a go-live gate" },
      { href: "/audit-trail", label: "Audit trail", icon: Blocks, blurb: "Hash-chained ledger of every agent and human action" },
    ],
  },
];

export const NAV_FLAT = NAV.flatMap((g) => g.items.map((i) => ({ ...i, group: g.group })));

/**
 * GET endpoints each page reads on first render. Hovering a nav link (or idle time after start-up) warms them into
 * the SWR cache so the page opens complete; pages still revalidate on mount, so nothing goes stale. Page owners:
 * keep this in sync with the keys your view passes to useApi (an unused key only costs one cheap request).
 */
export const PAGE_DATA: Record<string, string[]> = {
  "/cockpit": ["/api/cockpit/overview", "/api/cockpit/portfolio"],
  "/knowledge-graph": ["/api/knowledge-graph/overview", "/api/knowledge-graph/graph"],
  // RW-001 = the notice the page opens on (notices.default)
  "/reg-watch": ["/api/reg-watch/notices", "/api/reg-watch/change", "/api/reg-watch/notices/RW-001"],
  "/prompt": ["/api/prompt/overview", "/api/prompt/drafts"],
  "/inspector": ["/api/inspector/sources"],
  "/translation-qa": ["/api/translation-qa/jobs", "/api/translation-qa/qa?job=returned", "/api/translation-qa/c3"],
  "/validation": ["/api/validation/summary", "/api/validation/showcase"],
  "/audit-trail": ["/api/audit-trail/overview", "/api/audit-trail/records", "/api/audit-trail/esignatures", "/api/audit-trail/tamper/options"],
};

export function findNav(pathname: string) {
  return NAV_FLAT.find((i) => pathname === i.href || pathname.startsWith(i.href + "/"));
}
