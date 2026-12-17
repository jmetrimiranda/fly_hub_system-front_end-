import { describe, expect, it } from "vitest";
import indexHtml from "../../index.html?raw";
import faviconSvg from "../../public/favicon.svg?raw";
import { BRAND } from "./brand";

// O index.html não importa TypeScript: o nome da marca é repetido nele à mão.
// Este teste é o que impede a próxima troca de nome de ficar pela metade.
const page = new DOMParser().parseFromString(indexHtml, "text/html");

describe("marca", () => {
  it("o título da aba é o de brand.ts", () => {
    expect(page.title).toBe(BRAND.title);
  });

  it("a meta description é a de brand.ts", () => {
    const meta = page.querySelector('meta[name="description"]');
    expect(meta?.getAttribute("content")).toBe(BRAND.description);
  });

  it("a aba aponta para um favicon que existe", () => {
    const icon = page.querySelector('link[rel="icon"]');
    expect(icon?.getAttribute("href")).toBe("/favicon.svg");
    expect(faviconSvg).toContain("<svg");
  });
});
