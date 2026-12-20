export type MockResponse = { status: number; body: any };
export const RESTAURANTS: any[];
export type MockMode = { requested: string; active: string; fallback_reason: string | null };
export function createApi(options?: { now?: () => number; mode?: MockMode | false }): {
  handle(method: string, url: string, body?: unknown): MockResponse;
  setMode(mode: MockMode | false): void;
  pin(slug: string, date: string, time: string, state: "full" | "free"): void;
  bookings: Map<string, any>;
  today(): string;
};
