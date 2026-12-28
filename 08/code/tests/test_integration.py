"""End-to-end contracts and deterministic deactivation ordering."""
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "08/code/backend"), str(ROOT / "08/code/tests")]
from app import create_app
from backup_restore import snapshot
from mongo_config import connect, TEST_DB
from users import create_user, set_user_status
from posts import create_post
from demo_business import demonstrate
import business


class TestIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = connect()
        cls.db = cls.client[TEST_DB]

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def setUp(self):
        self.db.posts.delete_many({})
        self.db.users.delete_many({})
        self.actor = create_user(self.db, {"username": "integration_actor", "longitude": 116.4074, "latitude": 39.9042})["_id"]
        self.post = create_post(self.db, self.actor, {"body": "集成正文", "tags": ["美食"]})
        self.app = create_app(self.db)

    def request(self, kind):
        path = f'/api/posts/{self.post["_id"]}'
        actor = str(self.actor)
        with self.app.test_client() as browser:
            if kind == "create":
                return browser.post('/api/posts', json={"operator_id": actor, "body": "新帖"}).status_code
            if kind == "edit":
                return browser.patch(path, json={"operator_id": actor, "revision": self.post["revision"], "body": "修改正文"}).status_code
            if kind == "like":
                return browser.post(path + '/likes', json={"operator_id": actor}).status_code
            return browser.post(path + '/tags', json={"operator_id": actor, "tag": "新标签"}).status_code

    def ordered_request(self, kind, check_first):
        reached, resume = Event(), Event()
        actual = business.operator
        target = 'business.operator' if kind in ('edit', 'tag') else 'posts.operator'

        def gate(db, actor_id):
            actor = actual(db, actor_id) if check_first else None
            reached.set()
            if not resume.wait(20):
                raise RuntimeError("同步信号超时")
            return actor if check_first else actual(db, actor_id)

        with patch(target, gate):
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(self.request, kind)
                try:
                    self.assertTrue(reached.wait(20))
                    set_user_status(self.db, self.actor, False)
                    stopped = snapshot(self.db)
                finally:
                    resume.set()
                status = future.result(timeout=20)
        if check_first:
            self.assertEqual(status, 201 if kind == 'create' else 200)
            self.assertNotEqual(snapshot(self.db), stopped)
        else:
            self.assertEqual(status, 403)
            self.assertEqual(snapshot(self.db), stopped)
        self.assertEqual(self.request(kind), 403)
        set_user_status(self.db, self.actor, True)

    def test_checked_requests_finish_after_deactivation(self):
        for kind in ('create', 'edit', 'like', 'tag'):
            with self.subTest(kind=kind):
                self.setUp()
                self.ordered_request(kind, True)

    def test_arrived_requests_checked_after_deactivation_are_rejected(self):
        for kind in ('create', 'edit', 'like', 'tag'):
            with self.subTest(kind=kind):
                self.setUp()
                self.ordered_request(kind, False)
                self.assertEqual(self.request(kind), 201 if kind == 'create' else 200)

    def test_complete_business_demo_is_clean(self):
        before = snapshot(self.db)
        demonstrate(self.db)
        self.assertEqual(snapshot(self.db), before)

    def test_independent_cli_and_endpoint_inventory(self):
        env = dict(os.environ, MONGODB_DB=TEST_DB)
        before = snapshot(self.db)
        for args in (['--only', 'nearby', '--radius', '5000'],
                     ['--only', 'search', '--q', '美食', '--tag', '美食'],
                     ['--only', 'nearby-tags', '--radius', '5000']):
            result = subprocess.run([sys.executable, str(ROOT / '08/code/backend/01_mongodb_demo.py'), *args],
                                    env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout))
        with self.app.test_client() as browser:
            endpoints = browser.get('/').json['endpoints']
        self.assertIn('POST /api/posts', endpoints)
        self.assertIn('DELETE /api/posts/<post_id>/likes', endpoints)
        self.assertIn('GET /api/stats/nearby-tags', endpoints)
        self.assertEqual(snapshot(self.db), before)
