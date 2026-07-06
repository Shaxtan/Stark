// Sidebar navigation model. Existing routes are preserved; the additional
// sections (Tasks/Workflows/Memory/Integrations/Settings) are new premium
// pages that share the same design system.
import {
  LayoutDashboard,
  Bot,
  ShieldCheck,
  ListTodo,
  Workflow,
  BookOpen,
  BrainCircuit,
  Activity,
  Plug,
  Settings,
  Briefcase,
  Crown,
  Target,
  History,
  Sparkles,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    title: "Overview",
    items: [{ href: "/", label: "Dashboard", icon: LayoutDashboard }],
  },
  {
    title: "Operate",
    items: [
      { href: "/ceo", label: "CEO", icon: Crown },
      { href: "/goals", label: "Goals", icon: Target },
      { href: "/agents", label: "Agents", icon: Bot },
      { href: "/career", label: "Career", icon: Briefcase },
      { href: "/approvals", label: "Approvals", icon: ShieldCheck },
      { href: "/tasks", label: "Tasks", icon: ListTodo },
      { href: "/workflows", label: "Workflows", icon: Workflow },
    ],
  },
  {
    title: "Knowledge",
    items: [
      { href: "/knowledge", label: "Knowledge", icon: BookOpen },
      { href: "/memory", label: "Explorer", icon: BrainCircuit },
      { href: "/timeline", label: "Timeline", icon: History },
    ],
  },
  {
    title: "System",
    items: [
      { href: "/intelligence", label: "Intelligence", icon: Sparkles },
      { href: "/metrics", label: "Metrics", icon: Activity },
      { href: "/integrations", label: "Integrations", icon: Plug },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];
