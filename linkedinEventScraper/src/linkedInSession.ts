import { chromium, type BrowserContext, type Page } from "playwright";
import path from "node:path";
import readline from "node:readline/promises";
import { stdin as input, stdout as output } from "node:process";

const defaultUserDataDir = ".linkedinBrowserProfile";

export type LinkedInSessionOptions = {
  userDataDir?: string;
  email?: string;
  password?: string;
  autoLogin?: boolean;
};

export async function openLinkedInSession(options: LinkedInSessionOptions = {}) {
  const userDataDir = options.userDataDir ?? process.env.LINKEDIN_USER_DATA_DIR ?? defaultUserDataDir;
  const context = await chromium.launchPersistentContext(path.resolve(userDataDir), {
    headless: false,
    viewport: { width: 1366, height: 900 },
    slowMo: 100
  });
  const page = context.pages()[0] ?? await context.newPage();
  return { context, page };
}

export async function ensureLoggedIn(page: Page, options: LinkedInSessionOptions = {}) {
  await page.goto("https://www.linkedin.com/feed/", { waitUntil: "domcontentloaded" });
  await page.waitForLoadState("domcontentloaded").catch(() => undefined);
  await page.waitForTimeout(2500);

  if (await isVerificationOrBlocked(page)) {
    await waitForManualContinue("LinkedIn is showing a verification or blocked-access screen. Complete it manually, then press Enter here.");
  }

  if (await needsLogin(page)) {
    const didAutoLogin = options.autoLogin && await tryAutoLogin(page, options);
    if (!didAutoLogin) {
      await waitForManualContinue("Log in to LinkedIn in the browser window, then press Enter here. Browser state stays local in the profile folder.");
    }
    await page.goto("https://www.linkedin.com/feed/", { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(2000);
  }

  if (await isVerificationOrBlocked(page)) {
    await waitForManualContinue("LinkedIn is showing a verification or blocked-access screen. Complete it manually, then press Enter here.");
  }

  if (await needsLogin(page)) {
    throw new Error("LinkedIn login did not complete. Check credentials, account verification, or use the saved browser profile after logging in once.");
  }
}

async function needsLogin(page: Page) {
  await page.waitForLoadState("domcontentloaded").catch(() => undefined);
  const url = page.url();
  if (url.includes("/login") || url.includes("/uas/login")) return true;
  return await page.locator("input[name='session_key']").first().isVisible({ timeout: 2500 }).catch(() => false);
}

async function tryAutoLogin(page: Page, options: LinkedInSessionOptions) {
  const email = options.email ?? process.env.LINKEDIN_EMAIL ?? "";
  const password = options.password ?? process.env.LINKEDIN_PASSWORD ?? "";
  if (!email || !password) {
    console.log("Auto-login requested, but LINKEDIN_EMAIL/LINKEDIN_PASSWORD or --email/--password were not provided.");
    return false;
  }

  console.log("Attempting LinkedIn login with provided credentials. Verification, CAPTCHA, or blocked access still requires manual completion.");
  if (!await page.locator("input[name='session_key']").first().isVisible({ timeout: 2500 }).catch(() => false)) {
    await page.goto("https://www.linkedin.com/login", { waitUntil: "domcontentloaded" });
  }

  const emailInput = page.locator("input[name='session_key']").first();
  const passwordInput = page.locator("input[name='session_password']").first();
  await emailInput.waitFor({ state: "visible", timeout: 15000 });
  await emailInput.fill(email);
  await passwordInput.fill(password);
  await page.locator("button[type='submit']").first().click();
  await Promise.race([
    page.waitForURL((url) => !url.toString().includes("/login") && !url.toString().includes("/uas/login"), { timeout: 15000 }).catch(() => undefined),
    page.waitForLoadState("domcontentloaded").catch(() => undefined)
  ]);
  await page.waitForTimeout(4000);
  if (await isVerificationOrBlocked(page)) return false;
  return !await needsLogin(page);
}

export async function isVerificationOrBlocked(page: Page) {
  const title = (await page.title().catch(() => "")).toLowerCase();
  const bodyText = (await page.locator("body").innerText({ timeout: 3000 }).catch(() => "")).toLowerCase();
  return [
    "captcha",
    "security verification",
    "verify",
    "unusual activity",
    "checkpoint",
    "restricted"
  ].some((pattern) => title.includes(pattern) || bodyText.includes(pattern));
}

export async function waitForManualContinue(message: string) {
  const rl = readline.createInterface({ input, output });
  await rl.question(`${message}\n`);
  rl.close();
}

export async function closeSession(context: BrowserContext) {
  await context.close();
}
