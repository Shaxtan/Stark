import {
  Bot,
  ListTodo,
  BookOpen,
  DollarSign,
  BrainCircuit,
  Activity,
  type LucideIcon,
} from "lucide-react";

// Resolve the string icon keys used in demo-data into Lucide components.
const ICONS: Record<string, LucideIcon> = {
  Bot,
  ListTodo,
  BookOpen,
  DollarSign,
  BrainCircuit,
  Activity,
};

export function resolveIcon(name: string): LucideIcon {
  return ICONS[name] ?? Activity;
}
