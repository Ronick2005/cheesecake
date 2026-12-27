import {
  CakeSlice,
  CircleUserRound,
  Clock,
  Copy,
  Layers,
  Menu,
  Search,
  Server,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";

const ICONS = {
  account: CircleUserRound,
  activity: Clock,
  apps: CakeSlice,
  close: X,
  copy: Copy,
  deployments: Layers,
  members: Users,
  menu: Menu,
  search: Search,
  server: Server,
} satisfies Record<string, LucideIcon>;

export type IconName = keyof typeof ICONS;

/** Always next to a word, or inside something with a label. */
export function Icon({ name }: { name: IconName }) {
  const Shape = ICONS[name];
  return <Shape className="icon" strokeWidth={1.75} aria-hidden="true" />;
}
