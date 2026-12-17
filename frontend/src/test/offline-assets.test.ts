import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const publicFile = (name: string) => readFileSync(resolve(__dirname, "../../public", name), "utf8");

describe("Offline frontend provenance", () => {
  it("keeps the lite UI on one local script without obsolete inline fallbacks", () => {
    const html = publicFile("lite.html");
    const scripts = [...html.matchAll(/<script\b([^>]*)>/g)];
    expect(scripts).toHaveLength(1);
    expect(scripts[0]?.[1]).toContain('src="/lite.js"');
    expect(html).not.toContain("SAFE TO BUY");
    expect(html).toContain("Thermal state not assessed");
  });

  it("does not import generator telemetry or hosted frontend services", () => {
    const packageJson = JSON.parse(publicFile("../package.json")) as { dependencies?: Record<string, string>; devDependencies?: Record<string, string> };
    const names = Object.keys({ ...packageJson.dependencies, ...packageJson.devDependencies });
    expect(names.some((name) => /lovable|supabase|posthog/i.test(name))).toBe(false);
    const assets = ["lite.html", "lite.js"].map(publicFile).join("\n");
    expect(assets).not.toMatch(/fonts\.googleapis|fonts\.gstatic|__lovable|reportLovableError|https?:\/\//i);
  });
});
