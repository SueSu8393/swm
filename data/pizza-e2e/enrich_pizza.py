"""Build the reviewed, completed pizza model from the Skill-delivered v1 text.

The starting point is the real doc-review-loop delivery (Chinese labels and
definitions). This script then supplements what the Skill did not cover:
metadata, typo-corrected identifiers, a common ingredient superclass, sound
subproperty domains/ranges, data properties, illustrative individuals and
additional restrictions/disjointness. It only writes local staging JSON.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1]))

from app.services import ontology as ontology_service
from app.services import ontology_review, owl

sys.stdout.reconfigure(encoding="utf-8")
model = json.loads((ROOT / "delivered-v1-model.json").read_text(encoding="utf-8"))
model = copy.deepcopy(model)

# ---------------------------------------------------------------------------
# 1. Metadata
# ---------------------------------------------------------------------------
model["meta"].update(
    {
        "name": "Pizza 披萨本体",
        "iri": "https://ontology.kingsware.cn/pizza",
        "prefix": "pizza",
        "description": (
            "披萨领域的示例本体：以披萨、披萨饼底、披萨顶料及其细分类组成分类层次，"
            "并补充了对象属性、数据属性、命名个体样例、属性限制与不相交公理。"
            "用于验证 SWM 本体工作台的建模、保存、导出与 Skill 审阅闭环。"
        ),
        "version": "1.1.0",
    }
)

# ---------------------------------------------------------------------------
# 2. Correct misspelled identifiers everywhere (ids + references)
# ---------------------------------------------------------------------------
RENAMES = {
    "PIzzaTopping": "PizzaTopping",
    "PapperTopping": "PepperTopping",
    "ParmezanTopping": "ParmesanTopping",
}


def rename_ref(value: str) -> str:
    return RENAMES.get(value, value)


for cls in model["classes"]:
    cls["id"] = rename_ref(cls["id"])
    cls["parents"] = [rename_ref(v) for v in cls["parents"]]
    cls["equivalents"] = [rename_ref(v) for v in cls["equivalents"]]
    cls["disjoints"] = [rename_ref(v) for v in cls["disjoints"]]
    for restriction in cls["restrictions"]:
        restriction["on_property"] = rename_ref(restriction["on_property"])
        restriction["filler"] = rename_ref(restriction["filler"])
for prop in model["object_properties"]:
    prop["domain"] = [rename_ref(v) for v in prop["domain"]]
    prop["range"] = [rename_ref(v) for v in prop["range"]]
    prop["parents"] = [rename_ref(v) for v in prop["parents"]]
    prop["inverse"] = rename_ref(prop["inverse"])
for prop in model["data_properties"]:
    prop["domain"] = [rename_ref(v) for v in prop["domain"]]
for ind in model["individuals"]:
    ind["types"] = [rename_ref(v) for v in ind["types"]]
    for assertion in ind.get("assertions", []):
        assertion["property"] = rename_ref(assertion["property"])

classes = {item["id"]: item for item in model["classes"]}

# ---------------------------------------------------------------------------
# 3. Concept classes: add the common ingredient superclass and refine wording
# ---------------------------------------------------------------------------
classes["Pizza"]["label"] = "披萨"
classes["Pizza"]["comment"] = (
    "本体的核心领域概念，指以饼底和顶料组成的餐品。它是具名披萨的上位概念，"
    "与披萨组成要素互斥；模型要求每个披萨恰有一个饼底并至少有一种顶料。"
)
classes["Pizza"]["parents"] = []
classes["Pizza"]["disjoints"] = ["PizzaComponent"]
classes["Pizza"]["restrictions"] = [
    {"on_property": "hasBase", "kind": "exactly", "filler": "PizzaBase", "cardinality": 1},
    {"on_property": "hasTopping", "kind": "some", "filler": "PizzaTopping", "cardinality": None},
]

classes["NamedPizza"]["label"] = "具名披萨"
classes["NamedPizza"]["comment"] = (
    "具有明确品种名称的披萨，是披萨的直接子类，也是美式辣味披萨、玛格丽特披萨、"
    "苏豪披萨等具体品种的上位概念。"
)

classes["PizzaComponent"] = {
    "id": "PizzaComponent",
    "label": "披萨组成要素",
    "comment": (
        "可组成披萨的实体总类，是披萨饼底与披萨顶料的共同父类；它使通用关系 "
        "hasIngredient 的值域同时覆盖饼底与顶料，并与披萨本身互斥。"
    ),
    "parents": [],
    "equivalents": [],
    "disjoints": ["Pizza"],
    "restrictions": [],
    "annotations": [],
}
classes["PizzaBase"]["parents"] = ["PizzaComponent"]
classes["PizzaBase"]["disjoints"] = ["PizzaTopping"]
classes["PizzaBase"]["label"] = "披萨饼底"
classes["PizzaBase"]["comment"] = (
    "披萨所用的饼底，属于披萨组成要素，是厚底饼底与薄脆饼底的直接父类。"
)
classes["ThinAndCrispyBase"]["comment"] = "一种薄而酥脆的披萨饼底，与厚底饼底并列，同属披萨饼底的直接子类。"
classes["DeepPanBase"]["comment"] = "一种厚实、松软的披萨饼底，与薄脆饼底并列，同属披萨饼底的直接子类。"

classes["PizzaTopping"]["label"] = "披萨顶料"
classes["PizzaTopping"]["parents"] = ["PizzaComponent"]
classes["PizzaTopping"]["disjoints"] = ["PizzaBase"]
classes["PizzaTopping"]["comment"] = (
    "铺在披萨上的顶料（广义配料）的总类，属于披萨组成要素，与披萨饼底并列；"
    "下位概念包括奶酪、肉类、海鲜和蔬菜四类顶料。"
)
classes["MozzarellaTopping"]["label"] = "莫扎里拉奶酪配料"
classes["ParmesanTopping"]["label"] = "帕尔玛奶酪配料"
classes["ParmesanTopping"]["comment"] = "一种奶酪类披萨配料，属于奶酪配料的下位概念，指用帕尔玛奶酪制成的配料。"
classes["MeatTopping"]["comment"] = (
    "披萨顶料中肉类配料的上位概念，下位概念包括火腿、意式辣香肠、萨拉米香肠和香辣牛肉等肉类配料。"
)
classes["PepperTopping"]["label"] = "椒类配料"
classes["PepperTopping"]["comment"] = (
    "蔬菜类披萨配料中椒类配料的上位概念，下位概念包括青椒、红椒和墨西哥辣椒配料。"
)

# Pairwise disjointness between the four main topping families.
families = ["CheeseTopping", "MeatTopping", "SeafoodTopping", "VegetableTopping"]
for member in families:
    classes[member]["disjoints"] = sorted(other for other in families if other != member)

# Filled-in named pizza descriptions + restrictions. The first group is from
# the original Protégé file; missing base/pepperoni clauses are supplemented.
classes["MargheritaPizza"]["comment"] = (
    "具名披萨的一种经典品种，模型要求其使用披萨饼底，并至少包含莫扎里拉奶酪和番茄两种顶料。"
)
classes["MargheritaPizza"]["restrictions"] = [
    {"on_property": "hasBase", "kind": "some", "filler": "PizzaBase", "cardinality": None},
    {"on_property": "hasTopping", "kind": "some", "filler": "MozzarellaTopping", "cardinality": None},
    {"on_property": "hasTopping", "kind": "some", "filler": "TomatoTopping", "cardinality": None},
]
classes["AmericanHotPizza"]["comment"] = (
    "具名披萨中的辣味品种，模型要求其使用披萨饼底，并至少包含墨西哥辣椒、莫扎里拉奶酪、"
    "意式辣香肠和番茄四种顶料；原文件缺少饼底与意式辣香肠约束，本次已补充。"
)
classes["AmericanHotPizza"]["restrictions"] = [
    {"on_property": "hasBase", "kind": "some", "filler": "PizzaBase", "cardinality": None},
    {"on_property": "hasTopping", "kind": "some", "filler": "JalapenoPepperTopping", "cardinality": None},
    {"on_property": "hasTopping", "kind": "some", "filler": "MozzarellaTopping", "cardinality": None},
    {"on_property": "hasTopping", "kind": "some", "filler": "PepperoniTopping", "cardinality": None},
    {"on_property": "hasTopping", "kind": "some", "filler": "TomatoTopping", "cardinality": None},
]
classes["SohoPizza"]["comment"] = (
    "具名披萨的一种特色品种，模型要求其使用披萨饼底，并至少包含莫扎里拉奶酪、橄榄和番茄三种顶料；"
    "原文件缺少饼底约束，本次已补充。"
)
classes["SohoPizza"]["restrictions"] = [
    {"on_property": "hasBase", "kind": "some", "filler": "PizzaBase", "cardinality": None},
    {"on_property": "hasTopping", "kind": "some", "filler": "MozzarellaTopping", "cardinality": None},
    {"on_property": "hasTopping", "kind": "some", "filler": "OliveTopping", "cardinality": None},
    {"on_property": "hasTopping", "kind": "some", "filler": "TomatoTopping", "cardinality": None},
]

model["classes"] = list(classes.values())

# ---------------------------------------------------------------------------
# 4. Object properties: repair the Skill's over-narrow ingredient range,
#    make inverse pairs sound, and add functional axioms for the single base.
# ---------------------------------------------------------------------------
props = {item["id"]: item for item in model["object_properties"]}
props["hasIngredient"].update(
    {
        "label": "含食材",
        "comment": (
            "披萨与其所用食材之间的通用关系，表示某披萨含有某个披萨组成要素（饼底或顶料）。"
            "它是 hasBase 与 hasTopping 的上位属性，逆属性为 isIngredientOf。"
        ),
        "domain": ["Pizza"],
        "range": ["PizzaComponent"],
        "inverse": "isIngredientOf",
        "parents": [],
    }
)
props["isIngredientOf"].update(
    {
        "label": "是……的食材",
        "comment": (
            "披萨组成要素与使用它的披萨之间的通用关系，表示某披萨饼底或顶料被某披萨使用。"
            "它是 isBaseOf 与 isToppingOf 的上位属性，逆属性为 hasIngredient。"
        ),
        "domain": ["PizzaComponent"],
        "range": ["Pizza"],
        "inverse": "hasIngredient",
        "parents": [],
    }
)
props["hasBase"].update(
    {
        "label": "使用饼底",
        "comment": (
            "披萨与其饼底之间的关系，表示某披萨使用某个披萨饼底；它是 hasIngredient 的子属性，"
            "逆属性为 isBaseOf。每个披萨在该模型中恰有一个饼底。"
        ),
        "domain": ["Pizza"],
        "range": ["PizzaBase"],
        "inverse": "isBaseOf",
        "parents": ["hasIngredient"],
        "characteristics": ["Functional"],
    }
)
props["isBaseOf"].update(
    {
        "label": "是……的饼底",
        "comment": (
            "披萨饼底与使用它的披萨之间的关系，表示某披萨饼底被某披萨使用；它是 isIngredientOf 的子属性，"
            "逆属性为 hasBase。"
        ),
        "domain": ["PizzaBase"],
        "range": ["Pizza"],
        "inverse": "hasBase",
        "parents": ["isIngredientOf"],
        "characteristics": ["InverseFunctional"],
    }
)
props["hasTopping"].update(
    {
        "label": "含顶料",
        "comment": (
            "披萨与其顶料之间的关系，表示某披萨使用某种披萨顶料作为配料；它是 hasIngredient 的子属性，"
            "逆属性为 isToppingOf。"
        ),
        "domain": ["Pizza"],
        "range": ["PizzaTopping"],
        "inverse": "isToppingOf",
        "parents": ["hasIngredient"],
    }
)
props["isToppingOf"].update(
    {
        "label": "是……的顶料",
        "comment": (
            "披萨顶料与使用它的披萨之间的关系，表示某披萨顶料被某披萨使用；它是 isIngredientOf 的子属性，"
            "逆属性为 hasTopping。"
        ),
        "domain": ["PizzaTopping"],
        "range": ["Pizza"],
        "inverse": "hasTopping",
        "parents": ["isIngredientOf"],
    }
)
model["object_properties"] = list(props.values())

# ---------------------------------------------------------------------------
# 5. Data properties (all five are functional on Pizza, with xsd value types)
# ---------------------------------------------------------------------------
model["data_properties"] = [
    {
        "id": "hasName", "label": "名称",
        "comment": "披萨在菜单或配方中展示的名称，取值为字符串。",
        "parents": [], "domain": ["Pizza"], "range": "xsd:string", "functional": True, "annotations": [],
    },
    {
        "id": "hasMenuPrice", "label": "菜单价格",
        "comment": "一份披萨的菜单标价，取值为十进制数值。本模型只记录数值，不绑定币种，也不预设任何具体价格。",
        "parents": [], "domain": ["Pizza"], "range": "xsd:decimal", "functional": True, "annotations": [],
    },
    {
        "id": "hasCalorieValue", "label": "热量值",
        "comment": "一份披萨所含能量的整数数值字段，约定单位为千卡。本模型只声明计量字段，不对具体披萨作营养事实断言。",
        "parents": [], "domain": ["Pizza"], "range": "xsd:integer", "functional": True, "annotations": [],
    },
    {
        "id": "isVegetarian", "label": "是否素食",
        "comment": "表示披萨配方是否符合素食要求的布尔值字段；true 表示建模者认定为素食，false 表示非素食。",
        "parents": [], "domain": ["Pizza"], "range": "xsd:boolean", "functional": True, "annotations": [],
    },
    {
        "id": "hasSpicinessLevel", "label": "辣度等级",
        "comment": "表示披萨辣度等级的整数建模字段，数值越大表示越辣，具体等级尺度由使用方约定。",
        "parents": [], "domain": ["Pizza"], "range": "xsd:integer", "functional": True, "annotations": [],
    },
]

# ---------------------------------------------------------------------------
# 6. Individuals: clearly labeled synthetic sample data, not real menu facts.
# ---------------------------------------------------------------------------


def obj(prop: str, target: str) -> dict[str, str]:
    return {"property": prop, "value": target, "value_type": "iri", "datatype": "", "lang": ""}


def lit(prop: str, value: str, datatype: str) -> dict[str, str]:
    return {"property": prop, "value": value, "value_type": "literal", "datatype": datatype, "lang": ""}


SAMPLE_NOTE = "演示与往返测试用的合成样例个体，不是真实门店数据；数值仅用于验证字面量与数据类型，不代表真实价格、热量或配方。"


def pizza_ind(name: str, label: str, cls: str, values: dict[str, tuple[str, str]], base: str, toppings: list[str]) -> dict:
    assertions = [lit(prop, val, dtype) for prop, (val, dtype) in values.items()]
    assertions.append(obj("hasBase", base))
    assertions += [obj("hasTopping", top) for top in toppings]
    return {
        "id": name, "label": label, "comment": SAMPLE_NOTE, "types": [cls], "assertions": assertions, "annotations": [],
    }


def component_ind(name: str, label: str, cls: str, inverse_prop: str, pizzas: list[str]) -> dict:
    return {
        "id": name,
        "label": label,
        "comment": SAMPLE_NOTE,
        "types": [cls],
        "assertions": [obj(inverse_prop, pizza) for pizza in pizzas],
        "annotations": [],
    }


common = {
    "hasName": ("样例", "xsd:string"),
    "hasMenuPrice": ("0.00", "xsd:decimal"),
    "hasCalorieValue": ("0", "xsd:integer"),
    "isVegetarian": ("true", "xsd:boolean"),
    "hasSpicinessLevel": ("0", "xsd:integer"),
}


def sample_values(name: str, price: str, calorie: str, vegetarian: str, spicy: str) -> dict[str, tuple[str, str]]:
    return {
        "hasName": (name, "xsd:string"),
        "hasMenuPrice": (price, "xsd:decimal"),
        "hasCalorieValue": (calorie, "xsd:integer"),
        "isVegetarian": (vegetarian, "xsd:boolean"),
        "hasSpicinessLevel": (spicy, "xsd:integer"),
    }


model["individuals"] = [
    pizza_ind(
        "margheritaPizzaSample", "玛格丽特披萨样例", "MargheritaPizza",
        sample_values("玛格丽特披萨（样例）", "68.00", "780", "true", "0"),
        "thinAndCrispyBaseSample", ["mozzarellaSample", "tomatoSample"],
    ),
    pizza_ind(
        "americanHotPizzaSample", "美式辣味披萨样例", "AmericanHotPizza",
        sample_values("美式辣味披萨（样例）", "78.00", "980", "false", "3"),
        "deepPanBaseSample", ["jalapenoSample", "mozzarellaSample", "pepperoniSample", "tomatoSample"],
    ),
    pizza_ind(
        "sohoPizzaSample", "苏豪披萨样例", "SohoPizza",
        sample_values("苏豪披萨（样例）", "82.00", "890", "true", "0"),
        "thinAndCrispyBaseSample", ["mozzarellaSample", "oliveSample", "tomatoSample"],
    ),
    component_ind("thinAndCrispyBaseSample", "薄脆饼底样例", "ThinAndCrispyBase", "isBaseOf", ["margheritaPizzaSample", "sohoPizzaSample"]),
    component_ind("deepPanBaseSample", "厚底饼底样例", "DeepPanBase", "isBaseOf", ["americanHotPizzaSample"]),
    component_ind("mozzarellaSample", "莫扎里拉奶酪样例", "MozzarellaTopping", "isToppingOf", ["margheritaPizzaSample", "americanHotPizzaSample", "sohoPizzaSample"]),
    component_ind("tomatoSample", "番茄样例", "TomatoTopping", "isToppingOf", ["margheritaPizzaSample", "americanHotPizzaSample", "sohoPizzaSample"]),
    component_ind("jalapenoSample", "墨西哥辣椒样例", "JalapenoPepperTopping", "isToppingOf", ["americanHotPizzaSample"]),
    component_ind("pepperoniSample", "意式辣香肠样例", "PepperoniTopping", "isToppingOf", ["americanHotPizzaSample"]),
    component_ind("oliveSample", "橄榄样例", "OliveTopping", "isToppingOf", ["sohoPizzaSample"]),
]

# Keep custom axioms empty; all axioms in this version are derived from the
# structured class/property/individual fields, so there is one source of truth.
model["axioms"] = []
model = ontology_service.normalize_model(model)

# ---------------------------------------------------------------------------
# 7. Local semantic sanity checks + model-based round trips
# ---------------------------------------------------------------------------
warnings = owl.validate_model(model)
assert not warnings, warnings
class_ids = {item["id"] for item in model["classes"]}
op_ids = {item["id"] for item in model["object_properties"]}
dp_ids = {item["id"] for item in model["data_properties"]}
ind_ids = {item["id"] for item in model["individuals"]}
assert len(class_ids) == len(model["classes"]) == 32
assert len(op_ids) == 6 and len(dp_ids) == 5 and len(ind_ids) == 10
# every inverse is reciprocal and swaps domain/range
ops = {item["id"]: item for item in model["object_properties"]}
for ident, prop in ops.items():
    inverse = ops[prop["inverse"]]
    assert inverse["inverse"] == ident, ident
    assert set(inverse["domain"]) == set(prop["range"]) and set(inverse["range"]) == set(prop["domain"]), ident
    assert set(prop["domain"]) <= class_ids and set(prop["range"]) <= class_ids
# every subproperty endpoint is compatible with its superproperty
parents_of = {item["id"]: item["parents"] for item in model["classes"]}


def is_subclass(child: str, parent: str) -> bool:
    todo, seen = [child], set()
    while todo:
        current = todo.pop()
        if current == parent:
            return True
        if current in seen:
            continue
        seen.add(current)
        todo.extend(parents_of.get(current, []))
    return False


for ident, prop in ops.items():
    for parent in prop["parents"]:
        assert all(any(is_subclass(c, p) for p in ops[parent]["domain"]) for c in prop["domain"]), ident
        assert all(any(is_subclass(c, p) for p in ops[parent]["range"]) for c in prop["range"]), ident
for ind in model["individuals"]:
    assert set(ind["types"]) <= class_ids
    for assertion in ind["assertions"]:
        if assertion["value_type"] == "iri":
            assert assertion["property"] in op_ids, assertion
            assert assertion["value"] in ind_ids, assertion
        else:
            assert assertion["property"] in dp_ids, assertion

rdfxml = owl.model_to_rdfxml(model)
turtle = owl.model_to_turtle(model)
(ROOT / "pizza-enriched.rdf.xml").write_text(rdfxml, encoding="utf-8")
(ROOT / "pizza-enriched.ttl").write_text(turtle, encoding="utf-8")

for fmt, text, suffix in (("rdfxml", rdfxml, "rdfxml"), ("turtle", turtle, "turtle")):
    triples = owl.parse_graph(text, fmt)
    back, import_warnings = owl.model_from_triples(triples, name_hint="pizza", prefix_hint="pizza")
    back = ontology_service.normalize_model(back)
    print(f"roundtrip {fmt}: triples={len(triples)} warnings={len(import_warnings)}")
    for w in import_warnings:
        print("   import warning:", w)
    for key in ("classes", "object_properties", "data_properties", "individuals"):
        print(f"   {key}: exported={len(model[key])} reimported={len(back[key])}")
    # values / semantic payload comparison (identifiers can be re-sorted)
    def bag(rows, keys):
        return sorted(json.dumps({k: row.get(k) for k in keys}, ensure_ascii=False, sort_keys=True) for row in rows)
    for key, fields in {
        "classes": ["id", "label", "comment", "parents", "disjoints", "restrictions"],
        "object_properties": ["id", "label", "comment", "parents", "domain", "range", "inverse", "characteristics"],
        "data_properties": ["id", "label", "comment", "domain", "range", "functional"],
        "individuals": ["id", "label", "types", "assertions"],
    }.items():
        a, b = bag(model[key], fields), bag(back[key], fields)
        if a != b:
            print(f"   !! {key} payload differs")
            for x, y in zip(a, b):
                if x != y:
                    print("      ORIGINAL", x)
                    print("      REIMPORT", y)
                    break
        else:
            print(f"   {key} payload identical")

health = ontology_review.assess_health(model)
blocks = ontology_review.build_blocks(model, 2)
annotations = ontology_review.diagnose(model, blocks)
print("\nenriched health:", health["score"], health["grade"], health["metrics"])
for dim in health["dimensions"]:
    print("  ", dim["key"], dim["score"], "/", dim["max"], "|", dim["detail"])
print("derived axioms:", len(owl.derive_axioms(model)), "| review blocks:", len(blocks), "| rule annotations:", len(annotations))
for ann in annotations:
    print("   remaining preflight:", ann["rule"], ann["affected"])
(ROOT / "enriched-model.json").write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding="utf-8")
print("saved", ROOT / "enriched-model.json")
