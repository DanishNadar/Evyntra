import type { Page } from "playwright";
import type { ScrapedEventDetails } from "../../shared/types/eventTypes.js";

function unique(values: string[]) {
  return Array.from(new Set(values.map((value) => value.trim()).filter(Boolean)));
}

function parseDateParts(text: string) {
  const compact = text.replace(/\s+/g, " ").trim();
  const timeMatch = compact.match(/(\d{1,2}:\d{2}\s?(?:AM|PM|am|pm)?|\d{1,2}\s?(?:AM|PM|am|pm))(?:\s*[-–]\s*(\d{1,2}:\d{2}\s?(?:AM|PM|am|pm)?|\d{1,2}\s?(?:AM|PM|am|pm)))?/);
  const timezoneMatch = compact.match(/\b(UTC|GMT|EST|EDT|CST|CDT|MST|MDT|PST|PDT)\b/);
  const eventDate = timeMatch ? compact.slice(0, timeMatch.index).trim() : compact;
  return {
    eventDate,
    eventStartTime: timeMatch?.[1] ?? "",
    eventEndTime: timeMatch?.[2] ?? "",
    eventTimezone: timezoneMatch?.[1] ?? ""
  };
}

function inferTags(text: string) {
  const tags = [
    "AI",
    "machine learning",
    "agents",
    "data",
    "robotics",
    "computer vision",
    "infrastructure",
    "LLM",
    "automation",
    "software engineering"
  ];
  const lowerText = text.toLowerCase();
  return tags.filter((tag) => lowerText.includes(tag.toLowerCase()));
}

function looksOnline(locationText: string, pageText: string) {
  const combined = `${locationText} ${pageText}`.toLowerCase();
  const onlineSignals = ["online", "virtual", "webinar", "live stream", "livestream", "zoom", "teams"];
  const physicalSignals = ["in person", "in-person", "venue", "street", "suite", "room ", "campus"];
  if (onlineSignals.some((signal) => combined.includes(signal))) return true;
  if (physicalSignals.some((signal) => combined.includes(signal))) return false;
  return false;
}

export async function extractEventDetails(page: Page, eventUrl: string): Promise<ScrapedEventDetails | null> {
  await page.goto(eventUrl, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2000);

  const eventTitle = await page.locator("h1").first().innerText({ timeout: 7000 }).catch(() => "");
  const pageText = await page.locator("body").innerText({ timeout: 7000 }).catch(() => "");
  if (!eventTitle.trim()) return null;

  const links = await page.locator("a[href]").evaluateAll((anchors) => anchors.map((anchor) => ({
    href: (anchor as HTMLAnchorElement).href,
    text: (anchor.textContent ?? "").trim()
  }))).catch(() => []);

  const linkedInLinks = unique(links.map((link) => link.href).filter((href) => href.includes("linkedin.com/")));
  const profileLinks = linkedInLinks.filter((href) => href.includes("/in/"));
  const companyLinks = linkedInLinks.filter((href) => href.includes("/company/") || href.includes("/school/"));
  const visibleLinkedInNames = unique(links.filter((link) => link.href.includes("linkedin.com/")).map((link) => link.text));

  const locationCandidate = pageText.split("\n").find((line) => /online|virtual|webinar|location|zoom|teams/i.test(line)) ?? "";
  const dateCandidate = pageText.split("\n").find((line) => /\b(am|pm|utc|gmt|est|edt|cst|cdt|pst|pdt|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b/i.test(line)) ?? "";
  const descriptionLines = pageText
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line.length > 40 && !line.includes("LinkedIn"))
    .slice(0, 8);
  const eventDescription = unique(descriptionLines).join("\n\n");
  const dateParts = parseDateParts(dateCandidate);
  const isOnline = looksOnline(locationCandidate, pageText);

  if (!isOnline) return null;

  return {
    eventTitle: eventTitle.trim(),
    eventUrl,
    ...dateParts,
    locationText: locationCandidate,
    isOnline,
    eventDescription,
    hostNames: visibleLinkedInNames.slice(0, 10),
    speakerNames: visibleLinkedInNames.slice(0, 10),
    companyNames: unique(links.filter((link) => /company|school|organization|org/i.test(link.href)).map((link) => link.text)).slice(0, 10),
    profileLinks,
    companyLinks,
    topicTags: inferTags(`${eventTitle}\n${pageText}`),
    rawJson: {
      eventTitle,
      eventUrl,
      locationCandidate,
      dateCandidate,
      links: links.slice(0, 80),
      pageTextSample: pageText.slice(0, 6000)
    }
  };
}
