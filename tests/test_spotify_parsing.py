import unittest

from spotify_service import build_playlist_items


def track(track_id, name="Song", uri=None, artists=None, images=None, duration_ms=200000, is_local=False):
    return {
        "id": track_id,
        "uri": uri if uri is not None else (f"spotify:track:{track_id}" if track_id else None),
        "name": name,
        "artists": artists if artists is not None else [{"name": "Artist"}],
        "album": {"images": images if images is not None else [{"url": "http://img/front"}]},
        "duration_ms": duration_ms,
        "is_local": is_local,
    }


class PlaylistParsingTest(unittest.TestCase):
    def test_old_and_new_wrapper_formats(self):
        raw = [
            {"track": track("T1", name="Song A", artists=[{"name": "Artist 1"}, {"name": "Artist 2"}], images=[{"url": "http://img/big"}, {"url": "http://img/small"}])},
            {"item": track("T2", name="Song B", artists=[{"name": "Artist 3"}], images=[], duration_ms=50000)},
        ]
        items = build_playlist_items(raw)
        self.assertEqual(len(items), 2)
        first, second = items

        self.assertEqual(first.position, 0)
        self.assertEqual(first.item_key, "T1#1")
        self.assertEqual(first.track_key, "T1")
        self.assertEqual(first.track_id, "T1")
        self.assertEqual(first.uri, "spotify:track:T1")
        self.assertEqual(first.name, "Song A")
        self.assertEqual(first.artists, "Artist 1, Artist 2")
        self.assertEqual(first.image_url, "http://img/big")
        self.assertEqual(first.duration_ms, 200000)
        self.assertFalse(first.is_local)
        self.assertFalse(first.is_duplicate)

        self.assertEqual(second.position, 1)
        self.assertEqual(second.item_key, "T2#1")
        self.assertEqual(second.track_key, "T2")
        self.assertEqual(second.artists, "Artist 3")
        self.assertIsNone(second.image_url)
        self.assertEqual(second.duration_ms, 50000)
        self.assertFalse(second.is_duplicate)

    def test_duplicate_track_ids_are_collapsed(self):
        raw = [
            {"track": track("T1", name="First occurrence")},
            {"track": track("T1", name="Second occurrence")},
            {"track": track("T2", name="Other")},
        ]
        items = build_playlist_items(raw)
        self.assertEqual([it.item_key for it in items], ["T1#1", "T1#2", "T2#1"])
        self.assertEqual([it.track_key for it in items], ["T1", "T1", "T2"])
        self.assertEqual([it.is_duplicate for it in items], [False, True, False])
        self.assertEqual([it.position for it in items], [0, 1, 2])
        self.assertEqual(len({it.item_key for it in items}), 3)

    def test_local_track_has_local_key_no_cover_and_name(self):
        local_uri = "spotify:local:Artist:Album:Local%20Title:180"
        local = track(
            None,
            name="Local Title",
            uri=local_uri,
            artists=[{"name": "Local Artist"}],
            images=[{"url": "http://should/not/be/used"}],
            duration_ms=180000,
            is_local=True,
        )
        items = build_playlist_items([
            {"track": local},
            {"track": local},
            {"track": track("T1")},
        ])
        first, second, third = items
        self.assertTrue(first.is_local)
        self.assertEqual(first.track_key, "local:" + local_uri)
        self.assertEqual(first.item_key, "local:" + local_uri + "#1")
        self.assertIsNone(first.track_id)
        self.assertEqual(first.uri, local_uri)
        self.assertEqual(first.name, "Local Title")
        self.assertEqual(first.artists, "Local Artist")
        self.assertIsNone(first.image_url)
        self.assertEqual(first.duration_ms, 180000)
        self.assertFalse(first.is_duplicate)
        self.assertTrue(second.is_duplicate)
        self.assertEqual(second.track_key, first.track_key)
        self.assertEqual(second.item_key, "local:" + local_uri + "#2")
        self.assertEqual(third.track_key, "T1")

    def test_missing_fields_use_fallbacks(self):
        raw = [
            {"track": {"id": "T1", "uri": "spotify:track:T1", "is_local": False}},
            {"track": {"id": "T2", "uri": "spotify:track:T2", "name": "", "artists": [], "album": None, "duration_ms": "bad"}},
        ]
        items = build_playlist_items(raw)
        self.assertEqual(items[0].name, "(bez tytułu)")
        self.assertEqual(items[0].artists, "Nieznany artysta")
        self.assertIsNone(items[0].image_url)
        self.assertEqual(items[0].duration_ms, 0)
        self.assertEqual(items[1].name, "(bez tytułu)")
        self.assertEqual(items[1].artists, "Nieznany artysta")
        self.assertEqual(items[1].duration_ms, 0)

    def test_unavailable_item_does_not_crash_and_keeps_position(self):
        raw = [{"track": track("T1")}, {}, {"track": None}, {"track": track("T2")}]
        items = build_playlist_items(raw)
        self.assertEqual(len(items), 4)
        self.assertEqual([it.position for it in items], [0, 1, 2, 3])
        self.assertEqual(items[0].track_key, "T1")
        self.assertEqual(items[3].track_key, "T2")
        self.assertIn("niedostępny", items[1].name)
        self.assertIn("niedostępny", items[2].name)
        self.assertIsNone(items[1].uri)
        self.assertIsNone(items[2].uri)
        self.assertEqual(len({it.item_key for it in items}), 4)

    def test_wrapper_level_is_local_is_honored(self):
        raw = [{"is_local": True, "track": {"name": "Local", "uri": "spotify:local:X:Y:Z:10", "duration_ms": 10000}}]
        items = build_playlist_items(raw)
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0].is_local)
        self.assertEqual(items[0].track_key, "local:spotify:local:X:Y:Z:10")
        self.assertEqual(items[0].artists, "Nieznany artysta")
        self.assertIsNone(items[0].image_url)

    def test_local_file_episode_uses_show_name_and_episode_image(self):
        raw = [
            {
                "track": {
                    "id": "EP1",
                    "uri": "spotify:episode:EP1",
                    "name": "Norweski Ogrodnik",
                    "type": "episode",
                    "duration_ms": 361395,
                    "artists": None,
                    "images": [{"url": "http://img/episode"}, {"url": "http://img/small"}],
                    "show": {
                        "name": "Local Files",
                        "publisher": "Piotryk",
                        "images": [{"url": "http://img/show"}],
                    },
                }
            },
            {
                "track": {
                    "id": "EP2",
                    "uri": "spotify:episode:EP2",
                    "name": "Podcast Odcinek",
                    "type": "episode",
                    "duration_ms": 1000,
                    "show": {
                        "name": "",
                        "publisher": "Wydawca",
                        "images": [{"url": "http://img/show2"}],
                    },
                }
            },
            {
                "track": {
                    "id": "EP3",
                    "uri": "spotify:episode:EP3",
                    "name": "Bez show",
                    "type": "episode",
                    "duration_ms": 1000,
                }
            },
        ]
        items = build_playlist_items(raw)
        first, second, third = items
        self.assertEqual(first.track_key, "EP1")
        self.assertEqual(first.uri, "spotify:episode:EP1")
        self.assertEqual(first.artists, "Local Files")
        self.assertEqual(first.image_url, "http://img/episode")
        self.assertFalse(first.is_local)
        self.assertEqual(first.duration_ms, 361395)
        self.assertEqual(second.artists, "Wydawca")
        self.assertEqual(second.image_url, "http://img/show2")
        self.assertEqual(third.artists, "Nieznany artysta")
        self.assertIsNone(third.image_url)

    def test_episode_with_artists_keeps_them_and_album_images_win(self):
        raw = [
            {
                "track": {
                    "id": "EP4",
                    "uri": "spotify:episode:EP4",
                    "name": "Z Artysta",
                    "type": "episode",
                    "artists": [{"name": "Gosc"}],
                    "images": [{"url": "http://img/ep"}],
                    "show": {"name": "Show", "images": [{"url": "http://img/show"}]},
                }
            },
            {
                "track": {
                    "id": "T1",
                    "uri": "spotify:track:T1",
                    "name": "Song",
                    "artists": [{"name": "Artist"}],
                    "album": {"images": []},
                    "images": [{"url": "http://img/track"}],
                }
            },
        ]
        items = build_playlist_items(raw)
        self.assertEqual(items[0].artists, "Gosc")
        self.assertEqual(items[0].image_url, "http://img/ep")
        self.assertEqual(items[1].artists, "Artist")
        self.assertEqual(items[1].image_url, "http://img/track")


if __name__ == "__main__":
    unittest.main()
