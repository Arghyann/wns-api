from django.core.management import call_command
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from accounts.models import Role, User
from warehouse.models import Pallet

LOAD = {"pallet_number": "P1", "barcode": "B1", "item_name": "Widget", "quantity": 5, "location": "B2"}


class Base(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("adm", password="pw-adm-12345", role=Role.ADMIN)
        self.tech = User.objects.create_user("tech", password="pw-tech-12345", role=Role.TECHNICIAN)
        self.aud = User.objects.create_user("aud", password="pw-aud-12345", role=Role.AUDITOR)

    def as_user(self, user):
        tok, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {tok.key}")


class AuthTests(Base):
    def test_login_and_generic_failure(self):
        r = self.client.post("/api/auth/login/", {"username": "tech", "password": "pw-tech-12345"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["user"]["role"], "technician")
        bad = self.client.post("/api/auth/login/", {"username": "nobody", "password": "x"})
        bad2 = self.client.post("/api/auth/login/", {"username": "tech", "password": "x"})
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(bad.data, bad2.data)

    def test_unauthenticated_blocked_health_open(self):
        self.assertEqual(self.client.get("/api/warehouse/map/").status_code, 401)
        self.assertEqual(self.client.get("/health/").status_code, 200)

    def test_deactivated_user_cannot_use_token(self):
        self.as_user(self.tech)
        self.as_admin_deactivate = None
        self.tech.is_active = False
        self.tech.save()
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)


class PermissionTests(Base):
    def test_matrix(self):
        cases = [
            # (user, method, url, body, expected status)
            (self.aud, "post", "/api/warehouse/load/", LOAD, 403),
            (self.aud, "post", "/api/warehouse/unload/", {"location": "B2"}, 403),
            (self.tech, "get", "/api/dashboard/", None, 403),
            (self.tech, "get", "/api/users/", None, 403),
            (self.aud, "get", "/api/users/", None, 403),
            (self.aud, "get", "/api/dashboard/", None, 200),
            (self.admin, "get", "/api/dashboard/", None, 200),
            (self.admin, "get", "/api/users/", None, 200),
            (self.aud, "get", "/api/warehouse/map/", None, 200),
            (self.aud, "get", "/api/shuttle/", None, 404),  # none seeded in tests
        ]
        for user, method, url, body, expected in cases:
            self.as_user(user)
            r = getattr(self.client, method)(url, body, format="json")
            self.assertEqual(r.status_code, expected, f"{user.role} {method} {url}")

    def test_admin_and_tech_can_load(self):
        self.as_user(self.tech)
        self.assertEqual(self.client.post("/api/warehouse/load/", LOAD, format="json").status_code, 201)
        self.as_user(self.admin)
        other = {**LOAD, "pallet_number": "P2", "barcode": "B2", "location": "C3"}
        self.assertEqual(self.client.post("/api/warehouse/load/", other, format="json").status_code, 201)


class LoadUnloadTests(Base):
    def setUp(self):
        super().setUp()
        self.as_user(self.tech)

    def load(self, **over):
        return self.client.post("/api/warehouse/load/", {**LOAD, **over}, format="json")

    def test_load_updates_map_and_unload_frees(self):
        r = self.load()
        self.assertEqual(r.status_code, 201)
        cell = next(c for c in r.data["map"]["cells"] if c["location"] == "B2")
        self.assertTrue(cell["occupied"])
        self.assertEqual(r.data["map"]["occupied"], 1)
        self.assertEqual(r.data["map"]["free"], 23)
        u = self.client.post("/api/warehouse/unload/", {"location": "b2"}, format="json")
        self.assertEqual(u.status_code, 200)
        self.assertEqual(u.data["map"]["occupied"], 0)
        p = Pallet.objects.get()
        self.assertEqual((p.status, p.location, p.last_location), ("removed", None, "B2"))

    def test_rejections(self):
        self.assertEqual(self.load(location="A1").status_code, 400)
        self.assertEqual(self.load(location="F9").status_code, 400)
        self.assertEqual(self.load(quantity=0).status_code, 400)
        self.assertEqual(self.load(quantity=-3).status_code, 400)
        self.assertEqual(self.load(quantity="abc").status_code, 400)
        self.assertEqual(self.load(item_name="  ").status_code, 400)
        self.assertEqual(self.load(barcode="has space").status_code, 400)
        self.assertEqual(Pallet.objects.count(), 0)

    def test_conflicts(self):
        self.assertEqual(self.load().status_code, 201)
        self.assertEqual(self.load(pallet_number="P9", barcode="B9").status_code, 409)  # occupied cell
        self.assertEqual(self.load(location="C3", barcode="B9").status_code, 409)       # dup number
        self.assertEqual(self.load(location="C3", pallet_number="P9").status_code, 409)  # dup barcode
        self.assertEqual(Pallet.objects.count(), 1)

    def test_unload_empty_and_transfer_point(self):
        self.assertEqual(self.client.post("/api/warehouse/unload/", {"location": "B2"}, format="json").status_code, 409)
        self.assertEqual(self.client.post("/api/warehouse/unload/", {"location": "A1"}, format="json").status_code, 400)

    def test_number_reusable_after_unload(self):
        self.load()
        self.client.post("/api/warehouse/unload/", {"location": "B2"}, format="json")
        self.assertEqual(self.load(location="D4").status_code, 201)

    def test_map_shape(self):
        m = self.client.get("/api/warehouse/map/").data
        self.assertEqual(len(m["cells"]), 25)
        self.assertEqual(m["cells"][0]["type"], "transfer")
        self.assertEqual(m["capacity"], 24)


class DashboardSeedTests(Base):
    def test_seed_idempotent_and_history(self):
        env = {f"EVAL_{k}_PASSWORD": f"disposable-pass-{k}" for k in ("ADMIN", "AUDITOR", "TECHNICIAN")}
        import os
        os.environ.update(env)
        call_command("seed_demo", stdout=open(os.devnull, "w"))
        n_users, n_pal = User.objects.count(), Pallet.objects.count()
        call_command("seed_demo", stdout=open(os.devnull, "w"))
        self.assertEqual((User.objects.count(), Pallet.objects.count()), (n_users, n_pal))
        self.as_user(User.objects.get(username="demo_auditor"))
        d = self.client.get("/api/dashboard/").data
        self.assertEqual(len(d["history"]), 7)
        self.assertEqual(d["history"][-1]["occupied"], d["occupied"])
        self.assertEqual(d["occupied"] + d["free"], 24)
        self.assertEqual(self.client.get("/api/shuttle/").data["identifier"], "SHUTTLE-01")


class UserAdminTests(Base):
    def setUp(self):
        super().setUp()
        self.as_user(self.admin)

    def test_create_reset_deactivate(self):
        r = self.client.post("/api/users/", {"username": "n1", "password": "longpassw0rd", "role": "technician"}, format="json")
        self.assertEqual(r.status_code, 201)
        uid = r.data["id"]
        self.assertEqual(self.client.post(f"/api/users/{uid}/password/", {"password": "another-pass-9"}, format="json").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/users/{uid}/").status_code, 204)
        self.assertFalse(User.objects.get(pk=uid).is_active)

    def test_self_and_last_admin_protected(self):
        self.assertEqual(self.client.patch(f"/api/users/{self.admin.id}/", {"role": "auditor"}, format="json").status_code, 409)
        self.assertEqual(self.client.delete(f"/api/users/{self.admin.id}/").status_code, 409)
        self.assertEqual(self.client.post("/api/users/", {"username": "x", "password": "123", "role": "auditor"}, format="json").status_code, 400)
