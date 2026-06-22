import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "../src/App";

vi.stubGlobal("fetch", vi.fn(async () => ({
  ok: true,
  json: async () => []
})));

describe("App", () => {
  it("renders the FleetRelay title", () => {
    render(<App />);
    expect(screen.getByText("Fleet")).toBeTruthy();
    expect(screen.getByText("Relay")).toBeTruthy();
  });
});

