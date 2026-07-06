# Submission Report

## AI Usage
AI was used generally to understand the overall usage of individual routes and services paths and clarify the dataflow if it felt abstract. It was also used to understand how to package certain models, return values, and function calls such as notification events with create_notification() when fixing Bug 2. AI was also valuable in creating additional test cases. A generated test case was used to test the notification system since the given tests did not include them which was very valuable for testing the bug where rating songs did not trigger a notification. Overall AI use was kept small in scope and verified to prevent errors from too much information.

## Codebase Map

### Overview

```

ai201-project5-mixtape-starter/
├── app.py                      # Flask app factory and DB setup
├── models.py                   # SQLAlchemy models for all entities
├── routes/
│   ├── songs.py                # Song sharing, search, and rating routes
│   ├── playlists.py            # Playlist creation and song management
│   ├── users.py                # User profiles, streaks, notifications
│   └── feed.py                 # Friends listening now, activity feed
├── services/
│   ├── streak_service.py       # Listening streak logic
│   ├── feed_service.py         # Friends listening now feed logic
│   ├── search_service.py       # Song search logic
│   ├── notification_service.py # Notification creation and retrieval
│   └── playlist_service.py     # Playlist retrieval logic
├── tests/
│   ├── test_streaks.py
│   ├── test_search.py
│   └── test_playlists.py
├── seed_data.py                # Populates DB with test data
├── requirements.txt
└── .gitignore

```

### Expanded Look

**`app.py`** - Main entry point for the app that initializes the database and the routes.

**`models.py`** — Defines all SQLAlchemy models: User, Song, Tag, Playlist, Rating, ListeningEvent, and Notification, plus three association tables (friendships, song_tags, playlist_entries). Each model includes a to_dict() method for JSON serialization.

**/routes:**

- `songs.py` — Exposes endpoints to search songs, get song details, submit a rating, and record a listening event. Delegates to search_service, notification_service, and streak_service.

- `playlists.py` — Exposes endpoints to create a playlist, fetch playlist metadata, list a playlist's songs, and add a song to a playlist. Delegates to playlist_service and notification_service.

- `users.py` — Exposes endpoints to fetch a user's profile, get their listening streak, list their notifications, and mark a notification as read. Delegates to streak_service and notification_service.

- `feed.py` — Exposes two endpoints: friends currently/recently listening, and a general activity feed. Both delegate entirely to feed_service.

**/services:**

- `feed_service.py` — Builds social feeds from friends' listening activity. get_friends_listening_now returns each friend's most recent song within a 24-hour window (deduplicated per friend); get_activity_feed returns the N most recent events regardless of recency.

- `notification_service.py` — Central hub for ratings and notifications. Handles rating a song (rate_song), adding a song to a playlist plus notifying the original sharer (add_to_playlist), and creating/fetching/marking notifications as read.

- `playlist_service.py` — Handles playlist lifecycle: creating a playlist, fetching its metadata, listing a user's playlists, and retrieving a playlist's songs in position order via the playlist_entries join table.

- `search_service.py` — Handles song lookup: case-insensitive search by title/artist (with tags joined in), and single-song retrieval by ID.

- `streak_service.py` — Tracks and updates each user's consecutive-day listening streak whenever a listening event is recorded, resetting to 1 if a day is skipped and incrementing if the user listened on the previous calendar day.

### Dataflow example: 

**Adding Song to Playlist**
1. `POST "/<playlist_id>/songs"` in `routes/playlists.py` calls
2. `add_to_playlist(playlist_id, song_id, added_by)` in `services/notification_service.py`
3. The function then adds it to the playlist and notifies the user that a new song was added to a playlist.

Generally, routes are called by the HTTP requests. The routes unpack the data from the request and 
call the services functions, then the services functions use the data models to process the information.


## Known Bugs

| # | Title | Affected service |
|---|-------|-----------------|
| 1 | The last song in a playlist never shows up | `playlist_service.py` |
| 2 | I got notified when a friend added my song to a playlist but not when they rated it | `notification_service.py` |
| 3 | My listening streak keeps resetting | `streak_service.py` |


### Reproducing the Bugs

1. `The last song in a playlist never shows up`

- How to reproduce: Hitting the playlist endpoint with `curl -s http://127.0.0.1:5000/playlists/<playlist_id>/songs` will
always show one less song than it shoud.

2. `I got notified when a friend added my song to a playlist but not when they rated it`

- Step 1: check a user's notifications
- Step 2: have another user rate a song
- Step 3: check the original user's notifications again
- Note that the notifications did not change

3. `My listening streak keeps resetting`
- With test data, create a listening event on Saturday > 1, then manually create another listening event on the next day. Check that the streak now says 1 instead of > 1.




## Fixing the Bugs

### 1: `Number of playlists / songs not showing correctly`

- Steps to reproduce: Hit GET /playlists/<id>/songs. Cross-check against test_playlist_returns_all_songs, which seeds exactly 5 songs, asserts len(songs) == 5. Observe the mismatch between the expected and actual return from the GET request.

- How root cause was found: Start at routes/playlists.py where the route just calls get_playlist_songs() with no logic of its own. Follow it into services/playlist_service.py. The query builds the correct full list into songs. Saw that the return line: songs[:-1] — a slice that drops the last item of any list regardless of playlist size.

- Root cause: After building the correct, fully ordered song list, get_playlist_songs() returns songs[:-1] instead of songs. Which truncates the last song from every non-empty playlist every time.

- The fix: Changed songs[:-1] to songs in get_playlist_songs() found in playlist_service.py. 

- Side-effect check: Checked ordering logic untouched (still sorted by position), empty-playlist case unaffected ([][:-1] == [] either way), no other call site is impacted.

### 2: `No notification when a friend rates your song`

- Steps to reproduce: Rate a song as a different user than its sharer, and compared the sharer's GET /users/<id>/notifications before and after which ended up being identical.

- How root cause was found: routes/songs.py's /rate route calls notification_service.rate_song(). Reading that function top to bottom: validates score, loads song/rater, creates or updates the Rating row, commits, returns without a call to create_notification() anywhere. Comparing directly against add_to_playlist() in the same file, which does call create_notification() after its commit, confirmed the established pattern was simply never applied here.

- Root cause: rate_song() never calls create_notification() when it should.

- The fix: Added a create_notification() call after db.session.commit(), guarded by song.shared_by != user_id so self-ratings don't self-notify, in the same way other notifications are checked. 

- Side-effect check: Used a distinct notification_type ("song_rated") so it won't be confused with "song_added_to_playlist" by any future filtering. Added a new test program to test the notification counts.

### 3: `Listening streak resets instead of incrementing on Sundays`

- Steps to reproduce: With test data, create a listening event on Saturday > 1, then manually create another listening event on the next day. Check that the streak now says 1 instead of > 1.

- How root cause was found: routes/songs.py's /listen route calls record_listening_event(), which calls update_listening_streak(). That function's docstring lists a 4-rule spec with no mention of weekdays. Reading the actual elif condition lines, an extra clause, and today.weekday() != 6, was in the increment branch that does not appear in the documented rules.

- Root cause: The increment branch requires `days_since_last == 1 and today.weekday() != 6`. This means listening on a one day gap is only increments if the current day isn't Sunday. On Sundays specifically, it falls through to the else branch and resets the streak to 1, despite the docstring stating no such exception exists.

- The fix: Removed `and today.weekday() != 6`, leaving `elif days_since_last == 1:`. 

- Side-effect check: Checked by running the test_streaks tests and confirming their operation and the bug is not present for other days like Sunday to Monday, Monday to Tuesday, etc.

## Git Commit History Screenshot
![Git Commit History Screenshot](git-commit-history.png)
