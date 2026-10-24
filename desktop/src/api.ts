// Types shared with the Python engine (app/desktop_backend.py) and the preload bridge.

export type Status =
  | 'queued' | 'connecting' | 'downloading' | 'paused' | 'completed'
  | 'failed' | 'canceled' | 'scheduled' | 'merging' | 'verifying';

export type RouteName = 'system' | 'proxy' | 'bypass' | 'local' | null;

export interface Segment { start: number; end: number | null; done: number }

export interface Download {
  id: string;
  filename: string;
  url: string;
  destination: string;
  status: Status;
  total: number | null;
  downloaded: number;
  category: string;
  error: string | null;
  connections: number;
  resumable: boolean;
  host: string;
  route: RouteName;
  segments: Segment[];
  created: string;
  completed: string | null;
  scheduled: string | null;
  speed: number;
  eta: number | null;
}

export type ProxyMode = 'auto' | 'vpn' | 'direct' | 'manual';
export type Theme = 'System' | 'Dark' | 'Light';

export interface Settings {
  default_download_dir: string;
  default_connections: 1 | 2 | 4 | 8 | 16;
  max_concurrent_downloads: number;
  speed_limit_bps: number;
  proxy_mode: ProxyMode;
  proxy_url: string;
  theme: Theme;
  connect_timeout: number;
  read_timeout: number;
  retry_count: number;
}

export interface Snapshot { downloads: Download[]; settings: Settings }

export interface Probe {
  token: string;
  filename: string;
  total: number | null;
  resumable: boolean;
  mime: string | null;
  category: string;
  route: RouteName;
  final_url: string;
}

export interface NetworkInfo {
  vpn_active: boolean;
  physical_address: string | null;
  default_address: string | null;
  system_proxy: string | null;
  local_proxies: string[];
}

export interface BrowserStatus { name: string; registered: boolean; ok: boolean; manifestPath: string | null }
export interface InstalledBrowser { id: string; name: string; page: string }
export interface ExtensionStatus { connected: boolean; version?: string; expected?: string; browser?: string; at?: number | null }
export interface IntegrationStatus { extensionDir: string; host: string; hostExists: boolean; browsers: BrowserStatus[] }

export type Command = 'start' | 'resume' | 'pause' | 'cancel' | 'restart' | 'start_all' | 'pause_all';
export interface Toast { kind: 'ok' | 'error' | 'info'; text: string }

export interface Bridge {
  snapshot(): Promise<Snapshot>;
  probe(p: { url: string }): Promise<Probe>;
  add(p: { token?: string; url?: string; directory?: string; filename?: string; connections?: number; start: boolean }): Promise<string>;
  command(p: { name: Command; id?: string }): Promise<void>;
  delete(p: { id: string; delete_file?: boolean }): Promise<boolean>;
  schedule(p: { id: string; when: string }): Promise<void>;
  update_url(p: { id: string; url: string }): Promise<void>;
  settings(p: Partial<Settings>): Promise<Settings>;
  network(p: { refresh?: boolean }): Promise<NetworkInfo>;
  test_url(p: { url: string }): Promise<{ status: number; route: RouteName; ms: number }>;
  folder(p: { initial?: string }): Promise<string | null>;
  reveal(p: { path: string }): Promise<void>;
  open(p: { path: string }): Promise<void>;
  clipboard(): Promise<string>;
  notify(p: { title: string; body: string }): Promise<void>;
  theme(p: { dark: boolean }): Promise<void>;
  integration(): Promise<IntegrationStatus>;
  extension(): Promise<string>;
  repair(): Promise<IntegrationStatus & { ping: { ok: boolean; version?: string } }>;
  external(p: { url: string }): Promise<void>;
  version(): Promise<string>;
  copy(p: { text: string }): Promise<void>;
  browsers(): Promise<InstalledBrowser[]>;
  openBrowser(p: { id: string }): Promise<string>;
  extensionStatus(): Promise<ExtensionStatus>;
  extensionPath(): Promise<string>;
  setupSeen(): Promise<boolean>;
  markSetupSeen(): Promise<void>;
  onToast(fn: (toast: Toast) => void): () => void;
}

declare global {
  interface Window { sdm: Bridge }
}

export const api = (): Bridge => window.sdm;

export const ACTIVE: Status[] = ['connecting', 'downloading', 'merging', 'verifying'];
export const WAITING: Status[] = ['queued', 'paused', 'scheduled'];
