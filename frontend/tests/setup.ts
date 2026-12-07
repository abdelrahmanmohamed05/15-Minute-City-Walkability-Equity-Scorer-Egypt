import "@testing-library/jest-dom/vitest";

// Recharts ResponsiveContainer relies on ResizeObserver in jsdom
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

globalThis.ResizeObserver = ResizeObserverMock;
