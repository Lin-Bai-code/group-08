"""Shared #2 ranking semantics and benchmark isolation."""
import importlib.util
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"08/code/backend"))
from mongo_config import connect,TEST_DB
from data_model import seed_database
from analytics import top_authors,hot_posts
from app import create_app
from backup_restore import snapshot

class TestRankings(unittest.TestCase):
    def test_rankings_cli_api_shared_and_read_only(self):
        with connect() as client:
            db=client[TEST_DB]
            seed_database(db,reset=True,confirmation=TEST_DB)
            before=snapshot(db)
            authors=top_authors(db)
            self.assertEqual([x["count"] for x in authors],sorted(
                [x["n"] for x in db.posts.aggregate([{"$group":{"_id":"$author_id","n":{"$sum":1}}}])],
                reverse=True)[:5])
            hot=hot_posts(db)
            self.assertEqual([x["likes"] for x in hot],sorted(
                [x["likes"] for x in db.posts.find({"likes":{"$gt":500}})],reverse=True)[:5])
            browser=create_app(db).test_client()
            self.assertEqual(len(browser.get("/api/stats/top-authors").json),5)
            self.assertEqual(browser.get("/api/stats/hot-posts").json[0]["likes"],hot[0]["likes"])
            self.assertEqual(browser.get("/api/stats/top-authors?limit=0").status_code,400)
            self.assertEqual(snapshot(db),before)

    def test_index_experiment_compares_ids(self):
        spec=importlib.util.spec_from_file_location("bench",ROOT/"08/code/benchmarks/run_indexes.py")
        bench=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench)
        with bench.disposable_mongo() as (client,_):
            result=bench.experiment(client[TEST_DB],2000,10)
            self.assertEqual(len(result["comparisons"]),4)
            self.assertTrue(all(r["same_result_ids"] for r in result["comparisons"]))
            self.assertEqual(len(result["text_weight_effect"]),2)
            self.assertEqual([r["radius_m"] for r in result["geo_radius"]],[1000,3000,5000,10000])
