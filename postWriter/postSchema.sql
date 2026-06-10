CREATE TABLE IF NOT EXISTS posts (
  postId INTEGER PRIMARY KEY AUTOINCREMENT,
  postTitle TEXT,
  postText TEXT,
  postTopic TEXT,
  eventTitle TEXT,
  createdAt TEXT,
  sourceNotesPath TEXT,
  styleTags TEXT
);

CREATE INDEX IF NOT EXISTS idxPostsCreatedAt ON posts (createdAt);
CREATE INDEX IF NOT EXISTS idxPostsEventTitle ON posts (eventTitle);
