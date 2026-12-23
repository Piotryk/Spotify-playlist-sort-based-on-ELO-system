import unittest

from playback import Device, PlaybackController, PlaybackError
from repository import Repository
from spotify_service import SpotifyService, translate_playback_error
from spotipy.exceptions import SpotifyException


class FakeService:
    def __init__(self, devices=None, play_outcomes=None, pause_outcomes=None, devices_error=None):
        self.devices_list = list(devices or [])
        self.play_outcomes = list(play_outcomes or [])
        self.pause_outcomes = list(pause_outcomes or [])
        self.devices_error = devices_error
        self.devices_calls = 0
        self.play_calls = []
        self.pause_calls = []

    def get_devices(self):
        self.devices_calls += 1
        if self.devices_error is not None:
            raise self.devices_error
        return list(self.devices_list)

    def play_track(self, playlist_id, track_uri, device_id, position_ms=0):
        self.play_calls.append((playlist_id, track_uri, device_id, position_ms))
        if self.play_outcomes:
            outcome = self.play_outcomes.pop(0)
            if outcome is not None:
                raise outcome

    def pause_playback(self, device_id=None):
        self.pause_calls.append(device_id)
        if self.pause_outcomes:
            outcome = self.pause_outcomes.pop(0)
            if outcome is not None:
                raise outcome


class PlaybackControllerTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repository(":memory:")
        self.addCleanup(self.repo.close)
        self.playlist = "PL_TEST"
        self.uri = "spotify:track:T1"

    def controller(self, service):
        return PlaybackController(service, self.repo, self.playlist)

    def test_play_rejects_local_track_without_calling_service(self):
        service = FakeService()
        controller = self.controller(service)
        with self.assertRaises(PlaybackError) as ctx:
            controller.play("spotify:local:A:B:C:60", is_local=True)
        self.assertEqual(ctx.exception.code, "local")
        self.assertEqual(service.play_calls, [])
        self.assertEqual(service.devices_calls, 0)

    def test_play_rejects_missing_uri(self):
        service = FakeService()
        controller = self.controller(service)
        with self.assertRaises(PlaybackError) as ctx:
            controller.play(None)
        self.assertEqual(ctx.exception.code, "local")
        self.assertEqual(service.play_calls, [])

    def test_play_uses_saved_device_first_and_passes_position(self):
        self.repo.set_last_device_id("saved")
        service = FakeService(
            devices=[
                Device("active", "Active", is_active=True),
                Device("saved", "Saved"),
            ]
        )
        controller = self.controller(service)
        device_id = controller.play(self.uri, position_ms=60000)
        self.assertEqual(device_id, "saved")
        self.assertEqual(service.play_calls, [(self.playlist, self.uri, "saved", 60000)])
        self.assertEqual(service.devices_calls, 0)
        self.assertEqual(self.repo.get_last_device_id(), "saved")

    def test_play_without_saved_device_picks_active_and_remembers_it(self):
        service = FakeService(
            devices=[
                Device("first", "First"),
                Device("active", "Active", is_active=True),
                Device("last", "Last"),
            ]
        )
        controller = self.controller(service)
        device_id = controller.play(self.uri, position_ms=0)
        self.assertEqual(device_id, "active")
        self.assertEqual(service.play_calls, [(self.playlist, self.uri, "active", 0)])
        self.assertEqual(service.devices_calls, 1)
        self.assertEqual(self.repo.get_last_device_id(), "active")

    def test_play_stale_saved_device_falls_back_to_active(self):
        self.repo.set_last_device_id("saved")
        service = FakeService(
            devices=[
                Device("other", "Other"),
                Device("saved", "Saved"),
                Device("active", "Active", is_active=True),
            ],
            play_outcomes=[PlaybackError("stale", "device"), None],
        )
        controller = self.controller(service)
        device_id = controller.play(self.uri)
        self.assertEqual(device_id, "active")
        self.assertEqual(
            [call[2] for call in service.play_calls],
            ["saved", "active"],
        )
        self.assertEqual(self.repo.get_last_device_id(), "active")

    def test_play_fallback_prefers_saved_device_over_inactive_others(self):
        self.repo.set_last_device_id("saved")
        service = FakeService(
            devices=[
                Device("other1", "Other 1"),
                Device("other2", "Other 2"),
                Device("saved", "Saved"),
            ],
            play_outcomes=[PlaybackError("stale", "device"), None],
        )
        controller = self.controller(service)
        device_id = controller.play(self.uri)
        self.assertEqual(device_id, "saved")
        self.assertEqual([call[2] for call in service.play_calls], ["saved", "saved"])
        self.assertEqual(self.repo.get_last_device_id(), "saved")

    def test_play_skips_restricted_devices(self):
        service = FakeService(
            devices=[
                Device("restricted", "Restricted", is_active=True, is_restricted=True),
                Device("usable", "Usable"),
            ]
        )
        controller = self.controller(service)
        device_id = controller.play(self.uri)
        self.assertEqual(device_id, "usable")
        self.assertEqual(self.repo.get_last_device_id(), "usable")

    def test_play_tries_next_device_when_candidate_fails_with_device_error(self):
        service = FakeService(
            devices=[Device("d1", "D1"), Device("d2", "D2")],
            play_outcomes=[PlaybackError("gone", "device"), None],
        )
        controller = self.controller(service)
        device_id = controller.play(self.uri)
        self.assertEqual(device_id, "d2")
        self.assertEqual(self.repo.get_last_device_id(), "d2")

    def test_play_all_candidates_failing_raises_device_error(self):
        service = FakeService(
            devices=[Device("d1", "D1"), Device("d2", "D2")],
            play_outcomes=[
                PlaybackError("gone-1", "device"),
                PlaybackError("gone-2", "device"),
            ],
        )
        controller = self.controller(service)
        with self.assertRaises(PlaybackError) as ctx:
            controller.play(self.uri)
        self.assertEqual(ctx.exception.code, "device")
        self.assertIn("urządzeniu", ctx.exception.message)
        self.assertIsNone(self.repo.get_last_device_id())

    def test_play_without_any_device_gives_readable_message(self):
        service = FakeService(devices=[])
        controller = self.controller(service)
        with self.assertRaises(PlaybackError) as ctx:
            controller.play(self.uri)
        self.assertEqual(ctx.exception.code, "device")
        self.assertIn("Nie znaleziono urządzenia", ctx.exception.message)
        self.assertEqual(service.devices_calls, 1)

    def test_play_premium_error_does_not_retry_or_touch_device_list(self):
        self.repo.set_last_device_id("saved")
        service = FakeService(
            devices=[Device("active", "Active", is_active=True)],
            play_outcomes=[PlaybackError("Odtwarzanie wymaga Premium.", "premium_required")],
        )
        controller = self.controller(service)
        with self.assertRaises(PlaybackError) as ctx:
            controller.play(self.uri)
        self.assertEqual(ctx.exception.code, "premium_required")
        self.assertEqual(service.devices_calls, 0)
        self.assertEqual(len(service.play_calls), 1)
        self.assertEqual(self.repo.get_last_device_id(), "saved")

    def test_play_propagates_devices_listing_error(self):
        service = FakeService(devices_error=PlaybackError("Limit zapytań", "rate_limit"))
        controller = self.controller(service)
        with self.assertRaises(PlaybackError) as ctx:
            controller.play(self.uri)
        self.assertEqual(ctx.exception.code, "rate_limit")
        self.assertEqual(service.play_calls, [])

    def test_pause_uses_saved_device(self):
        self.repo.set_last_device_id("saved")
        service = FakeService(devices=[Device("active", "Active", is_active=True)])
        controller = self.controller(service)
        controller.pause()
        self.assertEqual(service.pause_calls, ["saved"])
        self.assertEqual(service.devices_calls, 0)

    def test_pause_stale_saved_device_falls_back_and_remembers_new_one(self):
        self.repo.set_last_device_id("saved")
        service = FakeService(
            devices=[Device("d1", "D1"), Device("active", "Active", is_active=True)],
            pause_outcomes=[PlaybackError("stale", "device"), None],
        )
        controller = self.controller(service)
        controller.pause()
        self.assertEqual(service.pause_calls, ["saved", "active"])
        self.assertEqual(self.repo.get_last_device_id(), "active")

    def test_pause_without_saved_device_uses_active(self):
        service = FakeService(
            devices=[Device("d1", "D1"), Device("active", "Active", is_active=True)]
        )
        controller = self.controller(service)
        controller.pause()
        self.assertEqual(service.pause_calls, ["active"])
        self.assertEqual(self.repo.get_last_device_id(), "active")

    def test_pause_without_devices_raises_device_error(self):
        service = FakeService(devices=[])
        controller = self.controller(service)
        with self.assertRaises(PlaybackError) as ctx:
            controller.pause()
        self.assertEqual(ctx.exception.code, "device")
        self.assertIn("Nie znaleziono urządzenia", ctx.exception.message)

    def test_pause_non_device_error_propagates_immediately(self):
        self.repo.set_last_device_id("saved")
        service = FakeService(
            devices=[Device("active", "Active", is_active=True)],
            pause_outcomes=[PlaybackError("Brak Premium", "premium_required")],
        )
        controller = self.controller(service)
        with self.assertRaises(PlaybackError) as ctx:
            controller.pause()
        self.assertEqual(ctx.exception.code, "premium_required")
        self.assertEqual(service.devices_calls, 0)


class FakeClient:
    def __init__(
        self,
        devices_payload=None,
        devices_error=None,
        market="PL",
        me_error=None,
        track_payloads=None,
        track_error=None,
    ):
        self.devices_payload = devices_payload
        self.devices_error = devices_error
        self.market = market
        self.me_error = me_error
        self.track_payloads = dict(track_payloads or {})
        self.track_error = track_error
        self.start_calls = []
        self.pause_calls = []
        self.me_calls = 0
        self.track_calls = []
        self.start_error = None
        self.pause_error = None

    def devices(self):
        if self.devices_error is not None:
            raise self.devices_error
        return self.devices_payload

    def me(self):
        self.me_calls += 1
        if self.me_error is not None:
            raise self.me_error
        return {"country": self.market}

    def track(self, track_id, market=None):
        self.track_calls.append((track_id, market))
        if self.track_error is not None:
            raise self.track_error
        if track_id in self.track_payloads:
            payload = self.track_payloads[track_id]
            if isinstance(payload, Exception):
                raise payload
            return payload
        return {"id": track_id, "is_playable": True}

    def start_playback(self, **kwargs):
        self.start_calls.append(kwargs)
        if self.start_error is not None:
            raise self.start_error

    def pause_playback(self, device_id=None):
        self.pause_calls.append(device_id)
        if self.pause_error is not None:
            raise self.pause_error


def make_service(client):
    service = object.__new__(SpotifyService)
    service._client = client
    return service


def spotify_error(status, message, reason=None):
    return SpotifyException(
        status,
        -1,
        f"https://api.spotify.com/v1/me/player/play:\n {message}",
        reason=reason,
    )


class SpotifyServicePlaybackTest(unittest.TestCase):
    def test_get_devices_parses_payload_and_skips_invalid_entries(self):
        client = FakeClient(
            devices_payload={
                "devices": [
                    {
                        "id": "dev1",
                        "name": "Telefon",
                        "type": "Smartphone",
                        "is_active": True,
                        "is_restricted": False,
                    },
                    {"id": "dev2"},
                    {"id": None, "name": "Bez ID"},
                    "not-a-dict",
                    {
                        "id": "dev3",
                        "name": "Głośnik",
                        "is_active": False,
                        "is_restricted": True,
                    },
                ]
            }
        )
        devices = make_service(client).get_devices()
        self.assertEqual(
            devices,
            [
                Device("dev1", "Telefon", "Smartphone", True, False),
                Device("dev2", "Urządzenie Spotify", "", False, False),
                Device("dev3", "Głośnik", "", False, True),
            ],
        )

    def test_get_devices_handles_empty_payload(self):
        self.assertEqual(make_service(FakeClient(devices_payload=None)).get_devices(), [])
        self.assertEqual(
            make_service(FakeClient(devices_payload={})).get_devices(), []
        )

    def test_get_devices_translates_spotify_error(self):
        client = FakeClient(devices_error=spotify_error(401, "Invalid access token"))
        with self.assertRaises(PlaybackError) as ctx:
            make_service(client).get_devices()
        self.assertEqual(ctx.exception.code, "auth")

    def test_play_track_uses_playlist_context_offset_and_position(self):
        client = FakeClient()
        make_service(client).play_track("PL1", "spotify:track:T1", "dev1", 60000)
        self.assertEqual(
            client.start_calls,
            [
                {
                    "device_id": "dev1",
                    "context_uri": "spotify:playlist:PL1",
                    "offset": {"uri": "spotify:track:T1"},
                    "position_ms": 60000,
                }
            ],
        )

    def test_play_track_blocks_market_unavailable_track_with_reason(self):
        client = FakeClient(
            track_payloads={
                "T1": {
                    "id": "T1",
                    "is_playable": False,
                    "restrictions": {"reason": "market"},
                }
            }
        )
        service = make_service(client)
        with self.assertRaises(PlaybackError) as ctx:
            service.play_track("PL1", "spotify:track:T1", "dev1", 0)
        self.assertEqual(ctx.exception.code, "unavailable")
        self.assertIn("rynku Spotify", ctx.exception.message)
        self.assertIn("PL", ctx.exception.message)
        self.assertEqual(client.track_calls, [("T1", "PL")])
        self.assertEqual(client.start_calls, [])
        self.assertEqual(client.me_calls, 1)

        # Wynik sprawdzenia jest cache'owany per URI (kolejna proba bez API).
        with self.assertRaises(PlaybackError) as ctx2:
            service.play_track("PL1", "spotify:track:T1", "dev2", 0)
        self.assertEqual(ctx2.exception.code, "unavailable")
        self.assertEqual(client.track_calls, [("T1", "PL")])
        self.assertEqual(client.me_calls, 1)
        self.assertEqual(client.start_calls, [])

    def test_play_track_blocks_unavailable_without_market_restriction(self):
        client = FakeClient(
            track_payloads={"T1": {"id": "T1", "is_playable": False}}
        )
        with self.assertRaises(PlaybackError) as ctx:
            make_service(client).play_track(
                "PL1", "spotify:track:T1", "dev1", 0
            )
        self.assertEqual(ctx.exception.code, "unavailable")
        self.assertIn("niedostępny", ctx.exception.message)
        self.assertIn("PL", ctx.exception.message)
        self.assertEqual(client.start_calls, [])

    def test_play_track_check_errors_or_missing_signal_do_not_block(self):
        cases = (
            FakeClient(me_error=spotify_error(500, "Me failed")),
            FakeClient(track_error=spotify_error(500, "Track failed")),
            FakeClient(track_payloads={"T1": {"id": "T1"}}),
            FakeClient(track_payloads={"T1": {"id": "T1", "is_playable": None}}),
            FakeClient(track_payloads={"T1": {"id": "T1", "is_playable": True}}),
        )
        for idx, client in enumerate(cases):
            with self.subTest(case=idx):
                make_service(client).play_track(
                    "PL1", "spotify:track:T1", "dev1", 0
                )
                self.assertEqual(len(client.start_calls), 1)

    def test_play_track_skips_availability_check_for_non_track_uri(self):
        client = FakeClient()
        make_service(client).play_track(
            "PL1", "spotify:episode:E1", "dev1", 0
        )
        self.assertEqual(client.me_calls, 0)
        self.assertEqual(client.track_calls, [])
        self.assertEqual(len(client.start_calls), 1)

    def test_availability_from_playlist_fetch_blocks_without_extra_track_call(self):
        class FetchClient(FakeClient):
            def playlist(self, playlist_id):
                return {"name": "Lista", "snapshot_id": "S", "tracks": {"total": 1}}

            def playlist_items(self, playlist_id, **kwargs):
                self.items_kwargs = kwargs
                return {
                    "items": [
                        {
                            "track": {
                                "id": "T1",
                                "uri": "spotify:track:T1",
                                "name": "Unavailable",
                                "is_playable": False,
                                "restrictions": {"reason": "market"},
                            }
                        }
                    ],
                    "next": None,
                    "total": 1,
                }

        client = FetchClient()
        service = make_service(client)
        service.fetch_playlist("PL1")
        with self.assertRaises(PlaybackError) as ctx:
            service.play_track("PL1", "spotify:track:T1", "dev1", 0)

        self.assertEqual(ctx.exception.code, "unavailable")
        self.assertIn("rynku Spotify", ctx.exception.message)
        self.assertEqual(client.track_calls, [])
        self.assertEqual(client.start_calls, [])
        self.assertEqual(client.items_kwargs["market"], "PL")

    def test_pause_playback_passes_device_id(self):
        client = FakeClient()
        make_service(client).pause_playback("dev1")
        make_service(client).pause_playback()
        self.assertEqual(client.pause_calls, ["dev1", None])

    def test_play_track_translates_premium_error(self):
        client = FakeClient()
        client.start_error = spotify_error(
            403, "Player command failed: Premium required", "PREMIUM_REQUIRED"
        )
        with self.assertRaises(PlaybackError) as ctx:
            make_service(client).play_track("PL1", "spotify:track:T1", "dev1", 0)
        self.assertEqual(ctx.exception.code, "premium_required")
        self.assertIn("Premium", ctx.exception.message)

    def test_play_track_translates_device_errors(self):
        for error in (
            spotify_error(404, "Player command failed: No active device found", "NO_ACTIVE_DEVICE"),
            spotify_error(404, "Device not found", None),
        ):
            client = FakeClient()
            client.start_error = error
            with self.assertRaises(PlaybackError) as ctx:
                make_service(client).play_track("PL1", "spotify:track:T1", "dev1", 0)
            self.assertEqual(ctx.exception.code, "device")

    def test_pause_translates_restriction_error(self):
        client = FakeClient()
        client.pause_error = spotify_error(403, "Player command failed: Restriction violated", None)
        with self.assertRaises(PlaybackError) as ctx:
            make_service(client).pause_playback("dev1")
        self.assertEqual(ctx.exception.code, "restricted")
        self.assertIn("aplikacja Spotify jest zamknięta", ctx.exception.message)
        self.assertNotIn("odrzuciło odtwarzanie", ctx.exception.message)

    def test_pause_translates_common_causes_without_generic_playback_text(self):
        cases = (
            (
                spotify_error(403, "Forbidden"),
                "forbidden",
            ),
            (
                spotify_error(500, "Something broke"),
                "unknown",
            ),
        )
        for error, expected_code in cases:
            with self.subTest(code=expected_code):
                client = FakeClient()
                client.pause_error = error
                with self.assertRaises(PlaybackError) as ctx:
                    make_service(client).pause_playback("dev1")
                self.assertEqual(ctx.exception.code, expected_code)
                self.assertIn(
                    "Spotify nic teraz nie odtwarza", ctx.exception.message
                )
                self.assertNotIn("odrzuciło odtwarzanie", ctx.exception.message)
        client = FakeClient()
        client.pause_error = spotify_error(404, "Player command failed: No active device found", "NO_ACTIVE_DEVICE")
        with self.assertRaises(PlaybackError) as ctx:
            make_service(client).pause_playback("dev1")
        self.assertEqual(ctx.exception.code, "device")
        self.assertIn("zatrzymać odtwarzania", ctx.exception.message)
        self.assertIn("aktywnego urządzenia", ctx.exception.message)

    def test_translate_other_statuses(self):
        self.assertEqual(translate_playback_error(spotify_error(429, "Too many requests")).code, "rate_limit")
        self.assertEqual(translate_playback_error(spotify_error(403, "Forbidden")).code, "forbidden")
        unknown = translate_playback_error(spotify_error(500, "Something broke"))
        self.assertEqual(unknown.code, "unknown")
        self.assertIn("Something broke", unknown.message)


if __name__ == "__main__":
    unittest.main()
