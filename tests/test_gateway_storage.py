"""Devices, pairing codes and TLS identity: what the gateway keeps on disk."""

import json
import ssl
import stat
import tempfile
import unittest
from pathlib import Path

from jarvis.gateway import devices as devices_module, tls
from jarvis.gateway.devices import (
    MAX_DEVICES,
    DeviceLimitReached,
    DeviceStore,
    clean_name,
    hash_token,
    migrate,
)
from jarvis.gateway.pairing import MAX_ATTEMPTS, PairingCodes, pairing_uri, parse_pairing_uri
from jarvis.gateway.paths import gateway_dir, write_private


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.dir = Path(self._temp.name)


class PathsTest(TempDirTest):
    def test_directory_can_be_overridden(self):
        import os
        from unittest import mock

        with mock.patch.dict(os.environ, {"JARVIS_GATEWAY_DIR": str(self.dir)}):
            self.assertEqual(gateway_dir(), self.dir)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(gateway_dir().name, "gateway")

    def test_files_are_owner_only_and_replaced_atomically(self):
        target = self.dir / "sub" / "secret.json"
        write_private(target, b"one")
        write_private(target, b"two")

        self.assertEqual(target.read_bytes(), b"two")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(target.parent.stat().st_mode), 0o700)
        self.assertEqual([p.name for p in target.parent.iterdir()], ["secret.json"])


class DeviceStoreTest(TempDirTest):
    def store(self, clock=None):
        return DeviceStore(self.dir / "devices.json", clock=clock)

    def test_token_is_shown_once_and_never_stored(self):
        device, token = self.store().add("Galaxy S24")

        content = (self.dir / "devices.json").read_text()
        self.assertNotIn(token, content)
        self.assertIn(hash_token(token), content)
        self.assertNotIn("token", device.to_public())
        self.assertEqual(device.name, "Galaxy S24")

    def test_authentication_survives_a_restart(self):
        _, token = self.store().add("Galaxy")

        reopened = self.store()

        self.assertEqual(reopened.authenticate(token).name, "Galaxy")
        for wrong in (token + "x", "", None, 12, token[:-1]):
            self.assertIsNone(reopened.authenticate(wrong))

    def test_each_device_has_its_own_token(self):
        store = self.store()
        first, token_a = store.add("A")
        second, token_b = store.add("B")

        self.assertNotEqual(token_a, token_b)
        self.assertEqual(store.authenticate(token_a).id, first.id)
        self.assertEqual(store.authenticate(token_b).id, second.id)

    def test_revoked_device_is_refused_and_the_other_kept(self):
        store = self.store()
        first, token_a = store.add("A")
        _, token_b = store.add("B")

        self.assertTrue(store.revoke(first.id))
        self.assertFalse(store.revoke(first.id))

        reopened = self.store()
        self.assertIsNone(reopened.authenticate(token_a))
        self.assertIsNotNone(reopened.authenticate(token_b))
        self.assertEqual([d.name for d in reopened.list()], ["B"])

    def test_revocation_from_another_process_applies_to_the_running_gateway(self):
        clock = Clock()
        running = self.store(clock)
        revoked, token_a = running.add("Ancien")
        _, token_b = running.add("S24")
        self.assertIsNotNone(running.authenticate(token_a))

        self.assertTrue(self.store().revoke(revoked.id))  # `jarvis-gateway revoke`

        self.assertIsNone(running.authenticate(token_a))
        clock.now += devices_module.LAST_SEEN_GRANULARITY_SECONDS
        self.assertIsNotNone(running.authenticate(token_b))  # rewrites the file
        self.assertEqual([d.name for d in self.store().list()], ["S24"])

    def test_a_device_added_elsewhere_is_known_without_restart(self):
        running = self.store()
        running.list()

        _, token = self.store().add("Nouveau")

        self.assertEqual(running.authenticate(token).name, "Nouveau")

    def test_a_deleted_file_means_nobody_is_trusted_any_more(self):
        running = self.store()
        _, token = running.add("S24")

        (self.dir / "devices.json").unlink()

        self.assertIsNone(running.authenticate(token))
        self.assertEqual(running.list(), [])

    def test_last_seen_is_saved_at_most_every_few_minutes(self):
        clock = Clock()
        store = self.store(clock)
        _, token = store.add("A")

        store.authenticate(token)
        first_write = (self.dir / "devices.json").stat().st_mtime_ns
        clock.now += 10
        store.authenticate(token)
        self.assertEqual((self.dir / "devices.json").stat().st_mtime_ns, first_write)
        self.assertEqual(store.list()[0].last_seen_at, 1000.0)

        clock.now += devices_module.LAST_SEEN_GRANULARITY_SECONDS
        store.authenticate(token)
        self.assertEqual(self.store().list()[0].last_seen_at, clock.now)

    def test_device_count_is_bounded(self):
        store = self.store()
        for index in range(MAX_DEVICES):
            store.add(f"D{index}")

        with self.assertRaises(DeviceLimitReached):
            store.add("de trop")

    def test_names_are_cleaned(self):
        self.assertEqual(clean_name("  Mon\n tel\x00  "), "Mon tel")
        self.assertEqual(clean_name(""), "Appareil")
        self.assertEqual(clean_name(None), "Appareil")
        self.assertEqual(len(clean_name("x" * 200)), 40)

    def test_corrupt_file_is_set_aside_and_nobody_is_trusted(self):
        path = self.dir / "devices.json"
        for content in ("{pas du json", json.dumps({"version": 99, "devices": []})):
            path.write_text(content)

            store = self.store()

            self.assertEqual(store.list(), [])
            self.assertFalse(path.exists())
            self.assertEqual((self.dir / "devices.json.corrupt").read_text(), content)

    def test_migrate_rejects_malformed_entries(self):
        good = {
            "id": "a",
            "name": "A",
            "token_sha256": "0" * 64,
            "created_at": 1,
            "last_seen_at": None,
        }
        self.assertEqual(len(migrate({"version": 1, "devices": [good]})), 1)
        self.assertEqual(
            migrate({"version": 1, "devices": [good | {"last_seen_at": 5}]})[0].last_seen_at, 5.0
        )
        for bad in (
            [],
            {"version": 1},
            {"version": 1, "devices": ["x"]},
            {"version": 1, "devices": [good | {"token_sha256": "court"}]},
            {"version": 1, "devices": [good | {"id": 3}]},
            {"version": 1, "devices": [good | {"created_at": "hier"}]},
            {"version": 1, "devices": [good | {"last_seen_at": "hier"}]},
        ):
            self.assertIsNone(migrate(bad), bad)


class PairingCodesTest(TempDirTest):
    def codes(self, clock=None):
        return PairingCodes(self.dir / "pairing.json", clock=clock)

    def test_code_works_once_across_processes(self):
        code = self.codes().issue()
        server_side = self.codes()

        self.assertTrue(server_side.pending())
        self.assertTrue(server_side.redeem(code))
        self.assertFalse(server_side.redeem(code))
        self.assertFalse(server_side.pending())

    def test_code_is_stored_hashed(self):
        code = self.codes().issue()

        self.assertNotIn(code, (self.dir / "pairing.json").read_text())

    def test_code_expires(self):
        clock = Clock()
        codes = self.codes(clock)
        code = codes.issue()

        clock.now += 301

        self.assertFalse(codes.pending())
        self.assertFalse(codes.redeem(code))

    def test_code_dies_after_too_many_wrong_attempts(self):
        codes = self.codes()
        code = codes.issue()

        for _ in range(MAX_ATTEMPTS):
            self.assertFalse(codes.redeem("faux"))

        self.assertFalse(codes.redeem(code))

    def test_a_few_wrong_attempts_do_not_burn_the_code(self):
        codes = self.codes()
        code = codes.issue()

        self.assertFalse(codes.redeem("faux"))
        self.assertFalse(codes.redeem(None))

        self.assertTrue(codes.redeem(code))

    def test_new_code_replaces_the_previous_one(self):
        codes = self.codes()
        old = codes.issue()
        new = codes.issue()

        self.assertFalse(codes.redeem(old))
        self.assertTrue(codes.redeem(new))

    def test_without_or_with_unreadable_file_nothing_is_accepted(self):
        codes = self.codes()
        self.assertFalse(codes.redeem("x"))
        for content in ("{", "[]", '{"code_sha256": 1}', '{"code_sha256": "a", "expires_at": 9e9}'):
            (self.dir / "pairing.json").write_text(content)
            self.assertFalse(codes.redeem("x"), content)
            self.assertFalse(codes.pending(), content)
        (self.dir / "pairing.json").write_text(
            '{"code_sha256": "a", "expires_at": 9e9, "attempts": true}'
        )
        self.assertFalse(codes.pending())


class PairingUriTest(unittest.TestCase):
    def test_round_trip(self):
        uri = pairing_uri(["100.101.102.103", "192.168.1.20"], 8765, "ab" * 32, "c-d_e", "Mac & co")

        self.assertTrue(uri.startswith("jarvis://pair?"))
        self.assertEqual(
            parse_pairing_uri(uri),
            {
                "hosts": ["100.101.102.103", "192.168.1.20"],
                "port": 8765,
                "fingerprint": "ab" * 32,
                "code": "c-d_e",
                "name": "Mac & co",
            },
        )

    def test_foreign_or_incomplete_uris_are_rejected(self):
        for uri in (
            "https://pair?v=1",
            "jarvis://autre?v=1",
            "jarvis://pair?v=2&hosts=a&port=1&fp=x&code=y",
            "jarvis://pair?v=1&hosts=a&port=abc&fp=x&code=y",
            "jarvis://pair?v=1&hosts=a&port=1&fp=x",
        ):
            self.assertIsNone(parse_pairing_uri(uri), uri)


class TlsIdentityTest(TempDirTest):
    def test_identity_is_created_once_then_reused(self):
        first = tls.load_or_create(self.dir)
        second = tls.load_or_create(self.dir)

        self.assertEqual(first.fingerprint, second.fingerprint)
        self.assertRegex(first.fingerprint, r"^[0-9a-f]{64}$")
        self.assertEqual(stat.S_IMODE(first.key_path.stat().st_mode), 0o600)
        self.assertNotIn(b"PRIVATE", first.cert_path.read_bytes())

    def test_unreadable_certificate_is_replaced(self):
        first = tls.load_or_create(self.dir)
        first.cert_path.write_bytes(b"pas un certificat")

        second = tls.load_or_create(self.dir)

        self.assertNotEqual(first.fingerprint, second.fingerprint)

    def test_server_context_refuses_old_protocols(self):
        context = tls.load_or_create(self.dir).server_context()

        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_fingerprint_matches_what_a_client_sees(self):
        identity = tls.load_or_create(self.dir)
        der = ssl.PEM_cert_to_DER_cert(identity.cert_path.read_text())
        import hashlib

        self.assertEqual(identity.fingerprint, hashlib.sha256(der).hexdigest())


if __name__ == "__main__":
    unittest.main()
