import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CandidateInterview } from "./candidate-interview";

describe("CandidateInterview", () => {
  it("inicia em estado seguro sem expor credenciais", () => {
    const html = renderToStaticMarkup(<CandidateInterview inviteToken="synthetic-invite" />);

    expect(html).toContain("Preparando seu acesso");
    expect(html).toContain("Ambiente seguro");
    expect(html).not.toContain("participant_token");
    expect(html).not.toContain("resume_token");
  });
});
