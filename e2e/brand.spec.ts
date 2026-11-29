import { expect, test } from "@playwright/test";

const backgrounds = {
  light: "rgb(240, 244, 245)",
  dark: "rgb(4, 35, 46)",
} as const;

for (const [colorScheme, background] of Object.entries(backgrounds)) {
  test(`the page background follows the brand in ${colorScheme} mode`, async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme: colorScheme as "light" | "dark" });
    await page.goto("/");
    await expect(page.locator("body")).toHaveCSS(
      "background-color",
      background,
    );
  });
}
