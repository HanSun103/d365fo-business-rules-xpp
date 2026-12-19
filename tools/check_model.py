"""Static checks on the X++ model. This is not a compiler.

It catches what can be checked without Dynamics 365: broken metadata XML, missing
project entries, unbalanced code, and references to fields, enum values, labels,
methods or objects that do not exist. Field names of standard tables come from
Microsoft's published Common Data Model (see standard_fields.json).

Every check covers every model: each product model and the test model that depends on it.
The second product model builds on the first, so names are checked across all of them.

    python tools/check_model.py            run the checks
    python tools/check_model.py --write    refresh the readable copies in xpp/
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCTS = ("OpeningBalanceMigration", "PayRules")
MODELS = {name: ROOT / "Metadata" / name / name for product in PRODUCTS for name in (product, product + "Test")}
READABLE = ROOT / "xpp"
# Object prefix, which is also the label file id -> the page its rule codes come from, and what a code looks like.
RULE_PAGES = {"OBM": ("RULES.md", r"\b[TIB]0\d\b"), "PRL": ("PAY_RULES.md", r"\bP0\d\b")}
OWN = "(?:" + "|".join(RULE_PAGES) + ")"
SYSTEM_FIELDS = {"RecId", "DataAreaId", "TableId", "Partition", "RecVersion",
                 "CreatedBy", "CreatedDateTime", "ModifiedBy", "ModifiedDateTime"}
PAIRS = {")": "(", "]": "[", "}": "{"}


def without_namespaces(root: ET.Element) -> ET.Element:
    """Menu items carry a default namespace, other objects do not."""
    for node in root.iter():
        node.tag = node.tag.rpartition("}")[2]
    return root


class Model:
    """The objects of all models, read from the metadata XML."""

    def __init__(self) -> None:
        self.files = sorted(p for folder in MODELS.values() for p in folder.glob("Ax*/*.xml"))
        self.test_names = {p.stem for p in self.files if p.parents[1].name.endswith("Test")}
        self.trees = {p: without_namespaces(ET.parse(p).getroot()) for p in self.files}
        self.objects = {(p.parent.name, p.stem): r for p, r in self.trees.items()}
        standard = json.loads((ROOT / "tools" / "standard_fields.json").read_text("utf-8"))
        self.fields = {t: set(v["fields"]) for t, v in standard["tables"].items()}
        for kind in ("AxTable", "AxDataEntityView"):
            for name, root in self.of_kind(kind):
                self.fields[name] = {f.findtext("Name") for f in root.find("Fields")}
        self.enums = {name: {v.findtext("Name") for v in root.find("EnumValues")}
                      for name, root in self.of_kind("AxEnum")}
        self.methods = {name: {m.findtext("Name") for m in root.iter("Method")}
                        for kind in ("AxClass", "AxTable") for name, root in self.of_kind(kind)}
        self.names = {name for _, name in self.objects}

    def of_kind(self, kind: str):
        return [(n, r) for (k, n), r in self.objects.items() if k == kind]

    def sources(self):
        """Yield (object, method, source) for every piece of X++."""
        for (kind, name), root in self.objects.items():
            if kind not in ("AxClass", "AxTable", "AxDataEntityView"):
                continue
            code = root.find("SourceCode")
            if code is None:
                continue
            yield name, "declaration", code.findtext("Declaration") or ""
            for method in code.iter("Method"):
                yield name, method.findtext("Name"), method.findtext("Source") or ""


def strip_code(source: str) -> str:
    """Remove comments and the content of string literals."""
    token = r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
    return re.sub(token, lambda m: " " if m[0][0] == "/" else '""', source, flags=re.S)


def check_files(model: Model) -> list[str]:
    errors = []
    for path, root in model.trees.items():
        if root.findtext("Name") != path.stem:
            errors.append(f"{path.name}: <Name> is {root.findtext('Name')}")
        if b"\r" in path.read_bytes():
            errors.append(f"{path.name}: has CRLF line endings")
    for name, folder in MODELS.items():
        project = ROOT / "Projects" / name / f"{name}.rnrproj"
        listed = set(re.findall(r'<Content Include="([^"]+)"', project.read_text("utf-8-sig")))
        actual = {f"{p.parent.name}\\{p.stem}" for p in model.files if folder in p.parents}
        errors += [f"{project.name} does not list {x}" for x in sorted(actual - listed)]
        errors += [f"{project.name} lists missing {x}" for x in sorted(listed - actual)]
        if not (ROOT / "Metadata" / name / "Descriptor" / f"{name}.xml").is_file():
            errors.append(f"{name} has no descriptor")
    return errors


def check_balance(model: Model) -> list[str]:
    errors = []
    for name, method, source in model.sources():
        stack = []
        for char in strip_code(source):
            if char in "([{":
                stack.append(char)
            elif char in PAIRS and (not stack or stack.pop() != PAIRS[char]):
                errors.append(f"{name}.{method}: unbalanced {char}")
                break
        else:
            if stack:
                errors.append(f"{name}.{method}: unclosed {stack[-1]}")
    return errors


def buffers(code: str, tables: set[str]) -> dict[str, str]:
    """Map table buffer variable names to their table."""
    found = {}
    for match in re.finditer(r"\b(\w+)[ \t]+(\w+(?:[ \t]*,[ \t]*\w+(?![ \t]+\w))*)[ \t]*(?=[;=,)\n])", code):
        if match[1] in tables:
            for variable in re.split(r"\s*,\s*", match[2]):
                found[variable.lower()] = match[1]
    return found


def check_references(model: Model) -> list[str]:
    errors = []
    known = {t: {f.lower() for f in fields} | {f.lower() for f in SYSTEM_FIELDS}
             for t, fields in model.fields.items()}
    declared = {n: s for n, m, s in model.sources() if m == "declaration"}
    for name, method, source in model.sources():
        where = f"{name}.{method}"
        code = strip_code(source)
        variables = buffers(strip_code(declared[name]), set(known)) | buffers(code, set(known))
        if name in known:
            variables["this"] = name
        for variable, field in re.findall(r"\b(\w+)\.(\w+)\b(?!\s*\()", code):
            table = variables.get(variable.lower())
            if table and field.lower() not in known[table]:
                errors.append(f"{where}: {table} has no field {field}")
        for table, field in re.findall(r"\bfield(?:Num|Str)\((\w+),\s*(\w+)\)", code, re.I):
            if table in known and field.lower() not in known[table]:
                errors.append(f"{where}: {table} has no field {field}")
        for owner, member in re.findall(rf"\b({OWN}\w+)::(\w+)", code):
            members = model.enums.get(owner) or model.methods.get(owner, set())
            if member not in members:
                errors.append(f"{where}: {owner}::{member} does not exist")
        words = set(re.findall(rf"\b{OWN}[A-Z]\w+", code))
        for word in words - model.names:
            errors.append(f"{where}: unknown object {word}")
        if name not in model.test_names:
            for word in words & model.test_names:
                errors.append(f"{where}: product code uses test object {word}")
        for owner, member in re.findall(rf"\bmethodStr\(({OWN}\w+),\s*(\w+)\)", code, re.I):
            if member not in model.methods.get(owner, set()):
                errors.append(f"{where}: {owner} has no method {member}")
    return errors


def check_metadata(model: Model) -> list[str]:
    errors = []
    for name, root in model.of_kind("AxTable") + model.of_kind("AxDataEntityView"):
        fields = model.fields[name] | SYSTEM_FIELDS
        for part in ("FieldGroups", "Indexes", "Keys"):
            for node in root.iterfind(f"{part}//DataField"):
                if node.text not in fields:
                    errors.append(f"{name}: {part} uses missing field {node.text}")
        for relation in root.iterfind("Relations/AxTableRelation"):
            other = model.fields.get(relation.findtext("RelatedTable"))
            for constraint in relation.iterfind("Constraints/AxTableRelationConstraint"):
                if constraint.findtext("Field") not in fields:
                    errors.append(f"{name}: relation uses missing field {constraint.findtext('Field')}")
                related = constraint.findtext("RelatedField")
                if other and related not in other | SYSTEM_FIELDS:
                    errors.append(f"{name}: relation uses missing related field {related}")
    for name, root in model.of_kind("AxDataEntityView"):
        staging = root.findtext("DataManagementStagingTable")
        missing = model.fields[name] - model.fields.get(staging, set())
        errors += [f"{staging}: staging table lacks {f}" for f in sorted(missing)]
        for field in root.find("Fields"):
            source, column = field.findtext("DataSource"), field.findtext("DataField")
            if source and column not in model.fields.get(source, set()) | SYSTEM_FIELDS:
                errors.append(f"{name}: maps missing field {source}.{column}")
    for (kind, name), root in model.objects.items():
        for tag in ("ExtendedDataType", "EnumType", "DataManagementStagingTable", "Object", "ObjectName"):
            for node in root.iter(tag):
                if re.match(OWN, node.text or "") and node.text not in model.names:
                    errors.append(f"{name}: {tag} {node.text} does not exist")
    return errors


def check_labels(model: Model) -> list[str]:
    """A label may be used from any model, so the second model can reuse a text of the first."""
    defined = {f"@{path.name.split('.')[0]}:{label}"
               for folder in MODELS.values() for path in folder.glob("AxLabelFile/LabelResources/en-US/*.label.txt")
               for label in re.findall(r"^([A-Za-z]\w*)=", path.read_text("utf-8-sig"), re.M)}
    used = set()
    for path in model.files:
        used |= set(re.findall(rf"@{OWN}:\w+", path.read_text("utf-8-sig")))
    return ([f"label {x} is not defined" for x in sorted(used - defined)]
            + [f"label {x} is never used" for x in sorted(defined - used)])


def check_rule_codes(model: Model) -> list[str]:
    errors = []
    for prefix, (page, pattern) in RULE_PAGES.items():
        rules = set(re.findall(pattern, (ROOT / "docs" / page).read_text("utf-8")))
        code = "\n".join(s for n, _, s in model.sources() if n.startswith(prefix) and n not in model.test_names)
        used = set(re.findall(pattern, re.sub(r"//[^\n]*", "", code)))
        errors += [f"rule {c} is in only one of {page} and the {prefix} X++" for c in sorted(rules ^ used)]
    return errors


def readable_copies(model: Model) -> dict[str, str]:
    """Plain .xpp text per class and table with code, for reading on GitHub."""
    parts: dict[str, list[str]] = {}
    for name, _, source in model.sources():
        parts.setdefault(name, []).append(source.strip("\n"))
    copies = {}
    for name, (declaration, *methods) in parts.items():
        if not methods:
            continue
        head, _, _ = declaration.rstrip().rpartition("}")
        copies[f"{name}.xpp"] = head.rstrip() + "\n\n" + "\n\n".join(m.rstrip() for m in methods) + "\n}\n"
    return copies


def check_readable(model: Model, write: bool) -> list[str]:
    copies = readable_copies(model)
    if write:
        READABLE.mkdir(exist_ok=True)
        for old in READABLE.glob("*.xpp"):
            old.unlink()
        for name, text in copies.items():
            (READABLE / name).write_bytes(text.encode("utf-8"))
    current = {p.name: p.read_bytes().decode("utf-8") for p in READABLE.glob("*.xpp")}
    return [f"xpp/{n} is out of date, run with --write"
            for n in sorted(set(copies) | set(current)) if copies.get(n) != current.get(n)]


def main() -> int:
    model = Model()
    checks = {
        "metadata files and project": check_files(model),
        "balanced code": check_balance(model),
        "references": check_references(model),
        "indexes, relations, entities": check_metadata(model),
        "labels": check_labels(model),
        "rule codes match RULES.md, PAY_RULES.md": check_rule_codes(model),
        "readable copies": check_readable(model, "--write" in sys.argv),
    }
    for title, errors in checks.items():
        print(f"{'FAIL' if errors else 'ok':5}{title}")
        for error in errors:
            print(f"       {error}")
    counts = ", ".join(f"{sum(folder in p.parents for p in model.files)} in {name}" for name, folder in MODELS.items())
    print(f"{len(model.files)} objects checked ({counts}). These are static checks, not a compile.")
    return 1 if any(checks.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
