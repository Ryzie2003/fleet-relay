import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "../src/App";

vi.stubGlobal("fetch", vi.fn(() => new Promise(() => undefined)));

describe("App", () => {
  it("renders the FleetRelay title", () => {
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "Fleet Relay" })).toBeTruthy();
  });
});
