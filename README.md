# AI Event Pipeline

A local CLI pipeline for finding online AI events, ranking them against your learning goals, drafting thoughtful LinkedIn posts, and generating LinkedIn-ready event visuals.

The first version uses:

- TypeScript and Playwright for LinkedIn browser automation.
- SQLite for local, inspectable event and post data.
- Python for local LLM and image workflows.
- Manual LinkedIn login only. The scraper does not bypass login walls, CAPTCHA, verification, rate limits, or anti-bot systems.

## Project Layout

```text
aiEventPipeline/
  data/events/
  data/posts/
  data/images/
  linkedinEventScraper/src/
  eventRecommender/
  postWriter/
  imageGenerator/
  calendarSync/
  shared/
  sampleInputs/
```

## Install Node Dependencies

From this folder:

```bash
npm install
npx playwright install chromium
```

## Install Python Dependencies

Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

Recommended optional packages:

```bash
python -m pip install llama-cpp-python
python -m pip install torch diffusers transformers accelerate safetensors
```

Use `llama-cpp-python` for local GGUF text models. Use `diffusers` and `torch` for local image generation. If these are not installed, the post writer and recommender can still run in lightweight fallback modes when `--modelPath` is omitted, and the image generator can run with `--skipGeneration`.

## Set Up Databases

Create or refresh the events table:

```bash
npm run setupDb -- --db data/events/linkedInEvents_YYYYMMDD_HHMM.sqlite
```

The LinkedIn scraper also creates the schema automatically.

## LinkedIn Compliance Warning

Use this tool only with your own normal browser session. You are responsible for following LinkedIn's terms, rate limits, and access rules.

The scraper:

- Opens a visible Chromium browser through Playwright.
- Lets you log in manually.
- Stores browser state only in a local persistent profile after you log in.
- Uses low request volume and delays.
- Pauses if LinkedIn shows verification, blocked access, CAPTCHA, or a checkpoint.
- Does not bypass LinkedIn security, login walls, CAPTCHA, rate limits, or anti-bot systems.

## Run the LinkedIn Event Scraper

```bash
npm run scrapeLinkedInEvents -- --query "AI Events" --db "data/events/linkedInEvents_YYYYMMDD_HHMM.sqlite"
```

Optional:

```bash
npm run scrapeLinkedInEvents -- --query "AI Engineering webinar" --db data/events/linkedInEvents.sqlite --limit 10
```

To refresh the database, run the scraper again with the same `--db` path. Duplicate event titles update the existing row because `eventTitle` is the primary key.

The scraper saves only events that look online. It ignores in-person or unclear physical-only events.

## Run Event Recommendations

```bash
python eventRecommender/recommendEvents.py \
  --db data/events/linkedInEvents_YYYYMMDD_HHMM.sqlite \
  --profile sampleInputs/profile.txt \
  --preferences sampleInputs/eventPreferences.txt \
  --out data/events/recommendedEvents_YYYYMMDD_HHMM.md
```

With a local GGUF model:

```bash
python eventRecommender/recommendEvents.py \
  --db data/events/linkedInEvents_YYYYMMDD_HHMM.sqlite \
  --profile sampleInputs/profile.txt \
  --preferences sampleInputs/eventPreferences.txt \
  --modelPath models/qwen2.5-3b-instruct.gguf \
  --out data/events/recommendedEvents_YYYYMMDD_HHMM.md
```

Supported local model choices include Qwen2.5 Instruct GGUF files, Phi-3.5 mini instruct, Gemma 2 2B IT, and SmolLM2 instruct when your local tooling and license setup support them.

The recommender also updates the event database with `recommendationStatus`, `recommendationSummary`, and `matchScore`, which lets the calendar sync command export only top recommended events later.

## Generate a LinkedIn Post

```bash
python postWriter/writeLinkedInPost.py \
  --notes sampleInputs/eventNotes.txt \
  --profile sampleInputs/profile.txt \
  --styleDb data/posts/myLinkedInPosts.sqlite \
  --modelPath models/qwen2.5-3b-instruct.gguf \
  --out data/posts/generatedPost_YYYYMMDD_HHMM.md
```

If you do not have a local model ready yet, omit `--modelPath`:

```bash
python postWriter/writeLinkedInPost.py \
  --notes sampleInputs/eventNotes.txt \
  --profile sampleInputs/profile.txt \
  --styleDb data/posts/myLinkedInPosts.sqlite \
  --out data/posts/generatedPost_YYYYMMDD_HHMM.md
```

Previous posts are read from `data/posts/myLinkedInPosts.sqlite` using the `posts` table. If the database does not exist, the script creates it.

## Generate an Event Image

Prompt only:

```bash
python imageGenerator/generateEventImage.py \
  --eventContent sampleInputs/eventNotes.txt \
  --imageBrief sampleInputs/imageBrief.txt \
  --out data/images/generatedEventImage_YYYYMMDD_HHMM.png \
  --skipGeneration
```

Run local image generation:

```bash
python imageGenerator/generateEventImage.py \
  --eventContent sampleInputs/eventNotes.txt \
  --imageBrief sampleInputs/imageBrief.txt \
  --out data/images/generatedEventImage_YYYYMMDD_HHMM.png \
  --modelId segmind/tiny-sd \
  --device cpu \
  --steps 4 \
  --width 512 \
  --height 512 \
  --seed 42
```

For stronger hardware, try `stabilityai/sdxl-turbo`, `runwayml/stable-diffusion-v1-5`, `latent-consistency/lcm-lora-sdv1-5`, or `dreamlike-art/dreamlike-photoreal-2.0` if your local environment supports them.

## Export Events to Outlook ICS

Create an Outlook-compatible `.ics` calendar file from online LinkedIn events:

```bash
python calendarSync/addEventsToOutlook.py \
  --db data/events/linkedInEvents_YYYYMMDD_HHMM.sqlite \
  --mode ics \
  --out data/events/linkedInEventsCalendar_YYYYMMDD_HHMM.ics
```

The export includes only events where:

- `isOnline = 1`
- `eventDate` is present
- `eventStartTime` is present
- `eventUrl` is present

If no separate meeting link is available, the LinkedIn event URL is used as the calendar location and event link.

## Preview Calendar Events First

Run a dry run before creating an ICS file or syncing:

```bash
python calendarSync/addEventsToOutlook.py \
  --db data/events/linkedInEvents_YYYYMMDD_HHMM.sqlite \
  --mode ics \
  --dryRun true
```

## Import the ICS File into Outlook

After generating the `.ics` file, open it directly or import it in Outlook:

- Outlook desktop: open the `.ics` file, then save or import the event calendar items.
- Outlook on the web: go to Calendar, choose Add calendar, upload from file, then select the generated `.ics`.

## Sync Only Top Recommended Events

After running the recommender, export only the strongest matches:

```bash
python calendarSync/addEventsToOutlook.py \
  --db data/events/linkedInEvents_YYYYMMDD_HHMM.sqlite \
  --mode ics \
  --recommendedOnly true \
  --minMatchScore 8 \
  --limit 10 \
  --out data/events/topRecommendedAiEvents.ics
```

The command updates calendar tracking columns:

- `calendarStatus`
- `calendarAddedAt`
- `calendarEventId`
- `calendarIcsPath`

Statuses include `notAdded`, `exportedIcs`, `syncedOutlook`, `skippedMissingDate`, `skippedMissingTime`, and `failed`.

## Future Microsoft Graph Outlook Sync

Direct Outlook calendar creation is available as an optional mode:

```bash
python calendarSync/addEventsToOutlook.py \
  --db data/events/linkedInEvents_YYYYMMDD_HHMM.sqlite \
  --mode graph
```

Graph mode uses Microsoft OAuth and does not hardcode credentials. Add these values to `.env`:

```bash
MS_GRAPH_CLIENT_ID=your-azure-app-client-id
MS_GRAPH_TENANT_ID=your-tenant-id-or-common
```

Then install the optional packages:

```bash
python -m pip install msal requests
```

In Azure, register an application that supports public client/device-code login and grants delegated `Calendars.ReadWrite` permission. If credentials or packages are missing, the command prints a clear setup message and points you back to `--mode ics`.

## Add Future Scrapers

Add new scraper folders beside `linkedinEventScraper`, for example:

```text
eventbriteEventScraper/
meetupEventScraper/
```

Each scraper should normalize its output into the same `events` table fields:

- `eventTitle`
- `eventUrl`
- `eventDate`
- `eventStartTime`
- `eventEndTime`
- `eventTimezone`
- `locationText`
- `isOnline`
- `eventDescription`
- `hostNames`
- `speakerNames`
- `companyNames`
- `profileLinks`
- `companyLinks`
- `topicTags`
- `scrapedAt`
- `sourcePlatform`
- `recommendationStatus`
- `rawJson`

Use `sourcePlatform` values such as `eventbrite` or `meetup`.

## Troubleshooting

- Missing database file: create it with `npm run setupDb` or run the scraper first.
- Missing profile, preferences, notes, or brief files: check the path passed to the CLI.
- No online events found: broaden your search query or inspect LinkedIn results manually.
- LinkedIn login required: complete login in the visible browser and press Enter in the terminal.
- LinkedIn verification or blocked access: resolve it manually. The scraper will not bypass it.
- Model path not found: verify the GGUF path or omit `--modelPath`.
- `llama-cpp-python` missing: install it or run without `--modelPath`.
- CPU image generation unavailable: reduce size and steps, use `--skipGeneration`, or run on a GPU with `--device cuda`.
- Playwright browser missing: run `npx playwright install chromium`.
- Calendar export skipped events: confirm `eventDate`, `eventStartTime`, and `eventUrl` are populated in SQLite.
- Graph sync credentials missing: use `--mode ics` or add Microsoft Graph OAuth values to `.env`.
