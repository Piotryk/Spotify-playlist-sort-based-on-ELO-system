# SpotifySorterELO

[Polish version](README%20-%20pl.md)

SpotifySorterELO helps you sort your Spotify playlist by preference by comparing tracks in pairs. You choose the track you like more, and the app updates local ELO ratings. When the order is ready, you can save it back to Spotify. Progress is stored locally, so you can close the app and come back to it later.

## Requirements

- Windows and Python 3.11 (the project uses `.venv`).
- Playback requires a Spotify Premium account and the Spotify app open on your phone or computer. Comparing, ranking, resetting, and publishing work without Premium; publishing requires an account with permission to modify the playlist.
- Access to the Spotify API: [Spotify Developer Dashboard](https://developer.spotify.com/dashboard).

## Configuration

1. Copy `.env.example` to `.env` and fill in `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET`, and `SPOTIPY_CLIENT_URL` (Redirect URIs).
2. `SCOPE_MASTER` in `.env` must include:
   `playlist-read-private playlist-read-collaborative playlist-modify-public playlist-modify-private user-read-playback-state user-modify-playback-state`.
3. After changing the permission scope, delete `data/oauth_cache` and sign in again on the next launch (Spotify will open your browser).

Settings, comparison history, backups, and covers are stored locally in the `data/` directory. The `.env` file is not part of the repository.
If you want to change any parameters (e.g. the parameters used to calculate ELO), they are all in `defaults.py`.

## Language and copying text

- The app starts in English by default. The **EN | PL** switch on the playlist selection screen and in the sorting view changes the language; your choice is remembered.

## How to use

### 1. Choose a playlist

On first launch, Spotify opens a browser for authorization.

After startup, you'll see a list of your playlists (private and shared). The most recently selected playlist is highlighted. Click **Refresh** to reload the list, or **Select** on a playlist to start sorting.

Above the list is the **Pre-sorted** checkbox:

- If the playlist has no comparison history yet, checking it gives tracks initial ratings based on their order in the playlist.
- If the playlist already has comparison history, this setting is ignored and the saved ratings are used.
- The mode is remembered for each playlist. It will be applied again after resetting ratings.

### 2. Compare tracks

In the sorting screen you'll see two track cards. Choose the one you like more with the **Choose** button or the `←` / `→` key. If the tracks are equally good, click **Draw** or press `↓`.

- After each choice, the next pair appears automatically.
- **Pairing** offers four modes: **Mini-tournament (default)** compares smaller groups of tracks with the fewest games, **Fewest games** picks pairs based on game count and rating, **Random** picks pairs at random, and **Keep one** keeps one track from the previous pair and picks its next opponent.
- The progress bar shows how many tracks already have the minimum number of comparisons (5 by default) needed for meaningful results. Once the threshold is reached, the **Ready to sort!** status appears — you can keep comparing to refine the results.
- On the left is the **ELO ranking** panel with the current order that will be saved to Spotify. The panel is for viewing only. Colors mean: green — winner of the last comparison, red — loser, yellow — track with no comparisons, neutral — the rest.
- In **Pre-sorted** mode, the ranking also shows an arrow for the change relative to the starting position: green `↑` — moved up, red `↓` — moved down, neutral `-` — unchanged.
- On each card you can check **Mark for removal**. The choice is saved together with your vote or draw; a marked track still takes part in comparisons, and its name is struck through in the ranking. It will be removed from the playlist when you update it on Spotify. You can clear marks with the **Reset marks…** button.
- Each playlist's session is saved locally and resumed after restarting the app. New tracks on the playlist get an initial rating, and tracks removed from the playlist are skipped.

### 3. Playback (optional)

Each card has **▶ From 0:00** and **▶ From 1:00** buttons. In the header you'll find a shared **⏸ Pause** button, the **Auto-pause** checkbox, and the playback status.

- Spotify must be open on an active device (phone or computer). The app selects the device automatically and remembers the last one.
- **Auto-pause** (on by default) stops the music after a vote or draw. If you uncheck it, playback continues.
- Tracks shorter than 75 seconds don't have an active **From 1:00** button.
- Classic local files cannot be played through Spotify — their playback buttons are disabled. Modern Spotify “Local Files” entries work like regular tracks.
- Playback errors (no Premium, no active device, Spotify app closed, etc.) appear as a clear message in the header and don't block comparisons.
- Tracks unavailable in your Spotify market have disabled playback buttons, and a message appears on the card and in the header. You can still compare and save such tracks to the playlist. This doesn't apply to episodes or local files.

### 4. Update the playlist on Spotify

The **Update on Spotify** button is highlighted once the threshold is reached, but you can use it at any time.

- It orders track positions on Spotify according to the ranking panel and removes all occurrences of tracks marked for removal from Spotify. Duplicate songs are placed at the end of the playlist.
- Changes apply only to the currently selected playlist.
- Marked local files and other items that cannot be removed stay in the playlist and remain marked. Due to API limitations, they must be removed from the playlist manually.
- Before saving, the app refreshes the playlist and takes any changes into account: new tracks get an initial rating, and removed tracks disappear.
- In **Pre-sorted** mode, publishing changes the order on Spotify, but the arrows in the ranking still show the change relative to the original starting position.
- After a successful publish, the button stays disabled until the next comparison; after an error, you can try again right away. While publishing, voting, playback, and closing the window are blocked.

### 5. Reset ratings and marks

The **Reset ratings…** button is on the right side of the action row. It's useful when the user has changed or the entire playlist has been replaced.

- Before resetting, a backup of the data is created automatically in `data/backups/`.
- The reset restores active tracks to their starting state, clears comparison history, and sets progress to 0%. In **Pre-sorted** mode, all arrows in the ranking become neutral.
- The reset doesn't change the playlist on Spotify or other playlists. If **Auto-pause** is enabled, it also stops the music.

The **Reset marks…** button clears only removal marks on the current playlist. Ratings and comparison history remain unchanged.

### 6. Automatic playlist opening and other settings

- **Open this playlist on startup** (checkbox in the sorting view header): on the next launch, the app opens this playlist right away and skips the playlist list. The setting is remembered.
- **Back to playlists** returns to the playlist list. It uses the cache if the list was already loaded in this session. Otherwise, the current list is fetched from Spotify.
- **Auto-pause** is remembered locally.

### Keyboard shortcuts

| Key | Action |
|---|---|
| `←` / `→` | choose the left / right track |
| `↓` | mark the current pair as a draw |
| `Space` | pause playback |
| `Shift` + `←` / `→` | play the left / right track from 0:00 |
| `Ctrl` + `←` / `→` | play the left / right track from 1:00 |
