CREATE TABLE mriya_events (
 signature TEXT PRIMARY KEY NOT NULL,
 slot INTEGER NOT NULL,
 idx INTEGER NOT NULL,
 seconds INTEGER NOT NULL,
 ok INTEGER NOT NULL,
 fee INTEGER, delta INTEGER, other INTEGER, venues TEXT,
 retries INTEGER NOT NULL DEFAULT 0
);
--> statement-breakpoint
CREATE INDEX events_recent ON mriya_events(seconds DESC,slot DESC,idx DESC);
--> statement-breakpoint
CREATE INDEX needs_detail ON mriya_events(seconds DESC,slot DESC,idx DESC) WHERE fee IS NULL AND retries < 4;
--> statement-breakpoint
CREATE TABLE mriya_sync (
 id INTEGER PRIMARY KEY CHECK(id=1),
 lease INTEGER NOT NULL DEFAULT 0,
 checked INTEGER NOT NULL DEFAULT 0,
 first_seen INTEGER NOT NULL DEFAULT 0,
 head TEXT, backlog TEXT,
 last_error TEXT, detail_error TEXT, fails INTEGER NOT NULL DEFAULT 0
);
