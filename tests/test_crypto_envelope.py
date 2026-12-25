#!/usr/bin/env python3
"""Tests for Tech-Web AES-256-GCM + PBKDF2-SHA256 vault envelope hardening and backward compatibility."""

import base64
import os
import re
import secrets
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import techweb_backend as tb


class CryptoEnvelopeTests(unittest.TestCase):
    def test_pbkdf2_constants_match_owasp_and_chrome_extension(self):
        self.assertEqual(tb.PBKDF2_ITERATIONS, 600_000)
        self.assertEqual(tb.PBKDF2_MIN_ITERATIONS, 100_000)
        self.assertEqual(tb.PBKDF2_MAX_ITERATIONS, 5_000_000)

        crypto_js_path = os.path.join(os.path.dirname(__file__), "..", "chrome-extension", "crypto.js")
        with open(crypto_js_path, "r", encoding="utf-8") as fh:
            js_src = fh.read()
        m_iter = re.search(r"const\s+PBKDF2_ITERATIONS\s*=\s*(\d+);", js_src)
        m_min = re.search(r"const\s+PBKDF2_MIN_ITERATIONS\s*=\s*(\d+);", js_src)
        m_max = re.search(r"const\s+PBKDF2_MAX_ITERATIONS\s*=\s*(\d+);", js_src)
        self.assertIsNotNone(m_iter)
        self.assertIsNotNone(m_min)
        self.assertIsNotNone(m_max)
        self.assertEqual(int(m_iter.group(1)), tb.PBKDF2_ITERATIONS)
        self.assertEqual(int(m_min.group(1)), tb.PBKDF2_MIN_ITERATIONS)
        self.assertEqual(int(m_max.group(1)), tb.PBKDF2_MAX_ITERATIONS)

    def test_derive_key_supports_600k_and_legacy_250k(self):
        salt = b"0123456789abcdef"
        k600 = tb._derive_key("TestMasterPass!2026", salt, 600_000)
        k250 = tb._derive_key("TestMasterPass!2026", salt, 250_000)
        self.assertEqual(len(k600), 32)
        self.assertEqual(len(k250), 32)
        self.assertNotEqual(k600, k250)

    def test_encrypt_uses_owasp_600k_and_v1(self):
        try:
            env = tb.encrypt_envelope({"passwords": [{"site": "example.com"}]}, "TestMasterPass!2026")
        except RuntimeError as exc:
            self.skipTest(f"OpenSSL EVP_aes_256_gcm unavailable on host test runner: {exc}")
        self.assertEqual(env["v"], 1)
        self.assertEqual(env["iter"], 600_000)
        decoded = tb.decrypt_envelope(env, "TestMasterPass!2026")
        self.assertEqual(decoded, {"passwords": [{"site": "example.com"}]})

    def test_decrypt_rejects_out_of_range_iterations(self):
        dummy_env = {
            "v": 1,
            "alg": "PBKDF2-SHA256+AES-256-GCM",
            "iter": 1,
            "salt": base64.b64encode(secrets.token_bytes(16)).decode("ascii"),
            "iv": base64.b64encode(secrets.token_bytes(12)).decode("ascii"),
            "ct": base64.b64encode(b"abc").decode("ascii"),
            "tag": base64.b64encode(b"0" * 16).decode("ascii"),
        }
        try:
            tb._load_libcrypto()
        except RuntimeError as exc:
            self.skipTest(f"libcrypto unavailable on host test runner: {exc}")

        with self.assertRaises(ValueError):
            tb.decrypt_envelope(dummy_env, "pass")

        dummy_env["iter"] = 10_000_000
        with self.assertRaises(ValueError):
            tb.decrypt_envelope(dummy_env, "pass")

    def test_backward_compatibility_with_250k_legacy_envelope(self):
        orig_iter = tb.PBKDF2_ITERATIONS
        try:
            tb.PBKDF2_ITERATIONS = 250_000
            legacy_env = tb.encrypt_envelope({"legacy": True}, "LegacyPass!2025")
        except RuntimeError as exc:
            self.skipTest(f"OpenSSL EVP_aes_256_gcm unavailable on host test runner: {exc}")
        finally:
            tb.PBKDF2_ITERATIONS = orig_iter

        self.assertEqual(legacy_env["v"], 1)
        self.assertEqual(legacy_env["iter"], 250_000)
        self.assertEqual(tb.decrypt_envelope(legacy_env, "LegacyPass!2025"), {"legacy": True})


if __name__ == "__main__":
    unittest.main()
