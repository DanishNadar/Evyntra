import path from "node:path";
import { fileURLToPath } from "node:url";
import type { ScrapedEventDetails } from "../../shared/types/eventTypes.js";
import { openSqliteDb, parseArgs, runSqlFile } from "../../shared/database/sqliteUtils.js";

const currentFile = fileURLToPath(import.meta.url);
const currentDir = path.dirname(currentFile);
const schemaPath = path.join(currentDir, "eventSchema.sql");

export function setupEventDatabase(dbPath: string) {
  const db = openSqliteDb(dbPath);
  runSqlFile(db, schemaPath);
  migrateEventDatabase(db);
  return db;
}

function migrateEventDatabase(db: ReturnType<typeof openSqliteDb>) {
  const existingColumns = new Set(
    db.prepare("SELECT name FROM pragma_table_info('events')").all().map((row) => String((row as { name: string }).name))
  );
  const columnsToAdd = [
    ["recommendationSummary", "TEXT"],
    ["matchScore", "REAL"],
    ["calendarStatus", "TEXT DEFAULT 'notAdded'"],
    ["calendarAddedAt", "TEXT"],
    ["calendarEventId", "TEXT"],
    ["calendarIcsPath", "TEXT"]
  ];

  for (const [columnName, columnType] of columnsToAdd) {
    if (!existingColumns.has(columnName)) {
      db.exec(`ALTER TABLE events ADD COLUMN ${columnName} ${columnType}`);
    }
  }
}

export function saveEvent(dbPath: string, eventDetails: ScrapedEventDetails) {
  const db = setupEventDatabase(dbPath);
  const now = new Date().toISOString();
  const statement = db.prepare(`
    INSERT INTO events (
      eventTitle, eventUrl, eventDate, eventStartTime, eventEndTime, eventTimezone,
      locationText, isOnline, eventDescription, hostNames, speakerNames, companyNames,
      profileLinks, companyLinks, topicTags, scrapedAt, sourcePlatform,
      recommendationStatus, recommendationSummary, matchScore,
      calendarStatus, calendarAddedAt, calendarEventId, calendarIcsPath, rawJson
    ) VALUES (
      ?, ?, ?, ?, ?, ?,
      ?, ?, ?, ?, ?, ?,
      ?, ?, ?, ?, ?, ?, ?,
      ?, ?, ?, ?, ?, ?
    )
    ON CONFLICT(eventTitle) DO UPDATE SET
      eventUrl = excluded.eventUrl,
      eventDate = excluded.eventDate,
      eventStartTime = excluded.eventStartTime,
      eventEndTime = excluded.eventEndTime,
      eventTimezone = excluded.eventTimezone,
      locationText = excluded.locationText,
      isOnline = excluded.isOnline,
      eventDescription = excluded.eventDescription,
      hostNames = excluded.hostNames,
      speakerNames = excluded.speakerNames,
      companyNames = excluded.companyNames,
      profileLinks = excluded.profileLinks,
      companyLinks = excluded.companyLinks,
      topicTags = excluded.topicTags,
      scrapedAt = excluded.scrapedAt,
      sourcePlatform = excluded.sourcePlatform,
      rawJson = excluded.rawJson
  `);

  statement.run(
    eventDetails.eventTitle,
    eventDetails.eventUrl,
    eventDetails.eventDate ?? "",
    eventDetails.eventStartTime ?? "",
    eventDetails.eventEndTime ?? "",
    eventDetails.eventTimezone ?? "",
    eventDetails.locationText ?? "",
    eventDetails.isOnline ? 1 : 0,
    eventDetails.eventDescription ?? "",
    JSON.stringify(eventDetails.hostNames),
    JSON.stringify(eventDetails.speakerNames),
    JSON.stringify(eventDetails.companyNames),
    JSON.stringify(eventDetails.profileLinks),
    JSON.stringify(eventDetails.companyLinks),
    JSON.stringify(eventDetails.topicTags),
    now,
    "linkedin",
    "new",
    "",
    null,
    "notAdded",
    "",
    "",
    "",
    JSON.stringify(eventDetails.rawJson, null, 2)
  );

  db.close();
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const args = parseArgs(process.argv.slice(2));
  const dbPath = String(args.db ?? "data/events/linkedInEvents.sqlite");
  const db = setupEventDatabase(dbPath);
  db.close();
  console.log(`Created or refreshed SQLite schema at ${dbPath}`);
}
