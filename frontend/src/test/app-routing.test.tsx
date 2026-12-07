import { rootRouteId } from "@tanstack/react-router";
import { describe, expect, it } from "vitest";
import { createAppRouter } from "@/router";

describe("App routing", () => {
  it("matches / and all diagnostic sections without falling back to not found", () => {
    const router = createAppRouter();
    for (const path of [
      "/",
      "/storage",
      "/claims",
      "/ports",
      "/screen",
      "/audio",
      "/input",
      "/cooling",
      "/os",
      "/history",
      "/safety",
      "/hardware",
      "/findings",
      "/certificate",
    ]) {
      const matches = router.matchRoutes(path);
      expect(matches.at(-1)?.routeId).not.toBe(rootRouteId);
    }
  });
});
