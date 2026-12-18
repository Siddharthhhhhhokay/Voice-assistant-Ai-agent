import "@testing-library/jest-dom/vitest";

// jsdom has no layout: scrolling and the calendar download are stubbed
window.scrollTo = (() => {}) as typeof window.scrollTo;
