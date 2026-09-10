import { expect, test } from "@playwright/test";

test.describe("Kaiju GUI Phase 8 smoke workflows", () => {
  test.beforeEach(async ({ page }) => {
    const pageErrors = [];
    page.on("pageerror", (error) => pageErrors.push(error.message));
    await page.route("http://127.0.0.1:5053/api/auth/status", async (route) => {
      await route.fulfill({
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          authenticated: true,
          provider_id: "phase8",
          provider_name: "Phase 8 Test Provider",
        }),
      });
    });
    await page.goto("/#/workspace");
    await expect(page.locator(".kaiju-shell")).toBeVisible();
    await expect(page.locator(".topbar")).toBeVisible();
    page._kaijuPageErrors = pageErrors;
  });

  test.afterEach(async ({ page }) => {
    expect(page._kaijuPageErrors || []).toEqual([]);
  });

  test("navigates the primary workspace modules", async ({ page }) => {
    const modules = [
      ["workspace", "#viewport-panel"],
      ["smart-tools", "#smart-tools-panel"],
      ["workflow", "#node-graph-panel"],
      ["simulation", "#simulation-panel"],
      ["sectors", "#sectors-panel"],
      ["export", "#export-panel"],
      ["plugins", "#plugins-panel"],
    ];

    for (const [moduleId, expectedSelector] of modules) {
      await page.locator(`[data-module="${moduleId}"]`).first().click();
      await expect(page.locator(expectedSelector).first()).toBeVisible();
    }
  });

  test("exercises viewport controls and AI compose controls", async ({ page }) => {
    for (const action of ["tree", "fit", "grid", "theme"]) {
      await page.locator(`[data-viewport-action="${action}"]`).first().click();
    }

    await page.locator('[data-viewport-action="help"]').first().click();
    await expect(page.locator(".shortcuts-overlay.open")).toBeVisible();
    await page.getByLabel("Close shortcuts").click();
    await expect(page.locator(".shortcuts-overlay.open")).toHaveCount(0);

    const input = page.locator("[data-role='input']").first();
    await input.fill("Create a 50mm sphere and shell it to 3mm");
    await expect(page.locator("#ai-panel [data-role='send']").first()).toBeEnabled();
    await expect(page.locator("#ai-panel [data-role='build']").first()).toBeEnabled();
    await page.locator("#ai-panel [data-role='clear']").first().click();
    await expect(input).toHaveValue("");

    await page.locator('[data-viewport-action="settings"]').first().click();
    await expect(page.getByRole("heading", { name: /Settings|Provider|Tools/i }).first()).toBeVisible();
  });

  test("opens smart tools, workflow, simulation, export, and plugin surfaces", async ({ page }) => {
    await page.locator('[data-module="smart-tools"]').click();
    await expect(page.locator(".smart-tools-panel")).toBeVisible();
    await page.locator("[data-smart-tab]").nth(1).click();
    await expect(page.locator(".smart-tools-panel")).toHaveAttribute("data-active-tool", /fastener|bolt|bearing|beam|pipe|thread|spring/);

    await page.locator('[data-module="workflow"]').click();
    await expect(page.locator("#node-graph-panel")).toBeVisible();
    await page.getByRole("button", { name: /\+ Sphere/i }).click();
    await expect(page.locator("#node-graph-panel")).toContainText(/Sphere|Command Sequence|workflow/i);

    await page.locator('[data-module="simulation"]').click();
    await expect(page.locator("#simulation-panel")).toBeVisible();
    await expect(page.locator("#simulation-panel")).toContainText(/Simulation|FEA|CFD|Topology/i);

    await page.locator('[data-module="export"]').click();
    await expect(page.locator("#export-panel")).toBeVisible();
    await expect(page.locator("#export-panel")).toContainText(/STL|OpenVDB|Export/i);

    await page.locator('[data-module="plugins"]').click();
    await expect(page.locator("#plugins-panel")).toBeVisible();
    await expect(page.locator("#plugins-panel")).toContainText(/Plugin|Reload|Marketplace/i);
  });
});
