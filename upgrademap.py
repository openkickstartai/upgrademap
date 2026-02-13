"""UpgradeMap — Personalized dependency upgrade impact analyzer."""
import ast
import os
from dataclasses import dataclass, field


@dataclass
class SymbolInfo:
    name: str
    kind: str
    params: list = field(default_factory=list)


@dataclass
class BreakingChange:
    symbol: str
    change_type: str
    detail: str


@dataclass
class Usage:
    filepath: str
    line: int
    symbol: str


@dataclass
class Impact:
    usage: Usage
    change: BreakingChange


@dataclass
class ImpactReport:
    total_usages: int
    affected_count: int
    affected_files: list
    impacts: list


def extract_api(source):
    """Extract public symbols and their signatures from Python source."""
    api = {}
    for node in ast.iter_child_nodes(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and not node.name.startswith('_'):
            params = [a.arg for a in node.args.args]
            api[node.name] = SymbolInfo(node.name, 'function', params)
        elif isinstance(node, ast.ClassDef) and not node.name.startswith('_'):
            api[node.name] = SymbolInfo(node.name, 'class')
            for item in ast.iter_child_nodes(node):
                if isinstance(item, ast.FunctionDef) and not item.name.startswith('_'):
                    params = [a.arg for a in item.args.args if a.arg != 'self']
                    key = f"{node.name}.{item.name}"
                    api[key] = SymbolInfo(key, 'method', params)
    return api


def diff_api(old_api, new_api):
    """Compute breaking changes between two API versions."""
    changes = []
    for name, old_sym in old_api.items():
        if name not in new_api:
            changes.append(BreakingChange(name, 'removed', f"'{name}' was removed"))
        elif old_sym.params != new_api[name].params:
            removed = set(old_sym.params) - set(new_api[name].params)
            for p in removed:
                changes.append(BreakingChange(
                    name, 'param_removed', f"Param '{p}' removed from '{name}'"))
            if not removed:
                changes.append(BreakingChange(
                    name, 'signature_changed', f"Signature of '{name}' changed"))
    return changes


def scan_source(source, filepath, package):
    """Find all usages of a package in a single source string."""
    tree = ast.parse(source)
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module == package or node.module.startswith(package + '.'):
                for alias in node.names:
                    imported[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == package or alias.name.startswith(package + '.'):
                    imported[alias.asname or alias.name] = alias.name
    usages, call_ids = [], set()
    nodes = list(ast.walk(tree))
    for node in nodes:
        if isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in imported:
                usages.append(Usage(filepath, node.lineno, imported[fn.id]))
                call_ids.add(id(fn))
            elif isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
                if fn.value.id in imported:
                    qual = f"{imported[fn.value.id]}.{fn.attr}"
                    usages.append(Usage(filepath, node.lineno, qual))
                    call_ids.add(id(fn.value))
    for node in nodes:
        if isinstance(node, ast.Name) and node.id in imported:
            if id(node) not in call_ids:
                usages.append(Usage(filepath, node.lineno, imported[node.id]))
    return usages


def scan_directory(dirpath, package):
    """Recursively scan all .py files in a directory."""
    usages = []
    for root, _, files in os.walk(dirpath):
        for fname in files:
            if fname.endswith('.py'):
                path = os.path.join(root, fname)
                with open(path, encoding='utf-8') as fh:
                    usages.extend(scan_source(fh.read(), path, package))
    return usages


def analyze_impact(changes, usages):
    """Cross-reference breaking changes with actual code usages."""
    cmap = {c.symbol: c for c in changes}
    impacts = []
    for u in usages:
        if u.symbol in cmap:
            impacts.append(Impact(u, cmap[u.symbol]))
        else:
            for sym, ch in cmap.items():
                if u.symbol.startswith(sym + '.') or sym.startswith(u.symbol + '.'):
                    impacts.append(Impact(u, ch))
                    break
    files = sorted({i.usage.filepath for i in impacts})
    return ImpactReport(len(usages), len(impacts), files, impacts)


def format_report(report):
    """Render an ImpactReport as human-readable text."""
    sep = "=" * 50
    lines = [sep, "  UpgradeMap Impact Report", sep,
             f"Total usages:    {report.total_usages}",
             f"Affected usages: {report.affected_count}",
             f"Affected files:  {len(report.affected_files)}", "-" * 50]
    for imp in report.impacts:
        u = imp.usage
        lines.append(f"  {u.filepath}:{u.line} \u2014 {u.symbol}")
        lines.append(f"    \u26a0  {imp.change.detail}")
    if not report.impacts:
        lines.append("  \u2705 No breaking changes affect your codebase!")
    lines.append(sep)
    return "\n".join(lines)
