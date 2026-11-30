import { describe, expect, it } from "vitest";

import { errorMessage, formatMoney, safeHttpUrl, totalsByCurrency } from "./format.js";

describe("format helpers", () => {
  it("keeps currencies separate and handles missing values", () => {
    expect(totalsByCurrency([
      { potential_revenue: { SEK: 5, EUR: 1 } },
      { potential_revenue: { SEK: 7 } },
      { potential_revenue: {} }
    ])).toEqual({ SEK: 12, EUR: 1 });
    expect(formatMoney(null, "SEK")).toBe("Not provided");
    expect(formatMoney(1500, "EUR")).toMatch(/1.500 EUR/);
  });

  it("allows only http(s) attachment links", () => {
    expect(safeHttpUrl("https://example.test/a.pdf")).toBe("https://example.test/a.pdf");
    expect(safeHttpUrl("/sample-rfp", "http://localhost:8000")).toBe("http://localhost:8000/sample-rfp");
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
  });

  it("formats API validation and string errors", () => {
    expect(errorMessage(409, { detail: "Tender changed" })).toBe("409: Tender changed");
    expect(errorMessage(422, { detail: [{ loc: ["body", "title"], msg: "too short" }] })).toBe("422: title too short");
    expect(errorMessage(500, null)).toBe("500: Request failed");
  });
});
