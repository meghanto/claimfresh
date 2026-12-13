import unittest

import access


ENV = {"CF_AUTH_USER": "staff", "CF_AUTH_PASSWORD": "correct horse",
       "CF_AUTH_SECRET": "x" * 32}


class AccessTest(unittest.TestCase):
    def setUp(self):
        self.settings = access.Settings.from_env(ENV)

    def test_partial_hosted_configuration_fails_closed(self):
        setting = access.Settings.from_env({"CF_AUTH_USER": "staff"})
        self.assertTrue(setting.enabled)
        self.assertFalse(setting.ready)
        with self.assertRaises(ValueError):
            setting.check()
        self.assertFalse(access.verify(setting, "anything"))

    def test_signed_expiring_session_and_cookie_flags(self):
        session, csrf = access.issue(self.settings, now=100)
        self.assertEqual(access.verify(self.settings, session, now=101)["csrf"], csrf)
        self.assertIsNone(access.verify(self.settings, session + "x", now=101))
        self.assertIsNone(access.verify(self.settings, session, now=100 + access.SESSION_SECONDS))
        self.assertIn("HttpOnly", access.cookie_header(session, secure=True))
        self.assertIn("SameSite=Strict", access.cookie_header(session, secure=True))
        self.assertIn("Secure", access.cookie_header(session, secure=True))
        self.assertIn("Max-Age=0", access.expired_cookie(secure=False))

    def test_login_csrf_and_cookie_parser(self):
        self.assertIsNone(access.login(self.settings, "staff", "wrong", now=1))
        session, csrf = access.login(self.settings, "staff", "correct horse", now=1)
        parsed = access.verify(self.settings, session, now=2)
        self.assertTrue(access.csrf_ok(parsed, csrf))
        self.assertFalse(access.csrf_ok(parsed, csrf + "x"))
        self.assertEqual(access.cookie_value("x=1; claimfresh_session=" + session), session)

    def test_public_reply_url_never_accepts_embedded_credentials(self):
        settings = access.Settings.from_env({**ENV, "CF_PUBLIC_URL": "https://reply.example.org/base"})
        self.assertEqual(access.public_partner_url(settings, "http://localhost:8765", "a/b"),
                         "https://reply.example.org/base/partner?t=a%2Fb")
        bad = access.Settings.from_env({**ENV, "CF_PUBLIC_URL": "https://staff:pass@example.org"})
        with self.assertRaises(ValueError):
            access.public_partner_url(bad, "http://localhost:8765", "token")

    def test_remote_deployment_needs_https_and_access(self):
        with self.assertRaises(ValueError):
            access.validate_deployment("0.0.0.0", access.Settings.from_env({}))
        local = access.Settings.from_env({})
        access.validate_deployment("127.0.0.1", local)
        secure = access.Settings.from_env({**ENV, "CF_PUBLIC_URL": "https://claimfresh.example.org"})
        access.validate_deployment("0.0.0.0", secure)


if __name__ == "__main__":
    unittest.main()
