"""SWM 本体工作台测试：默认模型、CRUD、OWL 导入导出与解析。"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest

_TEST_DIR = tempfile.mkdtemp(prefix="swm-ontology-test-")
os.environ.setdefault("SWM_DB_PATH", os.path.join(_TEST_DIR, "swm-ontology-test.db"))
os.environ.setdefault("SWM_DEBUG", "0")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import owl  # noqa: E402

DEFAULT_ID = "swm-social-world"


class OntologyApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_context.__exit__(None, None, None)
        shutil.rmtree(_TEST_DIR, ignore_errors=True)

    def test_page_renders_workbench(self) -> None:
        response = self.client.get("/module/swm-ontology")
        self.assertEqual(response.status_code, 200)
        for text in [
            "社会世界模型本体",
            "语义网络",
            "实体浏览器",
            "公理与校验",
            "导入 OWL",
            "OWL 已挂载",
            "/ontology/swm-social-world.owl",
            "ontology.js",
            "ontology.css",
        ]:
            self.assertIn(text, response.text)

    def test_default_ontology(self) -> None:
        listing = self.client.get("/api/ontology/list")
        self.assertEqual(listing.status_code, 200)
        items = listing.json()["items"]
        default_item = next(item for item in items if item["id"] == DEFAULT_ID)
        self.assertTrue(default_item["builtin"])

        detail = self.client.get(f"/api/ontology/{DEFAULT_ID}")
        self.assertEqual(detail.status_code, 200)
        payload = detail.json()
        self.assertTrue(payload["builtin"])
        self.assertEqual(payload["warnings"], [])
        stats = payload["stats"]
        # 词表前五层 201 + 表1 门类/大类 117 + 表2 市场监管 138 + 表3 层级 14 + 表4 区域层级 4
        self.assertGreaterEqual(stats["classes"], 400)
        self.assertGreaterEqual(stats["object_properties"], 10)
        self.assertGreaterEqual(stats["data_properties"], 5)
        self.assertGreaterEqual(stats["individuals"], 30)
        self.assertGreater(stats["axioms"], 500)

        labels = {item["label"] for item in payload["ontology"]["classes"]}
        for label in ("社会世界模型", "社会底图", "任务范式", "信息表达", "行业", "领域", "层级", "区域"):
            self.assertIn(label, labels)
        self.assertTrue(any(item["id"].startswith("swmRegion_") for item in payload["ontology"]["individuals"]))
        self.assertTrue(any(axiom["statement"].startswith(":swmC1_1 SubClassOf") for axiom in payload["axioms"]))

        annotations = payload["ontology"]["meta"]["annotations"]
        self.assertGreaterEqual(len(annotations), 2)
        self.assertTrue(
            any(item["property"] == "dcterms:identifier" and item["value"].startswith("swm-excel-") for item in annotations)
        )

    def test_create_save_analyze_delete(self) -> None:
        created = self.client.post(
            "/api/ontology/create",
            json={"name": "测试本体", "prefix": "testonto", "template": "blank"},
        )
        self.assertEqual(created.status_code, 200)
        ontology_id = created.json()["id"]
        self.assertEqual(created.json()["stats"]["classes"], 0)

        model = created.json()["ontology"]
        model["classes"].append(
            {
                "id": "Person",
                "label": "人",
                "comment": "测试类",
                "parents": [],
                "equivalents": [],
                "disjoints": [],
                "restrictions": [],
                "annotations": [],
            }
        )
        model["object_properties"].append(
            {
                "id": "knows",
                "label": "认识",
                "comment": "",
                "parents": [],
                "domain": ["Person"],
                "range": ["Person"],
                "inverse": "",
                "characteristics": ["Symmetric"],
                "annotations": [],
            }
        )
        saved = self.client.put(f"/api/ontology/{ontology_id}", json={"ontology": model})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["stats"]["classes"], 1)
        self.assertEqual(saved.json()["warnings"], [])

        analyzed = self.client.post("/api/ontology/analyze", json={"ontology": saved.json()["ontology"]})
        self.assertEqual(analyzed.status_code, 200)
        self.assertTrue(analyzed.json()["valid"])
        self.assertGreaterEqual(analyzed.json()["stats"]["axioms"], 3)

        deleted = self.client.delete(f"/api/ontology/{ontology_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/api/ontology/{ontology_id}").status_code, 404)

    def test_builtin_protection_and_reset(self) -> None:
        before = self.client.get(f"/api/ontology/{DEFAULT_ID}").json()
        self.assertEqual(self.client.delete(f"/api/ontology/{DEFAULT_ID}").status_code, 400)
        reset = self.client.post(f"/api/ontology/{DEFAULT_ID}/reset")
        self.assertEqual(reset.status_code, 200)
        self.assertEqual(reset.json()["stats"]["classes"], before["stats"]["classes"])
        self.assertEqual(reset.json()["ontology"]["meta"]["annotations"], before["ontology"]["meta"]["annotations"])

    def test_mounted_owl_artifacts(self) -> None:
        detail = self.client.get(f"/api/ontology/{DEFAULT_ID}").json()
        expected_classes = detail["stats"]["classes"]

        owl_response = self.client.get("/ontology/swm-social-world.owl")
        self.assertEqual(owl_response.status_code, 200)
        self.assertIn("application/rdf+xml", owl_response.headers["content-type"])
        self.assertIn("<owl:Class", owl_response.text)
        triples = owl.parse_rdfxml(owl_response.text)
        classes = {
            triple[0].rsplit("#", 1)[-1]
            for triple in triples
            if triple[1] == "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
            and triple[2] == owl.OWL_CLASS
        }
        self.assertEqual(len(classes), expected_classes)

        ttl_response = self.client.get("/ontology/swm-social-world.ttl")
        self.assertEqual(ttl_response.status_code, 200)
        self.assertIn("text/turtle", ttl_response.headers["content-type"])
        self.assertIn("@prefix", ttl_response.text)

        vocabulary = self.client.get("/ontology/swm-vocabulary.owl")
        self.assertEqual(vocabulary.status_code, 200)
        self.assertIn("application/rdf+xml", vocabulary.headers["content-type"])
        self.assertGreater(len(vocabulary.text), 1_000_000)
        self.assertIn("swmV1", vocabulary.text)

    def test_generated_artifacts(self) -> None:
        from app.services import ontology_artifacts

        model = ontology_artifacts.default_model()
        self.assertIsNotNone(model)
        assert model is not None
        self.assertGreater(len(model["classes"]), 400)
        self.assertTrue(ontology_artifacts.signature(model).startswith("swm-excel-"))

        context = ontology_artifacts.page_context()
        self.assertTrue(context["available"])
        keys = {item["key"] for item in context["files"]}
        for key in ("core-owl", "core-ttl", "core-json", "vocab-owl", "vocab-ttl"):
            self.assertIn(key, keys)
        self.assertGreaterEqual(context["core"]["classes"], 400)
        self.assertGreaterEqual(context["vocabulary"]["classes"], 10_000)

    def test_export_formats_and_roundtrip(self) -> None:
        detail = self.client.get(f"/api/ontology/{DEFAULT_ID}").json()
        expected = detail["stats"]

        for fmt, media, marker in (
            ("rdfxml", "application/rdf+xml", "<owl:Class"),
            ("turtle", "text/turtle", "@prefix"),
            ("json", "application/json", '"classes"'),
        ):
            with self.subTest(fmt=fmt):
                response = self.client.get(f"/api/ontology/{DEFAULT_ID}/export", params={"format": fmt})
                self.assertEqual(response.status_code, 200)
                self.assertIn(media, response.headers["content-type"])
                self.assertIn(marker, response.text)
                self.assertIn("attachment", response.headers["content-disposition"])

        xml = self.client.get(f"/api/ontology/{DEFAULT_ID}/export", params={"format": "rdfxml"}).text
        imported = self.client.post("/api/ontology/import", json={"content": xml, "filename": "swm.owl"})
        self.assertEqual(imported.status_code, 200)
        stats = imported.json()["stats"]
        self.assertEqual(stats["classes"], expected["classes"])
        self.assertEqual(stats["object_properties"], expected["object_properties"])
        self.assertEqual(stats["data_properties"], expected["data_properties"])
        self.assertEqual(stats["individuals"], expected["individuals"])

        turtle = self.client.get(f"/api/ontology/{DEFAULT_ID}/export", params={"format": "turtle"}).text
        imported_ttl = self.client.post("/api/ontology/import", json={"content": turtle, "filename": "swm.ttl"})
        self.assertEqual(imported_ttl.status_code, 200)
        self.assertEqual(imported_ttl.json()["stats"]["classes"], expected["classes"])

    def test_import_turtle_fixture(self) -> None:
        turtle = """
        @prefix : <https://example.org/demo#> .
        @prefix owl: <http://www.w3.org/2002/07/owl#> .
        @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
        @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

        <https://example.org/demo> a owl:Ontology ; rdfs:label "演示导入本体" .
        :Agent a owl:Class ; rdfs:label "行动者" .
        :Person a owl:Class ; rdfs:label "人" ; rdfs:subClassOf :Agent .
        :knows a owl:ObjectProperty ; rdfs:label "认识" ; rdfs:domain :Person ; rdfs:range :Person .
        :name a owl:DatatypeProperty ; rdfs:label "姓名" ; rdfs:domain :Person ; rdfs:range xsd:string .
        :Alice a owl:NamedIndividual, :Person ; rdfs:label "Alice" ; :name "Alice" .
        """
        response = self.client.post("/api/ontology/import", json={"content": turtle, "filename": "demo.ttl"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["stats"]["classes"], 2)
        self.assertEqual(payload["stats"]["object_properties"], 1)
        self.assertEqual(payload["stats"]["data_properties"], 1)
        self.assertEqual(payload["stats"]["individuals"], 1)
        self.assertEqual(payload["ontology"]["meta"]["name"], "演示导入本体")
        self.assertEqual(payload["warnings"], [])

    def test_import_turtle_with_datatype_restrictions(self) -> None:
        turtle = """
        @prefix : <https://example.org/police#> .
        @prefix owl: <http://www.w3.org/2002/07/owl#> .
        @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
        @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

        <https://example.org/police> a owl:Ontology ; rdfs:label "案件本体" .
        :Case a owl:Class ;
            rdfs:subClassOf [ a owl:Restriction ; owl:onProperty :amount ;
                owl:cardinality "1"^^xsd:nonNegativeInteger ] ;
            rdfs:subClassOf [ a owl:Restriction ; owl:onProperty :hasPerson ;
                owl:maxQualifiedCardinality "1"^^xsd:nonNegativeInteger ;
                owl:onClass :Person ] .
        :Person a owl:Class .
        :amount a owl:DatatypeProperty ; rdfs:domain :Case ; rdfs:range xsd:decimal .
        :hasPerson a owl:ObjectProperty ; rdfs:domain :Case ; rdfs:range :Person .
        """
        response = self.client.post("/api/ontology/import", json={"content": turtle, "filename": "police.ttl"})
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["stats"]["classes"], 2)
        self.assertEqual(payload["stats"]["object_properties"], 1)
        self.assertEqual(payload["stats"]["data_properties"], 1)
        self.assertEqual([item["id"] for item in payload["ontology"]["object_properties"]], ["hasPerson"])
        self.assertEqual([item["id"] for item in payload["ontology"]["data_properties"]], ["amount"])
        case = next(item for item in payload["ontology"]["classes"] if item["id"] == "Case")
        restrictions = {item["on_property"]: item for item in case["restrictions"]}
        self.assertEqual(restrictions["amount"]["kind"], "exactly")
        self.assertEqual(restrictions["amount"]["cardinality"], 1)
        self.assertEqual(restrictions["hasPerson"]["kind"], "max")
        self.assertEqual(restrictions["hasPerson"]["cardinality"], 1)
        self.assertEqual(restrictions["hasPerson"]["filler"], "Person")

    def test_invalid_payload_rejected(self) -> None:
        bad = self.client.put(
            f"/api/ontology/{DEFAULT_ID}",
            json={"ontology": {"meta": {}, "classes": [{"id": "bad id!"}]}},
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn("标识不合法", bad.json()["detail"])

        empty_import = self.client.post("/api/ontology/import", json={"content": "   "})
        self.assertEqual(empty_import.status_code, 400)

    def test_rdfxml_restriction_and_characteristics(self) -> None:
        xml = """<?xml version="1.0"?>
        <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
                 xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
                 xmlns:owl="http://www.w3.org/2002/07/owl#">
          <owl:Ontology rdf:about="https://example.org/r"/>
          <owl:Class rdf:about="https://example.org/r#Person">
            <rdfs:label xml:lang="zh">人</rdfs:label>
            <rdfs:subClassOf>
              <owl:Restriction>
                <owl:onProperty rdf:resource="https://example.org/r#hasPart"/>
                <owl:someValuesFrom rdf:resource="https://example.org/r#Body"/>
              </owl:Restriction>
            </rdfs:subClassOf>
          </owl:Class>
          <owl:Class rdf:about="https://example.org/r#Body"/>
          <owl:ObjectProperty rdf:about="https://example.org/r#hasPart">
            <rdf:type rdf:resource="http://www.w3.org/2002/07/owl#TransitiveProperty"/>
            <rdfs:domain rdf:resource="https://example.org/r#Person"/>
            <rdfs:range rdf:resource="https://example.org/r#Body"/>
          </owl:ObjectProperty>
        </rdf:RDF>"""
        triples = owl.parse_rdfxml(xml)
        model, warnings = owl.model_from_triples(triples, name_hint="r", prefix_hint="r")
        self.assertEqual(warnings, [])
        person = next(item for item in model["classes"] if item["id"] == "Person")
        self.assertEqual(person["restrictions"][0]["on_property"], "hasPart")
        self.assertEqual(person["restrictions"][0]["filler"], "Body")
        prop = model["object_properties"][0]
        self.assertEqual(prop["characteristics"], ["Transitive"])


if __name__ == "__main__":
    unittest.main()
