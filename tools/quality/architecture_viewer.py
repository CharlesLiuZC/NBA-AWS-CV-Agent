#!/usr/bin/env python3
"""Build and optionally open a dependency-free architecture/code viewer.

The generated HTML contains its CSS, JavaScript, graph data, and first-party
Python sources.  It therefore works from ``file://`` without Mermaid, Graphviz,
an npm install, or a server.  Clicking a module or dependency opens the relevant
repository-relative source with line numbers in the right-hand pane.

Examples::

    python tools/quality/architecture_viewer.py --repo . --open
    python tools/quality/architecture_viewer.py --repo . --check
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
import webbrowser
from pathlib import Path
from typing import Any, Mapping, Sequence

if __package__:
    from .check_dependencies import DEFAULT_RULES, load_rules, scan
else:  # direct script execution from a checkout
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from check_dependencies import DEFAULT_RULES, load_rules, scan  # type: ignore


SCHEMA_VERSION = "quality.architecture.v1"
DEFAULT_OUTPUT = Path("artifacts/quality/architecture.html")
DEFAULT_GRAPH = Path("artifacts/quality/architecture.json")
MAX_SOURCE_BYTES = 250_000


def _posix(path: str | Path) -> str:
    return str(path).replace("\\", "/")


def _read_source(repo: Path, rel: str) -> dict[str, Any]:
    path = repo / rel
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return {"content": "", "error": f"{type(exc).__name__}: {exc}", "line_count": 0, "truncated": False}
    truncated = len(raw) > MAX_SOURCE_BYTES
    if truncated:
        raw = raw[:MAX_SOURCE_BYTES]
    text = raw.decode("utf-8", errors="replace")
    return {
        "content": text,
        "error": None,
        "line_count": text.count("\n") + (1 if text else 0),
        "truncated": truncated,
    }


def _metadata(rules: Mapping[str, Any], group: str) -> dict[str, Any]:
    all_metadata = rules.get("group_metadata", {})
    value = all_metadata.get(group, {}) if isinstance(all_metadata, Mapping) else {}
    return dict(value) if isinstance(value, Mapping) else {}


def _build_nodes(
    repo: Path, rules: Mapping[str, Any], report: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    violation_groups = {
        str(item.get("source_group"))
        for item in report.get("violations", [])
        if isinstance(item, Mapping)
    }
    nodes: list[dict[str, Any]] = []
    source_map: dict[str, Any] = {}
    groups = report.get("groups", [])
    for group_record in groups if isinstance(groups, list) else []:
        if not isinstance(group_record, Mapping):
            continue
        name = str(group_record.get("name", ""))
        files = sorted(str(value) for value in group_record.get("files", []) if isinstance(value, str))
        metadata = _metadata(rules, name)
        interfaces = [
            str(value) for value in metadata.get("public_interfaces", [])
            if isinstance(value, str)
        ]
        entrypoint = next((value for value in interfaces if value in files), files[0] if files else None)
        nodes.append({
            "id": name,
            "label": str(metadata.get("label", name)),
            "role": str(metadata.get("role", "module")),
            "description": str(metadata.get("description", "")),
            "public_interfaces": interfaces,
            "entrypoint": entrypoint,
            "files": files,
            "file_count": len(files),
            "status": "FAIL" if name in violation_groups else "PASS",
        })
        for rel in files:
            source_map.setdefault(rel, _read_source(repo, rel))
    return nodes, source_map


def _build_actual_edges(
    repo: Path, report: Mapping[str, Any], source_map: dict[str, Any],
) -> list[dict[str, Any]]:
    actual_edges = []
    for edge in report.get("dependencies", []):
        if not isinstance(edge, Mapping):
            continue
        evidence = []
        for item in edge.get("evidence", []):
            if not isinstance(item, Mapping):
                continue
            source = str(item.get("source", ""))
            line = int(item.get("line", 1))
            evidence.append({
                "source": source,
                "line": line,
                "imported": str(item.get("imported", "")),
                "target": item.get("target"),
            })
            if source and source not in source_map:
                source_map[source] = _read_source(repo, source)
        actual_edges.append({
            "source": str(edge.get("source_group", "")),
            "target": str(edge.get("target_group", "")),
            "count": int(edge.get("count", 0)),
            "evidence": sorted(evidence, key=lambda item: (item["source"], item["line"], item["imported"])),
        })
    return actual_edges


def _build_permitted_edges(
    rules: Mapping[str, Any], nodes: list[dict[str, Any]],
) -> list[dict[str, str]]:
    permitted_edges: list[dict[str, str]] = []
    configured_rules = rules.get("rules", {})
    node_ids = {node["id"] for node in nodes}
    if isinstance(configured_rules, Mapping):
        for source in sorted(node_ids):
            rule = configured_rules.get(source, {})
            allowed = rule.get("allow", []) if isinstance(rule, Mapping) else []
            for target in sorted(str(value) for value in allowed if str(value) in node_ids and str(value) != source):
                permitted_edges.append({"source": source, "target": target})
    return permitted_edges


def build_model(repo: Path, rules_path: Path = DEFAULT_RULES) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the portable graph and embedded source map."""
    repo = repo.resolve()
    rules = load_rules(rules_path)
    report = scan(repo, rules_path)
    nodes, source_map = _build_nodes(repo, rules, report)
    actual_edges = _build_actual_edges(repo, report, source_map)
    permitted_edges = _build_permitted_edges(rules, nodes)

    graph = {
        "schema_version": SCHEMA_VERSION,
        "status": report.get("status"),
        "rules_sha256": report.get("rules_sha256"),
        "summary": {
            "modules": len(nodes),
            "files_scanned": report.get("files_scanned"),
            "imports_scanned": report.get("imports_scanned"),
            "violations": len(report.get("violations", [])),
            "source_root_cycles": len(report.get("source_root_cycles", [])),
            "external_dependencies": len(report.get("external_dependencies", [])),
        },
        "nodes": sorted(nodes, key=lambda item: item["id"]),
        "actual_edges": sorted(actual_edges, key=lambda item: (item["source"], item["target"])),
        "permitted_edges": permitted_edges,
        "violations": report.get("violations", []),
        "cycle_scope": report.get("cycle_scope"),
        "source_root_cycles": report.get("source_root_cycles", []),
        "external_dependencies": report.get("external_dependencies", []),
        "rules": rules.get("rules", {}),
        "path_groups": rules.get("path_groups", []),
    }
    return graph, dict(sorted(source_map.items()))


def _script_json(value: object) -> str:
    # Prevent source code containing </script> from terminating the data block.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).replace("</", "<\\/")


def render_html(graph: Mapping[str, Any], source_map: Mapping[str, Any]) -> str:
    graph_json = _script_json(graph)
    source_json = _script_json(source_map)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NBA-AWS Architecture</title>
<style>
:root {{ color-scheme: light; --ink:#17212b; --muted:#66737f; --line:#cbd3da; --paper:#f5f7f8; --panel:#ffffff; --blue:#2166ac; --teal:#188977; --gold:#b57412; --red:#b63d34; --violet:#7757a5; }}
* {{ box-sizing:border-box; }}
html,body {{ width:100%; height:100%; margin:0; overflow:hidden; font-family:Inter,Segoe UI,Arial,sans-serif; color:var(--ink); background:var(--paper); letter-spacing:0; }}
button,input,select {{ font:inherit; letter-spacing:0; }}
.app {{ display:grid; grid-template-rows:52px 1fr; height:100%; }}
.toolbar {{ display:flex; align-items:center; gap:10px; padding:0 14px; border-bottom:1px solid var(--line); background:#fff; min-width:0; }}
.brand {{ font-weight:720; font-size:15px; margin-right:8px; white-space:nowrap; }}
.summary {{ color:var(--muted); font-size:12px; white-space:nowrap; }}
.spacer {{ flex:1; }}
.search {{ width:min(280px,28vw); height:32px; border:1px solid #b9c3cb; padding:0 9px; border-radius:5px; background:#fff; }}
.toggle {{ display:flex; align-items:center; gap:6px; font-size:12px; color:#394854; white-space:nowrap; }}
.status {{ padding:4px 8px; border-radius:4px; font-size:11px; font-weight:700; border:1px solid #9fc6b9; background:#e9f5f1; color:#176956; }}
.status.fail {{ border-color:#dfaaa5; background:#faecea; color:#8d2922; }}
.main {{ display:grid; grid-template-columns:minmax(480px,1.45fr) minmax(360px,0.85fr); min-height:0; }}
.canvas {{ position:relative; min-width:0; overflow:auto; background:#f7f9fa; border-right:1px solid var(--line); }}
#graph {{ width:100%; height:100%; min-height:620px; display:block; }}
.edge {{ fill:none; stroke:#75828d; stroke-width:1.6; marker-end:url(#arrow); }}
.edge.permitted {{ stroke:#aeb8c0; stroke-dasharray:5 5; stroke-width:1.1; opacity:.48; }}
.edge.hidden {{ display:none; }}
.edge-hit {{ fill:none; stroke:transparent; stroke-width:14; cursor:pointer; }}
.edge-label {{ font-size:10px; fill:#56636e; pointer-events:none; }}
.node {{ cursor:pointer; outline:none; }}
.node rect {{ rx:6; fill:#fff; stroke:#84929e; stroke-width:1.3; }}
.node:hover rect,.node:focus rect,.node.selected rect {{ stroke:#17212b; stroke-width:2.2; }}
.node[data-role="deep-module"] rect {{ fill:#edf7f4; stroke:var(--teal); }}
.node[data-role="contract"] rect {{ fill:#fff6df; stroke:var(--gold); }}
.node[data-role="infrastructure"] rect {{ fill:#eef3f8; stroke:var(--blue); }}
.node[data-role="application"] rect {{ fill:#f4eff9; stroke:var(--violet); }}
.node[data-role="output"] rect {{ fill:#f8f0eb; stroke:#a65d38; }}
.node.fail rect {{ fill:#faecea; stroke:var(--red); }}
.node-title {{ font-size:13px; font-weight:700; fill:#17212b; pointer-events:none; }}
.node-meta {{ font-size:10px; fill:#60707c; pointer-events:none; }}
.panel {{ min-width:0; min-height:0; display:grid; grid-template-rows:auto auto 1fr; background:var(--panel); }}
.detail {{ padding:14px 16px 10px; border-bottom:1px solid var(--line); min-height:112px; max-height:39vh; overflow:auto; }}
.detail h1 {{ margin:0 0 5px; font-size:18px; line-height:1.25; }}
.detail p {{ margin:5px 0 9px; font-size:12px; line-height:1.5; color:#42515d; }}
.kicker {{ color:var(--muted); font-size:10px; text-transform:uppercase; }}
.chips {{ display:flex; flex-wrap:wrap; gap:5px; }}
.chip {{ appearance:none; border:1px solid #bdc7ce; background:#fff; color:#263640; padding:4px 7px; border-radius:4px; font-size:11px; cursor:pointer; max-width:100%; overflow:hidden; text-overflow:ellipsis; }}
.chip:hover {{ border-color:#566977; }}
.filebar {{ display:grid; grid-template-columns:1fr auto; gap:8px; padding:8px 10px; border-bottom:1px solid var(--line); background:#f7f9fa; }}
.filebar select {{ min-width:0; height:30px; border:1px solid #bdc7ce; border-radius:4px; background:#fff; padding:0 6px; }}
.linejump {{ width:76px; height:30px; border:1px solid #bdc7ce; border-radius:4px; padding:0 6px; }}
.source {{ min-height:0; overflow:auto; background:#17212b; color:#e9eff3; font-family:Cascadia Code,Consolas,monospace; font-size:11px; line-height:1.55; tab-size:4; }}
.source-line {{ display:block; min-height:17px; white-space:pre; padding-right:12px; }}
.source-line::before {{ content:attr(data-line); display:inline-block; width:52px; margin-right:12px; padding-right:9px; text-align:right; color:#7f919f; border-right:1px solid #35434e; user-select:none; }}
.source-line.focus {{ background:#514a28; color:#fff; }}
.empty {{ padding:22px; color:#9eb0bd; }}
@media (max-width:900px) {{ .main {{ grid-template-columns:1fr; grid-template-rows:54% 46%; }} .canvas {{ border-right:0; border-bottom:1px solid var(--line); }} .summary {{ display:none; }} .search {{ width:34vw; }} }}
</style>
</head>
<body>
<div class="app">
  <header class="toolbar">
    <div class="brand">NBA-AWS Architecture</div>
    <div class="summary" id="summary"></div>
    <div class="spacer"></div>
    <label class="toggle"><input id="allowedToggle" type="checkbox"> Allowed edges</label>
    <input class="search" id="search" type="search" placeholder="Filter modules or files" aria-label="Filter modules or files">
    <div class="status" id="status"></div>
  </header>
  <main class="main">
    <section class="canvas" aria-label="Module dependency graph"><svg id="graph" viewBox="0 0 1180 760" role="img"></svg></section>
    <aside class="panel">
      <section class="detail" id="detail"></section>
      <div class="filebar"><select id="fileSelect" aria-label="Source file"></select><input class="linejump" id="lineJump" type="number" min="1" value="1" aria-label="Line"></div>
      <div class="source" id="source"><div class="empty">Select a module.</div></div>
    </aside>
  </main>
</div>
<script id="graph-data" type="application/json">{graph_json}</script>
<script id="source-data" type="application/json">{source_json}</script>
<script>
const model=JSON.parse(document.getElementById('graph-data').textContent);
const sources=JSON.parse(document.getElementById('source-data').textContent);
const svg=document.getElementById('graph');
const NS='http://www.w3.org/2000/svg';
const positions={{}};
let selected=null;
const roleOrder={{input:0,contract:1,'deep-module':2,domain:2,application:3,output:3,infrastructure:3,orchestration:4,module:4}};
const columns=[[],[],[],[],[]];
model.nodes.forEach(n=>columns[roleOrder[n.role]??4].push(n));
columns.forEach(c=>c.sort((a,b)=>a.id.localeCompare(b.id)));
function el(name,attrs={{}}){{const n=document.createElementNS(NS,name);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,String(v)));return n;}}
function pointFor(node,col,row,total){{const x=35+col*224;const usable=690;const gap=Math.min(132,usable/Math.max(total,1));const y=38+(usable-gap*Math.max(total-1,0))/2+row*gap;return {{x,y,w:184,h:66}};}}
columns.forEach((col,ci)=>col.forEach((node,ri)=>positions[node.id]=pointFor(node,ci,ri,col.length)));
const defs=el('defs');const marker=el('marker',{{id:'arrow',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:6,markerHeight:6,orient:'auto-start-reverse'}});marker.appendChild(el('path',{{d:'M 0 0 L 10 5 L 0 10 z',fill:'#75828d'}}));defs.appendChild(marker);svg.appendChild(defs);
function edgePath(a,b){{const s=positions[a],t=positions[b];if(!s||!t)return '';const sx=s.x+s.w,sy=s.y+s.h/2,tx=t.x,ty=t.y+t.h/2;if(tx>=sx)return `M ${{sx}} ${{sy}} C ${{sx+55}} ${{sy}}, ${{tx-55}} ${{ty}}, ${{tx}} ${{ty}}`;const startX=s.x+s.w/2,endX=t.x+t.w/2;const bend=Math.max(s.y+s.h,t.y+t.h)+46;return `M ${{startX}} ${{s.y+s.h}} C ${{startX}} ${{bend}}, ${{endX}} ${{bend}}, ${{endX}} ${{t.y+t.h}}`;}}
function addEdge(edge,permitted=false){{if(!positions[edge.source]||!positions[edge.target])return;const group=el('g',{{class:permitted?'permitted-group hidden':'actual-group'}});const path=edgePath(edge.source,edge.target);const visible=el('path',{{d:path,class:'edge'+(permitted?' permitted':'')}});const hit=el('path',{{d:path,class:'edge-hit'}});if(!permitted)hit.addEventListener('click',()=>showEdge(edge));group.append(visible,hit);if(!permitted){{const s=positions[edge.source],t=positions[edge.target];const text=el('text',{{x:(s.x+t.x+t.w)/2,y:(s.y+t.y)/2+25,class:'edge-label'}});text.textContent=String(edge.count);group.appendChild(text);}}svg.appendChild(group);}}
model.permitted_edges.forEach(e=>addEdge(e,true));model.actual_edges.forEach(e=>addEdge(e,false));
model.nodes.forEach(node=>{{const p=positions[node.id];const g=el('g',{{class:'node '+(node.status==='FAIL'?'fail':''),'data-id':node.id,'data-role':node.role,tabindex:'0'}});g.appendChild(el('rect',{{x:p.x,y:p.y,width:p.w,height:p.h}}));const title=el('text',{{x:p.x+12,y:p.y+25,class:'node-title'}});title.textContent=node.label;const meta=el('text',{{x:p.x+12,y:p.y+47,class:'node-meta'}});meta.textContent=`${{node.role}} · ${{node.file_count}} files`;g.append(title,meta);g.addEventListener('click',()=>showNode(node.id));g.addEventListener('keydown',e=>{{if(e.key==='Enter'||e.key===' ')showNode(node.id);}});svg.appendChild(g);}});
function esc(value){{return String(value??'').replace(/[&<>"']/g,ch=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[ch]));}}
function lineLink(item){{return `<button class="chip" data-file="${{esc(item.source)}}" data-line="${{item.line||1}}">${{esc(item.source)}}:${{item.line||1}}</button>`;}}
function activateLinks(){{document.querySelectorAll('[data-file]').forEach(b=>b.addEventListener('click',()=>openSource(b.dataset.file,Number(b.dataset.line||1))));}}
function setSelected(id){{selected=id;document.querySelectorAll('.node').forEach(n=>n.classList.toggle('selected',n.dataset.id===id));}}
function filesFor(id){{const node=model.nodes.find(n=>n.id===id);return node?node.files:[];}}
function fillFiles(files,preferred){{const select=document.getElementById('fileSelect');select.replaceChildren();files.forEach(path=>{{const o=document.createElement('option');o.value=path;o.textContent=path;select.appendChild(o);}});if(preferred&&files.includes(preferred))select.value=preferred;}}
function showNode(id){{const node=model.nodes.find(n=>n.id===id);if(!node)return;setSelected(id);const outgoing=model.actual_edges.filter(e=>e.source===id);const incoming=model.actual_edges.filter(e=>e.target===id);const rule=model.rules[id]||{{}};const interfaces=node.public_interfaces.filter(path=>sources[path]);document.getElementById('detail').innerHTML=`<div class="kicker">${{esc(node.role)}} · ${{esc(node.status)}}</div><h1>${{esc(node.label)}}</h1><p>${{esc(node.description)}}</p><div class="chips">${{interfaces.map(path=>`<button class="chip" data-file="${{esc(path)}}" data-line="1">${{esc(path)}}</button>`).join('')}}</div><p><strong>Actual:</strong> ${{outgoing.map(e=>esc(e.target)).join(', ')||'none'}} &nbsp; <strong>Used by:</strong> ${{incoming.map(e=>esc(e.source)).join(', ')||'none'}}</p><p><strong>Allowed:</strong> ${{(rule.allow||[]).filter(x=>x!=='external').map(esc).join(', ')||'none'}}<br><strong>Forbidden:</strong> ${{(rule.forbid||[]).map(esc).join(', ')||'none'}}</p>`;activateLinks();fillFiles(node.files,node.entrypoint);if(node.entrypoint)openSource(node.entrypoint,1,false);}}
function showEdge(edge){{setSelected(null);const evidence=edge.evidence||[];document.getElementById('detail').innerHTML=`<div class="kicker">Actual dependency · ${{edge.count}} import${{edge.count===1?'':'s'}}</div><h1>${{esc(edge.source)}} → ${{esc(edge.target)}}</h1><div class="chips">${{evidence.slice(0,80).map(lineLink).join('')}}</div>`;activateLinks();const files=[...new Set(evidence.map(e=>e.source))];fillFiles(files,files[0]);if(evidence[0])openSource(evidence[0].source,evidence[0].line,false);}}
function openSource(path,line=1,refreshSelect=true){{const record=sources[path];const target=document.getElementById('source');if(!record){{target.innerHTML='<div class="empty">Source is outside the embedded first-party set.</div>';return;}}if(refreshSelect){{const select=document.getElementById('fileSelect');if([...select.options].some(o=>o.value===path))select.value=path;}}const lines=record.content.split(String.fromCharCode(10));target.replaceChildren();const frag=document.createDocumentFragment();lines.forEach((text,index)=>{{const row=document.createElement('span');row.className='source-line'+(index+1===line?' focus':'');row.dataset.line=String(index+1);row.textContent=text||' ';frag.appendChild(row);}});target.appendChild(frag);document.getElementById('lineJump').value=String(Math.max(1,line));const focus=target.querySelector('.focus');if(focus)focus.scrollIntoView({{block:'center'}});}}
document.getElementById('fileSelect').addEventListener('change',e=>openSource(e.target.value,1,false));
document.getElementById('lineJump').addEventListener('change',e=>{{const path=document.getElementById('fileSelect').value;if(path)openSource(path,Number(e.target.value||1),false);}});
document.getElementById('allowedToggle').addEventListener('change',e=>document.querySelectorAll('.permitted-group').forEach(g=>g.classList.toggle('hidden',!e.target.checked)));
document.getElementById('search').addEventListener('input',e=>{{const q=e.target.value.trim().toLowerCase();document.querySelectorAll('.node').forEach(g=>{{const node=model.nodes.find(n=>n.id===g.dataset.id);const hay=[node.id,node.label,node.description,...node.files].join(' ').toLowerCase();g.style.display=!q||hay.includes(q)?'':'none';}});}});
const summary=model.summary;document.getElementById('summary').textContent=`${{summary.modules}} modules · ${{summary.files_scanned}} files · ${{summary.imports_scanned}} imports`;
const status=document.getElementById('status');status.textContent=model.status;status.classList.toggle('fail',model.status!=='PASS');
if(model.nodes.length)showNode(model.nodes.find(n=>n.id==='world_model')?.id||model.nodes[0].id);
</script>
</body>
</html>
"""


def write_viewer(
    repo: Path,
    output: Path,
    graph_output: Path,
    rules_path: Path = DEFAULT_RULES,
) -> tuple[Path, Path, dict[str, Any]]:
    repo = repo.resolve()
    output = output if output.is_absolute() else repo / output
    graph_output = graph_output if graph_output.is_absolute() else repo / graph_output
    graph, sources = build_model(repo, rules_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    graph_output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_html(graph, sources), encoding="utf-8", newline="\n")
    graph_output.write_text(
        json.dumps(graph, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return output.resolve(), graph_output.resolve(), graph


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--graph-output", type=Path, default=DEFAULT_GRAPH)
    parser.add_argument("--open", action="store_true", help="open the generated local HTML in the default browser")
    parser.add_argument("--check", action="store_true", help="return non-zero when dependency validation fails")
    args = parser.parse_args(argv)
    output, graph_output, graph = write_viewer(args.repo, args.output, args.graph_output, args.rules)
    print(json.dumps({
        "status": graph["status"],
        "html": _posix(output),
        "graph": _posix(graph_output),
        "summary": graph["summary"],
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    if args.open:
        webbrowser.open(output.as_uri())
    if args.check and graph["status"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
