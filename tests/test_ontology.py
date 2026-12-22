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
            "社会世界模型 SWM 本体",
            "本体库",
            "新建本体库",
            "本体网络图",
            "新建概念类",
            "新建关系",
            "新建数据属性",
            "新建个体",
            "搜索网络图节点",
            "公理编辑",
            "实体浏览器",
            "导入 OWL / RDF",
            "首页",
            "ontology.js",
            "ontology.css",
            "ontology-studio.css",
        ]:
            self.assertIn(text, response.text)
        # 顶部独立的「本体智能体」按钮由右下角统一智能体替代；底部折叠式浏览器改为左侧 Tab。
        for retired in ['data-action="open-agent"', "studio-agent-btn", 'data-action="toggle-browser"', 'id="browser-body"']:
            self.assertNotIn(retired, response.text)
        self.assertIn('data-side-tab="libraries"', response.text)
        self.assertIn('data-side-tab="entities"', response.text)
        # 红框内的 Hero / OWL 挂载面板已移除，面包屑由首页直达 SWM 本体。
        for removed in ["onto-hero", "OWL 已挂载", "公理与校验", "SWM · ONTOLOGY STUDIO"]:
            self.assertNotIn(removed, response.text)
        crumbs = response.text.split('aria-label="面包屑"', 1)[1].split("</nav>", 1)[0]
        self.assertIn("首页", crumbs)
        self.assertIn("SWM 本体", crumbs)
        self.assertNotIn("平台与导航", crumbs)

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

    def test_builtin_reset(self) -> None:
        before = self.client.get(f"/api/ontology/{DEFAULT_ID}").json()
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

    def test_owlxml_detection_and_protege_style_import(self) -> None:
        """Protégé 默认导出的 OWL/XML（.owl）应被自动识别并完整映射。"""

        owlxml = """<?xml version="1.0"?>
        <Ontology xmlns="http://www.w3.org/2002/07/owl#"
             xml:base="https://example.org/pizzeria"
             xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
             xmlns:xsd="http://www.w3.org/2001/XMLSchema#"
             xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
             ontologyIRI="https://example.org/pizzeria">
            <Prefix name="" IRI="https://example.org/pizzeria#"/>
            <Prefix name="owl" IRI="http://www.w3.org/2002/07/owl#"/>
            <Prefix name="rdfs" IRI="http://www.w3.org/2000/01/rdf-schema#"/>
            <Prefix name="xsd" IRI="http://www.w3.org/2001/XMLSchema#"/>
            <Declaration><Class IRI="#Pizza"/></Declaration>
            <Declaration><Class IRI="#NamedPizza"/></Declaration>
            <Declaration><Class IRI="#MargheritaPizza"/></Declaration>
            <Declaration><Class IRI="#PizzaBase"/></Declaration>
            <Declaration><Class IRI="#Topping"/></Declaration>
            <Declaration><Class IRI="#CheeseTopping"/></Declaration>
            <Declaration><Class IRI="#MozzarellaTopping"/></Declaration>
            <Declaration><ObjectProperty IRI="#hasIngredient"/></Declaration>
            <Declaration><ObjectProperty IRI="#hasTopping"/></Declaration>
            <Declaration><ObjectProperty IRI="#hasBase"/></Declaration>
            <Declaration><ObjectProperty IRI="#isToppingOf"/></Declaration>
            <Declaration><DatatypeProperty IRI="#price"/></Declaration>
            <Declaration><NamedIndividual IRI="#margherita1"/></Declaration>
            <Declaration><NamedIndividual IRI="#mozzarella1"/></Declaration>
            <AnnotationAssertion>
                <AnnotationProperty abbreviatedIRI="rdfs:label"/>
                <IRI>#Pizza</IRI>
                <Literal xml:lang="en">Pizza</Literal>
            </AnnotationAssertion>
            <AnnotationAssertion>
                <AnnotationProperty abbreviatedIRI="rdfs:label"/>
                <AbbreviatedIRI>:MargheritaPizza</AbbreviatedIRI>
                <Literal xml:lang="zh">玛格丽特披萨</Literal>
            </AnnotationAssertion>
            <SubClassOf><Class IRI="#NamedPizza"/><Class IRI="#Pizza"/></SubClassOf>
            <SubClassOf><Class IRI="#MargheritaPizza"/><Class IRI="#NamedPizza"/></SubClassOf>
            <SubClassOf><Class IRI="#CheeseTopping"/><Class IRI="#Topping"/></SubClassOf>
            <SubClassOf><Class IRI="#MozzarellaTopping"/><Class IRI="#CheeseTopping"/></SubClassOf>
            <SubClassOf>
                <Class IRI="#MargheritaPizza"/>
                <ObjectSomeValuesFrom>
                    <ObjectProperty IRI="#hasTopping"/>
                    <Class IRI="#MozzarellaTopping"/>
                </ObjectSomeValuesFrom>
            </SubClassOf>
            <SubClassOf>
                <Class IRI="#MargheritaPizza"/>
                <ObjectMinCardinality cardinality="1">
                    <ObjectProperty IRI="#hasBase"/>
                    <Class IRI="#PizzaBase"/>
                </ObjectMinCardinality>
            </SubClassOf>
            <SubClassOf>
                <Class IRI="#MargheritaPizza"/>
                <ObjectExactCardinality cardinality="2">
                    <ObjectProperty IRI="#hasTopping"/>
                    <Class IRI="#Topping"/>
                </ObjectExactCardinality>
            </SubClassOf>
            <SubClassOf>
                <Class IRI="#MargheritaPizza"/>
                <DataSomeValuesFrom>
                    <DatatypeProperty IRI="#price"/>
                    <Datatype IRI="xsd:decimal"/>
                </DataSomeValuesFrom>
            </SubClassOf>
            <EquivalentClasses>
                <Class IRI="#MargheritaPizza"/>
                <ObjectIntersectionOf>
                    <Class IRI="#NamedPizza"/>
                    <ObjectSomeValuesFrom>
                        <ObjectProperty IRI="#hasTopping"/>
                        <Class IRI="#CheeseTopping"/>
                    </ObjectSomeValuesFrom>
                </ObjectIntersectionOf>
            </EquivalentClasses>
            <DisjointClasses><Class IRI="#Pizza"/><Class IRI="#Topping"/></DisjointClasses>
            <SubObjectPropertyOf><ObjectProperty IRI="#hasTopping"/><ObjectProperty IRI="#hasIngredient"/></SubObjectPropertyOf>
            <InverseObjectProperties><ObjectProperty IRI="#hasTopping"/><ObjectProperty IRI="#isToppingOf"/></InverseObjectProperties>
            <TransitiveObjectProperty><ObjectProperty IRI="#hasIngredient"/></TransitiveObjectProperty>
            <ObjectPropertyDomain><ObjectProperty IRI="#hasTopping"/><Class IRI="#Pizza"/></ObjectPropertyDomain>
            <ObjectPropertyRange><ObjectProperty IRI="#hasTopping"/><Class IRI="#Topping"/></ObjectPropertyRange>
            <DataPropertyDomain><DatatypeProperty IRI="#price"/><Class IRI="#Pizza"/></DataPropertyDomain>
            <DataPropertyRange><DatatypeProperty IRI="#price"/><Datatype IRI="xsd:decimal"/></DataPropertyRange>
            <FunctionalDataProperty><DatatypeProperty IRI="#price"/></FunctionalDataProperty>
            <ClassAssertion><Class IRI="#MargheritaPizza"/><NamedIndividual IRI="#margherita1"/></ClassAssertion>
            <ClassAssertion><Class IRI="#MozzarellaTopping"/><NamedIndividual IRI="#mozzarella1"/></ClassAssertion>
            <ObjectPropertyAssertion>
                <ObjectProperty IRI="#hasTopping"/>
                <NamedIndividual IRI="#margherita1"/>
                <NamedIndividual IRI="#mozzarella1"/>
            </ObjectPropertyAssertion>
            <DataPropertyAssertion>
                <DatatypeProperty IRI="#price"/>
                <NamedIndividual IRI="#margherita1"/>
                <Literal datatypeIRI="xsd:decimal">9.50</Literal>
            </DataPropertyAssertion>
        </Ontology>"""

        self.assertTrue(owl.is_owlxml(owlxml))
        response = self.client.post("/api/ontology/import", json={"content": owlxml, "filename": "pizzeria.owl"})
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        stats = payload["stats"]
        self.assertEqual(stats["classes"], 7)
        self.assertEqual(stats["object_properties"], 4)
        self.assertEqual(stats["data_properties"], 1)
        self.assertEqual(stats["individuals"], 2)
        self.assertEqual(stats["restrictions"], 5)
        self.assertEqual(payload["ontology"]["meta"]["iri"], "https://example.org/pizzeria")

        classes = {item["id"]: item for item in payload["ontology"]["classes"]}
        self.assertEqual(classes["MargheritaPizza"]["label"], "玛格丽特披萨")
        self.assertEqual(classes["Pizza"]["label"], "Pizza")
        self.assertEqual(classes["MargheritaPizza"]["parents"], ["NamedPizza"])
        self.assertIn("NamedPizza", classes["MargheritaPizza"]["equivalents"])
        self.assertEqual(classes["Pizza"]["disjoints"], ["Topping"])
        restrictions = classes["MargheritaPizza"]["restrictions"]
        by_property = {}
        for restriction in restrictions:
            by_property.setdefault(restriction["on_property"], []).append(restriction)
        self.assertIn(
            {"on_property": "hasTopping", "kind": "some", "filler": "MozzarellaTopping", "cardinality": None},
            by_property["hasTopping"],
        )
        # 定义类（EquivalentClasses + ObjectIntersectionOf）中的限制也应被保留
        self.assertIn(
            {"on_property": "hasTopping", "kind": "some", "filler": "CheeseTopping", "cardinality": None},
            by_property["hasTopping"],
        )
        self.assertIn(
            {"on_property": "hasBase", "kind": "min", "filler": "PizzaBase", "cardinality": 1},
            by_property["hasBase"],
        )
        self.assertIn(
            {"on_property": "hasTopping", "kind": "exactly", "filler": "Topping", "cardinality": 2},
            by_property["hasTopping"],
        )
        self.assertIn(
            {"on_property": "price", "kind": "some", "filler": "xsd:decimal", "cardinality": None},
            by_property["price"],
        )

        properties = {item["id"]: item for item in payload["ontology"]["object_properties"]}
        self.assertEqual(properties["hasTopping"]["parents"], ["hasIngredient"])
        self.assertEqual(properties["hasTopping"]["inverse"], "isToppingOf")
        self.assertEqual(properties["hasTopping"]["domain"], ["Pizza"])
        self.assertEqual(properties["hasTopping"]["range"], ["Topping"])
        self.assertEqual(properties["isToppingOf"]["inverse"], "hasTopping")
        self.assertEqual(properties["hasIngredient"]["characteristics"], ["Transitive"])

        price = payload["ontology"]["data_properties"][0]
        self.assertEqual(price["id"], "price")
        self.assertTrue(price["functional"])
        self.assertEqual(price["domain"], ["Pizza"])
        self.assertEqual(price["range"], "xsd:decimal")

        individuals = {item["id"]: item for item in payload["ontology"]["individuals"]}
        self.assertEqual(individuals["margherita1"]["types"], ["MargheritaPizza"])
        assertions = {item["property"]: item for item in individuals["margherita1"]["assertions"]}
        self.assertEqual(assertions["price"]["value"], "9.50")
        self.assertEqual(assertions["price"]["datatype"], "xsd:decimal")
        self.assertEqual(assertions["hasTopping"]["value"], "mozzarella1")
        self.assertEqual(assertions["hasTopping"]["value_type"], "iri")
        # xsd:decimal 是数据类型，不应被误识别为概念类
        self.assertNotIn("decimal", classes)
        self.assertFalse(any("xsd:decimal" in item for item in classes["MargheritaPizza"]["parents"]))

        # 即使显式选择了 RDF/XML，内容实际是 OWL/XML 时也应按内容正确解析
        forced = self.client.post(
            "/api/ontology/import",
            json={"content": owlxml, "filename": "pizzeria.owl", "format": "rdfxml"},
        )
        self.assertEqual(forced.status_code, 200, forced.text)
        self.assertEqual(forced.json()["stats"]["classes"], 7)

    def test_import_without_recognized_entities_is_rejected(self) -> None:
        """空壳或无法识别的文件不能静默落库成空本体。"""

        before = len(self.client.get("/api/ontology/list").json()["items"])
        rdfxml = """<?xml version="1.0"?>
        <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
                 xmlns:owl="http://www.w3.org/2002/07/owl#">
          <owl:Ontology rdf:about="https://example.org/empty"/>
        </rdf:RDF>"""
        response = self.client.post("/api/ontology/import", json={"content": rdfxml, "filename": "empty.owl"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("未能从文件中识别出任何本体实体", response.json()["detail"])
        after = len(self.client.get("/api/ontology/list").json()["items"])
        self.assertEqual(after, before)

    def test_authoring_axiom_and_property_roundtrip(self) -> None:
        created = self.client.post(
            "/api/ontology/create",
            json={"name": "建模往返测试", "prefix": "authoring", "template": "blank"},
        )
        self.assertEqual(created.status_code, 200)
        ontology_id = created.json()["id"]
        try:
            model = created.json()["ontology"]
            model["classes"] = [
                {"id": "Person", "label": "人员", "parents": []},
                {"id": "Employee", "label": "雇员", "parents": ["Person"]},
            ]
            model["object_properties"] = [
                {
                    "id": "employs",
                    "label": "雇佣",
                    "domain": ["Person"],
                    "range": ["Employee"],
                    "characteristics": [],
                }
            ]
            model["data_properties"] = [
                {
                    "id": "age",
                    "label": "年龄",
                    "domain": ["Person"],
                    "range": "xsd:integer",
                    "functional": True,
                }
            ]
            model["individuals"] = [
                {"id": "ZhangSan", "label": "张三", "types": ["Employee"], "assertions": []}
            ]
            model["axioms"] = [
                {
                    "id": "axiom-authoring-1",
                    "type": "DisjointClasses",
                    "subject": "Person",
                    "object": "Employee",
                    "predicate": "",
                    "note": "人员与雇员互不相交",
                }
            ]
            saved = self.client.put(f"/api/ontology/{ontology_id}", json={"ontology": model})
            self.assertEqual(saved.status_code, 200, saved.text)
            payload = saved.json()
            self.assertEqual(payload["warnings"], [])
            self.assertEqual(payload["stats"]["object_properties"], 1)
            self.assertEqual(payload["stats"]["data_properties"], 1)
            self.assertEqual(payload["stats"]["individuals"], 1)
            self.assertEqual(payload["stats"]["custom_axioms"], 1)
            relation = payload["ontology"]["object_properties"][0]
            self.assertEqual((relation["domain"], relation["range"]), (["Person"], ["Employee"]))
            attribute = payload["ontology"]["data_properties"][0]
            self.assertTrue(attribute["functional"])
            self.assertEqual(attribute["range"], "xsd:integer")
            self.assertEqual(payload["ontology"]["individuals"][0]["types"], ["Employee"])
            self.assertTrue(any(item["type"] == "DisjointClasses" and item["custom"] for item in payload["axioms"]))

            # 直接维护的公理可改主语、宾语、备注；保存后重新读取并出现在 OWL 导出中。
            editable = payload["ontology"]
            editable["axioms"][0].update({"subject": "Employee", "object": "Person", "note": "编辑后的公理说明"})
            edited = self.client.put(f"/api/ontology/{ontology_id}", json={"ontology": editable})
            self.assertEqual(edited.status_code, 200)
            stored = edited.json()["ontology"]["axioms"][0]
            self.assertEqual((stored["subject"], stored["object"]), ("Employee", "Person"))
            self.assertEqual(stored["note"], "编辑后的公理说明")
            exported = self.client.get(f"/api/ontology/{ontology_id}/export", params={"format": "turtle"})
            self.assertEqual(exported.status_code, 200)
            self.assertIn("<http://www.w3.org/2002/07/owl#disjointWith>", exported.text)
            self.assertIn(":Employee <http://www.w3.org/2002/07/owl#disjointWith> :Person", exported.text)
        finally:
            self.client.delete(f"/api/ontology/{ontology_id}")

    def test_individual_assertions_roundtrip_without_duplicate_axioms(self) -> None:
        created = self.client.post(
            "/api/ontology/create",
            json={"name": "个体断言往返测试", "prefix": "assertionrt", "template": "blank"},
        )
        self.assertEqual(created.status_code, 200)
        ontology_id = created.json()["id"]
        imported_ids: list[str] = []
        try:
            model = created.json()["ontology"]
            model["classes"] = [
                {"id": "Pizza", "label": "披萨", "parents": []},
                {"id": "Topping", "label": "顶料", "parents": []},
            ]
            model["object_properties"] = [
                {
                    "id": "hasTopping",
                    "label": "含顶料",
                    "domain": ["Pizza"],
                    "range": ["Topping"],
                    "inverse": "isToppingOf",
                    "characteristics": [],
                },
                {
                    "id": "isToppingOf",
                    "label": "是……的顶料",
                    "domain": ["Topping"],
                    "range": ["Pizza"],
                    "inverse": "hasTopping",
                    "characteristics": [],
                },
            ]
            model["data_properties"] = [
                {
                    "id": "hasName",
                    "label": "名称",
                    "domain": ["Pizza"],
                    "range": "xsd:string",
                    "functional": True,
                }
            ]
            model["individuals"] = [
                {
                    "id": "demoPizza",
                    "label": "示例披萨",
                    "types": ["Pizza"],
                    "assertions": [
                        {
                            "property": "hasTopping",
                            "value": "demoCheese",
                            "value_type": "iri",
                            "datatype": "",
                            "lang": "",
                        },
                        {
                            "property": "hasName",
                            "value": "示例名称",
                            "value_type": "literal",
                            "datatype": "xsd:string",
                            "lang": "",
                        },
                    ],
                },
                {
                    "id": "demoCheese",
                    "label": "示例奶酪顶料",
                    "types": ["Topping"],
                    "assertions": [
                        {
                            "property": "isToppingOf",
                            "value": "demoPizza",
                            "value_type": "iri",
                            "datatype": "",
                            "lang": "",
                        }
                    ],
                },
            ]
            saved = self.client.put(f"/api/ontology/{ontology_id}", json={"ontology": model})
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["stats"]["custom_axioms"], 0)

            for fmt in ("rdfxml", "turtle"):
                exported = self.client.get(f"/api/ontology/{ontology_id}/export", params={"format": fmt})
                self.assertEqual(exported.status_code, 200, exported.text)
                imported = self.client.post(
                    "/api/ontology/import",
                    json={"content": exported.text, "filename": f"assertionrt.{fmt}", "format": fmt},
                )
                self.assertEqual(imported.status_code, 200, imported.text)
                payload = imported.json()
                imported_ids.append(payload["id"])
                # 对象 / 字面量断言只保存在 individuals[].assertions，不能在重导入时
                # 又被复制成自定义公理，否则统计和界面会出现重复公理。
                self.assertEqual(payload["stats"]["custom_axioms"], 0, fmt)
                back = {item["id"]: item for item in payload["ontology"]["individuals"]}
                self.assertEqual(set(back), {"demoPizza", "demoCheese"})
                self.assertEqual(back["demoPizza"]["types"], ["Pizza"])
                self.assertEqual(back["demoCheese"]["types"], ["Topping"])
                object_assertions = [a for a in back["demoPizza"]["assertions"] if a["value_type"] == "iri"]
                literal_assertions = [a for a in back["demoPizza"]["assertions"] if a["value_type"] == "literal"]
                self.assertEqual(
                    [(a["property"], a["value"]) for a in object_assertions],
                    [("hasTopping", "demoCheese")],
                )
                self.assertEqual(
                    [(a["property"], a["value"], a["datatype"]) for a in literal_assertions],
                    [("hasName", "示例名称", "xsd:string")],
                )
                self.assertEqual(
                    [(a["property"], a["value"]) for a in back["demoCheese"]["assertions"]],
                    [("isToppingOf", "demoPizza")],
                )
        finally:
            for target in [ontology_id, *imported_ids]:
                self.client.delete(f"/api/ontology/{target}")

    def test_zz_builtin_can_be_deleted_without_reseed(self) -> None:
        from app import db
        from app.services import ontology as ontology_service

        with db.get_conn() as conn:
            snapshot = dict(conn.execute("SELECT * FROM ontologies WHERE id = ?", (DEFAULT_ID,)).fetchone())
        try:
            deleted = self.client.delete(f"/api/ontology/{DEFAULT_ID}")
            self.assertEqual(deleted.status_code, 200, deleted.text)
            self.assertEqual(self.client.get(f"/api/ontology/{DEFAULT_ID}").status_code, 404)
            listing = self.client.get("/api/ontology/list").json()
            self.assertNotIn(DEFAULT_ID, [item["id"] for item in listing["items"]])
            self.assertEqual(db.get_settings().get(ontology_service.SEED_DELETED_SETTING_KEY), "1")

            # 模拟服务重启：清空进程缓存后也不能把用户删除的内置库重新种回来。
            ontology_service._SEEDED_SIGNATURE = None
            listing_after_restart = self.client.get("/api/ontology/list").json()
            self.assertNotIn(DEFAULT_ID, [item["id"] for item in listing_after_restart["items"]])
            self.assertEqual(self.client.get(f"/api/ontology/{DEFAULT_ID}").status_code, 404)
        finally:
            db.set_settings({ontology_service.SEED_DELETED_SETTING_KEY: ""})
            ontology_service._SEEDED_SIGNATURE = None
            with db.get_conn() as conn:
                exists = conn.execute("SELECT 1 FROM ontologies WHERE id = ?", (DEFAULT_ID,)).fetchone()
                if not exists:
                    conn.execute(
                        """
                        INSERT INTO ontologies (id, name, iri, prefix, description, payload_json, builtin, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            snapshot["id"],
                            snapshot["name"],
                            snapshot["iri"],
                            snapshot["prefix"],
                            snapshot["description"],
                            snapshot["payload_json"],
                            snapshot["builtin"],
                            snapshot["updated_at"],
                        ),
                    )
            self.assertEqual(self.client.get(f"/api/ontology/{DEFAULT_ID}").status_code, 200)


if __name__ == "__main__":
    unittest.main()
