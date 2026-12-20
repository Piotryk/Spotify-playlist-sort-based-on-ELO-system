import unittest
from unittest import mock

from covers import CoverCache


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        return None


class CoverCacheTest(unittest.TestCase):
    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = CoverCache(self.tmp.name)

    def test_missing_returns_none(self):
        self.assertIsNone(self.cache.get_cached("http://example.test/a.jpg"))

    def test_download_is_cached_and_not_repeated(self):
        url = "http://example.test/a.jpg"
        with mock.patch("covers.requests.get", return_value=FakeResponse(b"image-bytes")) as get:
            path = self.cache.fetch_to_cache(url)
            self.assertIsNotNone(path)
            self.assertEqual(path.read_bytes(), b"image-bytes")
            self.assertEqual(get.call_count, 1)

            path_again = self.cache.fetch_to_cache(url)
            self.assertEqual(path, path_again)
            self.assertEqual(get.call_count, 1)

        self.assertEqual(self.cache.get_cached(url), path)

    def test_different_urls_get_different_files(self):
        with mock.patch(
            "covers.requests.get",
            side_effect=[FakeResponse(b"one"), FakeResponse(b"two")],
        ):
            p1 = self.cache.fetch_to_cache("http://example.test/1.jpg")
            p2 = self.cache.fetch_to_cache("http://example.test/2.jpg")
        self.assertNotEqual(p1, p2)
        self.assertEqual(p1.read_bytes(), b"one")
        self.assertEqual(p2.read_bytes(), b"two")

    def test_empty_response_does_not_create_cache_file(self):
        url = "http://example.test/empty.jpg"
        with mock.patch("covers.requests.get", return_value=FakeResponse(b"")):
            path = self.cache.fetch_to_cache(url)
        self.assertIsNone(path)
        self.assertIsNone(self.cache.get_cached(url))


if __name__ == "__main__":
    unittest.main()
