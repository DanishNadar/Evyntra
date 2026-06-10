CREATE TABLE IF NOT EXISTS events (
  eventTitle TEXT PRIMARY KEY,
  eventUrl TEXT,
  eventDate TEXT,
  eventStartTime TEXT,
  eventEndTime TEXT,
  eventTimezone TEXT,
  locationText TEXT,
  isOnline INTEGER,
  eventDescription TEXT,
  hostNames TEXT,
  speakerNames TEXT,
  companyNames TEXT,
  profileLinks TEXT,
  companyLinks TEXT,
  topicTags TEXT,
  scrapedAt TEXT,
  sourcePlatform TEXT,
  recommendationStatus TEXT,
  recommendationSummary TEXT,
  matchScore REAL,
  calendarStatus TEXT DEFAULT 'notAdded',
  calendarAddedAt TEXT,
  calendarEventId TEXT,
  calendarIcsPath TEXT,
  rawJson TEXT
);

CREATE INDEX IF NOT EXISTS idxEventsIsOnline ON events (isOnline);
CREATE INDEX IF NOT EXISTS idxEventsScrapedAt ON events (scrapedAt);
CREATE INDEX IF NOT EXISTS idxEventsRecommendationStatus ON events (recommendationStatus);
CREATE INDEX IF NOT EXISTS idxEventsMatchScore ON events (matchScore);
CREATE INDEX IF NOT EXISTS idxEventsCalendarStatus ON events (calendarStatus);
