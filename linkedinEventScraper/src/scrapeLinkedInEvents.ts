import { type Page } from "playwright";
import { parseArgs } from "../../shared/database/sqliteUtils.js";
import { extractEventDetails } from "./extractEventDetails.js";
import { saveEvent, setupEventDatabase } from "./eventDatabase.js";
import { closeSession, ensureLoggedIn, isVerificationOrBlocked, openLinkedInSession, waitForManualContinue } from "./linkedInSession.js";

const defaultQuery = "AI Events";

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function searchEvents(page: Page, query: string) {
  console.log(`Searching LinkedIn for "${query}" and filtering to Events.`);
  await page.goto("https://www.linkedin.com/feed/", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);

  const searchInput = page.locator("input[placeholder*='Search'], input[aria-label*='Search']").first();
  if (await searchInput.isVisible().catch(() => false)) {
    await searchInput.fill(query);
    await page.keyboard.press("Enter");
    await page.waitForTimeout(2500);

    if (await clickEventsFilter(page)) {
      await page.waitForTimeout(2500);
    } else {
      console.log("Events filter was not visible after search. Opening Events results URL directly.");
      await page.goto(`https://www.linkedin.com/search/results/events/?keywords=${encodeURIComponent(query)}`, { waitUntil: "domcontentloaded" });
    }
  } else {
    await page.goto(`https://www.linkedin.com/search/results/all/?keywords=${encodeURIComponent(query)}`, { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(2500);
    if (!await clickEventsFilter(page)) {
      console.log("Search box was not visible and Events filter was unavailable. Opening Events results URL directly.");
      await page.goto(`https://www.linkedin.com/search/results/events/?keywords=${encodeURIComponent(query)}`, { waitUntil: "domcontentloaded" });
    }
  }

  await page.waitForTimeout(3000);

  if (await isVerificationOrBlocked(page)) {
    await waitForManualContinue("LinkedIn needs manual verification before continuing. Complete it in the browser, then press Enter here.");
  }

  if (!page.url().includes("/search/results/events/")) {
    await page.goto(`https://www.linkedin.com/search/results/events/?keywords=${encodeURIComponent(query)}`, { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(2500);
  }
  console.log(`Collecting event URLs from ${page.url()}`);
}

async function clickEventsFilter(page: Page) {
  const filters = [
    page.getByRole("link", { name: /^Events$/i }).first(),
    page.getByRole("button", { name: /^Events$/i }).first(),
    page.locator("a[href*='/search/results/events/']").first()
  ];
  for (const filter of filters) {
    if (await filter.isVisible({ timeout: 2500 }).catch(() => false)) {
      await filter.click();
      return true;
    }
  }
  return false;
}

async function collectEventUrls(page: Page, limit: number) {
  const urls = new Set<string>();
  for (let scrollIndex = 0; scrollIndex < 6 && urls.size < limit; scrollIndex += 1) {
    const hrefs = await page.locator("a[href*='/events/']").evaluateAll((anchors) =>
      anchors
        .map((anchor) => (anchor as HTMLAnchorElement).href)
        .filter((href) => href.includes("linkedin.com/events/"))
    ).catch(() => []);

    for (const href of hrefs) {
      const cleanUrl = href.split("?")[0];
      urls.add(cleanUrl);
      if (urls.size >= limit) break;
    }

    await page.mouse.wheel(0, 900);
    await sleep(1800 + Math.random() * 1200);
  }
  return Array.from(urls);
}

async function run() {
  const args = parseArgs(process.argv.slice(2));
  const query = String(args.query ?? defaultQuery);
  const dbPath = String(args.db ?? "data/events/linkedInEvents.sqlite");
  const limit = Number(args.limit ?? process.env.LINKEDIN_SCRAPE_LIMIT ?? 20);
  const userDataDir = args.userDataDir ? String(args.userDataDir) : undefined;
  const email = args.email ? String(args.email) : undefined;
  const password = args.password ? String(args.password) : undefined;
  const autoLogin = args.autoLogin === true || String(args.autoLogin ?? "").toLowerCase() === "true";

  console.log("LinkedIn compliance warning: use this only with your own manual browser session and follow LinkedIn's terms, rate limits, and access rules.");
  setupEventDatabase(dbPath).close();

  const { context, page } = await openLinkedInSession({ userDataDir });
  let savedCount = 0;
  try {
    await ensureLoggedIn(page, { userDataDir, email, password, autoLogin });
    await searchEvents(page, query);
    const eventUrls = await collectEventUrls(page, limit);

    if (eventUrls.length === 0) {
      throw new Error("No LinkedIn event URLs found. Confirm you are logged in and the Events result page is visible.");
    }

    for (const eventUrl of eventUrls) {
      if (await isVerificationOrBlocked(page)) {
        await waitForManualContinue("LinkedIn displayed a verification or blocked-access screen. Resolve it manually, then press Enter to continue.");
      }

      console.log(`Reading ${eventUrl}`);
      const eventDetails = await extractEventDetails(page, eventUrl);
      if (eventDetails) {
        saveEvent(dbPath, eventDetails);
        savedCount += 1;
        console.log(`Saved online event: ${eventDetails.eventTitle}`);
      }
      await sleep(2500 + Math.random() * 2500);
    }

    if (savedCount === 0) {
      throw new Error("No online events found. The run completed, but every event looked in-person or unclear.");
    }

    console.log(`Saved ${savedCount} online LinkedIn event records to ${dbPath}`);
  } finally {
    await closeSession(context);
  }
}

run().catch((error) => {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
});
