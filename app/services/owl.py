"""轻量 OWL / RDF 读写与公理推导。

不依赖第三方 RDF 库（运行环境可离线部署），支持：

* 解析 RDF/XML（``.owl`` / ``.rdf``）与 Turtle（``.ttl``）的常用 OWL 2 子集；
* 导出 RDF/XML、Turtle；
* 从结构化本体模型推导 Manchester 风格公理列表；
* 对本体做基础一致性校验。

内部先把 RDF 文档解析为三元组，再映射为前端/数据库使用的结构化模型，
这样导入、导出与编辑共用同一份数据定义。
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable
from urllib.parse import quote, unquote, urljoin
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as xml_escape
from xml.sax.saxutils import quoteattr

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
XSD = "http://www.w3.org/2001/XMLSchema#"
SKOS = "http://www.w3.org/2004/02/skos/core#"
DCTERMS = "http://purl.org/dc/terms/"
DC = "http://purl.org/dc/elements/1.1/"
XML_NS = "http://www.w3.org/XML/1998/namespace"

RDF_TYPE = RDF + "type"
RDF_FIRST = RDF + "first"
RDF_REST = RDF + "rest"
RDF_NIL = RDF + "nil"
RDF_ABOUT = RDF + "about"
RDF_ID = RDF + "ID"
RDF_NODEID = RDF + "nodeID"
RDF_RESOURCE = RDF + "resource"
RDF_DATATYPE = RDF + "datatype"
RDF_PARSE_TYPE = RDF + "parseType"
XML_BASE = XML_NS + "base"
XML_LANG = XML_NS + "lang"

RDFS_LABEL = RDFS + "label"
RDFS_COMMENT = RDFS + "comment"
RDFS_SUBCLASS = RDFS + "subClassOf"
RDFS_SUBPROPERTY = RDFS + "subPropertyOf"
RDFS_DOMAIN = RDFS + "domain"
RDFS_RANGE = RDFS + "range"
RDFS_SEEALSO = RDFS + "seeAlso"
RDFS_ISDEFINEDBY = RDFS + "isDefinedBy"

OWL_ONTOLOGY = OWL + "Ontology"
OWL_CLASS = OWL + "Class"
OWL_OBJECT_PROPERTY = OWL + "ObjectProperty"
OWL_DATATYPE_PROPERTY = OWL + "DatatypeProperty"
OWL_ANNOTATION_PROPERTY = OWL + "AnnotationProperty"
OWL_NAMED_INDIVIDUAL = OWL + "NamedIndividual"
OWL_RESTRICTION = OWL + "Restriction"
OWL_EQUIVALENT_CLASS = OWL + "equivalentClass"
OWL_DISJOINT_WITH = OWL + "disjointWith"
OWL_INVERSE_OF = OWL + "inverseOf"
OWL_ON_PROPERTY = OWL + "onProperty"
OWL_SOME_VALUES_FROM = OWL + "someValuesFrom"
OWL_ALL_VALUES_FROM = OWL + "allValuesFrom"
OWL_HAS_VALUE = OWL + "hasValue"
OWL_CARDINALITY = OWL + "cardinality"
OWL_MIN_CARDINALITY = OWL + "minCardinality"
OWL_MAX_CARDINALITY = OWL + "maxCardinality"
OWL_QUALIFIED_CARDINALITY = OWL + "qualifiedCardinality"
OWL_MIN_QUALIFIED_CARDINALITY = OWL + "minQualifiedCardinality"
OWL_MAX_QUALIFIED_CARDINALITY = OWL + "maxQualifiedCardinality"
OWL_ON_CLASS = OWL + "onClass"
OWL_ON_DATA_RANGE = OWL + "onDataRange"
OWL_UNION_OF = OWL + "unionOf"
OWL_INTERSECTION_OF = OWL + "intersectionOf"
OWL_ONE_OF = OWL + "oneOf"
OWL_SAME_AS = OWL + "sameAs"
OWL_DIFFERENT_FROM = OWL + "differentFrom"
OWL_VERSION_INFO = OWL + "versionInfo"
OWL_PRIOR_VERSION = OWL + "priorVersion"
OWL_DEPRECATED = OWL + "deprecated"
OWL_COMPLEMENT_OF = OWL + "complementOf"
OWL_MEMBERS = OWL + "members"
OWL_HAS_SELF = OWL + "hasSelf"
OWL_PROPERTY_CHAIN_AXIOM = OWL + "propertyChainAxiom"
OWL_EQUIVALENT_PROPERTY = OWL + "equivalentProperty"
OWL_PROPERTY_DISJOINT_WITH = OWL + "propertyDisjointWith"

PREFIXES: dict[str, str] = {
    "rdf": RDF,
    "rdfs": RDFS,
    "owl": OWL,
    "xsd": XSD,
    "skos": SKOS,
    "dcterms": DCTERMS,
    "dc": DC,
}

ANNOTATION_PREDICATES: dict[str, str] = {
    RDFS_LABEL: "rdfs:label",
    RDFS_COMMENT: "rdfs:comment",
    RDFS_SEEALSO: "rdfs:seeAlso",
    RDFS_ISDEFINEDBY: "rdfs:isDefinedBy",
    SKOS + "prefLabel": "skos:prefLabel",
    SKOS + "altLabel": "skos:altLabel",
    SKOS + "definition": "skos:definition",
    SKOS + "note": "skos:note",
    SKOS + "example": "skos:example",
    SKOS + "scopeNote": "skos:scopeNote",
    SKOS + "editorialNote": "skos:editorialNote",
    SKOS + "changeNote": "skos:changeNote",
    SKOS + "historyNote": "skos:historyNote",
    DCTERMS + "title": "dcterms:title",
    DCTERMS + "description": "dcterms:description",
    DCTERMS + "creator": "dcterms:creator",
    DCTERMS + "contributor": "dcterms:contributor",
    DCTERMS + "created": "dcterms:created",
    DCTERMS + "modified": "dcterms:modified",
    DCTERMS + "license": "dcterms:license",
    DCTERMS + "source": "dcterms:source",
    DCTERMS + "rights": "dcterms:rights",
    DCTERMS + "publisher": "dcterms:publisher",
    DCTERMS + "identifier": "dcterms:identifier",
    DC + "title": "dc:title",
    DC + "description": "dc:description",
    DC + "creator": "dc:creator",
    DC + "date": "dc:date",
    DC + "source": "dc:source",
    OWL_VERSION_INFO: "owl:versionInfo",
    OWL_PRIOR_VERSION: "owl:priorVersion",
    OWL_DEPRECATED: "owl:deprecated",
}

CHARACTERISTIC_TYPES: dict[str, str] = {
    OWL + "FunctionalProperty": "Functional",
    OWL + "InverseFunctionalProperty": "InverseFunctional",
    OWL + "TransitiveProperty": "Transitive",
    OWL + "SymmetricProperty": "Symmetric",
    OWL + "AsymmetricProperty": "Asymmetric",
    OWL + "ReflexiveProperty": "Reflexive",
    OWL + "IrreflexiveProperty": "Irreflexive",
}
CHARACTERISTIC_URIS = {value: key for key, value in CHARACTERISTIC_TYPES.items()}

BUILTIN_TYPE_URIS = set(CHARACTERISTIC_TYPES) | {
    OWL_ONTOLOGY,
    OWL_CLASS,
    OWL_OBJECT_PROPERTY,
    OWL_DATATYPE_PROPERTY,
    OWL_ANNOTATION_PROPERTY,
    OWL_NAMED_INDIVIDUAL,
    OWL_RESTRICTION,
    RDFS + "Class",
    RDFS + "Resource",
    RDF + "Property",
    OWL + "Thing",
    OWL + "Nothing",
}

STRUCTURAL_PREDICATES = {
    RDF_TYPE,
    RDFS_SUBCLASS,
    RDFS_SUBPROPERTY,
    RDFS_DOMAIN,
    RDFS_RANGE,
    OWL_EQUIVALENT_CLASS,
    OWL_DISJOINT_WITH,
    OWL_INVERSE_OF,
    OWL_ON_PROPERTY,
    OWL_SOME_VALUES_FROM,
    OWL_ALL_VALUES_FROM,
    OWL_HAS_VALUE,
    OWL_CARDINALITY,
    OWL_MIN_CARDINALITY,
    OWL_MAX_CARDINALITY,
    OWL_QUALIFIED_CARDINALITY,
    OWL_MIN_QUALIFIED_CARDINALITY,
    OWL_MAX_QUALIFIED_CARDINALITY,
    OWL_ON_CLASS,
    OWL_ON_DATA_RANGE,
    OWL_UNION_OF,
    OWL_INTERSECTION_OF,
    OWL_ONE_OF,
    RDF_FIRST,
    RDF_REST,
    OWL_SAME_AS,
    OWL_DIFFERENT_FROM,
}

CUSTOM_AXIOM_TYPES: dict[str, str] = {
    "SubClassOf": RDFS_SUBCLASS,
    "EquivalentClasses": OWL_EQUIVALENT_CLASS,
    "DisjointClasses": OWL_DISJOINT_WITH,
    "Domain": RDFS_DOMAIN,
    "Range": RDFS_RANGE,
    "SubPropertyOf": RDFS_SUBPROPERTY,
    "InverseOf": OWL_INVERSE_OF,
    "SameIndividual": OWL_SAME_AS,
    "DifferentIndividuals": OWL_DIFFERENT_FROM,
}

RESTRICTION_QUALIFIERS = {
    "some": OWL_SOME_VALUES_FROM,
    "only": OWL_ALL_VALUES_FROM,
    "value": OWL_HAS_VALUE,
    "min": OWL_MIN_CARDINALITY,
    "max": OWL_MAX_CARDINALITY,
    "exactly": OWL_CARDINALITY,
}

DATATYPES = [
    "xsd:string",
    "xsd:boolean",
    "xsd:integer",
    "xsd:int",
    "xsd:decimal",
    "xsd:double",
    "xsd:float",
    "xsd:date",
    "xsd:dateTime",
    "xsd:time",
    "xsd:anyURI",
    "xsd:nonNegativeInteger",
    "xsd:positiveInteger",
    "xsd:long",
    "rdf:langString",
]


class OwlError(ValueError):
    """OWL / RDF 文本无法解析。"""


@dataclass(frozen=True)
class Literal:
    value: str
    lang: str | None = None
    datatype: str | None = None


@dataclass(frozen=True)
class BNode:
    id: str


Triple = tuple[str | BNode, str, str | BNode | Literal]


# ---------------------------------------------------------------------------
# 通用小工具
# ---------------------------------------------------------------------------
def _tag_uri(tag: str) -> str:
    """把 ElementTree 的 Clark 标签 ``{ns}local`` 还原为 URI。"""

    if tag.startswith("{"):
        namespace, local = tag[1:].split("}", 1)
        return namespace + local
    return tag


def _attr(element: ET.Element, uri: str) -> str | None:
    """读取 RDF/XML 属性：ElementTree 使用 Clark 记法保存属性名。"""

    value = element.attrib.get(uri)
    if value is not None:
        return value
    if uri.startswith(XML_NS):
        return element.attrib.get("{" + XML_NS + "}" + uri[len(XML_NS) :])
    if "#" in uri:
        namespace, local = uri.rsplit("#", 1)
        return element.attrib.get("{" + namespace + "#}" + local)
    if "/" in uri:
        namespace, local = uri.rsplit("/", 1)
        return element.attrib.get("{" + namespace + "/}" + local)
    return None


def _local_name(uri: str) -> str:
    raw = uri.rstrip("#/")
    if "#" in raw:
        raw = raw.rsplit("#", 1)[1]
    elif "/" in raw:
        raw = raw.rstrip("/").rsplit("/", 1)[1]
    if ":" in raw and raw.startswith(("urn:", "mailto:")):
        raw = raw.rsplit(":", 1)[1]
    return unquote(raw) or "Entity"


def _sanitize_id(raw: str) -> str:
    raw = unquote(raw).strip()
    raw = re.sub(r"[^\w\u4e00-\u9fff.\-]", "_", raw)
    raw = raw.strip(".-_") or "Entity"
    if not re.match(r"^[A-Za-z_\u4e00-\u9fff]", raw):
        raw = "E_" + raw
    return raw[:64]


def _compact_uri(uri: str) -> str:
    for prefix, namespace in PREFIXES.items():
        if uri.startswith(namespace):
            return f"{prefix}:{uri[len(namespace):]}"
    return uri


def _expand_property(prop: str) -> str:
    prop = (prop or "").strip()
    if prop in PREFIXES:
        return PREFIXES[prop]
    if ":" in prop:
        prefix, local = prop.split(":", 1)
        namespace = PREFIXES.get(prefix)
        if namespace:
            return namespace + local
    return prop


def _expand_datatype(datatype: str | None) -> str | None:
    if not datatype:
        return None
    datatype = datatype.strip()
    if datatype.startswith(("http://", "https://", "urn:")):
        return datatype
    return _expand_property(datatype)


def _compact_datatype(uri: str | None) -> str:
    if not uri:
        return ""
    return _compact_uri(uri)


def _resolve_iri(value: str, base: str, prefixes: dict[str, str]) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith("#"):
        root = base.split("#", 1)[0] if base else ""
        return (root or "urn:swm:ontology") + value
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", value):
        if not value.startswith(("http:", "https:", "urn:", "file:", "mailto:")):
            prefix, local = value.split(":", 1)
            if prefix in prefixes:
                return prefixes[prefix] + local
        return value
    return urljoin(base, value) if base else value


def _best_literal(values: Iterable[Literal]) -> str:
    values = list(values)
    if not values:
        return ""

    def rank(literal: Literal) -> int:
        lang = (literal.lang or "").lower()
        if lang.startswith("zh"):
            return 0
        if not lang:
            return 1
        if lang.startswith("en"):
            return 3
        return 2

    return sorted(values, key=rank)[0].value


def _escape_turtle_string(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )


# ---------------------------------------------------------------------------
# RDF/XML 解析
# ---------------------------------------------------------------------------
_TYPE_TAGS = {
    OWL_ONTOLOGY,
    OWL_CLASS,
    OWL_OBJECT_PROPERTY,
    OWL_DATATYPE_PROPERTY,
    OWL_ANNOTATION_PROPERTY,
    OWL_NAMED_INDIVIDUAL,
    OWL_RESTRICTION,
    RDFS + "Class",
}


def parse_rdfxml(text: str) -> list[Triple]:
    prefix_map = {
        match[0]: match[1]
        for match in re.findall(r'xmlns:([A-Za-z_][\w.\-]*)\s*=\s*["\']([^"\']+)["\']', text)
    }
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:  # pragma: no cover - 错误信息取决于输入
        raise OwlError(f"RDF/XML 解析失败：{exc}") from exc

    triples: list[Triple] = []
    counter = [0]

    def new_bnode() -> BNode:
        counter[0] += 1
        return BNode(f"b{counter[0]}")

    base = _attr(root, XML_BASE) or ""

    def resolve(value: str) -> str:
        if value == "" and base:
            return base
        return _resolve_iri(value, base, prefix_map)

    def subject_of(element: ET.Element) -> str | BNode:
        about = _attr(element, RDF_ABOUT)
        if about is not None:
            return resolve(about)
        identifier = _attr(element, RDF_ID)
        if identifier is not None:
            return resolve("#" + identifier)
        node_id = _attr(element, RDF_NODEID)
        if node_id is not None:
            return BNode(node_id)
        return new_bnode()

    def make_list(items: list[str | BNode]) -> str | BNode:
        if not items:
            return RDF_NIL
        head = new_bnode()
        current = head
        for index, item in enumerate(items):
            triples.append((current, RDF_FIRST, item))
            if index == len(items) - 1:
                triples.append((current, RDF_REST, RDF_NIL))
            else:
                nxt = new_bnode()
                triples.append((current, RDF_REST, nxt))
                current = nxt
        return head

    def parse_node(element: ET.Element, subject: str | BNode) -> None:
        tag = _tag_uri(element.tag)
        if tag in _TYPE_TAGS:
            triples.append((subject, RDF_TYPE, tag))

        lang = _attr(element, XML_LANG)
        for attr, value in element.attrib.items():
            attr_uri = _tag_uri(attr)
            if attr_uri in (XML_LANG, XML_BASE) or attr_uri.startswith(RDF):
                continue
            triples.append((subject, attr_uri, Literal(value, lang.lower() if lang else None)))

        for child in element:
            if child.tag is ET.Comment:
                continue
            predicate = _tag_uri(child.tag)
            if predicate == RDF_TYPE:
                resource = _attr(child, RDF_RESOURCE)
                if resource is not None:
                    triples.append((subject, RDF_TYPE, resolve(resource)))
                    continue
                node = subject_of(child)
                triples.append((subject, RDF_TYPE, node))
                parse_node(child, node)
                continue

            resource = _attr(child, RDF_RESOURCE)
            if resource is not None:
                triples.append((subject, predicate, resolve(resource)))
                continue
            nodeid = _attr(child, RDF_NODEID)
            if nodeid is not None:
                triples.append((subject, predicate, BNode(nodeid)))
                continue

            children = [item for item in child if item.tag is not ET.Comment]
            parse_type = _attr(child, RDF_PARSE_TYPE)

            if parse_type == "Collection":
                items: list[str | BNode] = []
                for item in children:
                    node = subject_of(item)
                    parse_node(item, node)
                    items.append(node)
                triples.append((subject, predicate, make_list(items)))
                continue

            if len(children) == 1:
                node = subject_of(children[0])
                triples.append((subject, predicate, node))
                parse_node(children[0], node)
                continue

            if parse_type == "Resource" or children:
                node = subject_of(child)
                triples.append((subject, predicate, node))
                parse_node(child, node)
                continue

            raw_text = "".join(child.itertext()).strip()
            datatype = _attr(child, RDF_DATATYPE)
            child_lang = _attr(child, XML_LANG) or lang
            triples.append(
                (
                    subject,
                    predicate,
                    Literal(
                        raw_text,
                        child_lang.lower() if child_lang else None,
                        resolve(datatype) if datatype else None,
                    ),
                )
            )

    if _tag_uri(root.tag) == RDF + "RDF":
        nodes = [item for item in root if item.tag is not ET.Comment]
    else:
        nodes = [root]
    for element in nodes:
        node = subject_of(element)
        parse_node(element, node)
    return triples


# ---------------------------------------------------------------------------
# OWL/XML 解析（Protégé「OWL/XML」序列化格式）
# ---------------------------------------------------------------------------
_DECLARATION_TYPE_URIS = {
    "Class": OWL_CLASS,
    "ObjectProperty": OWL_OBJECT_PROPERTY,
    "DatatypeProperty": OWL_DATATYPE_PROPERTY,
    "AnnotationProperty": OWL_ANNOTATION_PROPERTY,
    "NamedIndividual": OWL_NAMED_INDIVIDUAL,
    "Datatype": RDFS + "Datatype",
}

_OBJECT_CHARACTERISTIC_TAGS = {
    "FunctionalObjectProperty": OWL + "FunctionalProperty",
    "InverseFunctionalObjectProperty": OWL + "InverseFunctionalProperty",
    "ReflexiveObjectProperty": OWL + "ReflexiveProperty",
    "IrreflexiveObjectProperty": OWL + "IrreflexiveProperty",
    "SymmetricObjectProperty": OWL + "SymmetricProperty",
    "AsymmetricObjectProperty": OWL + "AsymmetricProperty",
    "TransitiveObjectProperty": OWL + "TransitiveProperty",
}

_DATATYPE_URIS = {
    RDFS + "Literal",
    RDF + "PlainLiteral",
    RDF + "langString",
    RDF + "XMLLiteral",
    RDF + "HTML",
    RDF + "XML",
    OWL + "real",
    OWL + "rational",
}


def _is_datatype_uri(uri: str) -> bool:
    """判断 IRI 是否表示数据类型（而不是概念类）。"""

    return uri.startswith(XSD) or uri in _DATATYPE_URIS


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _namespace_of_tag(tag: str) -> str:
    if tag.startswith("{") and "}" in tag:
        return tag[1:].split("}", 1)[0]
    return ""


def is_owlxml(text: str) -> bool:
    """判断文本是否为 OWL/XML（根元素为 owl:Ontology）序列化格式。"""

    head = (text or "").lstrip("\ufeff").lstrip()
    if not head.startswith("<"):
        return False
    probe = re.sub(
        r"^\s*(?:<\?xml[^>]*\?>\s*)?(?:<!--.*?-->\s*)*(?:<!DOCTYPE[^>]*>\s*)?",
        "",
        head[:16384],
        flags=re.S | re.I,
    )
    match = re.match(r"<([A-Za-z_][\w.\-]*:)?Ontology\b([^>]*)>", probe, re.S)
    if not match:
        return False
    prefix = (match.group(1) or "").rstrip(":")
    attrs = match.group(2)
    if prefix:
        pattern = r'xmlns:' + re.escape(prefix) + r'\s*=\s*["\']' + re.escape(OWL) + r'["\']'
    else:
        pattern = r'xmlns\s*=\s*["\']' + re.escape(OWL) + r'["\']'
    return bool(re.search(pattern, attrs))


class _OwlXmlReader:
    """把 OWL/XML 文档还原为 RDF 三元组，再交给统一的结构化映射。

    OWL/XML 与 RDF/XML 是同一 OWL 2 本体模型的不同序列化语法。这里把
    OWL/XML 的声明、类公理、属性公理、个体断言与注解还原为等价的 RDF
    三元组（匿名类表达式 / 限制使用空白节点），从而复用
    :func:`model_from_triples` 的标识分配、标签提取与校验逻辑。
    """

    def __init__(self, text: str) -> None:
        cleaned = (text or "").lstrip("\ufeff").strip()
        try:
            self.root = ET.fromstring(cleaned)
        except ET.ParseError as exc:
            raise OwlError(f"OWL/XML 解析失败：{exc}") from exc
        if _local_tag(self.root.tag) != "Ontology" or _namespace_of_tag(self.root.tag) != OWL:
            raise OwlError("不是有效的 OWL/XML 文档：根元素必须是 owl:Ontology")
        self.triples: list[Triple] = []
        self.counter = 0
        self.unsupported: set[str] = set()
        self.ontology_iri = (self.root.attrib.get("ontologyIRI") or "").strip()
        self.base = (_attr(self.root, XML_BASE) or self.ontology_iri or "").strip()
        self.prefixes: dict[str, str] = {
            "rdf": RDF,
            "rdfs": RDFS,
            "owl": OWL,
            "xsd": XSD,
            "xml": XML_NS,
        }
        for child in self.root:
            if isinstance(child.tag, str) and _local_tag(child.tag) == "Prefix":
                self.prefixes[child.attrib.get("name", "")] = child.attrib.get("IRI", "")
        if not self.ontology_iri:
            self.ontology_iri = self.base
        self.classes: set[str] = set()
        self.object_properties: set[str] = set()
        self.data_properties: set[str] = set()
        self.annotation_properties: set[str] = set()
        self.individuals: set[str] = set()
        self._builtin_entities = {
            OWL + "Thing",
            OWL + "Nothing",
            RDFS + "Resource",
            RDFS + "Literal",
            RDF + "List",
        }

    # ---- 基础工具 ---------------------------------------------------------
    def _expand_iri(self, value: str | None) -> str:
        value = (value or "").strip()
        if value.startswith("<") and value.endswith(">"):
            value = value[1:-1].strip()
        if not value:
            return ""
        if value.startswith(":"):
            return self.prefixes.get("", "") + value[1:]
        match = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*):(.*)$", value, re.S)
        if match and not value.startswith(("http:", "https:", "urn:", "file:", "mailto:", "tag:")):
            prefix = match.group(1)
            namespace = self.prefixes.get(prefix) or PREFIXES.get(prefix)
            if namespace:
                return namespace + match.group(2)
        return _resolve_iri(value, self.base, self.prefixes)

    def _attr_iri(self, elem: ET.Element) -> str:
        value = elem.attrib.get("IRI")
        if value is not None:
            return self._expand_iri(value)
        value = elem.attrib.get("abbreviatedIRI")
        if value is not None:
            return self._expand_iri(value)
        return ""

    @staticmethod
    def _operands(elem: ET.Element) -> list[ET.Element]:
        """返回公理的操作数，跳过公理注解（owl:Annotation）。"""

        return [child for child in elem if isinstance(child.tag, str) and _local_tag(child.tag) != "Annotation"]

    def _new_bnode(self, hint: str = "ox") -> BNode:
        self.counter += 1
        return BNode(f"{hint}{self.counter}")

    def _emit(self, subject: str | BNode, predicate: str, obj: Any) -> None:
        self.triples.append((subject, predicate, obj))

    def _rdf_list(self, items: list[Any]) -> str | BNode:
        if not items:
            return RDF_NIL
        head = self._new_bnode("ol")
        current = head
        for index, item in enumerate(items):
            self._emit(current, RDF_FIRST, item)
            if index == len(items) - 1:
                self._emit(current, RDF_REST, RDF_NIL)
            else:
                nxt = self._new_bnode("ol")
                self._emit(current, RDF_REST, nxt)
                current = nxt
        return head

    def _list_items(self, node: Any) -> list[Any]:
        items: list[Any] = []
        seen: set[Any] = set()
        while isinstance(node, BNode) and node not in seen:
            seen.add(node)
            first = next((obj for subject, predicate, obj in self.triples if subject == node and predicate == RDF_FIRST), None)
            rest = next((obj for subject, predicate, obj in self.triples if subject == node and predicate == RDF_REST), None)
            if first is not None:
                items.append(first)
            if rest is None or rest == RDF_NIL:
                break
            node = rest
        return items

    def _literal(self, elem: ET.Element) -> Literal:
        raw = "".join(elem.itertext())
        lang = _attr(elem, XML_LANG)
        datatype = elem.attrib.get("datatypeIRI")
        return Literal(
            raw,
            lang.lower() if lang else None,
            self._expand_iri(datatype) if datatype else None,
        )

    # ---- 声明 -------------------------------------------------------------
    def _declare_class(self, uri: str) -> None:
        if not uri or uri in self._builtin_entities or _is_datatype_uri(uri) or uri in self.classes:
            return
        self.classes.add(uri)
        self._emit(uri, RDF_TYPE, OWL_CLASS)

    def _declare_object_property(self, uri: str) -> None:
        if not uri or uri in self.object_properties:
            return
        self.object_properties.add(uri)
        self._emit(uri, RDF_TYPE, OWL_OBJECT_PROPERTY)

    def _declare_data_property(self, uri: str) -> None:
        if not uri or uri in self.data_properties:
            return
        self.data_properties.add(uri)
        self._emit(uri, RDF_TYPE, OWL_DATATYPE_PROPERTY)

    def _declare_annotation_property(self, uri: str) -> None:
        if not uri or uri in self.annotation_properties:
            return
        self.annotation_properties.add(uri)
        self._emit(uri, RDF_TYPE, OWL_ANNOTATION_PROPERTY)

    def _declare_individual(self, uri: str) -> None:
        if not uri or uri in self.individuals:
            return
        self.individuals.add(uri)
        self._emit(uri, RDF_TYPE, OWL_NAMED_INDIVIDUAL)

    def axiom_Declaration(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if not kids:
            return
        entity = kids[0]
        kind = _local_tag(entity.tag)
        uri = self._attr_iri(entity)
        if not uri:
            return
        type_uri = _DECLARATION_TYPE_URIS.get(kind)
        if not type_uri:
            self.unsupported.add(f"Declaration/{kind}")
            return
        if kind == "Class":
            self._declare_class(uri)
        elif kind == "ObjectProperty":
            self._declare_object_property(uri)
        elif kind == "DatatypeProperty":
            self._declare_data_property(uri)
        elif kind == "AnnotationProperty":
            self._declare_annotation_property(uri)
        elif kind == "NamedIndividual":
            self._declare_individual(uri)
        elif kind == "Datatype":
            self._emit(uri, RDF_TYPE, RDFS + "Datatype")

    # ---- 注解 -------------------------------------------------------------
    def _annotation_value(self, elem: ET.Element) -> Any:
        tag = _local_tag(elem.tag)
        if tag == "Literal":
            return self._literal(elem)
        if tag in ("IRI", "AbbreviatedIRI"):
            return self._expand_iri(elem.text or "")
        if tag == "AnonymousIndividual":
            return BNode(elem.attrib.get("nodeID") or "anon")
        return None

    def _annotation(self, elem: ET.Element, subject: Any) -> None:
        kids = self._operands(elem)
        if len(kids) < 2 or not subject:
            return
        prop_elem = kids[0]
        prop = self._attr_iri(prop_elem)
        if prop:
            self._declare_annotation_property(prop)
        value = self._annotation_value(kids[-1])
        if prop and value is not None:
            self._emit(subject, prop, value)

    def axiom_AnnotationAssertion(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 3:
            return
        prop = self._attr_iri(kids[0])
        if prop:
            self._declare_annotation_property(prop)
        subject = self._annotation_value(kids[1])
        if subject is None or not isinstance(subject, (str, BNode)):
            return
        value = self._annotation_value(kids[2])
        if prop and value is not None:
            self._emit(subject, prop, value)

    def _annotation_property_axiom(self, elem: ET.Element, predicate: str, range_: bool = False) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        prop = self._attr_iri(kids[0])
        if not prop:
            return
        self._declare_annotation_property(prop)
        target: Any
        if range_:
            target = self._annotation_value(kids[1])
        else:
            target = self._class_expr(kids[1])
        if target is not None:
            self._emit(prop, predicate, target)

    def axiom_AnnotationPropertyDomain(self, elem: ET.Element) -> None:
        self._annotation_property_axiom(elem, RDFS_DOMAIN)

    def axiom_AnnotationPropertyRange(self, elem: ET.Element) -> None:
        self._annotation_property_axiom(elem, RDFS_RANGE, range_=True)

    def axiom_SubAnnotationPropertyOf(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        sub = self._attr_iri(kids[0])
        sup = self._attr_iri(kids[1])
        if sub and sup:
            self._emit(sub, RDFS_SUBPROPERTY, sup)

    # ---- 属性表达式 -------------------------------------------------------
    def _object_property_ref(self, elem: ET.Element) -> Any:
        tag = _local_tag(elem.tag)
        if tag == "ObjectProperty":
            uri = self._attr_iri(elem)
            self._declare_object_property(uri)
            return uri
        if tag == "InverseObjectProperty":
            kids = self._operands(elem)
            inner = self._object_property_ref(kids[0]) if kids else ""
            if not inner:
                return ""
            node = self._new_bnode()
            self._emit(node, RDF_TYPE, OWL_OBJECT_PROPERTY)
            self._emit(node, OWL_INVERSE_OF, inner)
            return node
        uri = self._attr_iri(elem)
        if uri:
            self._declare_object_property(uri)
        return uri

    def _data_property_ref(self, elem: ET.Element) -> str:
        uri = self._attr_iri(elem)
        self._declare_data_property(uri)
        return uri

    def _individual_ref(self, elem: ET.Element) -> Any:
        tag = _local_tag(elem.tag)
        if tag == "AnonymousIndividual":
            return BNode(elem.attrib.get("nodeID") or "anon")
        if tag in ("IRI", "AbbreviatedIRI"):
            uri = self._expand_iri(elem.text or "")
        else:
            uri = self._attr_iri(elem)
        if uri:
            self._declare_individual(uri)
        return uri

    # ---- 类表达式 ---------------------------------------------------------
    def _restriction(self, prop: Any) -> BNode:
        node = self._new_bnode("or")
        self._emit(node, RDF_TYPE, OWL_RESTRICTION)
        self._emit(node, OWL_ON_PROPERTY, prop)
        return node

    def _data_range(self, elem: ET.Element) -> Any:
        tag = _local_tag(elem.tag)
        if tag == "Datatype":
            return self._attr_iri(elem)
        if tag in ("DataIntersectionOf", "DataUnionOf"):
            items = [self._data_range(child) for child in self._operands(elem)]
            items = [item for item in items if item]
            if not items:
                return ""
            if len(items) == 1:
                return items[0]
            node = self._new_bnode()
            self._emit(node, RDF_TYPE, RDFS + "Datatype")
            predicate = OWL_INTERSECTION_OF if tag == "DataIntersectionOf" else OWL_UNION_OF
            self._emit(node, predicate, self._rdf_list(items))
            return node
        if tag == "DataComplementOf":
            kids = self._operands(elem)
            return self._data_range(kids[0]) if kids else ""
        if tag == "DatatypeRestriction":
            kids = self._operands(elem)
            return self._attr_iri(kids[0]) if kids else ""
        if tag == "DataOneOf":
            values = [self._literal(child) for child in self._operands(elem) if _local_tag(child.tag) == "Literal"]
            if not values:
                return ""
            node = self._new_bnode()
            self._emit(node, RDF_TYPE, RDFS + "Datatype")
            self._emit(node, OWL_ONE_OF, self._rdf_list(values))
            return node
        if tag in ("IRI", "AbbreviatedIRI"):
            return self._expand_iri(elem.text or "")
        return self._attr_iri(elem)

    def _class_expr(self, elem: ET.Element) -> Any:
        tag = _local_tag(elem.tag)
        if tag == "Class":
            uri = self._attr_iri(elem)
            self._declare_class(uri)
            return uri
        if tag in ("ObjectIntersectionOf", "ObjectUnionOf"):
            items = [self._class_expr(child) for child in self._operands(elem)]
            items = [item for item in items if item]
            if not items:
                return None
            if len(items) == 1:
                return items[0]
            node = self._new_bnode()
            self._emit(node, RDF_TYPE, OWL_CLASS)
            predicate = OWL_INTERSECTION_OF if tag == "ObjectIntersectionOf" else OWL_UNION_OF
            self._emit(node, predicate, self._rdf_list(items))
            return node
        if tag == "ObjectComplementOf":
            kids = self._operands(elem)
            if not kids:
                return None
            inner = self._class_expr(kids[0])
            if not inner:
                return None
            node = self._new_bnode()
            self._emit(node, RDF_TYPE, OWL_CLASS)
            self._emit(node, OWL_COMPLEMENT_OF, inner)
            return node
        if tag == "ObjectOneOf":
            members = [self._individual_ref(child) for child in self._operands(elem)]
            members = [member for member in members if isinstance(member, str) and member]
            if not members:
                return None
            node = self._new_bnode()
            self._emit(node, RDF_TYPE, OWL_CLASS)
            self._emit(node, OWL_ONE_OF, self._rdf_list(members))
            return node
        if tag in ("ObjectSomeValuesFrom", "ObjectAllValuesFrom"):
            kids = self._operands(elem)
            if len(kids) < 2:
                return None
            prop = self._object_property_ref(kids[0])
            filler = self._class_expr(kids[1])
            if not prop or not filler:
                return None
            node = self._restriction(prop)
            predicate = OWL_SOME_VALUES_FROM if tag == "ObjectSomeValuesFrom" else OWL_ALL_VALUES_FROM
            self._emit(node, predicate, filler)
            return node
        if tag == "ObjectHasValue":
            kids = self._operands(elem)
            if len(kids) < 2:
                return None
            prop = self._object_property_ref(kids[0])
            value = self._individual_ref(kids[1])
            if not prop or not value:
                return None
            node = self._restriction(prop)
            self._emit(node, OWL_HAS_VALUE, value)
            return node
        if tag in ("ObjectMinCardinality", "ObjectMaxCardinality", "ObjectExactCardinality"):
            kids = self._operands(elem)
            if not kids:
                return None
            prop = self._object_property_ref(kids[0])
            if not prop:
                return None
            filler = self._class_expr(kids[1]) if len(kids) > 1 else None
            qualified, plain = {
                "ObjectMinCardinality": (OWL_MIN_QUALIFIED_CARDINALITY, OWL_MIN_CARDINALITY),
                "ObjectMaxCardinality": (OWL_MAX_QUALIFIED_CARDINALITY, OWL_MAX_CARDINALITY),
                "ObjectExactCardinality": (OWL_QUALIFIED_CARDINALITY, OWL_CARDINALITY),
            }[tag]
            count = (elem.attrib.get("cardinality") or "0").strip()
            node = self._restriction(prop)
            self._emit(node, qualified if filler else plain, Literal(count, datatype=XSD + "nonNegativeInteger"))
            if filler:
                self._emit(node, OWL_ON_CLASS, filler)
            return node
        if tag in ("DataSomeValuesFrom", "DataAllValuesFrom"):
            kids = self._operands(elem)
            if len(kids) < 2:
                return None
            prop = self._data_property_ref(kids[0])
            filler = self._data_range(kids[-1])
            if not prop or not filler:
                return None
            node = self._restriction(prop)
            predicate = OWL_SOME_VALUES_FROM if tag == "DataSomeValuesFrom" else OWL_ALL_VALUES_FROM
            self._emit(node, predicate, filler)
            return node
        if tag == "DataHasValue":
            kids = self._operands(elem)
            if len(kids) < 2:
                return None
            prop = self._data_property_ref(kids[0])
            if not prop:
                return None
            node = self._restriction(prop)
            self._emit(node, OWL_HAS_VALUE, self._literal(kids[1]))
            return node
        if tag in ("DataMinCardinality", "DataMaxCardinality", "DataExactCardinality"):
            kids = self._operands(elem)
            if not kids:
                return None
            prop = self._data_property_ref(kids[0])
            if not prop:
                return None
            predicate = {
                "DataMinCardinality": OWL_MIN_CARDINALITY,
                "DataMaxCardinality": OWL_MAX_CARDINALITY,
                "DataExactCardinality": OWL_CARDINALITY,
            }[tag]
            count = (elem.attrib.get("cardinality") or "0").strip()
            node = self._restriction(prop)
            self._emit(node, predicate, Literal(count, datatype=XSD + "nonNegativeInteger"))
            return node
        self.unsupported.add(tag)
        return None

    # ---- 类公理 -----------------------------------------------------------
    def axiom_SubClassOf(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        sub = self._class_expr(kids[0])
        sup = self._class_expr(kids[1])
        if sub and sup:
            self._emit(sub, RDFS_SUBCLASS, sup)

    def _flatten_equivalent(self, anchor: str, expr: Any) -> None:
        """把 ``A EquivalentTo (B and R)`` 中的限制同时映射为 A 的子类限制。

        工作台用「等价类 + 限制」两个字段描述定义类，这里把交集表达式里的
        匿名限制下放为 A 的 rdfs:subClassOf 限制，避免定义类信息丢失。
        """

        if not isinstance(expr, BNode):
            return
        heads = [obj for subject, predicate, obj in self.triples if subject == expr and predicate == OWL_INTERSECTION_OF]
        for head in heads:
            for item in self._list_items(head):
                if not isinstance(item, BNode):
                    continue
                is_restriction = any(
                    subject == item and predicate == OWL_ON_PROPERTY for subject, predicate, _ in self.triples
                )
                if is_restriction:
                    self._emit(anchor, RDFS_SUBCLASS, item)

    def axiom_EquivalentClasses(self, elem: ET.Element) -> None:
        nodes = [self._class_expr(child) for child in self._operands(elem)]
        nodes = [node for node in nodes if node]
        if len(nodes) < 2:
            return
        named = [node for node in nodes if isinstance(node, str)]
        anchor = nodes[0] if isinstance(nodes[0], str) else (named[0] if named else None)
        if not isinstance(anchor, str):
            return
        for other in nodes:
            if other is anchor or other == anchor:
                continue
            self._emit(anchor, OWL_EQUIVALENT_CLASS, other)
            self._flatten_equivalent(anchor, other)

    def axiom_DisjointClasses(self, elem: ET.Element) -> None:
        nodes = [self._class_expr(child) for child in self._operands(elem)]
        nodes = [node for node in nodes if isinstance(node, str)]
        for index, first in enumerate(nodes):
            for second in nodes[index + 1 :]:
                if first != second:
                    self._emit(first, OWL_DISJOINT_WITH, second)

    def axiom_DisjointUnion(self, elem: ET.Element) -> None:
        self.unsupported.add("DisjointUnion")

    # ---- 对象属性公理 -----------------------------------------------------
    def axiom_SubObjectPropertyOf(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        if _local_tag(kids[0].tag) == "ObjectPropertyChain":
            self.unsupported.add("ObjectPropertyChain")
            return
        sub = self._object_property_ref(kids[0])
        sup = self._object_property_ref(kids[1])
        if isinstance(sub, str) and isinstance(sup, str) and sub and sup:
            self._emit(sub, RDFS_SUBPROPERTY, sup)

    def axiom_EquivalentObjectProperties(self, elem: ET.Element) -> None:
        names = [self._object_property_ref(child) for child in self._operands(elem)]
        names = [name for name in names if isinstance(name, str) and name]
        for index, first in enumerate(names):
            for second in names[index + 1 :]:
                if first != second:
                    self._emit(first, RDFS_SUBPROPERTY, second)
                    self._emit(second, RDFS_SUBPROPERTY, first)

    def axiom_DisjointObjectProperties(self, elem: ET.Element) -> None:
        names = [self._object_property_ref(child) for child in self._operands(elem)]
        names = [name for name in names if isinstance(name, str) and name]
        for index, first in enumerate(names):
            for second in names[index + 1 :]:
                if first != second:
                    self._emit(first, OWL_PROPERTY_DISJOINT_WITH, second)

    def axiom_InverseObjectProperties(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        first = self._object_property_ref(kids[0])
        second = self._object_property_ref(kids[1])
        if isinstance(first, str) and isinstance(second, str) and first and second:
            self._emit(first, OWL_INVERSE_OF, second)
            self._emit(second, OWL_INVERSE_OF, first)

    def axiom_ObjectPropertyDomain(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        prop = self._object_property_ref(kids[0])
        domain = self._class_expr(kids[1])
        if isinstance(prop, str) and prop and domain:
            self._emit(prop, RDFS_DOMAIN, domain)

    def axiom_ObjectPropertyRange(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        prop = self._object_property_ref(kids[0])
        range_value = self._class_expr(kids[1])
        if isinstance(prop, str) and prop and range_value:
            self._emit(prop, RDFS_RANGE, range_value)

    def _object_characteristic(self, elem: ET.Element, type_uri: str) -> None:
        kids = self._operands(elem)
        if not kids:
            return
        prop = self._object_property_ref(kids[0])
        if isinstance(prop, str) and prop:
            self._emit(prop, RDF_TYPE, type_uri)

    # ---- 数据属性公理 -----------------------------------------------------
    def axiom_SubDataPropertyOf(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        sub = self._data_property_ref(kids[0])
        sup = self._data_property_ref(kids[1])
        if sub and sup:
            self._emit(sub, RDFS_SUBPROPERTY, sup)

    def axiom_EquivalentDataProperties(self, elem: ET.Element) -> None:
        names = [self._data_property_ref(child) for child in self._operands(elem)]
        names = [name for name in names if name]
        for index, first in enumerate(names):
            for second in names[index + 1 :]:
                if first != second:
                    self._emit(first, RDFS_SUBPROPERTY, second)
                    self._emit(second, RDFS_SUBPROPERTY, first)

    def axiom_DisjointDataProperties(self, elem: ET.Element) -> None:
        names = [self._data_property_ref(child) for child in self._operands(elem)]
        names = [name for name in names if name]
        for index, first in enumerate(names):
            for second in names[index + 1 :]:
                if first != second:
                    self._emit(first, OWL_PROPERTY_DISJOINT_WITH, second)

    def axiom_DataPropertyDomain(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        prop = self._data_property_ref(kids[0])
        domain = self._class_expr(kids[1])
        if prop and domain:
            self._emit(prop, RDFS_DOMAIN, domain)

    def axiom_DataPropertyRange(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        prop = self._data_property_ref(kids[0])
        range_value = self._data_range(kids[1])
        if prop and range_value:
            self._emit(prop, RDFS_RANGE, range_value)

    def axiom_FunctionalDataProperty(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if not kids:
            return
        prop = self._data_property_ref(kids[0])
        if prop:
            self._emit(prop, RDF_TYPE, OWL + "FunctionalProperty")

    def axiom_DatatypeDefinition(self, elem: ET.Element) -> None:
        self.unsupported.add("DatatypeDefinition")

    # ---- 个体公理 ---------------------------------------------------------
    def axiom_ClassAssertion(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 2:
            return
        cls = self._class_expr(kids[0])
        individual = self._individual_ref(kids[1])
        if cls and isinstance(individual, str) and individual:
            self._emit(individual, RDF_TYPE, cls)

    def axiom_SameIndividual(self, elem: ET.Element) -> None:
        names = [self._individual_ref(child) for child in self._operands(elem)]
        names = [name for name in names if isinstance(name, str) and name]
        for other in names[1:]:
            if other != names[0]:
                self._emit(names[0], OWL_SAME_AS, other)

    def axiom_DifferentIndividuals(self, elem: ET.Element) -> None:
        names = [self._individual_ref(child) for child in self._operands(elem)]
        names = [name for name in names if isinstance(name, str) and name]
        for index, first in enumerate(names):
            for second in names[index + 1 :]:
                if first != second:
                    self._emit(first, OWL_DIFFERENT_FROM, second)

    def axiom_ObjectPropertyAssertion(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 3:
            return
        prop = self._object_property_ref(kids[0])
        subject = self._individual_ref(kids[1])
        obj = self._individual_ref(kids[2])
        if (
            isinstance(prop, str)
            and prop
            and isinstance(subject, str)
            and subject
            and isinstance(obj, str)
            and obj
        ):
            self._emit(subject, prop, obj)

    def axiom_DataPropertyAssertion(self, elem: ET.Element) -> None:
        kids = self._operands(elem)
        if len(kids) < 3 or _local_tag(kids[2].tag) != "Literal":
            return
        prop = self._data_property_ref(kids[0])
        subject = self._individual_ref(kids[1])
        if prop and isinstance(subject, str) and subject:
            self._emit(subject, prop, self._literal(kids[2]))

    # ---- 入口 -------------------------------------------------------------
    def parse(self) -> list[Triple]:
        if self.ontology_iri:
            self._emit(self.ontology_iri, RDF_TYPE, OWL_ONTOLOGY)
        for child in self.root:
            if not isinstance(child.tag, str):
                continue
            tag = _local_tag(child.tag)
            if tag == "Prefix":
                continue
            if tag == "Import":
                self.unsupported.add("Import")
                continue
            if tag == "Annotation":
                self._annotation(child, self.ontology_iri)
                continue
            if tag in _OBJECT_CHARACTERISTIC_TAGS:
                self._object_characteristic(child, _OBJECT_CHARACTERISTIC_TAGS[tag])
                continue
            handler = getattr(self, f"axiom_{tag}", None)
            if callable(handler):
                handler(child)
            else:
                self.unsupported.add(tag)
        return self.triples


def parse_owlxml(text: str) -> list[Triple]:
    """解析 OWL/XML（Protégé「OWL/XML Syntax」导出）为 RDF 三元组。"""

    return _OwlXmlReader(text).parse()


# ---------------------------------------------------------------------------
# Turtle 解析（OWL 常用子集）
# ---------------------------------------------------------------------------
def _tokenize_turtle(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char.isspace():
            index += 1
            continue
        if char == "#":
            newline = text.find("\n", index)
            index = length if newline < 0 else newline + 1
            continue
        if char == "<":
            end = text.find(">", index)
            if end < 0:
                raise OwlError("Turtle 解析失败：IRI 缺少 '>'")
            tokens.append(("iri", text[index + 1 : end]))
            index = end + 1
            continue
        if char in "\"'":
            quote_char = char * 3 if text.startswith(char * 3, index) else char
            cursor = index + len(quote_char)
            while cursor < length:
                if text[cursor] == "\\":
                    cursor += 2
                    continue
                if text.startswith(quote_char, cursor):
                    break
                cursor += 1
            if cursor >= length:
                raise OwlError("Turtle 解析失败：字符串未闭合")
            tokens.append(("string", text[index : cursor + len(quote_char)]))
            index = cursor + len(quote_char)
            continue
        if char == "^" and text.startswith("^^", index):
            tokens.append(("dt", "^^"))
            index += 2
            continue
        if char == "@":
            match = re.match(r"@[A-Za-z][\w-]*", text[index:])
            if not match:
                raise OwlError(f"Turtle 解析失败：无法识别 {text[index:index + 12]!r}")
            value = match.group(0)
            kind = "directive" if value.lower() in ("@prefix", "@base") else "lang"
            tokens.append((kind, value))
            index += len(value)
            continue
        if char in ";,.()[]":
            tokens.append(("punct", char))
            index += 1
            continue
        number = re.match(r"[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", text[index:])
        if number:
            tokens.append(("number", number.group(0)))
            index += number.end()
            continue
        word = re.match(
            r"(?::[^\s;,.\])]*)|(?:[A-Za-z\u4e00-\u9fff_][\w.\-\u4e00-\u9fff]*:[^\s;,.\])]*)"
            r"|(?:[A-Za-z\u4e00-\u9fff_][\w.\-\u4e00-\u9fff]*)",
            text[index:],
        )
        if word:
            tokens.append(("word", word.group(0)))
            index += word.end()
            continue
        raise OwlError(f"Turtle 解析失败：无法识别 {text[index:index + 16]!r}")
    return tokens


class _TurtleParser:
    def __init__(self, tokens: list[tuple[str, str]], base: str) -> None:
        self.tokens = tokens
        self.pos = 0
        self.base = base
        self.prefixes: dict[str, str] = dict(PREFIXES)
        self.triples: list[Triple] = []
        self.counter = 0

    def eof(self) -> bool:
        return self.pos >= len(self.tokens)

    def peek(self) -> tuple[str, str] | None:
        return None if self.eof() else self.tokens[self.pos]

    def take(self) -> tuple[str, str]:
        if self.eof():
            raise OwlError("Turtle 解析失败：语句意外结束")
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def expect(self, kind: str, value: str | None = None) -> tuple[str, str]:
        token = self.take()
        if token[0] != kind or (value is not None and token[1] != value):
            raise OwlError(f"Turtle 解析失败：期望 {value or kind}，实际为 {token[1]!r}")
        return token

    def new_bnode(self) -> BNode:
        self.counter += 1
        return BNode(f"tb{self.counter}")

    def parse(self) -> list[Triple]:
        while not self.eof():
            token = self.peek()
            assert token is not None
            if token[0] == "directive":
                self.parse_directive(token[1])
                continue
            if token[0] == "word" and token[1].upper() in ("PREFIX", "BASE"):
                self.parse_directive(token[1].upper())
                continue
            subject = self.parse_subject()
            self.parse_predicate_object_list(subject)
            if self.peek() == ("punct", "."):
                self.pos += 1
            elif not self.eof():
                nxt = self.peek()
                if nxt and nxt[0] in ("word", "iri") and self.tokens[self.pos - 1][0] == "punct":
                    continue
                raise OwlError(f"Turtle 解析失败：期望 '.'，实际为 {nxt[1] if nxt else 'EOF'!r}")
        return self.triples

    def parse_directive(self, token: str) -> None:
        self.pos += 1
        lowered = token.lower()
        if lowered in ("@prefix", "prefix"):
            prefix_token = self.take()
            if prefix_token[0] != "word" or not prefix_token[1].endswith(":"):
                raise OwlError("Turtle 解析失败：@prefix 缺少前缀名")
            iri = self.expect("iri")[1]
            self.prefixes[prefix_token[1][:-1]] = iri
            if self.peek() == ("punct", "."):
                self.pos += 1
            return
        iri = self.expect("iri")[1]
        self.base = iri
        if self.peek() == ("punct", "."):
            self.pos += 1

    def parse_subject(self) -> str | BNode:
        token = self.peek()
        if token == ("punct", "["):
            return self.parse_blank_node()
        if token == ("punct", "("):
            return self.parse_collection()
        if token and token[0] == "iri":
            self.pos += 1
            return self.resolve(token[1])
        if token and token[0] == "word":
            self.pos += 1
            return self.expand(token[1])
        raise OwlError(f"Turtle 解析失败：无法识别主语 {token[1] if token else 'EOF'!r}")

    def parse_predicate_object_list(self, subject: str | BNode) -> None:
        while True:
            token = self.peek()
            if token in (("punct", "]"), ("punct", "."), ("punct", ")")) or token is None:
                return
            predicate = self.parse_predicate()
            while True:
                obj = self.parse_object()
                self.triples.append((subject, predicate, obj))
                if self.peek() == ("punct", ","):
                    self.pos += 1
                    continue
                break
            if self.peek() == ("punct", ";"):
                while self.peek() == ("punct", ";"):
                    self.pos += 1
                continue
            return

    def parse_predicate(self) -> str:
        token = self.take()
        if token[0] == "iri":
            return self.resolve(token[1])
        if token[0] == "word":
            if token[1] == "a":
                return RDF_TYPE
            return self.expand(token[1])
        raise OwlError(f"Turtle 解析失败：无法识别谓词 {token[1]!r}")

    def parse_object(self) -> str | BNode | Literal:
        token = self.peek()
        if token is None:
            raise OwlError("Turtle 解析失败：缺少宾语")
        if token == ("punct", "["):
            return self.parse_blank_node()
        if token == ("punct", "("):
            return self.parse_collection()
        if token[0] == "iri":
            self.pos += 1
            return self.resolve(token[1])
        if token[0] == "string":
            self.pos += 1
            return self.parse_literal(token[1])
        if token[0] == "number":
            self.pos += 1
            raw = token[1]
            datatype = XSD + ("integer" if re.fullmatch(r"[+-]?\d+", raw) else "decimal")
            return Literal(raw, datatype=datatype)
        if token[0] == "word":
            self.pos += 1
            if token[1] in ("true", "false"):
                return Literal(token[1], datatype=XSD + "boolean")
            return self.expand(token[1])
        raise OwlError(f"Turtle 解析失败：无法识别宾语 {token[1]!r}")

    def parse_literal(self, raw: str) -> Literal:
        try:
            value = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            value = raw[1:-1] if len(raw) >= 2 else raw
        if not isinstance(value, str):
            value = str(value)
        lang: str | None = None
        datatype: str | None = None
        token = self.peek()
        if token and token[0] == "lang":
            lang = token[1][1:].lower()
            self.pos += 1
        elif token == ("dt", "^^"):
            self.pos += 1
            dt_token = self.take()
            if dt_token[0] == "iri":
                datatype = self.resolve(dt_token[1])
            elif dt_token[0] == "word":
                datatype = self.expand(dt_token[1])
            else:
                raise OwlError("Turtle 解析失败：数据类型不合法")
        return Literal(value, lang, datatype)

    def parse_blank_node(self) -> BNode:
        self.expect("punct", "[")
        node = self.new_bnode()
        if self.peek() != ("punct", "]"):
            self.parse_predicate_object_list(node)
        self.expect("punct", "]")
        return node

    def parse_collection(self) -> str | BNode:
        self.expect("punct", "(")
        items: list[str | BNode | Literal] = []
        while self.peek() != ("punct", ")"):
            if self.eof():
                raise OwlError("Turtle 解析失败：集合缺少 ')'")
            items.append(self.parse_object())
        self.expect("punct", ")")
        if not items:
            return RDF_NIL
        head = self.new_bnode()
        current = head
        for index, item in enumerate(items):
            self.triples.append((current, RDF_FIRST, item))
            if index == len(items) - 1:
                self.triples.append((current, RDF_REST, RDF_NIL))
            else:
                nxt = self.new_bnode()
                self.triples.append((current, RDF_REST, nxt))
                current = nxt
        return head

    def expand(self, word: str) -> str | BNode:
        if word.startswith("_:"):
            return BNode(word[2:])
        if ":" in word:
            prefix, local = word.split(":", 1)
            namespace = self.prefixes.get(prefix)
            if namespace is None:
                raise OwlError(f"Turtle 解析失败：未知前缀 {prefix!r}")
            return namespace + local
        raise OwlError(f"Turtle 解析失败：无法识别名称 {word!r}")

    def resolve(self, iri: str) -> str:
        return _resolve_iri(iri, self.base, self.prefixes)


def parse_turtle(text: str) -> list[Triple]:
    tokens = _tokenize_turtle(text)
    base_match = re.search(r"@base\s+<([^>]+)>", text, re.IGNORECASE)
    base = base_match.group(1) if base_match else ""
    return _TurtleParser(tokens, base).parse()


def parse_graph(text: str, fmt: str = "auto") -> list[Triple]:
    fmt = (fmt or "auto").strip().lower()
    if fmt in ("auto", ""):
        stripped = text.lstrip("\ufeff \t\r\n")
        if is_owlxml(text):
            fmt = "owlxml"
        elif stripped.startswith("<"):
            fmt = "rdfxml"
        elif re.search(r"(?im)^\s*(?:@prefix|@base|prefix|base)\s", text):
            fmt = "turtle"
        elif "@prefix" in text.lower():
            fmt = "turtle"
        else:
            fmt = "turtle"
    if fmt in ("owlxml", "owx", "owl/xml"):
        return parse_owlxml(text)
    if fmt in ("rdfxml", "rdf", "xml", "owl"):
        # 文件扩展名同为 .owl：实际内容是 Protégé 的 OWL/XML 时自动按 OWL/XML 解析
        if is_owlxml(text):
            return parse_owlxml(text)
        return parse_rdfxml(text)
    if fmt in ("turtle", "ttl"):
        return parse_turtle(text)
    raise OwlError(f"不支持的导入格式：{fmt}（支持 OWL/XML、RDF/XML、Turtle 与 SWM JSON）")


# ---------------------------------------------------------------------------
# 三元组 -> 结构化本体模型
# ---------------------------------------------------------------------------
def _empty_class(ident: str) -> dict[str, Any]:
    return {
        "id": ident,
        "label": "",
        "comment": "",
        "parents": [],
        "equivalents": [],
        "disjoints": [],
        "restrictions": [],
        "annotations": [],
    }


def _empty_object_property(ident: str) -> dict[str, Any]:
    return {
        "id": ident,
        "label": "",
        "comment": "",
        "parents": [],
        "domain": [],
        "range": [],
        "inverse": "",
        "characteristics": [],
        "annotations": [],
    }


def _empty_data_property(ident: str) -> dict[str, Any]:
    return {
        "id": ident,
        "label": "",
        "comment": "",
        "parents": [],
        "domain": [],
        "range": "xsd:string",
        "functional": False,
        "annotations": [],
    }


def _empty_individual(ident: str) -> dict[str, Any]:
    return {
        "id": ident,
        "label": "",
        "comment": "",
        "types": [],
        "assertions": [],
        "annotations": [],
    }


def _append_unique(items: list[Any], value: Any) -> None:
    if value and value not in items:
        items.append(value)


def model_from_triples(
    triples: list[Triple],
    *,
    name_hint: str = "",
    prefix_hint: str = "onto",
) -> tuple[dict[str, Any], list[str]]:
    """把 RDF 三元组映射成页面使用的结构化本体模型。"""

    warnings: list[str] = []
    by_subject: dict[Any, list[tuple[str, Any]]] = defaultdict(list)
    for subject, predicate, obj in triples:
        by_subject[subject].append((predicate, obj))

    def values(subject: Any, predicate: str) -> list[Any]:
        return [obj for pred, obj in by_subject.get(subject, []) if pred == predicate]

    def types_of(subject: Any) -> set[str]:
        return {obj for obj in values(subject, RDF_TYPE) if isinstance(obj, str)}

    annotation_uris = set(ANNOTATION_PREDICATES)
    for subject in by_subject:
        if OWL_ANNOTATION_PROPERTY in types_of(subject):
            annotation_uris.add(str(subject))

    # ---- 发现实体 ---------------------------------------------------------
    ontology_subjects = [subject for subject in by_subject if OWL_ONTOLOGY in types_of(subject)]
    classes: set[str] = set()
    object_properties: set[str] = set()
    data_properties: set[str] = set()
    individuals: set[str] = set()
    annotation_properties: set[str] = set()

    for subject in by_subject:
        if not isinstance(subject, str):
            continue
        subject_types = types_of(subject)
        if OWL_CLASS in subject_types or RDFS + "Class" in subject_types:
            classes.add(subject)
        # 同时声明为 ObjectProperty 与 DatatypeProperty 的 IRI 无法同时建模，
        # 以 DatatypeProperty 为准，避免同一实体在两个列表中出现重复标识。
        if OWL_OBJECT_PROPERTY in subject_types and OWL_DATATYPE_PROPERTY not in subject_types:
            object_properties.add(subject)
        if OWL_DATATYPE_PROPERTY in subject_types:
            data_properties.add(subject)
        if OWL_ANNOTATION_PROPERTY in subject_types:
            annotation_properties.add(subject)

    declared_entities = classes | object_properties | data_properties | annotation_properties | set(ontology_subjects)

    for subject in by_subject:
        if not isinstance(subject, str) or subject in declared_entities:
            continue
        subject_types = types_of(subject)
        if OWL_NAMED_INDIVIDUAL in subject_types or any(
            item not in BUILTIN_TYPE_URIS for item in subject_types
        ):
            individuals.add(subject)

    # 补全被引用但未声明的类 / 属性
    for subject, predicate, obj in triples:
        if (
            predicate in (RDFS_SUBCLASS, OWL_EQUIVALENT_CLASS, OWL_DISJOINT_WITH)
            and isinstance(obj, str)
            and obj not in BUILTIN_TYPE_URIS
            and not _is_datatype_uri(obj)
        ):
            classes.add(obj)
        if predicate == RDF_TYPE and isinstance(subject, str) and subject in individuals and isinstance(obj, str):
            if obj not in BUILTIN_TYPE_URIS and not _is_datatype_uri(obj):
                classes.add(obj)
        if predicate in (RDFS_DOMAIN, RDFS_RANGE) and isinstance(obj, str):
            if subject in data_properties:
                if predicate == RDFS_DOMAIN and not _is_datatype_uri(obj):
                    classes.add(obj)
            else:
                if subject not in object_properties and subject not in data_properties:
                    object_properties.add(subject)
                if not _is_datatype_uri(obj):
                    classes.add(obj)
        if predicate in (RDFS_SUBPROPERTY, OWL_INVERSE_OF):
            if isinstance(subject, str) and subject not in data_properties:
                object_properties.add(subject)
            if isinstance(obj, str) and obj not in data_properties:
                object_properties.add(obj)
        if predicate == OWL_ON_PROPERTY and isinstance(obj, str):
            # 数据属性也会出现在 owl:onProperty 中（如 owl:cardinality 约束），
            # 不能因此把它误判为对象属性。
            if obj not in data_properties and obj not in annotation_properties:
                object_properties.add(obj)
        elif predicate == OWL_INVERSE_OF and isinstance(obj, str):
            object_properties.add(obj)
        if (
            predicate in (OWL_SOME_VALUES_FROM, OWL_ALL_VALUES_FROM, OWL_ON_CLASS)
            and isinstance(obj, str)
            and obj not in BUILTIN_TYPE_URIS
            and not _is_datatype_uri(obj)
        ):
            classes.add(obj)

    # 个体断言中首次出现的属性
    for subject in list(individuals):
        for predicate, obj in by_subject.get(subject, []):
            if predicate in STRUCTURAL_PREDICATES or predicate in annotation_uris:
                continue
            if isinstance(obj, Literal):
                if predicate not in object_properties and predicate not in annotation_properties:
                    data_properties.add(predicate)
            elif isinstance(obj, str):
                if predicate not in data_properties and predicate not in annotation_properties:
                    object_properties.add(predicate)

    # 对象属性与数据属性共用同一套去重后的短标识，若仍有冲突则以数据属性为准。
    object_properties -= data_properties
    object_properties -= annotation_properties
    data_properties -= annotation_properties

    # ---- 分配短标识 -------------------------------------------------------
    all_uris = sorted(classes | object_properties | data_properties | individuals)
    uri_to_id: dict[str, str] = {}
    used: set[str] = set()
    for uri in all_uris:
        base_id = _sanitize_id(_local_name(uri))
        candidate = base_id
        suffix = 2
        while candidate in used:
            candidate = f"{base_id}{suffix}"
            suffix += 1
        used.add(candidate)
        uri_to_id[uri] = candidate

    def ident(value: Any) -> str:
        if isinstance(value, str):
            return uri_to_id.get(value) or _sanitize_id(_local_name(value))
        return ""

    def list_items(node: Any) -> list[str | BNode]:
        items: list[str | BNode] = []
        seen: set[Any] = set()
        while isinstance(node, BNode) and node not in seen:
            seen.add(node)
            first = next((obj for pred, obj in by_subject.get(node, []) if pred == RDF_FIRST), None)
            rest = next((obj for pred, obj in by_subject.get(node, []) if pred == RDF_REST), None)
            if first is not None:
                items.append(first)
            if rest is None or rest == RDF_NIL:
                break
            node = rest
        return items

    def expression_members(node: Any) -> list[str]:
        members: list[str] = []
        if isinstance(node, str):
            members.append(node)
            return members
        if not isinstance(node, BNode):
            return members
        for predicate in (OWL_UNION_OF, OWL_INTERSECTION_OF):
            for head in values(node, predicate):
                for item in list_items(head):
                    if isinstance(item, str):
                        members.append(item)
        if not members:
            for predicate in (OWL_UNION_OF, OWL_INTERSECTION_OF, OWL_ONE_OF):
                if values(node, predicate):
                    warnings.append("复杂类表达式（union/intersection/oneOf）已简化为命名类")
        return members

    def parse_restriction(node: BNode) -> dict[str, Any] | None:
        props = by_subject.get(node, [])
        on_property = next((obj for pred, obj in props if pred == OWL_ON_PROPERTY), None)
        if not on_property:
            return None
        restriction: dict[str, Any] = {
            "on_property": ident(on_property),
            "kind": "some",
            "filler": "",
            "cardinality": None,
        }
        for pred, obj in props:
            if pred == OWL_SOME_VALUES_FROM:
                restriction["kind"] = "some"
                if isinstance(obj, Literal):
                    restriction["filler"] = obj.value
                elif isinstance(obj, str) and _is_datatype_uri(obj):
                    restriction["filler"] = _compact_datatype(obj)
                else:
                    members = expression_members(obj)
                    restriction["filler"] = ident(members[0]) if members else ""
                return restriction
            if pred == OWL_ALL_VALUES_FROM:
                restriction["kind"] = "only"
                if isinstance(obj, Literal):
                    restriction["filler"] = obj.value
                elif isinstance(obj, str) and _is_datatype_uri(obj):
                    restriction["filler"] = _compact_datatype(obj)
                else:
                    members = expression_members(obj)
                    restriction["filler"] = ident(members[0]) if members else ""
                return restriction
            if pred in (OWL_CARDINALITY, OWL_QUALIFIED_CARDINALITY):
                restriction["kind"] = "exactly"
                restriction["cardinality"] = int(float(obj.value)) if isinstance(obj, Literal) else 1
            elif pred in (OWL_MIN_CARDINALITY, OWL_MIN_QUALIFIED_CARDINALITY):
                restriction["kind"] = "min"
                restriction["cardinality"] = int(float(obj.value)) if isinstance(obj, Literal) else 1
            elif pred in (OWL_MAX_CARDINALITY, OWL_MAX_QUALIFIED_CARDINALITY):
                restriction["kind"] = "max"
                restriction["cardinality"] = int(float(obj.value)) if isinstance(obj, Literal) else 1
            elif pred == OWL_ON_CLASS:
                members = expression_members(obj)
                restriction["filler"] = ident(members[0]) if members else ""
            elif pred == OWL_ON_DATA_RANGE:
                if isinstance(obj, str) and _is_datatype_uri(obj):
                    restriction["filler"] = _compact_datatype(obj)
                else:
                    members = expression_members(obj)
                    restriction["filler"] = ident(members[0]) if members else ""
            elif pred == OWL_HAS_VALUE:
                restriction["kind"] = "value"
                restriction["filler"] = obj.value if isinstance(obj, Literal) else ident(obj)
                return restriction
        return restriction

    def collect_annotations(subject: Any) -> list[dict[str, Any]]:
        annotations: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str | None]] = set()
        for predicate, obj in by_subject.get(subject, []):
            if predicate in (RDFS_LABEL, RDFS_COMMENT):
                continue
            if predicate not in annotation_uris:
                continue
            prop = ANNOTATION_PREDICATES.get(predicate) or _compact_uri(predicate)
            if isinstance(obj, Literal):
                value, lang = obj.value, obj.lang
            elif isinstance(obj, str):
                value, lang = obj, None
            else:
                continue
            key = (prop, value, lang)
            if key in seen:
                continue
            seen.add(key)
            annotations.append({"property": prop, "value": value, "lang": lang or ""})
        return annotations

    def label_and_comment(subject: Any) -> tuple[str, str]:
        label_values = [
            obj
            for predicate, obj in by_subject.get(subject, [])
            if predicate in (RDFS_LABEL, SKOS + "prefLabel") and isinstance(obj, Literal)
        ]
        label = _best_literal(label_values)
        comment_values = [
            obj
            for predicate, obj in by_subject.get(subject, [])
            if predicate in (RDFS_COMMENT, SKOS + "definition", DCTERMS + "description")
            and isinstance(obj, Literal)
        ]
        return label, _best_literal(comment_values)

    # ---- 本体元信息 -------------------------------------------------------
    ontology_uri = ontology_subjects[0] if ontology_subjects else ""
    meta: dict[str, Any] = {
        "name": name_hint or "导入本体",
        "iri": ontology_uri or "",
        "prefix": prefix_hint,
        "description": "",
        "version": "",
        "annotations": [],
    }
    if ontology_uri:
        label, comment = label_and_comment(ontology_uri)
        if label:
            meta["name"] = label
        meta["description"] = comment
        version = next(
            (obj.value for pred, obj in by_subject.get(ontology_uri, []) if pred == OWL_VERSION_INFO and isinstance(obj, Literal)),
            "",
        )
        meta["version"] = version
        meta["annotations"] = [
            annotation
            for annotation in collect_annotations(ontology_uri)
            if annotation["property"] != "owl:versionInfo"
        ]
    if not meta["iri"]:
        meta["iri"] = f"https://example.org/ontology/{prefix_hint}"
        warnings.append("未找到 owl:Ontology 声明，已生成默认本体 IRI")

    # ---- 概念类 -----------------------------------------------------------
    class_entries: list[dict[str, Any]] = []
    for uri in sorted(classes, key=lambda item: uri_to_id[item].lower()):
        entry = _empty_class(uri_to_id[uri])
        entry["label"], entry["comment"] = label_and_comment(uri)
        for predicate, obj in by_subject.get(uri, []):
            if predicate == RDFS_SUBCLASS:
                if isinstance(obj, str):
                    _append_unique(entry["parents"], ident(obj))
                elif isinstance(obj, BNode):
                    restriction = parse_restriction(obj)
                    if restriction:
                        entry["restrictions"].append(restriction)
            elif predicate == OWL_EQUIVALENT_CLASS:
                for member in expression_members(obj):
                    _append_unique(entry["equivalents"], ident(member))
            elif predicate == OWL_DISJOINT_WITH:
                for member in expression_members(obj):
                    _append_unique(entry["disjoints"], ident(member))
        entry["annotations"] = collect_annotations(uri)
        class_entries.append(entry)

    # ---- 关系（对象属性） -------------------------------------------------
    object_entries: list[dict[str, Any]] = []
    for uri in sorted(object_properties, key=lambda item: uri_to_id[item].lower()):
        entry = _empty_object_property(uri_to_id[uri])
        entry["label"], entry["comment"] = label_and_comment(uri)
        for predicate, obj in by_subject.get(uri, []):
            if predicate == RDFS_DOMAIN:
                for member in expression_members(obj):
                    _append_unique(entry["domain"], ident(member))
            elif predicate == RDFS_RANGE:
                for member in expression_members(obj):
                    _append_unique(entry["range"], ident(member))
            elif predicate == RDFS_SUBPROPERTY and isinstance(obj, str):
                _append_unique(entry["parents"], ident(obj))
            elif predicate == OWL_INVERSE_OF and isinstance(obj, str):
                entry["inverse"] = ident(obj)
        for owl_type, characteristic in CHARACTERISTIC_TYPES.items():
            if owl_type in types_of(uri):
                _append_unique(entry["characteristics"], characteristic)
        entry["annotations"] = collect_annotations(uri)
        object_entries.append(entry)

    # ---- 函数（数据属性） -------------------------------------------------
    data_entries: list[dict[str, Any]] = []
    for uri in sorted(data_properties, key=lambda item: uri_to_id[item].lower()):
        entry = _empty_data_property(uri_to_id[uri])
        entry["label"], entry["comment"] = label_and_comment(uri)
        for predicate, obj in by_subject.get(uri, []):
            if predicate == RDFS_DOMAIN:
                for member in expression_members(obj):
                    _append_unique(entry["domain"], ident(member))
            elif predicate == RDFS_RANGE:
                ranges = expression_members(obj)
                if ranges:
                    entry["range"] = _compact_datatype(ranges[0])
            elif predicate == RDFS_SUBPROPERTY and isinstance(obj, str):
                _append_unique(entry["parents"], ident(obj))
        if OWL + "FunctionalProperty" in types_of(uri):
            entry["functional"] = True
        entry["annotations"] = collect_annotations(uri)
        data_entries.append(entry)

    object_property_ids = {entry["id"] for entry in object_entries}
    data_property_ids = {entry["id"] for entry in data_entries}
    property_ids = object_property_ids | data_property_ids

    # ---- 个体 -------------------------------------------------------------
    individual_entries: list[dict[str, Any]] = []
    for uri in sorted(individuals, key=lambda item: uri_to_id[item].lower()):
        entry = _empty_individual(uri_to_id[uri])
        entry["label"], entry["comment"] = label_and_comment(uri)
        for obj in values(uri, RDF_TYPE):
            if isinstance(obj, str) and obj not in BUILTIN_TYPE_URIS:
                _append_unique(entry["types"], ident(obj))
        for predicate, obj in by_subject.get(uri, []):
            if predicate in STRUCTURAL_PREDICATES or predicate in annotation_uris:
                continue
            prop = ident(predicate) if predicate in (object_properties | data_properties) else _compact_uri(predicate)
            if isinstance(obj, Literal):
                entry["assertions"].append(
                    {
                        "property": prop,
                        "value": obj.value,
                        "value_type": "literal",
                        "datatype": _compact_datatype(obj.datatype),
                        "lang": obj.lang or "",
                    }
                )
            elif isinstance(obj, str):
                entry["assertions"].append(
                    {
                        "property": prop,
                        "value": ident(obj) if obj in uri_to_id else obj,
                        "value_type": "iri",
                        "datatype": "",
                        "lang": "",
                    }
                )
        entry["annotations"] = collect_annotations(uri)
        individual_entries.append(entry)

    # ---- 自定义公理 -------------------------------------------------------
    custom_axioms: list[dict[str, Any]] = []
    known_subjects = set(classes) | set(object_properties) | set(data_properties) | set(individuals)
    for subject in sorted(known_subjects, key=lambda item: str(item)):
        for predicate, obj in by_subject.get(subject, []):
            # 个体的对象 / 数据属性断言已经结构化保存在 individuals[].assertions，
            # 导出时仍是普通的 RDF 三元组。重导入时不能把它们再次收进自定义公理，
            # 否则同一断言会有两份真相，统计和编辑界面出现重复。
            if subject in individuals and predicate in (object_properties | data_properties):
                continue
            if predicate in (OWL_SAME_AS, OWL_DIFFERENT_FROM) and isinstance(obj, str):
                axiom_type = "SameIndividual" if predicate == OWL_SAME_AS else "DifferentIndividuals"
            elif predicate in STRUCTURAL_PREDICATES or predicate in annotation_uris:
                continue
            elif predicate == RDF_TYPE or not isinstance(obj, str):
                continue
            else:
                axiom_type = "Custom"
            custom_axioms.append(
                {
                    "id": f"imported-{len(custom_axioms) + 1}",
                    "type": axiom_type,
                    "subject": ident(subject),
                    "object": ident(obj),
                    "predicate": _compact_uri(predicate) if axiom_type == "Custom" else "",
                    "note": "由导入文件保留",
                }
            )

    model: dict[str, Any] = {
        "meta": meta,
        "classes": class_entries,
        "object_properties": object_entries,
        "data_properties": data_entries,
        "individuals": individual_entries,
        "axioms": custom_axioms,
    }

    if not class_entries:
        warnings.append("文件中未识别到 owl:Class 定义")
    if len(custom_axioms) > 200:
        warnings.append("自定义公理数量较多，建议在 Protégé 中整理后再导入")

    # 引用 ID 的完整性由 validate_model 统一检查
    return model, warnings


# ---------------------------------------------------------------------------
# 结构化模型 -> 公理 / 统计 / 校验
# ---------------------------------------------------------------------------
_TYPE_LABELS = {
    "classes": "概念类",
    "object_properties": "关系",
    "data_properties": "函数",
    "individuals": "个体",
}


def _all_ids(model: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for key in ("classes", "object_properties", "data_properties", "individuals"):
        for entity in model.get(key) or []:
            if isinstance(entity, dict) and entity.get("id"):
                result[str(entity["id"])] = key
    return result


def derive_axioms(model: dict[str, Any]) -> list[dict[str, Any]]:
    """从结构化模型推导 Manchester 风格公理列表。"""

    axioms: list[dict[str, Any]] = []

    def add(
        axiom_type: str,
        subject: str,
        obj: str,
        statement: str,
        *,
        custom: bool = False,
        custom_id: str = "",
        note: str = "",
    ) -> None:
        axioms.append(
            {
                "id": f"derived:{len(axioms) + 1}",
                "type": axiom_type,
                "subject": subject,
                "object": obj,
                "statement": statement,
                "custom": custom,
                "custom_id": custom_id,
                "note": note,
            }
        )

    def ref(ident: str) -> str:
        return f":{ident}" if ident else "?"

    for entity in model.get("classes") or []:
        ident = entity.get("id", "")
        for parent in entity.get("parents") or []:
            add("SubClassOf", ident, parent, f"{ref(ident)} SubClassOf {ref(parent)}")
        for equivalent in entity.get("equivalents") or []:
            add("EquivalentClasses", ident, equivalent, f"{ref(ident)} EquivalentTo {ref(equivalent)}")
        for disjoint in entity.get("disjoints") or []:
            add("DisjointClasses", ident, disjoint, f"{ref(ident)} DisjointWith {ref(disjoint)}")
        for restriction in entity.get("restrictions") or []:
            prop = restriction.get("on_property", "")
            kind = restriction.get("kind", "some")
            filler = restriction.get("filler", "")
            if kind in ("min", "max", "exactly"):
                count = restriction.get("cardinality") or 0
                qualifier = {"min": "min", "max": "max", "exactly": ""}[kind]
                statement = f"{ref(ident)} SubClassOf {ref(prop)} {qualifier} {count}" + (
                    f" {ref(filler)}" if filler else ""
                )
                obj = str(count)
            else:
                statement = f"{ref(ident)} SubClassOf {ref(prop)} {kind} {ref(filler)}"
                obj = filler
            add("Restriction", ident, obj, statement)

    for entity in model.get("object_properties") or []:
        ident = entity.get("id", "")
        for domain in entity.get("domain") or []:
            add("Domain", ident, domain, f"{ref(ident)} Domain {ref(domain)}")
        for range_value in entity.get("range") or []:
            add("Range", ident, range_value, f"{ref(ident)} Range {ref(range_value)}")
        for parent in entity.get("parents") or []:
            add("SubPropertyOf", ident, parent, f"{ref(ident)} SubPropertyOf {ref(parent)}")
        if entity.get("inverse"):
            inverse = entity["inverse"]
            add("InverseOf", ident, inverse, f"{ref(ident)} InverseOf {ref(inverse)}")
        for characteristic in entity.get("characteristics") or []:
            add("Characteristic", ident, characteristic, f"{ref(ident)} Characteristic {characteristic}")

    for entity in model.get("data_properties") or []:
        ident = entity.get("id", "")
        for domain in entity.get("domain") or []:
            add("Domain", ident, domain, f"{ref(ident)} Domain {ref(domain)}")
        if entity.get("range"):
            add("Range", ident, entity["range"], f"{ref(ident)} Range {entity['range']}")
        if entity.get("functional"):
            add("Characteristic", ident, "Functional", f"{ref(ident)} Characteristic Functional")

    for entity in model.get("individuals") or []:
        ident = entity.get("id", "")
        for class_id in entity.get("types") or []:
            add("ClassAssertion", ident, class_id, f"{ref(ident)} Type {ref(class_id)}")
        for assertion in entity.get("assertions") or []:
            prop = assertion.get("property", "")
            value = assertion.get("value", "")
            if assertion.get("value_type") == "iri":
                statement = f"{ref(ident)} {ref(prop)} {ref(value)}"
            else:
                statement = f'{ref(ident)} {ref(prop)} "{value}"'
            add("Assertion", ident, value, statement)

    for entity in model.get("axioms") or []:
        axiom_type = entity.get("type", "Custom")
        subject = entity.get("subject", "")
        obj = entity.get("object", "")
        if axiom_type == "Custom":
            predicate = entity.get("predicate", "")
            statement = f"{ref(subject)} {predicate or '?'} {ref(obj)}"
        else:
            statement = f"{ref(subject)} {axiom_type} {ref(obj)}"
        add(
            axiom_type,
            subject,
            obj,
            statement,
            custom=True,
            custom_id=entity.get("id", ""),
            note=entity.get("note", ""),
        )

    return axioms


def compute_stats(model: dict[str, Any]) -> dict[str, int]:
    classes = model.get("classes") or []
    object_properties = model.get("object_properties") or []
    data_properties = model.get("data_properties") or []
    individuals = model.get("individuals") or []
    restrictions = sum(len(entity.get("restrictions") or []) for entity in classes)
    annotations = sum(
        len(entity.get("annotations") or [])
        for key in ("classes", "object_properties", "data_properties", "individuals")
        for entity in model.get(key) or []
    )
    custom_axioms = len(model.get("axioms") or [])
    return {
        "classes": len(classes),
        "object_properties": len(object_properties),
        "data_properties": len(data_properties),
        "individuals": len(individuals),
        "restrictions": restrictions,
        "annotations": annotations,
        "custom_axioms": custom_axioms,
        "axioms": len(derive_axioms(model)),
    }


def validate_model(model: dict[str, Any]) -> list[str]:
    """基础完整性检查，返回中文提示列表。"""

    warnings: list[str] = []
    classes = model.get("classes") or []
    object_properties = model.get("object_properties") or []
    data_properties = model.get("data_properties") or []
    individuals = model.get("individuals") or []
    axiom_entries = model.get("axioms") or []

    class_ids = {entity.get("id") for entity in classes if entity.get("id")}
    object_ids = {entity.get("id") for entity in object_properties if entity.get("id")}
    data_ids = {entity.get("id") for entity in data_properties if entity.get("id")}
    individual_ids = {entity.get("id") for entity in individuals if entity.get("id")}
    all_ids = class_ids | object_ids | data_ids | individual_ids

    seen: set[str] = set()
    for key, label in (
        ("classes", "概念类"),
        ("object_properties", "关系"),
        ("data_properties", "函数"),
        ("individuals", "个体"),
    ):
        for entity in model.get(key) or []:
            ident = entity.get("id", "")
            if not ident:
                warnings.append(f"{label}存在缺少标识的实体")
                continue
            if ident in seen:
                warnings.append(f"标识重复：{ident}")
            seen.add(ident)
            if not re.match(r"^[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff.\-]*$", ident):
                warnings.append(f"{label}标识不合法：{ident}（仅允许字母、数字、下划线、点与连字符）")
            if not entity.get("label"):
                warnings.append(f"{label} {ident} 缺少中文标签")

    def check_refs(owner: str, values: Iterable[str], target: set[str], target_label: str) -> None:
        for value in values or []:
            if value and value not in target:
                warnings.append(f"{owner} 引用了不存在的{target_label}：{value}")

    parent_map = {
        entity.get("id"): [parent for parent in entity.get("parents") or [] if parent in class_ids]
        for entity in classes
        if entity.get("id")
    }
    visiting: set[str] = set()
    checked: set[str] = set()

    def walk_class(ident: str, trail: list[str]) -> None:
        if ident in checked:
            return
        if ident in visiting:
            warnings.append("概念类层级存在环：" + " → ".join([*trail, ident]))
            return
        visiting.add(ident)
        for parent in parent_map.get(ident, []):
            walk_class(parent, [*trail, ident])
        visiting.discard(ident)
        checked.add(ident)

    for class_id in parent_map:
        walk_class(class_id, [])

    for entity in classes:
        ident = entity.get("id", "")
        check_refs(f"概念类 {ident} 的父类", entity.get("parents"), class_ids, "概念类")
        check_refs(f"概念类 {ident} 的等价类", entity.get("equivalents"), class_ids, "概念类")
        check_refs(f"概念类 {ident} 的不相交类", entity.get("disjoints"), class_ids, "概念类")
        for restriction in entity.get("restrictions") or []:
            prop = restriction.get("on_property", "")
            if prop and prop not in object_ids | data_ids:
                warnings.append(f"概念类 {ident} 的限制引用了不存在的属性：{prop}")
            filler = restriction.get("filler", "")
            # 数据属性限制的填充是数据类型（如 xsd:string），不是概念类，不参与类存在性检查
            if (
                filler
                and restriction.get("kind") in ("some", "only")
                and filler not in class_ids
                and prop not in data_ids
                and not filler.startswith(("xsd:", "rdf:", "rdfs:", "http://", "https://"))
            ):
                warnings.append(f"概念类 {ident} 的限制填充类不存在：{filler}")

    for entity in object_properties:
        ident = entity.get("id", "")
        check_refs(f"关系 {ident} 的父属性", entity.get("parents"), object_ids, "关系")
        check_refs(f"关系 {ident} 的定义域", entity.get("domain"), class_ids, "概念类")
        check_refs(f"关系 {ident} 的值域", entity.get("range"), class_ids, "概念类")
        inverse = entity.get("inverse", "")
        if inverse and inverse not in object_ids:
            warnings.append(f"关系 {ident} 的逆属性不存在：{inverse}")

    for entity in data_properties:
        ident = entity.get("id", "")
        check_refs(f"函数 {ident} 的父属性", entity.get("parents"), data_ids, "函数")
        check_refs(f"函数 {ident} 的定义域", entity.get("domain"), class_ids, "概念类")

    for entity in individuals:
        ident = entity.get("id", "")
        check_refs(f"个体 {ident} 的类型", entity.get("types"), class_ids, "概念类")
        for assertion in entity.get("assertions") or []:
            prop = assertion.get("property", "")
            if prop and prop not in object_ids | data_ids:
                warnings.append(f"个体 {ident} 的断言属性不存在：{prop}")

    for axiom in axiom_entries:
        subject = axiom.get("subject", "")
        obj = axiom.get("object", "")
        if subject and subject not in all_ids:
            warnings.append(f"公理主语不存在：{subject}")
        if obj and axiom.get("type") not in ("Custom",) and obj not in all_ids:
            warnings.append(f"公理宾语不存在：{obj}")

    if not classes:
        warnings.append("本体尚未定义任何概念类")
    return warnings


# ---------------------------------------------------------------------------
# 导出：RDF/XML
# ---------------------------------------------------------------------------
def _namespace(iri: str) -> str:
    iri = (iri or "").strip()
    if not iri:
        iri = "https://example.org/ontology"
    if not iri.endswith(("#", "/")):
        iri += "#"
    return iri


def _entity_iri(namespace: str, ident: str) -> str:
    if ident.startswith(("http://", "https://", "urn:")):
        return ident
    return namespace + quote(ident, safe="")


def _xml_literal(value: str, lang: str = "zh") -> str:
    return xml_escape(value, {'"': "&quot;"})


def _annotation_xml_tag(prop: str) -> str | None:
    if ":" not in prop:
        return None
    prefix, local = prop.split(":", 1)
    if prefix in ("rdf", "rdfs", "owl", "xsd", "skos", "dcterms"):
        return f"{prefix}:{local}"
    return None


def model_to_rdfxml(model: dict[str, Any]) -> str:
    meta = model.get("meta") or {}
    namespace = _namespace(meta.get("iri", ""))
    ontology_iri = (meta.get("iri") or namespace).strip()
    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<rdf:RDF xmlns:rdf="{RDF}" xmlns:rdfs="{RDFS}" xmlns:owl="{OWL}" '
            f'xmlns:xsd="{XSD}" xmlns:skos="{SKOS}" xmlns:dcterms="{DCTERMS}" '
            f'xmlns:swm={quoteattr(namespace)}>'
        ),
        f'  <owl:Ontology rdf:about={quoteattr(ontology_iri)}>',
    ]
    if meta.get("name"):
        lines.append(f'    <rdfs:label xml:lang="zh">{_xml_literal(meta["name"])}</rdfs:label>')
    if meta.get("description"):
        lines.append(f'    <rdfs:comment xml:lang="zh">{_xml_literal(meta["description"])}</rdfs:comment>')
    if meta.get("version"):
        lines.append(f'    <owl:versionInfo>{_xml_literal(meta["version"])}</owl:versionInfo>')
    for annotation in meta.get("annotations") or []:
        tag = _annotation_xml_tag(annotation.get("property", ""))
        if not tag:
            continue
        value = annotation.get("value", "")
        lang = annotation.get("lang") or ""
        if value.startswith(("http://", "https://", "urn:")):
            lines.append(f'    <{tag} rdf:resource={quoteattr(value)}/>')
        else:
            lang_attr = f' xml:lang="{lang}"' if lang else ""
            lines.append(f'    <{tag}{lang_attr}>{_xml_literal(value)}</{tag}>')
    lines.append("  </owl:Ontology>")

    object_ids = {entity.get("id") for entity in model.get("object_properties") or []}
    data_ids = {entity.get("id") for entity in model.get("data_properties") or []}
    data_property_map = {entity.get("id"): entity for entity in model.get("data_properties") or []}

    for entity in model.get("classes") or []:
        ident = entity.get("id", "")
        if not ident:
            continue
        lines.append(f'  <owl:Class rdf:about={quoteattr(_entity_iri(namespace, ident))}>')
        if entity.get("label"):
            lines.append(f'    <rdfs:label xml:lang="zh">{_xml_literal(entity["label"])}</rdfs:label>')
        if entity.get("comment"):
            lines.append(f'    <rdfs:comment xml:lang="zh">{_xml_literal(entity["comment"])}</rdfs:comment>')
        for annotation in entity.get("annotations") or []:
            tag = _annotation_xml_tag(annotation.get("property", ""))
            if not tag:
                continue
            value = annotation.get("value", "")
            lang = annotation.get("lang") or ""
            lang_attr = f' xml:lang="{lang}"' if lang else ""
            if value.startswith(("http://", "https://", "urn:")):
                lines.append(f'    <{tag} rdf:resource={quoteattr(value)}{lang_attr}/>')
            else:
                lines.append(f'    <{tag}{lang_attr}>{_xml_literal(value)}</{tag}>')
        for parent in entity.get("parents") or []:
            lines.append(f'    <rdfs:subClassOf rdf:resource={quoteattr(_entity_iri(namespace, parent))}/>')
        for equivalent in entity.get("equivalents") or []:
            lines.append(f'    <owl:equivalentClass rdf:resource={quoteattr(_entity_iri(namespace, equivalent))}/>')
        for disjoint in entity.get("disjoints") or []:
            lines.append(f'    <owl:disjointWith rdf:resource={quoteattr(_entity_iri(namespace, disjoint))}/>')
        for restriction in entity.get("restrictions") or []:
            prop = restriction.get("on_property", "")
            kind = restriction.get("kind", "some")
            filler = restriction.get("filler", "")
            count = restriction.get("cardinality")
            lines.append("    <rdfs:subClassOf>")
            lines.append("      <owl:Restriction>")
            lines.append(f'        <owl:onProperty rdf:resource={quoteattr(_entity_iri(namespace, prop))}/>')
            if kind == "value":
                if prop in data_ids:
                    lines.append(
                        f'        <owl:hasValue rdf:datatype="{_expand_datatype((data_property_map.get(prop) or {}).get("range")) or XSD + "string"}">'
                        f"{_xml_literal(str(filler))}</owl:hasValue>"
                    )
                else:
                    lines.append(f'        <owl:hasValue rdf:resource={quoteattr(_entity_iri(namespace, filler))}/>')
            elif kind in ("min", "max", "exactly"):
                tag = {"min": "owl:minCardinality", "max": "owl:maxCardinality", "exactly": "owl:cardinality"}[kind]
                lines.append(f"        <{tag} rdf:datatype=\"{XSD}nonNegativeInteger\">{int(count or 0)}</{tag}>")
                if filler:
                    lines.append(f'        <owl:onClass rdf:resource={quoteattr(_entity_iri(namespace, filler))}/>')
            else:
                tag = "owl:someValuesFrom" if kind == "some" else "owl:allValuesFrom"
                lines.append(f'        <{tag} rdf:resource={quoteattr(_entity_iri(namespace, filler))}/>')
            lines.append("      </owl:Restriction>")
            lines.append("    </rdfs:subClassOf>")
        lines.append("  </owl:Class>")

    for entity in model.get("object_properties") or []:
        ident = entity.get("id", "")
        if not ident:
            continue
        lines.append(f'  <owl:ObjectProperty rdf:about={quoteattr(_entity_iri(namespace, ident))}>')
        if entity.get("label"):
            lines.append(f'    <rdfs:label xml:lang="zh">{_xml_literal(entity["label"])}</rdfs:label>')
        if entity.get("comment"):
            lines.append(f'    <rdfs:comment xml:lang="zh">{_xml_literal(entity["comment"])}</rdfs:comment>')
        for annotation in entity.get("annotations") or []:
            tag = _annotation_xml_tag(annotation.get("property", ""))
            if tag:
                value = annotation.get("value", "")
                if value.startswith(("http://", "https://", "urn:")):
                    lines.append(f'    <{tag} rdf:resource={quoteattr(value)}/>')
                else:
                    lines.append(f'    <{tag} xml:lang="{annotation.get("lang") or "zh"}">{_xml_literal(value)}</{tag}>')
        for domain in entity.get("domain") or []:
            lines.append(f'    <rdfs:domain rdf:resource={quoteattr(_entity_iri(namespace, domain))}/>')
        for range_value in entity.get("range") or []:
            lines.append(f'    <rdfs:range rdf:resource={quoteattr(_entity_iri(namespace, range_value))}/>')
        for parent in entity.get("parents") or []:
            lines.append(f'    <rdfs:subPropertyOf rdf:resource={quoteattr(_entity_iri(namespace, parent))}/>')
        if entity.get("inverse"):
            lines.append(f'    <owl:inverseOf rdf:resource={quoteattr(_entity_iri(namespace, entity["inverse"]))}/>')
        for characteristic in entity.get("characteristics") or []:
            characteristic_uri = CHARACTERISTIC_URIS.get(characteristic)
            if characteristic_uri:
                lines.append(f'    <rdf:type rdf:resource="{characteristic_uri}"/>')
        lines.append("  </owl:ObjectProperty>")

    for entity in model.get("data_properties") or []:
        ident = entity.get("id", "")
        if not ident:
            continue
        lines.append(f'  <owl:DatatypeProperty rdf:about={quoteattr(_entity_iri(namespace, ident))}>')
        if entity.get("label"):
            lines.append(f'    <rdfs:label xml:lang="zh">{_xml_literal(entity["label"])}</rdfs:label>')
        if entity.get("comment"):
            lines.append(f'    <rdfs:comment xml:lang="zh">{_xml_literal(entity["comment"])}</rdfs:comment>')
        for annotation in entity.get("annotations") or []:
            tag = _annotation_xml_tag(annotation.get("property", ""))
            if tag:
                value = annotation.get("value", "")
                if value.startswith(("http://", "https://", "urn:")):
                    lines.append(f'    <{tag} rdf:resource={quoteattr(value)}/>')
                else:
                    lines.append(f'    <{tag} xml:lang="{annotation.get("lang") or "zh"}">{_xml_literal(value)}</{tag}>')
        for domain in entity.get("domain") or []:
            lines.append(f'    <rdfs:domain rdf:resource={quoteattr(_entity_iri(namespace, domain))}/>')
        if entity.get("range"):
            datatype = _expand_datatype(entity["range"]) or XSD + "string"
            lines.append(f'    <rdfs:range rdf:resource={quoteattr(datatype)}/>')
        if entity.get("functional"):
            lines.append(f'    <rdf:type rdf:resource="{OWL}FunctionalProperty"/>')
        lines.append("  </owl:DatatypeProperty>")

    object_property_map = {entity.get("id"): entity for entity in model.get("object_properties") or []}
    for entity in model.get("individuals") or []:
        ident = entity.get("id", "")
        if not ident:
            continue
        lines.append(f'  <owl:NamedIndividual rdf:about={quoteattr(_entity_iri(namespace, ident))}>')
        if entity.get("label"):
            lines.append(f'    <rdfs:label xml:lang="zh">{_xml_literal(entity["label"])}</rdfs:label>')
        if entity.get("comment"):
            lines.append(f'    <rdfs:comment xml:lang="zh">{_xml_literal(entity["comment"])}</rdfs:comment>')
        for class_id in entity.get("types") or []:
            lines.append(f'    <rdf:type rdf:resource={quoteattr(_entity_iri(namespace, class_id))}/>')
        for assertion in entity.get("assertions") or []:
            prop = assertion.get("property", "")
            value = assertion.get("value", "")
            if not prop:
                continue
            value_type = assertion.get("value_type", "literal")
            if prop in object_ids or (value_type == "iri" and prop not in data_ids):
                target = _entity_iri(namespace, value)
                lines.append(f'    <swm:{_sanitize_id(prop)} rdf:resource={quoteattr(target)}/>')
            else:
                datatype = _expand_datatype(assertion.get("datatype")) or XSD + "string"
                lang = assertion.get("lang") or ""
                lang_attr = f' xml:lang="{lang}"' if lang else ""
                lines.append(
                    f'    <swm:{_sanitize_id(prop)}{lang_attr} rdf:datatype={quoteattr(datatype)}>'
                    f"{_xml_literal(str(value))}</swm:{_sanitize_id(prop)}>"
                )
        lines.append("  </owl:NamedIndividual>")

    for axiom in model.get("axioms") or []:
        axiom_type = axiom.get("type", "Custom")
        subject = axiom.get("subject", "")
        obj = axiom.get("object", "")
        predicate = CUSTOM_AXIOM_TYPES.get(axiom_type)
        if axiom_type == "Custom":
            predicate = _expand_property(axiom.get("predicate", ""))
        if not subject or not predicate:
            continue
        tag = _annotation_xml_tag(_compact_uri(predicate))
        if not tag:
            continue
        lines.append(f'  <rdf:Description rdf:about={quoteattr(_entity_iri(namespace, subject))}>')
        lines.append(f'    <{tag} rdf:resource={quoteattr(_entity_iri(namespace, obj))}/>')
        lines.append("  </rdf:Description>")

    lines.append("</rdf:RDF>")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 导出：Turtle
# ---------------------------------------------------------------------------
def _turtle_literal(value: str, *, lang: str = "", datatype: str = "") -> str:
    body = f'"{_escape_turtle_string(str(value))}"'
    if lang:
        return f"{body}@{lang}"
    if datatype:
        datatype_iri = _expand_datatype(datatype) or ""
        compact = _compact_uri(datatype_iri)
        if compact.startswith("xsd:"):
            return f"{body}^^{compact}"
        return f"{body}^^<{datatype_iri}>"
    return body


def _turtle_ref(ident: str) -> str:
    if not ident:
        return "?entity"
    if re.match(r"^[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff.\-]*$", ident):
        return f":{ident}"
    return f"<{ident}>"


def model_to_turtle(model: dict[str, Any]) -> str:
    meta = model.get("meta") or {}
    namespace = _namespace(meta.get("iri", ""))
    ontology_iri = (meta.get("iri") or namespace).strip() or namespace
    lines = [
        f"@prefix : <{namespace}> .",
        f"@prefix owl: <{OWL}> .",
        f"@prefix rdf: <{RDF}> .",
        f"@prefix rdfs: <{RDFS}> .",
        f"@prefix xsd: <{XSD}> .",
        f"@prefix skos: <{SKOS}> .",
        f"@prefix dcterms: <{DCTERMS}> .",
        "",
        f"<{ontology_iri}> a owl:Ontology ;",
        f'    rdfs:label "{_escape_turtle_string(meta.get("name", ""))}"@zh',
    ]
    if meta.get("description"):
        lines[-1] += " ;"
        lines.append(f'    rdfs:comment "{_escape_turtle_string(meta["description"])}"@zh')
    if meta.get("version"):
        lines[-1] += " ;"
        lines.append(f'    owl:versionInfo "{_escape_turtle_string(meta["version"])}"')
    for annotation in meta.get("annotations") or []:
        prop = _expand_property(annotation.get("property", ""))
        value = annotation.get("value", "")
        if not prop or not value:
            continue
        lines[-1] += " ;"
        if value.startswith(("http://", "https://", "urn:")):
            lines.append(f"    <{prop}> <{value}>")
        else:
            lines.append(f"    <{prop}> {_turtle_literal(value, lang=annotation.get('lang') or '')}")
    lines[-1] += " ."
    lines.append("")

    data_ids = {entity.get("id") for entity in model.get("data_properties") or []}
    object_ids = {entity.get("id") for entity in model.get("object_properties") or []}

    for entity in model.get("classes") or []:
        ident = entity.get("id", "")
        parts: list[str] = ["a owl:Class"]
        if entity.get("label"):
            parts.append(f'rdfs:label "{_escape_turtle_string(entity["label"])}"@zh')
        if entity.get("comment"):
            parts.append(f'rdfs:comment "{_escape_turtle_string(entity["comment"])}"@zh')
        for annotation in entity.get("annotations") or []:
            prop = annotation.get("property", "")
            value = annotation.get("value", "")
            ref = _expand_property(prop)
            if value.startswith(("http://", "https://", "urn:")):
                parts.append(f"<{ref}> <{value}>")
            else:
                parts.append(f"<{ref}> {_turtle_literal(value, lang=annotation.get('lang') or '')}")
        for parent in entity.get("parents") or []:
            parts.append(f"rdfs:subClassOf {_turtle_ref(parent)}")
        for equivalent in entity.get("equivalents") or []:
            parts.append(f"owl:equivalentClass {_turtle_ref(equivalent)}")
        for disjoint in entity.get("disjoints") or []:
            parts.append(f"owl:disjointWith {_turtle_ref(disjoint)}")
        for restriction in entity.get("restrictions") or []:
            prop = restriction.get("on_property", "")
            kind = restriction.get("kind", "some")
            filler = restriction.get("filler", "")
            count = restriction.get("cardinality") or 0
            expression = ["a owl:Restriction", f"owl:onProperty {_turtle_ref(prop)}"]
            if kind == "value":
                if prop in data_ids:
                    expression.append(f'owl:hasValue {_turtle_literal(str(filler))}')
                else:
                    expression.append(f"owl:hasValue {_turtle_ref(filler)}")
            elif kind in ("min", "max", "exactly"):
                qualifier = {"min": "owl:minCardinality", "max": "owl:maxCardinality", "exactly": "owl:cardinality"}[kind]
                expression.append(f'{qualifier} "{int(count)}"^^xsd:nonNegativeInteger')
                if filler:
                    expression.append(f"owl:onClass {_turtle_ref(filler)}")
            else:
                qualifier = "owl:someValuesFrom" if kind == "some" else "owl:allValuesFrom"
                expression.append(f"{qualifier} {_turtle_ref(filler)}")
            parts.append("rdfs:subClassOf [ " + " ; ".join(expression) + " ]")
        lines.append(f"{_turtle_ref(ident)} " + " ;\n    ".join(parts) + " .")
        lines.append("")

    for entity in model.get("object_properties") or []:
        ident = entity.get("id", "")
        types = ["owl:ObjectProperty"]
        for characteristic in entity.get("characteristics") or []:
            uri = CHARACTERISTIC_URIS.get(characteristic)
            if uri:
                types.append(_compact_uri(uri))
        parts = ["a " + ", ".join(types)]
        if entity.get("label"):
            parts.append(f'rdfs:label "{_escape_turtle_string(entity["label"])}"@zh')
        if entity.get("comment"):
            parts.append(f'rdfs:comment "{_escape_turtle_string(entity["comment"])}"@zh')
        for annotation in entity.get("annotations") or []:
            ref = _expand_property(annotation.get("property", ""))
            value = annotation.get("value", "")
            if value.startswith(("http://", "https://", "urn:")):
                parts.append(f"<{ref}> <{value}>")
            else:
                parts.append(f"<{ref}> {_turtle_literal(value, lang=annotation.get('lang') or '')}")
        for domain in entity.get("domain") or []:
            parts.append(f"rdfs:domain {_turtle_ref(domain)}")
        for range_value in entity.get("range") or []:
            parts.append(f"rdfs:range {_turtle_ref(range_value)}")
        for parent in entity.get("parents") or []:
            parts.append(f"rdfs:subPropertyOf {_turtle_ref(parent)}")
        if entity.get("inverse"):
            parts.append(f"owl:inverseOf {_turtle_ref(entity['inverse'])}")
        lines.append(f"{_turtle_ref(ident)} " + " ;\n    ".join(parts) + " .")
        lines.append("")

    for entity in model.get("data_properties") or []:
        ident = entity.get("id", "")
        types = ["owl:DatatypeProperty"]
        if entity.get("functional"):
            types.append("owl:FunctionalProperty")
        parts = ["a " + ", ".join(types)]
        if entity.get("label"):
            parts.append(f'rdfs:label "{_escape_turtle_string(entity["label"])}"@zh')
        if entity.get("comment"):
            parts.append(f'rdfs:comment "{_escape_turtle_string(entity["comment"])}"@zh')
        for annotation in entity.get("annotations") or []:
            ref = _expand_property(annotation.get("property", ""))
            value = annotation.get("value", "")
            if value.startswith(("http://", "https://", "urn:")):
                parts.append(f"<{ref}> <{value}>")
            else:
                parts.append(f"<{ref}> {_turtle_literal(value, lang=annotation.get('lang') or '')}")
        for domain in entity.get("domain") or []:
            parts.append(f"rdfs:domain {_turtle_ref(domain)}")
        if entity.get("range"):
            datatype_iri = _expand_datatype(entity["range"]) or XSD + "string"
            compact = _compact_uri(datatype_iri)
            if compact.startswith(("xsd:", "rdf:")):
                parts.append(f"rdfs:range {compact}")
            else:
                parts.append(f"rdfs:range <{datatype_iri}>")
        lines.append(f"{_turtle_ref(ident)} " + " ;\n    ".join(parts) + " .")
        lines.append("")

    for entity in model.get("individuals") or []:
        ident = entity.get("id", "")
        types = ["owl:NamedIndividual"] + [ _turtle_ref(class_id) for class_id in entity.get("types") or [] ]
        parts = ["a " + ", ".join(types)]
        if entity.get("label"):
            parts.append(f'rdfs:label "{_escape_turtle_string(entity["label"])}"@zh')
        if entity.get("comment"):
            parts.append(f'rdfs:comment "{_escape_turtle_string(entity["comment"])}"@zh')
        for annotation in entity.get("annotations") or []:
            ref = _expand_property(annotation.get("property", ""))
            value = annotation.get("value", "")
            if value.startswith(("http://", "https://", "urn:")):
                parts.append(f"<{ref}> <{value}>")
            else:
                parts.append(f"<{ref}> {_turtle_literal(value, lang=annotation.get('lang') or '')}")
        for assertion in entity.get("assertions") or []:
            prop = assertion.get("property", "")
            value = assertion.get("value", "")
            if not prop:
                continue
            if assertion.get("value_type") == "iri" or prop in object_ids:
                parts.append(f"{_turtle_ref(prop)} {_turtle_ref(value)}")
            else:
                parts.append(
                    f"{_turtle_ref(prop)} "
                    f"{_turtle_literal(str(value), lang=assertion.get('lang') or '', datatype=assertion.get('datatype') or '')}"
                )
        lines.append(f"{_turtle_ref(ident)} " + " ;\n    ".join(parts) + " .")
        lines.append("")

    for axiom in model.get("axioms") or []:
        axiom_type = axiom.get("type", "Custom")
        subject = axiom.get("subject", "")
        obj = axiom.get("object", "")
        predicate = CUSTOM_AXIOM_TYPES.get(axiom_type)
        if axiom_type == "Custom":
            predicate = _expand_property(axiom.get("predicate", ""))
        if not subject or not predicate:
            continue
        lines.append(f"{_turtle_ref(subject)} <{predicate}> {_turtle_ref(obj)} .")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
