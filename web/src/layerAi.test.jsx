import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { LayerAiEditor, LayerModelEndpointsEditor } from "./pages/Configuration.jsx";
import { TenderLayerAi } from "./pages/Pack.jsx";

describe("layer AI controls", () => {
  it("keeps global editing locked without configuration access", () => {
    const markup = renderToStaticMarkup(<LayerAiEditor data={{ layerAi: { layer3: false, layer4: false } }} disabled save={() => {}} />);
    expect(markup).toContain("tender opt-in still required");
    expect(markup.match(/type="checkbox"/g)).toHaveLength(2);
    expect(markup).not.toContain('checked=""');
    expect(markup).toMatch(/<button[^>]*disabled=""/);
  });

  it("shows a global block even when the tender has opted in", () => {
    const policy = { global: { layer3: false, layer4: false }, tender: { layer3: false, layer4: true },
      effective: { layer3: false, layer4: false } };
    const markup = renderToStaticMarkup(<TenderLayerAi policy={policy} id="test" actor={{}} reload={() => {}} />);
    expect(markup.match(/Blocked by global setting/g)).toHaveLength(2);
    expect(markup).not.toContain(">AI enabled<");
    expect(markup.match(/checked=""/g)).toHaveLength(1);
  });

  it("shows enabled and missing tender consent independently for each layer", () => {
    const policy = { global: { layer3: true, layer4: true }, tender: { layer3: false, layer4: true },
      effective: { layer3: false, layer4: true } };
    const markup = renderToStaticMarkup(<TenderLayerAi policy={policy} id="test" actor={{}} reload={() => {}} />);
    expect(markup).toContain("Tender opt-in needed");
    expect(markup).toContain(">AI enabled<");
  });

  it("shows separate endpoint settings and the server host allow-list", () => {
    const markup = renderToStaticMarkup(<LayerModelEndpointsEditor data={{
      layerModelEndpoints: {
        layer3: { endpoint: "https://layer3.example", deployment: "restricted", protocol: "azure-openai",
          api_version: "2024-10-21", authentication: "managed-identity", token_scope: "scope", api_key_env: "", api_key_configured: false },
        layer4: { endpoint: "", deployment: "", protocol: "openai-compatible", api_version: "2024-10-21",
          authentication: "none", token_scope: "scope", api_key_env: "", api_key_configured: false }
      },
      allowedModelHosts: ["layer3.example"]
    }} disabled save={() => {}} />);
    expect(markup).toContain("Layer 3 model");
    expect(markup).toContain("Layer 4 model");
    expect(markup).toContain("Portal default model - all AI");
    expect(markup).toContain("Layer 1 model - public notice");
    expect(markup).toContain("Layer 2 model - buyer documents and responses");
    expect(markup).toContain("Choosing a model does not turn AI on");
    expect(markup).toContain("layer3.example");
    expect(markup).toContain("OpenAI-compatible /v1 API");
    expect(markup).toContain("HTTPS endpoint");
    expect(markup).toContain("disabled=\"\"");
  });
});
