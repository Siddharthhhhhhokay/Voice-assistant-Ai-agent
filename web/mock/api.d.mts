export type MockResponse = { status: number; body: any };
export const RESTAURANTS: any[];
export function createApi(options?: { now?: () => number }): {
  handle(method: string, url: string, body?: unknown): MockResponse;
  pin(slug: string, date: string, time: string, state: "full" | "free"): void;
  bookings: Map<string, any>;
  today(): string;
};
