import { AppWindow, Archive, File, FileText, Film, Image, Music } from 'lucide-react';

const ICONS = { Video: Film, Audio: Music, Documents: FileText, Programs: AppWindow, Compressed: Archive, Images: Image };

export function FileIcon({ category, size = 20 }: { category: string; size?: number }) {
  const Icon = ICONS[category as keyof typeof ICONS] ?? File;
  return <span className={`file-icon cat-${category.toLowerCase()}`}><Icon size={size} /></span>;
}
