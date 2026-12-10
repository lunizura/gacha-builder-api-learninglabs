"""
Automated Test Suite for Gacha Character & Team Builder REST API.
Menjalankan pengujian komprehensif untuk seluruh endpoint REST API:
- Root & Health Check
- Master Data (Elements, Weapons, Teams)
- Character CRUD (Create, Read, Update, Delete)
- Validasi Input & Constraint Domain
- Foreign Key Violation & Error Handling (400, 404, 405, 409)
"""

import os
import unittest
import json

# Pastikan menggunakan mock database jika DATABASE_URL tidak disediakan
if not os.environ.get("DATABASE_URL"):
    os.environ["USE_MOCK_DB"] = "true"

from api.index import app, reset_rate_limits
from api.db import mock_storage

TEST_ADMIN_KEY = "test-admin-key-for-unit-tests"


class GachaApiTestCase(unittest.TestCase):
    def setUp(self):
        """
        Setup Flask test client dan reset state mock storage sebelum tiap pengujian.
        """
        self.app = app
        self.app.config["TESTING"] = True
        # Endpoint tulis wajib ADMIN_API_KEY; test client utama mengirimnya,
        # sedangkan test auth membuat client polos tanpa header.
        os.environ["ADMIN_API_KEY"] = TEST_ADMIN_KEY
        os.environ.pop("ALLOW_UNAUTHENTICATED_LOCAL_WRITES", None)
        os.environ.pop("VERCEL", None)
        os.environ.pop("VERCEL_ENV", None)
        reset_rate_limits()
        self.client = self.app.test_client()
        self.client.environ_base["HTTP_X_API_KEY"] = TEST_ADMIN_KEY
        self.auth_headers = {"X-API-Key": TEST_ADMIN_KEY}
        mock_storage.reset()

    # ==========================================================================
    # 1. PENGUJIAN ROOT & HEALTH CHECK
    # ==========================================================================

    def test_01_root_endpoint(self):
        """Memastikan endpoint GET / mengembalikan metadata dan navigasi API."""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "operational")
        self.assertIn("documentation", data)
        self.assertIn("endpoints", data["documentation"])

    def test_02_health_check_endpoint(self):
        """Health minimal: status + database kasar, tanpa bocoran env/uptime."""
        response = self.client.get("/api/health")
        self.assertIn(response.status_code, [200, 503])
        data = response.get_json()
        self.assertIn("status", data)
        self.assertEqual(set(data["database"].keys()), {"status"})
        self.assertNotIn("uptime_seconds", data)
        self.assertNotIn("environment", data)

    # ==========================================================================
    # 2. PENGUJIAN MASTER DATA (ELEMENTS, WEAPONS, TEAMS)
    # ==========================================================================

    def test_03_get_elements(self):
        """Memastikan GET /api/elements mengembalikan seluruh 7 master element."""
        response = self.client.get("/api/elements")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "success")
        self.assertGreaterEqual(data["total"], 7)
        element_names = [e["nama_elemen"] for e in data["data"]]
        self.assertIn("Pyro", element_names)
        self.assertIn("Hydro", element_names)
        self.assertIn("Geo", element_names)

    def test_04_get_weapons_and_filters(self):
        """Memastikan GET /api/weapons dapat mengambil senjata dan menerapkan query filters."""
        # Ambil semua senjata
        response = self.client.get("/api/weapons")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertGreaterEqual(data["total"], 6)

        # Filter berdasarkan rarity
        resp_r5 = self.client.get("/api/weapons?rarity=5")
        self.assertEqual(resp_r5.status_code, 200)
        for w in resp_r5.get_json()["data"]:
            self.assertEqual(w["rarity"], 5)

        # Filter berdasarkan weapon_type
        resp_sword = self.client.get("/api/weapons?weapon_type=Sword")
        self.assertEqual(resp_sword.status_code, 200)
        for w in resp_sword.get_json()["data"]:
            self.assertEqual(w["tipe_senjata"].lower(), "sword")

        # Invalid rarity
        resp_bad = self.client.get("/api/weapons?rarity=invalid")
        self.assertEqual(resp_bad.status_code, 400)

    def test_05_get_teams_view(self):
        """Memastikan GET /api/teams mengembalikan formasi tim dari view v_party_team_details."""
        response = self.client.get("/api/teams")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "success")
        self.assertGreaterEqual(data["total_teams"], 1)
        first_team = data["data"][0]
        self.assertIn("nama_party", first_team)
        self.assertIn("members", first_team)
        self.assertGreater(len(first_team["members"]), 0)

    # ==========================================================================
    # 3. PENGUJIAN READ CHARACTERS & QUERY PARAMS
    # ==========================================================================

    def test_06_get_characters_list(self):
        """Memastikan GET /api/characters mengembalikan daftar karakter default."""
        response = self.client.get("/api/characters")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "success")
        self.assertGreaterEqual(data["total"], 7)

    def test_07_get_characters_filter_by_element(self):
        """Memastikan filter karakter berdasarkan elemen (?element=Pyro atau ?element=1)."""
        # Filter by element name
        resp_pyro = self.client.get("/api/characters?element=Pyro")
        self.assertEqual(resp_pyro.status_code, 200)
        for c in resp_pyro.get_json()["data"]:
            self.assertEqual(c["nama_elemen"], "Pyro")

        # Filter by element ID
        resp_el1 = self.client.get("/api/characters?element=1")
        self.assertEqual(resp_el1.status_code, 200)
        for c in resp_el1.get_json()["data"]:
            self.assertEqual(c["id_elemen"], 1)

    def test_08_get_characters_filter_by_rarity(self):
        """Memastikan filter karakter berdasarkan rarity (?rarity=4 atau 5)."""
        resp_r4 = self.client.get("/api/characters?rarity=4")
        self.assertEqual(resp_r4.status_code, 200)
        for c in resp_r4.get_json()["data"]:
            self.assertEqual(c["rarity"], 4)

        # Invalid rarity (e.g. 3) -> 400 Bad Request
        resp_bad = self.client.get("/api/characters?rarity=3")
        self.assertEqual(resp_bad.status_code, 400)

    def test_09_get_character_detail_success(self):
        """Memastikan GET /api/characters/<id> mengembalikan relasi elemen dan skill."""
        response = self.client.get("/api/characters/1")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "success")
        char = data["data"]
        self.assertEqual(char["id"], 1)
        self.assertEqual(char["nama_karakter"], "Hu Tao")
        self.assertEqual(char["nama_elemen"], "Pyro")
        self.assertIn("skills", char)
        self.assertGreater(len(char["skills"]), 0)

    def test_10_get_character_detail_not_found(self):
        """Memastikan GET /api/characters/9999 mengembalikan 404 Not Found."""
        response = self.client.get("/api/characters/9999")
        self.assertEqual(response.status_code, 404)
        data = response.get_json()
        self.assertEqual(data["status"], "error")
        self.assertIn("tidak ditemukan", data["message"])

    # ==========================================================================
    # 4. PENGUJIAN CREATE CHARACTER (POST) & VALIDATION
    # ==========================================================================

    def test_11_create_character_success(self):
        """Memastikan POST /api/characters berhasil menambahkan karakter baru (201 Created)."""
        payload = {
            "nama_karakter": "Navia",
            "id_elemen": 7,  # Geo
            "rarity": 5,
            "tipe_senjata": "Claymore",
            "role_utama": "Main DPS",
            "base_hp": 12650,
            "base_atk": 352,
            "base_def": 793,
            "ascension_stat": "CRIT DMG"
        }
        response = self.client.post(
            "/api/characters",
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 201)
        data = response.get_json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["data"]["nama_karakter"], "Navia")
        self.assertEqual(data["data"]["nama_elemen"], "Geo")
        self.assertIn("id", data["data"])

    def test_12_create_character_missing_fields(self):
        """Memastikan POST dengan field tidak lengkap mengembalikan 400 Bad Request."""
        payload = {
            "nama_karakter": "Incomplete Char"
            # Missing id_elemen, rarity, stats, dll
        }
        response = self.client.post(
            "/api/characters",
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertEqual(data["status"], "error")
        self.assertIn("errors", data)
        self.assertGreater(len(data["errors"]), 0)

    def test_13_create_character_invalid_rarity(self):
        """Memastikan POST dengan rarity tidak valid (misal 3 atau 6) mengembalikan 400."""
        payload = {
            "nama_karakter": "Test Char",
            "id_elemen": 1,
            "rarity": 3,  # Invalid, harus 4 atau 5
            "tipe_senjata": "Sword",
            "role_utama": "Main DPS",
            "base_hp": 10000,
            "base_atk": 200,
            "base_def": 500,
            "ascension_stat": "ATK%"
        }
        response = self.client.post(
            "/api/characters",
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    def test_14_create_character_invalid_weapon_type(self):
        """Memastikan POST dengan tipe_senjata tidak valid mengembalikan 400."""
        payload = {
            "nama_karakter": "Gunner Char",
            "id_elemen": 1,
            "rarity": 5,
            "tipe_senjata": "Gun",  # Invalid, bukan tipe senjata Genshin
            "role_utama": "Main DPS",
            "base_hp": 10000,
            "base_atk": 200,
            "base_def": 500,
            "ascension_stat": "ATK%"
        }
        response = self.client.post(
            "/api/characters",
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    def test_15_create_character_invalid_element_fk(self):
        """Memastikan POST dengan id_elemen yang tidak ada di master elements mengembalikan 400."""
        payload = {
            "nama_karakter": "Alien Char",
            "id_elemen": 999,  # Elemen tidak ada
            "rarity": 5,
            "tipe_senjata": "Sword",
            "role_utama": "Main DPS",
            "base_hp": 10000,
            "base_atk": 200,
            "base_def": 500,
            "ascension_stat": "ATK%"
        }
        response = self.client.post(
            "/api/characters",
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    # ==========================================================================
    # 5. PENGUJIAN UPDATE CHARACTER (PUT)
    # ==========================================================================

    def test_16_update_character_success(self):
        """Memastikan PUT /api/characters/<id> berhasil memperbarui data (200 OK)."""
        update_payload = {
            "base_atk": 350,
            "role_utama": "Main DPS",
            "ascension_stat": "Pyro DMG Bonus"
        }
        response = self.client.put(
            "/api/characters/7",  # Bennett
            data=json.dumps(update_payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["data"]["base_atk"], 350)
        self.assertEqual(data["data"]["role_utama"], "Main DPS")

    def test_17_update_character_not_found(self):
        """Memastikan PUT ke ID yang tidak ada mengembalikan 404 Not Found."""
        response = self.client.put(
            "/api/characters/9999",
            data=json.dumps({"base_atk": 300}),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 404)

    def test_18_update_character_empty_payload(self):
        """Memastikan PUT dengan payload kosong mengembalikan 400 Bad Request."""
        response = self.client.put(
            "/api/characters/1",
            data=json.dumps({}),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    # ==========================================================================
    # 6. PENGUJIAN DELETE CHARACTER & FOREIGN KEY INTEGRITY
    # ==========================================================================

    def test_19_delete_character_not_found(self):
        """Memastikan DELETE ke ID tidak terdaftar mengembalikan 404 Not Found."""
        response = self.client.delete("/api/characters/9999")
        self.assertEqual(response.status_code, 404)

    def test_20_delete_character_fk_conflict(self):
        """
        Memastikan DELETE karakter yang terikat dalam player inventory menghasilkan
        409 Conflict dengan penjelasan constraint yang ramah.
        """
        # ID 1 (Hu Tao) digunakan dalam player_inventory_characters
        response = self.client.delete("/api/characters/1")
        self.assertEqual(response.status_code, 409)
        data = response.get_json()
        self.assertEqual(data["status"], "error")
        self.assertIn("FOREIGN_KEY_VIOLATION", data.get("error_code", ""))

    def test_21_delete_character_success(self):
        """
        Memastikan DELETE karakter yang tidak terikat inventori berhasil dihapus (200 OK).
        """
        # Buat karakter sementara terlebih dahulu
        payload = {
            "nama_karakter": "Temporary Test Char",
            "id_elemen": 1,
            "rarity": 4,
            "tipe_senjata": "Bow",
            "role_utama": "Support",
            "base_hp": 9000,
            "base_atk": 150,
            "base_def": 400,
            "ascension_stat": "Energy Recharge"
        }
        create_resp = self.client.post(
            "/api/characters",
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(create_resp.status_code, 201)
        created_id = create_resp.get_json()["data"]["id"]

        # Hapus karakter tersebut
        del_resp = self.client.delete(f"/api/characters/{created_id}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(del_resp.get_json()["status"], "success")

        # Pastikan sudah tidak ada lagi
        get_resp = self.client.get(f"/api/characters/{created_id}")
        self.assertEqual(get_resp.status_code, 404)

    # ==========================================================================
    # 7. PENGUJIAN ERROR HANDLERS (404 & 405)
    # ==========================================================================

    def test_22_unknown_route_returns_404(self):
        """Memastikan rute antah berantah menghasilkan 404 JSON standard."""
        response = self.client.get("/api/unknown_resource")
        self.assertEqual(response.status_code, 404)
        data = response.get_json()
        self.assertEqual(data["error_code"], "NOT_FOUND")

    def test_23_method_not_allowed_returns_405(self):
        """Memastikan request method yang tidak didukung mengembalikan 405 JSON."""
        response = self.client.delete("/api/elements")
        self.assertEqual(response.status_code, 405)
        data = response.get_json()
        self.assertEqual(data["error_code"], "METHOD_NOT_ALLOWED")

    # ==========================================================================
    # 8. PENGUJIAN BOUNDARY, SECURITY & EDGE CASES
    # ==========================================================================

    def test_24_sort_by_sql_injection_defense(self):
        """Memastikan parameter sort_by aman dari SQL Injection dan hanya menerima whitelist."""
        response = self.client.get("/api/characters?sort_by=id;+DROP+TABLE+characters;--&order=desc")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        # Harus fallback ke 'id' yang aman
        self.assertEqual(data["filters"]["sort_by"], "id")

    def test_25_post_negative_stat_rejected(self):
        """Memastikan base_hp, base_atk, base_def <= 0 ditolak dengan 400 Bad Request."""
        payload = {
            "nama_karakter": "Zero HP Character",
            "id_elemen": 1,
            "rarity": 4,
            "tipe_senjata": "Bow",
            "role_utama": "Support",
            "base_hp": 0,  # Invalid
            "base_atk": -50,  # Invalid
            "base_def": 100,
            "ascension_stat": "ATK%"
        }
        response = self.client.post("/api/characters", json=payload)
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertIn("errors", data)

    def test_26_post_invalid_json_format(self):
        """Memastikan request body non-json atau format list ditolak dengan 400."""
        response = self.client.post("/api/characters", data="plain text data", content_type="text/plain")
        self.assertEqual(response.status_code, 400)

        response_list = self.client.post("/api/characters", json=[{"id": 1}])
        self.assertEqual(response_list.status_code, 400)

    def test_27_put_update_invalid_element_id(self):
        """Memastikan PUT dengan id_elemen yang tidak ada mengembalikan 400."""
        response = self.client.put("/api/characters/1", json={"id_elemen": 9999})
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertIn("tidak ditemukan", data["message"])

    def test_28_put_update_invalid_role(self):
        """Memastikan PUT dengan role_utama yang tidak valid mengembalikan 400."""
        response = self.client.put("/api/characters/1", json={"role_utama": "Sniper"})
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertIn("errors", data)

    def test_29_search_character_substring(self):
        """Memastikan filter search case-insensitive dan mencocokkan substring nama karakter."""
        response = self.client.get("/api/characters?search=tao")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["data"][0]["nama_karakter"], "Hu Tao")

    def test_30_get_characters_filter_role_and_weapon(self):
        """Memastikan kombinasi filter role dan weapon_type berfungsi bersamaan."""
        response = self.client.get("/api/characters?role=Main+DPS&weapon_type=Polearm")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        for c in data["data"]:
            self.assertEqual(c["role_utama"], "Main DPS")
            self.assertEqual(c["tipe_senjata"], "Polearm")

    def test_31_post_rejects_null_string_fields(self):
        """Memastikan field string bernilai null (JSON) ditolak dengan 400 Bad Request."""
        payload = {
            "nama_karakter": None,
            "id_elemen": 1,
            "rarity": 5,
            "tipe_senjata": "Sword",
            "role_utama": "Main DPS",
            "base_hp": 10000,
            "base_atk": 250,
            "base_def": 700,
            "ascension_stat": None
        }
        resp = self.client.post("/api/characters", json=payload)
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertIn("errors", data)
        errors_str = " ".join(data["errors"])
        self.assertIn("nama_karakter", errors_str)
        self.assertIn("ascension_stat", errors_str)

    def test_32_post_and_put_rejects_boolean_stats(self):
        """Memastikan passing tipe boolean true/false untuk stat numerik ditolak (400)."""
        # Test pada POST
        post_payload = {
            "nama_karakter": "Bool Test",
            "id_elemen": True,
            "rarity": 5,
            "tipe_senjata": "Sword",
            "role_utama": "Main DPS",
            "base_hp": True,
            "base_atk": True,
            "base_def": True,
            "ascension_stat": "ATK"
        }
        post_resp = self.client.post("/api/characters", json=post_payload)
        self.assertEqual(post_resp.status_code, 400)

        # Test pada PUT
        put_resp = self.client.put("/api/characters/1", json={"base_hp": True})
        self.assertEqual(put_resp.status_code, 400)

    def test_33_put_rejects_null_name(self):
        """Memastikan PUT dengan nama_karakter null ditolak (400 Bad Request)."""
        resp = self.client.put("/api/characters/1", json={"nama_karakter": None})
        self.assertEqual(resp.status_code, 400)

    def test_34_sorting_order_characters_and_weapons(self):
        """Memastikan sorting data karakter dan senjata berjalan dengan urutan yang benar."""
        # Sorting characters by base_atk descending
        resp_c = self.client.get("/api/characters?sort_by=base_atk&order=desc")
        self.assertEqual(resp_c.status_code, 200)
        atks = [c["base_atk"] for c in resp_c.get_json()["data"]]
        self.assertEqual(atks, sorted(atks, reverse=True))

        # Sorting weapons (default by rarity DESC, base_atk DESC, id ASC)
        resp_w = self.client.get("/api/weapons")
        self.assertEqual(resp_w.status_code, 200)
        w_data = resp_w.get_json()["data"]
        rarities = [w["rarity"] for w in w_data]
        self.assertEqual(rarities, sorted(rarities, reverse=True))

    def test_35_trailing_slash_normalization(self):
        """Memastikan request dengan trailing slash (/api/characters/) dilayani tanpa error 308/404."""
        resp = self.client.get("/api/characters/")
        self.assertEqual(resp.status_code, 200)

        resp_el = self.client.get("/api/elements/")
        self.assertEqual(resp_el.status_code, 200)

    def test_36_case_insensitive_domain_normalization(self):
        """Memastikan tipe senjata dan role dengan variasi huruf kecil dinormalisasi secara otomatis."""
        payload = {
            "nama_karakter": "Chevreuse",
            "id_elemen": 1,
            "rarity": 4,
            "tipe_senjata": "polearm",  # Huruf kecil
            "role_utama": "healer",     # Huruf kecil
            "base_hp": 11980,
            "base_atk": 193,
            "base_def": 605,
            "ascension_stat": "HP%"
        }
        resp = self.client.post("/api/characters", json=payload)
        self.assertEqual(resp.status_code, 201)
        data = resp.get_json()["data"]
        self.assertEqual(data["tipe_senjata"], "Polearm")
        self.assertEqual(data["role_utama"], "Healer")

    # ==========================================================================
    # 7. PENGUJIAN FRONTEND UI & CONTENT NEGOTIATION
    # ==========================================================================

    def test_37_frontend_ui_endpoints(self):
        """Memastikan endpoint UI (/ui, /app, /?format=html, browser headers) mengembalikan HTML Web UI."""
        # Test endpoint /ui
        resp_ui = self.client.get("/ui")
        self.assertEqual(resp_ui.status_code, 200)
        self.assertEqual(resp_ui.content_type, "text/html; charset=utf-8")
        self.assertIn(b"Gacha Character & Team Builder", resp_ui.data)
        self.assertIn(b"characters-grid", resp_ui.data)

        # Test endpoint /app
        resp_app = self.client.get("/app")
        self.assertEqual(resp_app.status_code, 200)
        self.assertEqual(resp_app.content_type, "text/html; charset=utf-8")

        # Test query parameter ?format=html
        resp_html = self.client.get("/?format=html")
        self.assertEqual(resp_html.status_code, 200)
        self.assertEqual(resp_html.content_type, "text/html; charset=utf-8")

        # Test browser Accept header
        browser_headers = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
        resp_browser = self.client.get("/", headers=browser_headers)
        self.assertEqual(resp_browser.status_code, 200)
        self.assertEqual(resp_browser.content_type, "text/html; charset=utf-8")

        # Test explicit JSON format
        resp_json = self.client.get("/?format=json")
        self.assertEqual(resp_json.status_code, 200)
        self.assertEqual(resp_json.content_type, "application/json")
        data = resp_json.get_json()
        self.assertEqual(data["status"], "operational")

        # Test /api endpoint
        resp_api = self.client.get("/api")
        self.assertEqual(resp_api.status_code, 200)
        self.assertEqual(resp_api.content_type, "application/json")

    def test_38_character_with_special_characters_handling(self):
        """Memastikan karakter dengan apostrof/kutip nama berhasil di-CRUD dan di-render aman."""
        payload = {
            "nama_karakter": "Kaedehara Kazuha's Friend",
            "id_elemen": 3,  # Anemo
            "rarity": 4,
            "tipe_senjata": "Sword",
            "role_utama": "Sub DPS",
            "base_hp": 11500,
            "base_atk": 210,
            "base_def": 680,
            "ascension_stat": "Elemental Mastery"
        }
        # 1. Create
        create_res = self.client.post("/api/characters", json=payload)
        self.assertEqual(create_res.status_code, 201)
        created_id = create_res.get_json()["data"]["id"]

        # 2. Get Detail
        detail_res = self.client.get(f"/api/characters/{created_id}")
        self.assertEqual(detail_res.status_code, 200)
        self.assertEqual(detail_res.get_json()["data"]["nama_karakter"], "Kaedehara Kazuha's Friend")

        # 3. Update
        update_res = self.client.put(f"/api/characters/{created_id}", json={
            "nama_karakter": "D'Artagnan",
            "ascension_stat": "CRIT Rate"
        })
        self.assertEqual(update_res.status_code, 200)
        self.assertEqual(update_res.get_json()["data"]["nama_karakter"], "D'Artagnan")

        # 4. Search
        search_res = self.client.get("/api/characters?search=D'Artagnan")
        self.assertEqual(search_res.status_code, 200)
        self.assertGreaterEqual(len(search_res.get_json()["data"]), 1)

        # 5. Delete
        del_res = self.client.delete(f"/api/characters/{created_id}")
        self.assertEqual(del_res.status_code, 200)

        # 6. Verify Frontend HTML contains cache map and escapeHtml fix
        html_res = self.client.get("/ui")
        self.assertIn(b"charactersCache", html_res.data)
        self.assertIn(b"if (str === null || str === undefined) return '';", html_res.data)

    def test_39_characters_filter_by_role_standalone(self):
        """Memastikan filter karakter berdasarkan role_utama berdiri sendiri bekerja dengan benar."""
        # 1. Filter role Healer (Qiqi)
        resp_healer = self.client.get("/api/characters?role=Healer")
        self.assertEqual(resp_healer.status_code, 200)
        data_healer = resp_healer.get_json()["data"]
        self.assertEqual(len(data_healer), 1)
        self.assertEqual(data_healer[0]["nama_karakter"], "Qiqi")
        self.assertEqual(data_healer[0]["role_utama"], "Healer")

        # 2. Case-insensitive role test (healer)
        resp_ci = self.client.get("/api/characters?role=healer")
        self.assertEqual(resp_ci.status_code, 200)
        self.assertEqual(len(resp_ci.get_json()["data"]), 1)

        # 3. Filter role Support (Kazuha, Bennett)
        resp_supp = self.client.get("/api/characters?role=Support")
        self.assertEqual(resp_supp.status_code, 200)
        data_supp = resp_supp.get_json()["data"]
        self.assertEqual(len(data_supp), 2)
        for c in data_supp:
            self.assertEqual(c["role_utama"], "Support")

        # 4. Filter role Shielder (Zhongli)
        resp_shield = self.client.get("/api/characters?role=Shielder")
        self.assertEqual(resp_shield.status_code, 200)
        data_shield = resp_shield.get_json()["data"]
        self.assertEqual(len(data_shield), 1)
        self.assertEqual(data_shield[0]["nama_karakter"], "Zhongli")

        # 5. Alias role_utama
        resp_alias = self.client.get("/api/characters?role_utama=Main%20DPS")
        self.assertEqual(resp_alias.status_code, 200)
        data_alias = resp_alias.get_json()["data"]
        self.assertEqual(len(data_alias), 1)
        self.assertEqual(data_alias[0]["nama_karakter"], "Hu Tao")

    def test_40_characters_filter_by_weapon_type_standalone(self):
        """Memastikan filter karakter berdasarkan weapon_type berdiri sendiri bekerja dengan benar."""
        # 1. Filter weapon Sword (Furina, Kazuha, Qiqi, Bennett)
        resp_sword = self.client.get("/api/characters?weapon_type=Sword")
        self.assertEqual(resp_sword.status_code, 200)
        data_sword = resp_sword.get_json()["data"]
        self.assertEqual(len(data_sword), 4)
        for c in data_sword:
            self.assertEqual(c["tipe_senjata"], "Sword")

        # 2. Case-insensitive weapon test (sword)
        resp_ci = self.client.get("/api/characters?weapon_type=sword")
        self.assertEqual(resp_ci.status_code, 200)
        self.assertEqual(len(resp_ci.get_json()["data"]), 4)

        # 3. Filter weapon Polearm (Hu Tao, Zhongli, Raiden)
        resp_pole = self.client.get("/api/characters?tipe_senjata=Polearm")
        self.assertEqual(resp_pole.status_code, 200)
        data_pole = resp_pole.get_json()["data"]
        self.assertEqual(len(data_pole), 3)
        for c in data_pole:
            self.assertEqual(c["tipe_senjata"], "Polearm")

        # 4. Filter weapon Claymore (0 karakter)
        resp_claymore = self.client.get("/api/characters?weapon_type=Claymore")
        self.assertEqual(resp_claymore.status_code, 200)
        json_claymore = resp_claymore.get_json()
        self.assertEqual(json_claymore["total"], 0)
        self.assertEqual(json_claymore["data"], [])

    def test_41_characters_filter_role_and_rarity_combinations(self):
        """Memastikan kombinasi filter role, rarity, dan filter ganda lainnya (root cause issue di Supabase)."""
        # 1. Rarity 4 & Healer (skenario bug UI persis: tidak ada 4-star Healer, harus return 200 OK & 0 data, bukan error 500)
        resp_r4_healer = self.client.get("/api/characters?rarity=4&role=Healer")
        self.assertEqual(resp_r4_healer.status_code, 200)
        json_r4_h = resp_r4_healer.get_json()
        self.assertEqual(json_r4_h["status"], "success")
        self.assertEqual(json_r4_h["total"], 0)
        self.assertEqual(json_r4_h["data"], [])

        # 2. Rarity 5 & Healer -> Qiqi
        resp_r5_healer = self.client.get("/api/characters?rarity=5&role=Healer")
        self.assertEqual(resp_r5_healer.status_code, 200)
        data_r5_h = resp_r5_healer.get_json()["data"]
        self.assertEqual(len(data_r5_h), 1)
        self.assertEqual(data_r5_h[0]["nama_karakter"], "Qiqi")

        # 3. Rarity 4 & Support -> Bennett
        resp_r4_supp = self.client.get("/api/characters?rarity=4&role=Support")
        self.assertEqual(resp_r4_supp.status_code, 200)
        data_r4_s = resp_r4_supp.get_json()["data"]
        self.assertEqual(len(data_r4_s), 1)
        self.assertEqual(data_r4_s[0]["nama_karakter"], "Bennett")

        # 4. Rarity 5 & Support -> Kaedehara Kazuha
        resp_r5_supp = self.client.get("/api/characters?rarity=5&role=Support")
        self.assertEqual(resp_r5_supp.status_code, 200)
        data_r5_s = resp_r5_supp.get_json()["data"]
        self.assertEqual(len(data_r5_s), 1)
        self.assertEqual(data_r5_s[0]["nama_karakter"], "Kaedehara Kazuha")

        # 5. Full 4-filter combination: element, rarity, weapon_type, role -> Hu Tao
        resp_combo = self.client.get("/api/characters?element=Pyro&rarity=5&weapon_type=Polearm&role=Main%20DPS")
        self.assertEqual(resp_combo.status_code, 200)
        data_combo = resp_combo.get_json()["data"]
        self.assertEqual(len(data_combo), 1)
        self.assertEqual(data_combo[0]["nama_karakter"], "Hu Tao")

    def test_42_sql_query_has_text_cast_for_enum_columns(self):
        """Memastikan klausa SQL WHERE menggunakan cast ::text eksplisit untuk kolom enum PostgreSQL."""
        from unittest.mock import patch
        from contextlib import contextmanager

        captured_queries = []

        class InterceptCursor:
            def execute(self, query, params=None):
                captured_queries.append(query)
            def fetchall(self):
                return []

        @contextmanager
        def fake_cursor(commit=False):
            yield InterceptCursor()

        with patch("api.index.get_db_cursor", side_effect=fake_cursor):
            self.client.get("/api/characters?role=Healer&weapon_type=Sword&element=Cryo&search=Qiqi")
            self.client.get("/api/weapons?weapon_type=Sword&search=Freedom")

        self.assertEqual(len(captured_queries), 2)
        char_sql = captured_queries[0]
        weapon_sql = captured_queries[1]

        # Memverifikasi cast ::text pada enum characters
        self.assertIn("LOWER(c.role_utama::text) = LOWER(%s)", char_sql)
        self.assertIn("LOWER(c.tipe_senjata::text) = LOWER(%s)", char_sql)
        self.assertIn("LOWER(e.nama_elemen::text) = LOWER(%s)", char_sql)
        self.assertIn("LOWER(c.nama_karakter::text) LIKE LOWER(%s)", char_sql)

        # Memverifikasi cast ::text pada enum weapons
        self.assertIn("LOWER(tipe_senjata::text) = LOWER(%s)", weapon_sql)
        self.assertIn("LOWER(nama_senjata::text) LIKE LOWER(%s)", weapon_sql)

    # ==========================================================================
    # 9. PENGUJIAN TAMBAHAN: ALIAS RUTE, MASTER DATA & QUERY (43-52)
    # ==========================================================================

    def _valid_payload(self, **overrides):
        """Payload POST yang valid, dapat ditimpa per field untuk uji validasi."""
        payload = {
            "nama_karakter": "Test Character",
            "id_elemen": 1,
            "rarity": 4,
            "tipe_senjata": "Bow",
            "role_utama": "Support",
            "base_hp": 9000,
            "base_atk": 150,
            "base_def": 400,
            "ascension_stat": "Energy Recharge",
        }
        payload.update(overrides)
        return payload

    def test_43_alias_routes_without_api_prefix(self):
        """Memastikan alias rute tanpa prefix /api melayani data yang sama."""
        for alias, canonical in [
            ("/characters", "/api/characters"),
            ("/elements", "/api/elements"),
            ("/weapons", "/api/weapons"),
            ("/teams", "/api/teams"),
        ]:
            resp_alias = self.client.get(alias)
            resp_canonical = self.client.get(canonical)
            self.assertEqual(resp_alias.status_code, 200, alias)
            self.assertEqual(resp_alias.get_json(), resp_canonical.get_json(), alias)

        resp_detail = self.client.get("/characters/1")
        self.assertEqual(resp_detail.status_code, 200)
        self.assertEqual(resp_detail.get_json()["data"]["nama_karakter"], "Hu Tao")

        resp_health = self.client.get("/health")
        self.assertEqual(resp_health.status_code, 200)
        self.assertEqual(resp_health.get_json()["status"], "healthy")

    def test_44_root_catalog_metadata(self):
        """Memastikan katalog root memuat versi, author, dan peta endpoint lengkap."""
        data = self.client.get("/?format=json").get_json()
        self.assertEqual(data["version"], "1.0.0")
        self.assertIn("lunizura", data["author"])
        endpoints = data["documentation"]["endpoints"]
        for key in ("health", "elements", "weapons", "teams", "characters"):
            self.assertIn(key, endpoints)
        for key in ("list", "detail", "create", "update", "delete"):
            self.assertIn(key, endpoints["characters"])

    def test_45_health_check_fields(self):
        """Health hanya memuat status, timestamp ISO, dan status database kasar."""
        from datetime import datetime

        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["database"], {"status": "connected"})
        for leaked in ("environment", "uptime_seconds", "provider", "latency_ms", "error"):
            self.assertNotIn(leaked, data)
            self.assertNotIn(leaked, data["database"])
        parsed = datetime.fromisoformat(data["timestamp"])
        self.assertIsNotNone(parsed.tzinfo)

    def test_46_elements_shape_and_ordering(self):
        """Memastikan elemen terurut berdasarkan id dan memuat warna serta reaksi."""
        data = self.client.get("/api/elements").get_json()
        self.assertEqual(data["total"], len(data["data"]))
        ids = [e["id"] for e in data["data"]]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(len(ids), len(set(ids)))
        for element in data["data"]:
            self.assertTrue(element["warna_hex"].startswith("#"))
            self.assertTrue(element["reaksi_efek"])

    def test_47_weapons_search_and_combined_filters(self):
        """Memastikan pencarian senjata case-insensitive dan filter dapat digabung."""
        resp_search = self.client.get("/api/weapons?search=homa")
        self.assertEqual(resp_search.status_code, 200)
        self.assertEqual(resp_search.get_json()["total"], 1)
        self.assertEqual(resp_search.get_json()["data"][0]["nama_senjata"], "Staff of Homa")
        self.assertEqual(resp_search.get_json()["filters"]["search"], "homa")

        resp_combo = self.client.get("/api/weapons?rarity=5&weapon_type=Sword")
        self.assertEqual(resp_combo.status_code, 200)
        for weapon in resp_combo.get_json()["data"]:
            self.assertEqual(weapon["rarity"], 5)
            self.assertEqual(weapon["tipe_senjata"], "Sword")

        # Alias parameter tipe_senjata juga diterima
        resp_alias = self.client.get("/api/weapons?tipe_senjata=Claymore")
        self.assertEqual(resp_alias.status_code, 200)
        self.assertGreater(resp_alias.get_json()["total"], 0)
        for weapon in resp_alias.get_json()["data"]:
            self.assertEqual(weapon["tipe_senjata"], "Claymore")

    def test_48_weapons_rarity_three_and_unknown_type(self):
        """Memastikan senjata rarity 3 dapat difilter dan tipe tak dikenal kosong."""
        resp_r3 = self.client.get("/api/weapons?rarity=3")
        self.assertEqual(resp_r3.status_code, 200)
        self.assertGreater(resp_r3.get_json()["total"], 0)
        for weapon in resp_r3.get_json()["data"]:
            self.assertEqual(weapon["rarity"], 3)

        resp_unknown = self.client.get("/api/weapons?weapon_type=Gun")
        self.assertEqual(resp_unknown.status_code, 200)
        self.assertEqual(resp_unknown.get_json()["total"], 0)
        self.assertEqual(resp_unknown.get_json()["data"], [])

    def test_49_teams_grouping_and_slots(self):
        """Memastikan tim tergrup dengan slot berurutan dan total slot konsisten."""
        data = self.client.get("/api/teams").get_json()
        self.assertEqual(data["total_teams"], len(data["data"]))
        total_members = sum(len(team["members"]) for team in data["data"])
        self.assertEqual(data["total_slots"], total_members)
        first_team = data["data"][0]
        self.assertIn("username", first_team)
        self.assertIn("in_game_uid", first_team)
        slots = [m["slot_position"] for m in first_team["members"]]
        self.assertEqual(slots, sorted(slots))
        for member in first_team["members"]:
            self.assertIn("nama_karakter", member)
            self.assertIn("nama_senjata", member)
            self.assertIn("role_dalam_party", member)

    def test_50_characters_no_match_and_invalid_rarity_text(self):
        """Memastikan filter tanpa hasil mengembalikan daftar kosong, bukan error."""
        for url in (
            "/api/characters?element=UnknownElement",
            "/api/characters?search=zzz-no-match",
            "/api/characters?role=UnknownRole",
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertEqual(response.get_json()["total"], 0, url)
            self.assertEqual(response.get_json()["data"], [], url)

        resp_bad = self.client.get("/api/characters?rarity=abc")
        self.assertEqual(resp_bad.status_code, 400)
        self.assertEqual(resp_bad.get_json()["status"], "error")
        self.assertIn("rarity", resp_bad.get_json()["message"])

    def test_51_sorting_fallbacks_and_case_insensitive_params(self):
        """Memastikan order tak dikenal fallback ke asc dan parameter sort case-insensitive."""
        resp_upper = self.client.get("/api/characters?sort_by=BASE_ATK&order=DESC")
        self.assertEqual(resp_upper.status_code, 200)
        self.assertEqual(resp_upper.get_json()["filters"]["sort_by"], "base_atk")
        self.assertEqual(resp_upper.get_json()["filters"]["order"], "desc")
        atks = [c["base_atk"] for c in resp_upper.get_json()["data"]]
        self.assertEqual(atks, sorted(atks, reverse=True))

        resp_bad_order = self.client.get("/api/characters?sort_by=base_hp&order=sideways")
        self.assertEqual(resp_bad_order.status_code, 200)
        self.assertEqual(resp_bad_order.get_json()["filters"]["order"], "asc")
        hps = [c["base_hp"] for c in resp_bad_order.get_json()["data"]]
        self.assertEqual(hps, sorted(hps))

        resp_by_name = self.client.get("/api/characters?sort_by=nama_karakter&order=asc")
        names = [c["nama_karakter"] for c in resp_by_name.get_json()["data"]]
        self.assertEqual(names, sorted(names))

    def test_52_character_detail_without_skills(self):
        """Memastikan detail karakter tanpa skill tetap sukses dengan daftar kosong."""
        response = self.client.get("/api/characters/4")  # Zhongli, tanpa seed skill
        self.assertEqual(response.status_code, 200)
        char = response.get_json()["data"]
        self.assertEqual(char["nama_karakter"], "Zhongli")
        self.assertEqual(char["nama_elemen"], "Geo")
        self.assertEqual(char["skills"], [])
        self.assertIn("reaksi_efek", char)
        self.assertIn("warna_hex", char)

    # ==========================================================================
    # 10. PENGUJIAN TAMBAHAN: VALIDASI TULIS, ERROR & HELPER (53-62)
    # ==========================================================================

    def test_53_post_field_length_boundaries(self):
        """Memastikan nama >100 dan ascension_stat >50 karakter ditolak, batas pas diterima."""
        resp_long_name = self.client.post(
            "/api/characters", json=self._valid_payload(nama_karakter="x" * 101)
        )
        self.assertEqual(resp_long_name.status_code, 400)
        self.assertIn("100", " ".join(resp_long_name.get_json()["errors"]))

        resp_long_stat = self.client.post(
            "/api/characters", json=self._valid_payload(ascension_stat="x" * 51)
        )
        self.assertEqual(resp_long_stat.status_code, 400)
        self.assertIn("50", " ".join(resp_long_stat.get_json()["errors"]))

        resp_at_limit = self.client.post(
            "/api/characters",
            json=self._valid_payload(nama_karakter="x" * 100, ascension_stat="y" * 50),
        )
        self.assertEqual(resp_at_limit.status_code, 201)

    def test_54_post_rejects_non_integer_types(self):
        """Memastikan stat float/string dan id_elemen string/negatif ditolak."""
        for overrides in (
            {"base_hp": 9000.5},
            {"base_atk": "150"},
            {"base_def": None},
            {"id_elemen": "1"},
            {"id_elemen": -1},
            {"id_elemen": 0},
            {"rarity": "4"},
        ):
            response = self.client.post(
                "/api/characters", json=self._valid_payload(**overrides)
            )
            self.assertEqual(response.status_code, 400, overrides)
            self.assertIn("errors", response.get_json(), overrides)

    def test_55_post_trims_whitespace_and_ignores_unknown_fields(self):
        """Memastikan string di-trim dan field tak dikenal tidak menggagalkan POST."""
        payload = self._valid_payload(
            nama_karakter="  Trimmed Name  ",
            ascension_stat="  Energy Recharge  ",
        )
        payload["unknown_field"] = "ignored"
        response = self.client.post("/api/characters", json=payload)
        self.assertEqual(response.status_code, 201)
        data = response.get_json()["data"]
        self.assertEqual(data["nama_karakter"], "Trimmed Name")
        self.assertEqual(data["ascension_stat"], "Energy Recharge")
        self.assertNotIn("unknown_field", data)

        resp_blank = self.client.post(
            "/api/characters", json=self._valid_payload(nama_karakter="   ")
        )
        self.assertEqual(resp_blank.status_code, 400)

        resp_empty = self.client.post("/api/characters", json={})
        self.assertEqual(resp_empty.status_code, 400)

    def test_56_put_rejects_invalid_values_and_unknown_only(self):
        """Memastikan PUT dengan nilai tak valid atau hanya field asing ditolak."""
        for payload in (
            {"base_atk": 1.5},
            {"base_hp": "9000"},
            {"rarity": 6},
            {"tipe_senjata": "Gun"},
            {"nama_karakter": "x" * 101},
            {"nama_karakter": "   "},
            {"ascension_stat": "x" * 51},
            {"id_elemen": 0},
        ):
            response = self.client.put("/api/characters/1", json=payload)
            self.assertEqual(response.status_code, 400, payload)

        resp_unknown = self.client.put("/api/characters/1", json={"unknown": 1})
        self.assertEqual(resp_unknown.status_code, 400)
        self.assertIn("Tidak ada field valid", resp_unknown.get_json()["message"])

    def test_57_put_partial_update_preserves_other_fields(self):
        """Memastikan PUT parsial hanya mengubah field yang dikirim."""
        before = self.client.get("/api/characters/7").get_json()["data"]
        response = self.client.put("/api/characters/7", json={"base_def": 999})
        self.assertEqual(response.status_code, 200)
        after = response.get_json()["data"]
        self.assertEqual(after["base_def"], 999)
        for field in ("nama_karakter", "rarity", "tipe_senjata", "role_utama",
                      "base_hp", "base_atk", "ascension_stat", "id_elemen"):
            self.assertEqual(after[field], before[field], field)

    def test_58_put_change_element_updates_relation(self):
        """Memastikan mengubah id_elemen ikut memperbarui nama elemen pada respons."""
        response = self.client.put("/api/characters/7", json={"id_elemen": 2})
        self.assertEqual(response.status_code, 200)
        data = response.get_json()["data"]
        self.assertEqual(data["id_elemen"], 2)
        self.assertEqual(data["nama_elemen"], "Hydro")

        detail = self.client.get("/api/characters/7").get_json()["data"]
        self.assertEqual(detail["nama_elemen"], "Hydro")

    def test_59_put_invalid_body_shapes(self):
        """Memastikan PUT dengan body non-JSON atau JSON list ditolak."""
        resp_text = self.client.put(
            "/api/characters/1", data="not json", content_type="application/json"
        )
        self.assertEqual(resp_text.status_code, 400)
        resp_list = self.client.put("/api/characters/1", json=[{"base_atk": 1}])
        self.assertEqual(resp_list.status_code, 400)

    def test_60_delete_returns_deleted_id_and_second_delete_404(self):
        """Memastikan DELETE mengembalikan deleted_id dan penghapusan ulang 404."""
        created = self.client.post("/api/characters", json=self._valid_payload())
        self.assertEqual(created.status_code, 201)
        created_id = created.get_json()["data"]["id"]

        deleted = self.client.delete(f"/api/characters/{created_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.get_json()["deleted_id"], created_id)

        second = self.client.delete(f"/api/characters/{created_id}")
        self.assertEqual(second.status_code, 404)

    def test_61_method_not_allowed_and_non_integer_id(self):
        """Memastikan method tak didukung 405 dan id non-integer 404 berformat JSON."""
        for method, url in (
            ("post", "/api/elements"),
            ("patch", "/api/characters/1"),
            ("put", "/api/characters"),
            ("post", "/api/teams"),
        ):
            response = getattr(self.client, method)(url, json={})
            self.assertEqual(response.status_code, 405, (method, url))
            self.assertEqual(response.get_json()["error_code"], "METHOD_NOT_ALLOWED")

        resp_bad_id = self.client.get("/api/characters/abc")
        self.assertEqual(resp_bad_id.status_code, 404)
        data = resp_bad_id.get_json()
        self.assertEqual(data["error_code"], "NOT_FOUND")
        self.assertEqual(data["received_path"], "/api/characters/abc")

    def test_62_vercel_path_middleware_and_serialize_helpers(self):
        """Memastikan middleware __path Vercel dan helper serialisasi bekerja."""
        # Rewrite ala Vercel: /?__path=api/elements harus melayani endpoint elemen
        resp_rewrite = self.client.get("/?__path=api/elements")
        self.assertEqual(resp_rewrite.status_code, 200)
        self.assertEqual(resp_rewrite.get_json()["total"], 7)

        resp_rewrite_slash = self.client.get("/?__path=/api/health")
        self.assertEqual(resp_rewrite_slash.status_code, 200)
        self.assertEqual(resp_rewrite_slash.get_json()["status"], "healthy")

        from datetime import date, datetime, timezone
        from decimal import Decimal

        import unittest.mock

        from api.db import get_database_url, serialize_data

        serialized = serialize_data({
            "integral": Decimal("10.0"),
            "fractional": Decimal("10.5"),
            "nested": [date(2026, 1, 2), {"at": datetime(2026, 1, 2, tzinfo=timezone.utc)}],
            "nothing": None,
        })
        self.assertEqual(serialized["integral"], 10)
        self.assertIsInstance(serialized["integral"], int)
        self.assertEqual(serialized["fractional"], 10.5)
        self.assertEqual(serialized["nested"][0], "2026-01-02")
        self.assertEqual(serialized["nested"][1]["at"], "2026-01-02T00:00:00+00:00")
        self.assertIsNone(serialized["nothing"])

        # Skema postgres:// dinormalisasi menjadi postgresql:// untuk psycopg2
        with unittest.mock.patch.dict(
            os.environ, {"DATABASE_URL": "postgres://user:pass@host.example/db"}
        ):
            self.assertTrue(get_database_url().startswith("postgresql://"))
        with unittest.mock.patch.dict(os.environ, {"DATABASE_URL": "  "}):
            self.assertIsNone(get_database_url())


    # ==========================================================================
    # 8. KEAMANAN: AUTH WRITE, FAIL-CLOSED, RATE LIMIT, ERROR AMAN
    # ==========================================================================

    def _plain_client(self):
        """Test client tanpa header API key bawaan."""
        return self.app.test_client()

    def test_63_write_endpoints_require_admin_key(self):
        """POST/PUT/DELETE tanpa/salah key -> 401; GET tetap publik; key benar -> sukses."""
        plain = self._plain_client()
        payload = self._valid_payload()
        for resp in (
            plain.post("/api/characters", json=payload),
            plain.put("/api/characters/1", json={"base_atk": 999}),
            plain.delete("/api/characters/1"),
            plain.post("/api/characters", json=payload,
                       headers={"X-API-Key": "wrong-key"}),
            plain.delete("/api/characters/1", headers={"X-API-Key": "wrong-key"}),
        ):
            self.assertEqual(resp.status_code, 401)
            self.assertEqual(resp.get_json()["error_code"], "UNAUTHORIZED")
        # Data tidak berubah oleh percobaan tanpa auth di atas
        self.assertEqual(plain.get("/api/characters").status_code, 200)
        self.assertEqual(plain.get("/api/characters").get_json()["total"], 7)
        # Key benar (header X-API-Key maupun Bearer) diterima
        created = plain.post("/api/characters", json=payload, headers=self.auth_headers)
        self.assertEqual(created.status_code, 201)
        created_id = created.get_json()["data"]["id"]
        updated = plain.put(
            f"/api/characters/{created_id}", json={"base_atk": 321},
            headers={"Authorization": f"Bearer {TEST_ADMIN_KEY}"},
        )
        self.assertEqual(updated.status_code, 200)
        deleted = plain.delete(f"/api/characters/{created_id}", headers=self.auth_headers)
        self.assertEqual(deleted.status_code, 200)

    def test_64_fail_closed_without_key_and_local_dev_opt_in(self):
        """Tanpa ADMIN_API_KEY: production 503; lokal hanya bila opt-in eksplisit."""
        import unittest.mock

        plain = self._plain_client()
        payload = self._valid_payload()
        # Production (Vercel) tanpa key -> fail closed, flag lokal diabaikan
        with unittest.mock.patch.dict(os.environ, {
            "VERCEL": "1", "ALLOW_UNAUTHENTICATED_LOCAL_WRITES": "true",
        }):
            os.environ.pop("ADMIN_API_KEY", None)
            resp = plain.post("/api/characters", json=payload)
            self.assertEqual(resp.status_code, 503)
            self.assertEqual(resp.get_json()["error_code"], "WRITES_DISABLED")
        # Lokal tanpa key dan tanpa opt-in -> tetap tertutup
        with unittest.mock.patch.dict(os.environ, {"FLASK_ENV": "development"}):
            os.environ.pop("ADMIN_API_KEY", None)
            os.environ.pop("ALLOW_UNAUTHENTICATED_LOCAL_WRITES", None)
            self.assertEqual(plain.post("/api/characters", json=payload).status_code, 503)
        # Lokal dengan opt-in eksplisit -> write diizinkan (dev saja)
        with unittest.mock.patch.dict(os.environ, {
            "FLASK_ENV": "development",
            "ALLOW_UNAUTHENTICATED_LOCAL_WRITES": "true",
        }):
            os.environ.pop("ADMIN_API_KEY", None)
            self.assertEqual(plain.post("/api/characters", json=payload).status_code, 201)

    def test_65_rate_limit_read_and_write(self):
        """Melewati batas per IP -> 429 + Retry-After + error_code RATE_LIMITED."""
        old_read = self.app.config["RATE_LIMIT_READ_PER_MINUTE"]
        old_write = self.app.config["RATE_LIMIT_WRITE_PER_MINUTE"]
        self.addCleanup(lambda: self.app.config.update(
            RATE_LIMIT_READ_PER_MINUTE=old_read,
            RATE_LIMIT_WRITE_PER_MINUTE=old_write))
        self.addCleanup(reset_rate_limits)

        self.app.config["RATE_LIMIT_READ_PER_MINUTE"] = 3
        reset_rate_limits()
        for _ in range(3):
            self.assertEqual(self.client.get("/api/elements").status_code, 200)
        limited = self.client.get("/api/elements")
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.get_json()["error_code"], "RATE_LIMITED")
        self.assertIn("Retry-After", limited.headers)

        self.app.config["RATE_LIMIT_WRITE_PER_MINUTE"] = 2
        reset_rate_limits()
        for _ in range(2):
            resp = self.client.post("/api/characters", json=self._valid_payload())
            self.assertEqual(resp.status_code, 201)
        limited_write = self.client.post("/api/characters", json=self._valid_payload())
        self.assertEqual(limited_write.status_code, 429)

    def test_66_database_errors_are_generic(self):
        """Error DB internal tidak bocor ke klien (tanpa host/constraint mentah)."""
        import unittest.mock

        secret = "psycopg2 host=db.internal.example password=hunter2 constraint fk_secret"
        with unittest.mock.patch(
            "api.index.get_db_cursor", side_effect=RuntimeError(secret)
        ):
            resp = self.client.get("/api/characters")
        self.assertEqual(resp.status_code, 500)
        body = resp.get_data(as_text=True)
        self.assertNotIn("db.internal.example", body)
        self.assertNotIn("hunter2", body)
        self.assertNotIn("fk_secret", body)
        self.assertEqual(resp.get_json()["error_code"], "INTERNAL_SERVER_ERROR")

    def test_67_health_degraded_does_not_leak_db_error(self):
        """Health saat DB putus: 503 generik tanpa pesan error/provider/env."""
        import unittest.mock

        with unittest.mock.patch(
            "api.index.check_db_health",
            return_value={"status": "disconnected",
                          "provider": "SecretProvider",
                          "error": "connection to db.internal.example failed"},
        ):
            resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 503)
        body = resp.get_data(as_text=True)
        self.assertNotIn("SecretProvider", body)
        self.assertNotIn("db.internal.example", body)
        self.assertEqual(resp.get_json()["database"], {"status": "disconnected"})

    def test_68_oversized_body_rejected(self):
        """Body > 64 KB ditolak 413 sebelum diproses."""
        resp = self.client.post(
            "/api/characters",
            json=self._valid_payload(nama_karakter="x" * 70000),
        )
        self.assertEqual(resp.status_code, 413)
        self.assertEqual(resp.get_json()["error_code"], "PAYLOAD_TOO_LARGE")

    def test_69_frontend_prompts_and_stores_admin_key(self):
        """UI demo meminta API key untuk write dan menyimpannya per tab."""
        html = self.client.get("/ui").get_data(as_text=True)
        self.assertIn("X-API-Key", html)
        self.assertIn("sessionStorage", html)
        self.assertIn("ADMIN_API_KEY", html)
        self.assertIn("safeColor", html)

    def test_70_stat_values_capped(self):
        """Statistik raksasa ditolak validasi, bukan meledak di database."""
        resp = self.client.post(
            "/api/characters", json=self._valid_payload(base_hp=999999999)
        )
        self.assertEqual(resp.status_code, 400)
        resp_put = self.client.put("/api/characters/1", json={"base_atk": 999999999})
        self.assertEqual(resp_put.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)


