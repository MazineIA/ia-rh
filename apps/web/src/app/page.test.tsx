import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import HomePage from "./page";

describe("HomePage", () => {
  it("comunica que a decisão é humana", () => {
    const html = renderToStaticMarkup(<HomePage />);

    expect(html).toContain("decisão final continua sendo humana");
  });
});

