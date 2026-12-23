// The club's own touch in a real browser (decisions 2026-12-21, "Individueller Touch"): Settings › Texts, Letterhead
// and Terms at phone size and on the desktop, then portal pages in the informal German form (Du) with the club's own
// text and the terms in the footer. Leaves the club as it found it (Sie, no own texts, no terms).
import { DESKTOP, expect, expectNoOverflow, PHONE, test, watch } from "./fixtures";

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`settings: texts, letterhead and terms (${label})`, async ({ admin, api }) => {
    await admin.setViewportSize(size);
    await api("PATCH", "/club/texts", { address: "sie", texts: { own_join_intro: { de: "" } } }); // the other run's
    await admin.goto("/admin/settings/texts");
    await expect(admin.getByRole("heading", { name: "Addressing members in German" })).toBeVisible();
    await admin.getByLabel(/Informal \(du\)/).check();
    await expect.poll(async () => (await api<{ address: string }>("GET", "/club/texts")).address).toBe("du");
    const texts = admin.getByRole("region", { name: "Own texts" });
    await texts.getByRole("combobox", { name: "Text", exact: true }).selectOption("own_join_intro");
    await texts.getByRole("combobox", { name: "Language", exact: true }).selectOption("de");
    await expect(admin.getByText(/Bitte füll das Formular aus/).first()).toBeVisible();
    const own = texts.getByRole("textbox", { name: /own text/i });
    await own.fill("Willkommen bei {club}!\nSchön, dass du da bist.");
    await admin.getByRole("button", { name: "Preview" }).click();
    await expect(admin.locator(".md-preview")).toContainText("Schön, dass du da bist.");
    await expect(admin.locator(".md-preview")).not.toContainText("{club}"); // with made-up values
    await admin.getByRole("button", { name: "Text", exact: true }).click();
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText("Saved.")).toBeVisible();
    await own.fill("Hallo {verein}");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText(/Unknown placeholder \{verein\}/)).toBeVisible();
    await expectNoOverflow(admin, `the texts settings (${label})`);

    await admin.goto("/admin/settings/letterhead");
    await admin.getByLabel("Letters in window envelopes").selectOption("b");
    await admin.getByLabel("Column 1").fill("Vorstand: Erika Muster");
    await admin.getByLabel("Cash receipts (fees)").fill("Q-{year}-{number}");
    await admin.getByRole("button", { name: "Save" }).click();
    await expect(admin.getByText("Saved.")).toBeVisible();
    await expect(admin.getByText(/Shown as: Q-\d{4}-42/)).toBeVisible();
    const preview = admin.waitForResponse((r) => r.url().includes("/club/letterhead/preview"));
    await admin.getByRole("button", { name: "Sample letter (PDF)" }).click();
    expect((await preview).headers()["content-type"]).toContain("application/pdf");
    await expectNoOverflow(admin, `the letterhead settings (${label})`);

    await admin.goto("/admin/settings/terms");
    const terms = admin.getByRole("region", { name: "Terms of use" });
    await terms.getByRole("button", { name: "Load template" }).click();
    await expect(terms.getByText(/Template loaded/)).toBeVisible();
    await expect(terms.getByLabel("Only new sign-ups")).toBeChecked();
    await terms.getByLabel("Also ask existing members").check();
    await terms.getByRole("button", { name: "Publish new version" }).click();
    // the template still has gaps in square brackets: asked about first
    await terms.getByRole("alertdialog").getByRole("button", { name: "Publish new version" }).click();
    await expect(terms.getByText(/Published: version \d+ of/)).toBeVisible();
    await terms.getByText("Versions", { exact: true }).click();
    await expect(terms.getByText(/existing members asked too/).first()).toBeVisible();
    const imprint = admin.getByRole("region", { name: "Imprint" });
    await imprint.getByLabel("Link to a page").check();
    await imprint.getByLabel(/Address \(https/).fill("https://tsv.example/impressum");
    await imprint.getByRole("button", { name: "Publish new version" }).click();
    await expect(imprint.getByText(/Published: version \d+ of/)).toBeVisible();
    await expectNoOverflow(admin, `the terms settings (${label})`);
  });
}

for (const [label, size] of [["phone", PHONE], ["desktop", DESKTOP]] as const) {
  test(`portal pages in the informal form with own text and terms (${label})`, async ({ admin, api, browser }) => {
    void admin;
    await api("PATCH", "/club/texts", { address: "du", texts: { own_join_intro: { de: "Willkommen bei {club}!\nSchön, dass du da bist." } } });
    await api("POST", "/club/terms", { doc: "terms", mode: "text", text: { de: "# Nutzungsbedingungen\n\nGilt für alle.", en: "# Terms" } });
    const join = await api<{ path: string }>("POST", "/portal/links", { label: `e2e touch ${label}` });
    const m = await api<{ id: number }>("POST", "/members", { first_name: "Dana", last_name: "Du", joined_on: "2020-01-01" });
    const cancel = await api<{ path: string }>("POST", `/members/${m.id}/cancel-link`);
    const stranger = await browser.newPage({ viewport: size, locale: "de-DE" });
    const problems: string[] = [];
    await watch(stranger, problems);
    await stranger.goto(join.path);
    await expect(stranger.getByText("Schön, dass du da bist.")).toBeVisible();
    await expect(stranger.getByText(/Wenn du möchtest, gib dein Konto an|Mit der Unterschrift beantragst du/).first()).toBeVisible();
    await expect(stranger.getByRole("link", { name: "Nutzungsbedingungen lesen" })).toBeVisible();
    const footer = stranger.getByRole("link", { name: "Nutzungsbedingungen" }).last();
    await expect(footer).toBeVisible();
    await expectNoOverflow(stranger, `the sign-up page in the Du form (${label})`);
    await stranger.goto(cancel.path);
    await expect(stranger.getByText(/Hallo Dana, wenn du heute kündigst/)).toBeVisible();
    await expectNoOverflow(stranger, `the cancellation page in the Du form (${label})`);
    await stranger.goto("/terms/terms");
    await expect(stranger.getByRole("heading", { name: "Nutzungsbedingungen", level: 1 })).toBeVisible();
    await expect(stranger.getByText(/Fassung \d+ vom/)).toBeVisible();
    await expectNoOverflow(stranger, `the terms page (${label})`);
    expect(problems).toEqual([]);
    await stranger.close();
    // back as it was for the other tests: Sie, no own texts, no terms
    await api("PATCH", "/club/texts", { address: "sie", texts: { own_join_intro: { de: "" } } });
    for (const doc of ["terms", "imprint"]) {
      const docs = await api<{ items: { doc: string; mode: string }[] }>("GET", "/club/terms");
      if (docs.items.find((d) => d.doc === doc)?.mode !== "none") await api("POST", "/club/terms/remove", { doc });
    }
    await api("PATCH", "/club/letterhead", { window: "", footer: ["", "", ""], cash_format: "{number}" });
  });
}
