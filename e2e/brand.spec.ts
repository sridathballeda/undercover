import { expect, test } from "@playwright/test";

const backgrounds = {
  light: "rgb(240, 244, 245)",
  dark: "rgb(4, 35, 46)",
} as const;

const counts = {
  waiting: "rgb(17, 138, 178)",
  in_progress: "rgb(255, 193, 69)",
  waiting_for_sign_off: "rgb(247, 140, 107)",
  decided: "rgb(6, 214, 160)",
  left_for_handler: "rgb(239, 71, 111)",
} as const;

test("each count on the queue is filled with its status's brand color", async ({
  page,
}) => {
  await page.goto("/");
  for (const [status, color] of Object.entries(counts)) {
    await expect(page.getByTestId(`count-${status}`).locator("..")).toHaveCSS(
      "background-color",
      color,
    );
  }
  await expect(
    page.getByRole("link", { name: "Queue", exact: true }),
  ).toHaveCSS("background-color", "rgb(6, 214, 160)");
});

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
