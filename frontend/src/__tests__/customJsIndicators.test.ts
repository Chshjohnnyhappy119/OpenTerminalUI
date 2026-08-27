import { beforeEach, describe, expect, it } from "vitest";

import {
  listCustomJsIndicators,
  removeCustomJsIndicator,
  upsertCustomJsIndicator,
} from "../shared/chart/IndicatorManager";

describe("custom JS indicators", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("is always disabled in favor of OpenScript", () => {
    expect(() =>
      upsertCustomJsIndicator({
        id: "disabled",
        name: "Disabled",
        category: "Custom JS",
        overlay: true,
        defaultInputs: {},
        script: "function calculate() { return { plots: {} }; }",
      }),
    ).toThrow(/disabled in the secure build/i);
  });

  it("can remove legacy persisted custom indicators without executing them", () => {
    localStorage.setItem("chart:custom-js-indicators:v1", JSON.stringify([{ id: "custom-js:to-remove" }]));
    expect(listCustomJsIndicators().length).toBe(1);
    removeCustomJsIndicator("custom-js:to-remove");
    expect(listCustomJsIndicators().length).toBe(0);
  });
});
