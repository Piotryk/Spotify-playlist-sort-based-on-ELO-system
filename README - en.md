# SpotifySort ELO

[Polish version](README.md)

An application for sorting a Spotify playlist by comparing tracks in pairs. Each choice updates local ELO ratings; when the order is ready, you can publish it back to Spotify with one button. Ratings, comparison history, and settings are stored locally in SQLite, so you can stop and resume later.

## Requirements

- Windows and Python 3.11 (the project uses `.venv`).
- Spotify Premium and the Spotify app open on a phone or computer are required for playback. Comparing, ranking, and resetting work without Premium; publishing requires an account with permission to modify the playlist.
- An app in the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) with a redirect URI matching `.env` (default: `http://127.0.0.1:8080/callback`).

## Configuration

1. Copy `.env.example` to `.env` and set `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET`, and `SPOTIPY_CLIENT_URL`.
2. `SCOPE_MASTER` in `.env` must include:
   `playlist-read-private playlist-read-collaborative playlist-modify-public playlist-modify-private user-read-playback-state user-modify-playback-state`.
3. If you change the permissions, delete `data/oauth_cache` and sign in again on the next launch (Spotify will open a browser).

Secrets are stored only in `.env` (outside version control). The OAuth token, database `data/spotify_sort_elo.db`, backups in `data/backups/`, and cover cache in `data/cache/covers/` are stored under `data/`.

On first launch, Spotify opens a browser for authorization.

## Language and copying text

The app starts in English by default. Use the small **EN | PL** switch on the playlist chooser or sorter to change the language. Currently available: Polish and English. Comments in code will be translated to english soon.

## How to use

### 1. Choose a playlist

After startup, you will see your playlists, including private and collaborative playlists. Each card shows a cover, name, track count, and owner. The most recently selected playlist is highlighted. Click **Select** to start sorting.

Above the list is the **Pre-sorted** checkbox:

- If a playlist has no comparison history, enabling it assigns starting ratings based on playlist order (`max(0, 1500 + N // 2 − position)`, for example 1502, 1501, 1500, 1499, 1498 for five tracks; the starting rating never drops below 0).
- If the playlist already has comparison history, the checkbox is ignored and saved ratings are used.
- The starting mode is remembered per playlist. Resetting ratings applies the same mode again and refreshes the starting positions to match the current playlist order.
- The checkbox state is remembered during the current app session when you return to the playlist chooser. When a playlist opens automatically at startup, the checkbox reflects the mode used for that playlist.

### 2. Compare tracks

The sorter shows two track cards. Choose the track you prefer with **Choose** or the `←` / `→` keys. If the tracks are equal, click **Draw** below “VS” or press `↓`.

- Each choice recalculates and saves ELO, then displays the next pair.
- The **Pairing** dropdown offers four methods: **Mini-tournament** (default), which compares up to 10 tracks with the fewest games for 3 comparisons per group; the existing method based on game counts and rating; **Random**; and **Keep one**. The values 10 and 3, and the 100% probability for **Keep one**, can be changed in `defaults.py`.
- The progress bar shows how many tracks have reached the minimum number of games (5 by default). Once the threshold is reached, a **Ready to sort** message appears; you can keep comparing to refine the results.
- The **ELO ranking** panel on the left shows the current order (the same order used for publishing). Colors indicate the winner (green), loser (red), a track with no games and its starting rating (yellow), and other tracks (neutral). The panel is informational.
- Each card has a **Mark for removal** checkbox. Its state is saved when you vote or declare a draw; marked tracks continue to be compared, and their names are struck through in the ranking. Changing a checkbox without resolving the pair does not save that change yet.
- Ranking rows start with an ordinal position (1, 2, 3, …), right-aligned in a column that also supports four-digit numbers. For a playlist opened in **Pre-sorted** mode, an arrow also shows the change from its starting position: green `↑` means it moved up, red `↓` means it moved down, and neutral `-` means no change. Starting positions are captured when sorting begins in this mode and are not changed by publishing or sorting (new tracks are appended to the starting order; removed tracks are ignored). In the default mode, the ordinal position is shown without an arrow.
- A **local files** count is shown next to the active track count (in the statistics below the cards and in the header). It counts unique active logical tracks, with duplicates grouped together: both classic local files and modern Spotify “Local Files” items (episodes from a private show) are included. Regular podcast episodes are not counted. The count updates after playlist changes, publishing, and resetting.
- ELO is displayed as an integer in the UI (calculations and saved values remain floating point). Cards and ranking show the first artist, and long titles are shortened for display only (parentheses and trailing dash-separated fragments containing words such as `edit`, `remix`, `remaster`, `feat.`, `version`, or `mix` are removed); full metadata remains in the database.
- Each playlist’s session is stored locally and resumes after restarting. New tracks receive a starting rating and enter comparisons; removed tracks are deactivated while their history is retained.

### 3. Playback (optional)

Each card has **▶ From 0:00** and **▶ From 1:00** buttons. The header has a shared **⏸ Pause** button, an **Auto-pause** checkbox, and playback status.

- Spotify must be open on an active device (phone or computer). The app selects a device and remembers the last one used.
- **Auto-pause** (enabled by default) pauses playback after a vote or draw. If unchecked, playback continues. The preference is saved.
- Resetting ratings also pauses playback only when **Auto-pause** is enabled.
- Tracks shorter than 75 seconds do not have an active **From 1:00** button.
- Classic local files (`is_local`) cannot be played through Spotify, so playback buttons are disabled for them. Modern Spotify “Local Files” items behave like regular tracks. Both formats are included in the local files count in the statistics and header.
- Playback errors (no Premium, no active device, Spotify app closed, etc.) appear as a readable header message and do not prevent comparisons.
- Track availability in your market is checked when the playlist is loaded (using Spotify data for the account country). Tracks marked as unavailable have their playback buttons disabled right away, and the card and header show “This track is not available in your Spotify market”. This does not affect publishing or ranking: the track can still be compared and kept in the playlist. If the playlist has no availability information, the check runs on the first playback attempt (only for `spotify:track:...`, with a message that includes the country); episodes and local files are not blocked this way, and check errors never block playback.

### 4. Update the Spotify playlist

The **Update on Spotify** button is on the left side of the action row below the progress bar. It is highlighted after the threshold is reached, but can be used at any time.

- The app removes every marked occurrence with a Spotify track ID, then sorts the remaining items using the ranking: highest ELO, then more wins, then original position. Changes affect only this playlist.
- Marked local files and other items without a Spotify track ID cannot be removed; they remain in the playlist and stay marked. The app warns about them even if publishing fails.
- Before writing, the app refreshes the playlist and accounts for changes (new tracks receive a starting rating; removed tracks are skipped).
- After removal and reordering, the app verifies that Spotify has the expected contents and order. The result appears below the buttons; a warning dialog appears if marked items without a track ID could not be removed.
- In **Pre-sorted** mode, publishing changes the Spotify order but does not change the saved starting positions used by ranking arrows.
- After successful publishing, the button stays disabled until the next comparison (it can be retried immediately after an error). Voting, playback, and closing the window are disabled while publishing.

### 5. Reset ratings

The **Reset ratings…** button is on the right side of the action row, away from publishing. It is useful if the Spotify user changed or the playlist was replaced.

- A confirmation appears with **Cancel** as the default.
- A database backup is automatically created in `data/backups/` before resetting.
- Reset restores the starting state for active tracks (the default rating or a positional seed for a **Pre-sorted** playlist), clears comparison history, and sets progress to 0%. In **Pre-sorted** mode, starting positions are refreshed to the current order, so all arrows are neutral after reset. The Spotify playlist and other playlists in the database are unchanged.
- The reset result appears in the message area and disappears after the next comparison.

### 6. Automatically open a playlist and other settings

- **Open this playlist on startup** (a checkbox in the sorter header): on the next launch, the app opens this playlist directly and skips the playlist chooser. The setting is saved; unchecking it restores the playlist list at startup.
- **Back to playlists** returns to the playlist list without fetching it again if it was already loaded in the current session. If the list has not been loaded (for example, when starting with automatic opening enabled), it is fetched from Spotify.
- **Auto-pause** is saved locally, as described above.

### Keyboard shortcuts

| Key | Action |
|---|---|
| `←` / `→` | Choose the left / right track |
| `↓` | Declare a draw for the current pair |
| `Space` | Pause playback |
| `Shift` + `←` / `→` | Play the left / right track from 0:00 |
| `Ctrl` + `←` / `→` | Play the left / right track from 1:00 |

## Tests

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
```

Tests do not require a Spotify connection or Premium account.

This file is a manually maintained English translation of `README.md`. Changes to the Polish README are not automatically translated here.