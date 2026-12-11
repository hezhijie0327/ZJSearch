// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Maps a search category to its icon — covers every known server
    category (settings engines, engine modules, searxng.msg); the fallback
    for unknown categories is the globe. */

import { SiTorbrowser } from "@icons-pack/react-simple-icons";
import {
  Archive,
  Banknote,
  Book,
  BookMarked,
  BookOpen,
  Boxes,
  Camera,
  Cloud,
  CloudRain,
  Code,
  FileText,
  Film,
  FlaskConical,
  Globe,
  HelpCircle,
  Image,
  Landmark,
  Languages,
  Layers,
  LayoutGrid,
  Library,
  MapPin,
  Mic,
  Music,
  Newspaper,
  Package,
  Palette,
  Play,
  Radio,
  Rss,
  ScrollText,
  Search,
  Shield,
  ShoppingBag,
  Tv,
  Users,
} from "lucide-react";
import type { ComponentType } from "react";

/** A category glyph: a lucide stroke icon or a simple-icons brand mark —
    both take className and aria-hidden only (CategoryIcon's contract). */
type CategoryGlyph = ComponentType<{ className?: string; "aria-hidden"?: boolean | "true" | "false" }>;

export const CATEGORY_ICONS: Record<string, CategoryGlyph> = {
  apps: LayoutGrid,
  blogs: Rss,
  books: Library,
  cargo: Boxes,
  cloud: Cloud,
  code: Code,
  currency: Banknote,
  define: BookMarked,
  dictionaries: Book,
  files: FileText,
  general: Search,
  icons: Palette,
  images: Image,
  it: Layers,
  lyrics: Mic,
  map: MapPin,
  movies: Film,
  music: Music,
  news: Newspaper,
  onions: Shield,
  packages: Package,
  "q&a": HelpCircle,
  radio: Radio,
  repos: Archive,
  science: FlaskConical,
  "scientific publications": ScrollText,
  shopping: ShoppingBag,
  "social media": Users,
  "software wikis": BookOpen,
  "stock images": Camera,
  tor: SiTorbrowser,
  translate: Languages,
  tv: Tv,
  videos: Play,
  weather: CloudRain,
  web: Globe,
  wikimedia: Landmark,
};

export function CategoryIcon({ category, className }: { category: string; className?: string }) {
  const Icon = CATEGORY_ICONS[category] ?? Globe;
  return <Icon aria-hidden className={className} />;
}
