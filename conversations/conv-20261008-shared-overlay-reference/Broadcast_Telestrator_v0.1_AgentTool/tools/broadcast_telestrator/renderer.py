"""Draw evidence-backed, 2.5D-style NBA telestration onto a broadcast frame.

The renderer is purely presentational: NO CV, no homography fitting, no gravity
calculation, no identity inference, no value prediction, no WorldState writes.
Inputs are explicitly pixel-space projected geometry from published state/claims.
For video, render transparent SVG/PNG overlays and composite by occurrence_id.
"""
from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import html
import json
import math
import mimetypes
from pathlib import Path
from typing import Any, Mapping

VERSION = "broadcast_overlay.v1"
COORD_SPACE = "image_px_top_left_y_down"
ORDER = ("zone", "beam", "link", "route", "halo", "metric", "caption")
PHASES = {"spatial": {"zone"}, "highlight": {"zone", "beam", "halo"},
          "paths": {"zone", "beam", "halo", "route", "link"},
          "explain": set(ORDER)}
PALETTE = {"attack": "#ff6a43", "defense": "#27a8ff", "neutral": "#f5f7ff",
           "choice": "#ffc54c", "hypothesis": "#caa3ff", "space": "#32e6b0"}
LIMITS = {"layers": 96, "anchors": 40, "route_points": 48, "polygon_points": 96,
          "canvas_px": 7680, "label_chars": 110}


def esc(x: Any) -> str:
    return html.escape(str(x), quote=True)


def valid_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def check_xy(p: Any, w: int, h: int) -> bool:
    return (isinstance(p, (list, tuple)) and len(p) == 2
            and valid_number(p[0]) and valid_number(p[1])
            and 0 <= p[0] <= w and 0 <= p[1] <= h)


def css_color(raw: Any, fallback: str) -> str:
    if not isinstance(raw, str):
        return fallback
    import re
    return raw if re.fullmatch(r"#[0-9a-fA-F]{6}", raw) else fallback


def pt(p: Any) -> str:
    return f"{p[0]:.2f},{p[1]:.2f}"


def distance(a: Any, b: Any) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _ref_identity(scene: Mapping[str, Any], ref: Mapping[str, Any]) -> bool:
    sref = scene["state_ref"]
    return all(ref.get(k) == sref[k] for k in ("run_id", "revision", "seg_id", "source_frame_index", "source_t_s")) and (not sref.get("cut_id") or ref.get("cut_id") == sref["cut_id"])


def validate_scene(scene: Mapping[str, Any]) -> None:
    """Fail closed for cross-run leakage, weak provenance, or invalid images."""
    if not isinstance(scene, Mapping) or scene.get("schema_version") != VERSION:
        raise ValueError(f"schema_version must be {VERSION}")
    frame, state_ref = scene.get("frame"), scene.get("state_ref")
    if not isinstance(frame, Mapping) or not isinstance(state_ref, Mapping):
        raise ValueError("frame and state_ref are required objects")
    w, h = frame.get("width"), frame.get("height")
    if any(not isinstance(i, int) or isinstance(i, bool) or i < 80 or i > LIMITS["canvas_px"] for i in (w, h)):
        raise ValueError("invalid frame dimensions")
    for f in ("run_id", "revision", "seg_id", "source_frame_index", "source_t_s"):
        if f not in state_ref:
            raise ValueError(f"state_ref.{f} is required")
    if not isinstance(state_ref["source_frame_index"], int) or state_ref["source_frame_index"] < 0:
        raise ValueError("source_frame_index must be nonnegative integer")
    if not valid_number(state_ref["source_t_s"]) or state_ref["source_t_s"] < 0:
        raise ValueError("source_t_s must be nonnegative finite")
    for k in ("run_id", "revision"):
        if scene.get(k) != state_ref[k] or not isinstance(scene.get(k), str) or not scene[k]:
            raise ValueError(f"scene/state_ref {k} mismatch")
    if scene.get("coordinate_space") != COORD_SPACE:
        raise ValueError("explicit image_px_top_left_y_down coordinate_space is required")
    if not isinstance(scene.get("occurrence_id"), str) or not scene["occurrence_id"]:
        raise ValueError("occurrence_id required for freeze/replay alignment")
    if not isinstance(scene.get("layers"), list) or len(scene["layers"]) > LIMITS["layers"]:
        raise ValueError("too many layers or missing layers")
    if not isinstance(scene.get("anchors", {}), Mapping) or len(scene.get("anchors", {})) > LIMITS["anchors"]:
        raise ValueError("invalid anchors")
    if scene.get("demo_mode") is not True:
        gate = scene.get("claim_gate")
        if not isinstance(gate, Mapping) or gate.get("state") != "PASS" or not isinstance(gate.get("allowed_claim_ids"), list):
            raise ValueError("production overlays require PASS claim_gate and allowed_claim_ids")
    seen = set()
    for layer in scene["layers"]:
        if not isinstance(layer, Mapping):
            raise ValueError("layer must be an object")
        layer_id = layer.get("id")
        if not isinstance(layer_id, str) or not layer_id or layer_id in seen:
            raise ValueError("layer id must be unique nonempty string")
        seen.add(layer_id)
        if layer.get("kind") not in ORDER:
            raise ValueError(f"unknown layer kind {layer.get('kind')!r}")
        if scene.get("demo_mode") is not True:
            claim_id = layer.get("claim_id")
            if not claim_id or claim_id not in scene["claim_gate"]["allowed_claim_ids"]:
                raise ValueError(f"layer {layer_id} has no approved claim")
            if not isinstance(layer.get("evidence_refs"), list) or not layer["evidence_refs"]:
                raise ValueError(f"layer {layer_id} lacks evidence_refs")
            if layer.get("semantic") == "hypothesis" and not layer.get("scenario_ref"):
                raise ValueError("hypothesis route requires scenario_ref")
        if layer.get("kind") == "metric":
            if layer.get("value") is not None and not valid_number(layer["value"]):
                raise ValueError("metric value must be finite or null")
            if layer.get("source_kind") not in ("official", "derived", "proxy", "scenario"):
                raise ValueError("metric must distinguish official/derived/proxy/scenario")
            if layer.get("format") == "percent" and layer.get("value") is not None:
                if layer.get("source_kind") != "official" and layer.get("calibrated") is not True:
                    raise ValueError("uncalibrated metric may not be shown as percentage")
    for aid, anchor in scene.get("anchors", {}).items():
        if not isinstance(anchor, Mapping):
            raise ValueError("invalid anchor")
        if scene.get("demo_mode") is not True:
            if not isinstance(anchor.get("state_ref"), Mapping) or not _ref_identity(scene, anchor["state_ref"]):
                raise ValueError(f"anchor {aid} has mismatched state_ref")
            if not anchor.get("evidence_refs"):
                raise ValueError(f"anchor {aid} lacks evidence_refs")


def _anchor(scene: Mapping[str, Any], target: Any) -> dict[str, Any] | None:
    raw = scene.get("anchors", {}).get(target) if isinstance(target, str) else None
    if not isinstance(raw, Mapping) or raw.get("status") not in {"KNOWN", "valid", "ok"}:
        return None
    p = raw.get("footpoint_px")
    w, h = scene["frame"]["width"], scene["frame"]["height"]
    if not check_xy(p, w, h):
        return None
    bbox = raw.get("bbox_xyxy_px")
    if bbox is not None and (not isinstance(bbox, (tuple, list)) or len(bbox) != 4 or
        not all(valid_number(x) for x in bbox) or bbox[2] < bbox[0] or bbox[3] < bbox[1]):
        bbox = None
    return {"foot": (float(p[0]), float(p[1])), "bbox": bbox, "record": raw}


def _layer_point(scene: Mapping[str, Any], layer: Mapping[str, Any], key: str = "anchor_px") -> tuple[float, float] | None:
    p = layer.get(key)
    w, h = scene["frame"]["width"], scene["frame"]["height"]
    return (float(p[0]), float(p[1])) if check_xy(p, w, h) else None


def _color(layer: Mapping[str, Any], default: str = "neutral") -> str:
    return css_color(layer.get("color"), PALETTE.get(layer.get("tone", default), PALETTE[default]))


def _seq_points(scene: Mapping[str, Any], layer: Mapping[str, Any], kind: str) -> list[tuple[float, float]] | None:
    vals = layer.get("points_px" if kind == "route" else "polygon_px")
    w, h = scene["frame"]["width"], scene["frame"]["height"]
    length = LIMITS["route_points" if kind == "route" else "polygon_points"]
    needed = 2 if kind == "route" else 3
    if (not isinstance(vals, list) or len(vals) < needed or len(vals) > length
            or any(not check_xy(p, w, h) for p in vals)):
        return None
    return [(float(x), float(y)) for x, y in vals]


def _metric_svg(scene: Mapping[str, Any], layer: Mapping[str, Any], index: int) -> str | None:
    anchor = _anchor(scene, layer.get("target"))
    p = anchor["foot"] if anchor else _layer_point(scene, layer)
    if p is None:
        return None
    value = layer.get("value")
    if value is None:
        return None  # Never render a pretend unknown value.
    fmt = layer.get("format", "decimal")
    disp = (f"{value * 100:.0f}%" if fmt == "percent" and layer.get("fraction") is True else
            f"{value:.1f}%" if fmt == "percent" else f"{value:.2f}" if fmt == "decimal" else f"{value}")
    label = str(layer.get("label", "METRIC"))[:LIMITS["label_chars"]]
    source = {"official": "NBA OFFICIAL", "derived": "DERIVED", "proxy": "PROXY", "scenario": "SCENARIO"}[layer["source_kind"]]
    w, h = scene["frame"]["width"], scene["frame"]["height"]
    bw, bh = 176, 65
    x = max(9, min(w-bw-9, p[0]+25))
    y = max(9, min(h-bh-9, p[1]-110-index*6))
    col = _color(layer, "space")
    return (f'<g data-layer="{esc(layer["id"])}" class="metric">'
            f'<path d="M {p[0]:.1f},{p[1]-8:.1f} L {x+7:.1f},{y+bh:.1f}" stroke="{col}" stroke-width="1.5" opacity=".8"/>'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw}" height="{bh}" rx="11" fill="#0b1323" fill-opacity=".89" stroke="{col}" stroke-opacity=".7"/>'
            f'<rect x="{x+9:.1f}" y="{y+10:.1f}" width="3" height="43" fill="{col}"/>'
            f'<text x="{x+20:.1f}" y="{y+21:.1f}" class="metric-title">{esc(label)}</text>'
            f'<text x="{x+20:.1f}" y="{y+44:.1f}" class="metric-value">{esc(disp)}</text>'
            f'<text x="{x+104:.1f}" y="{y+53:.1f}" class="metric-source">{esc(source)}</text></g>')


def _caption_svg(scene: Mapping[str, Any], layer: Mapping[str, Any]) -> str | None:
    p = _layer_point(scene, layer)
    if p is None: return None
    text = str(layer.get("text", ""))[:LIMITS["label_chars"]]
    if not text: return None
    label = "SCENARIO" if layer.get("semantic") == "hypothesis" else str(layer.get("source_kind", "OBSERVED")).upper()
    w,h=scene["frame"]["width"],scene["frame"]["height"]
    boxw=min(585,max(185,30+sum(20 if ord(ch)>127 else 10 for ch in text)))
    x=min(max(4,p[0]),max(4,w-boxw-5));y=min(max(5,p[1]),max(5,h-67))
    return (f'<g data-layer="{esc(layer["id"])}"><rect x="{x:.1f}" y="{y:.1f}" width="{boxw}" height="62" rx="9" fill="#091221" fill-opacity=".86" stroke="#879bb7" stroke-opacity=".65"/>'
            f'<text x="{x+12:.1f}" y="{y+20:.1f}" class="caption-kind">{esc(label)}</text>'
            f'<text x="{x+12:.1f}" y="{y+43:.1f}" class="caption-main">{esc(text)}</text></g>')


def _draw_layer(scene: Mapping[str, Any], layer: Mapping[str, Any], idx: int) -> str | None:
    kind, lid = layer["kind"], esc(layer["id"])
    color=_color(layer)
    if kind == "zone":
        poly = _seq_points(scene,layer,"zone")
        if poly is None: return None
        return (f'<g data-layer="{lid}" data-kind="zone"><polygon points="{" ".join(pt(p) for p in poly)}" fill="{color}" fill-opacity=".18" stroke="{color}" stroke-width="2.5" stroke-opacity=".75" stroke-dasharray="9 7"/>'
                f'<polygon points="{" ".join(pt(p) for p in poly)}" fill="url(#zonehatch)" opacity=".28"/></g>')
    if kind == "halo":
        a = _anchor(scene,layer.get("target"))
        if a is None: return None
        x,y=a["foot"]; bbox=a["bbox"]
        rx=max(15,min(54,(bbox[2]-bbox[0])*.58 if bbox else 28))
        ry=rx*.34
        return (f'<g data-layer="{lid}" data-target="{esc(layer.get("target"))}">'
                f'<ellipse cx="{x:.2f}" cy="{y:.2f}" rx="{rx*1.24:.2f}" ry="{ry*1.42:.2f}" fill="{color}" fill-opacity=".11"/>'
                f'<ellipse cx="{x:.2f}" cy="{y:.2f}" rx="{rx:.2f}" ry="{ry:.2f}" fill="{color}" fill-opacity=".22" stroke="#fff" stroke-width="2.5"/>'
                f'<ellipse cx="{x:.2f}" cy="{y:.2f}" rx="{rx*.77:.2f}" ry="{ry*.72:.2f}" fill="none" stroke="{color}" stroke-width="3.2"/>'
                f'<ellipse cx="{x:.2f}" cy="{y:.2f}" rx="{rx*1.2:.2f}" ry="{ry*1.25:.2f}" fill="none" stroke="{color}" stroke-width="1.2" opacity=".75"/></g>')
    if kind == "beam":
        a = _anchor(scene,layer.get("target"))
        if a is None or a["bbox"] is None: return None
        x,y=a["foot"]; bb=a["bbox"]
        top=max(0,bb[1]-18);width=max(25,min(85,(bb[2]-bb[0])*.72))
        return (f'<g data-layer="{lid}" data-kind="beam" opacity=".8">'
                f'<path d="M {x-width/2:.1f},{y:.1f} L {x-width*.67:.1f},{top:.1f} L {x+width*.67:.1f},{top:.1f} L {x+width/2:.1f},{y:.1f} Z" fill="url(#beamfill)"/>'
                f'<path d="M {x-width/2:.1f},{y:.1f} L {x-width*.67:.1f},{top:.1f} M {x+width/2:.1f},{y:.1f} L {x+width*.67:.1f},{top:.1f}" fill="none" stroke="{color}" stroke-width="1.2" opacity=".24"/></g>')
    if kind == "link":
        a,b=_anchor(scene,layer.get("from_target")),_anchor(scene,layer.get("to_target"))
        if a is None or b is None:return None
        x1,y1=a["foot"];x2,y2=b["foot"]
        return f'<g data-layer="{lid}" data-kind="link"><path d="M {x1:.1f},{y1:.1f} L {x2:.1f},{y2:.1f}" stroke="#060f18" stroke-width="7" opacity=".65"/><path d="M {x1:.1f},{y1:.1f} L {x2:.1f},{y2:.1f}" stroke="{color}" stroke-width="4" opacity=".95"/></g>'
    if kind == "route":
        points=_seq_points(scene,layer,"route")
        if points is None:return None
        dash='stroke-dasharray="15 10"' if layer.get("style","dashed")=="dashed" else ''
        d="M "+" L ".join(pt(p) for p in points)
        hyp=layer.get("semantic")=="hypothesis"
        lab='SCENARIO' if hyp else 'OBSERVED ROUTE' if layer.get("semantic")=="observed" else 'PASSING LANE'
        end=points[-1];start=points[-2];ang=math.atan2(end[1]-start[1],end[0]-start[0]);aa=11
        p1=(end[0]-aa*math.cos(ang-.52),end[1]-aa*math.sin(ang-.52))
        p2=(end[0]-aa*math.cos(ang+.52),end[1]-aa*math.sin(ang+.52))
        show_label=layer.get("show_label",True)
        mid=points[len(points)//2]
        label_svg=(f'<rect x="{mid[0]-6:.1f}" y="{mid[1]-32:.1f}" width="{len(lab)*7.6+15:.1f}" height="22" rx="7" fill="#101b28" fill-opacity=".88"/>'
                   f'<text x="{mid[0]+2:.1f}" y="{mid[1]-17:.1f}" class="route-tag">{lab}</text>') if show_label else ''
        return (f'<g data-layer="{lid}" data-kind="route" data-semantic="{esc(layer.get("semantic","unknown"))}">'
                f'<path d="{d}" fill="none" stroke="#05111a" stroke-width="8" {dash} stroke-linejoin="round"/>'
                f'<path d="{d}" fill="none" stroke="{color}" stroke-width="5" {dash} stroke-linejoin="round" stroke-linecap="round"/>'
                f'<path d="M {pt(p1)} L {pt(end)} L {pt(p2)}" fill="none" stroke="{color}" stroke-width="5" stroke-linecap="round"/>{label_svg}</g>')
    if kind == "metric":return _metric_svg(scene,layer,idx)
    if kind == "caption":return _caption_svg(scene,layer)
    return None


def render_svg(scene: Mapping[str, Any], background_path: str | Path | None = None, phase: str = "explain") -> tuple[str, dict[str, Any]]:
    """Returns (standalone_svg, honest_render_ledger). Unknown geometry is skipped."""
    validate_scene(scene)
    if phase not in PHASES:
        raise ValueError("phase must be spatial/highlight/paths/explain")
    w,h=scene["frame"]["width"],scene["frame"]["height"]
    bg=''
    if background_path:
        path=Path(background_path)
        if not path.is_file() or path.suffix.lower() not in {".png",".jpg",".jpeg",".webp"}:
            raise ValueError("background must be an existing local PNG/JPG/WebP")
        data=path.read_bytes()
        if len(data)>55_000_000:
            raise ValueError("background too large")
        from PIL import Image
        with Image.open(path) as im:
            if im.size!=(w,h):
                raise ValueError("background dimension mismatch (do not stretch court positions)")
        mime=mimetypes.guess_type(path.name)[0] or "image/png"
        bg=f'<image x="0" y="0" width="{w}" height="{h}" href="data:{mime};base64,{base64.b64encode(data).decode()}"/>'
    defs='''<defs><linearGradient id="beamfill" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#d4f6ff" stop-opacity=".16"/><stop offset=".5" stop-color="#fff" stop-opacity=".11"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient><pattern id="zonehatch" width="15" height="15" patternUnits="userSpaceOnUse" patternTransform="rotate(25)"><path d="M 0,0 L 0,15" stroke="#fff" stroke-width="3" opacity=".4"/></pattern></defs>'''
    css='''<style>.metric-title{font:700 12px "DejaVu Sans",Arial,sans-serif;fill:#b8cedf;letter-spacing:1px}.metric-value{font:800 21px "DejaVu Sans",Arial,sans-serif;fill:#fff}.metric-source{font:600 9px "DejaVu Sans",Arial,sans-serif;fill:#a8c6e8}.caption-kind{font:700 10px Arial,sans-serif;fill:#8fdbff;letter-spacing:2px}.caption-main{font:700 17px "Noto Sans CJK SC",sans-serif;fill:white}.route-tag{font:700 11px Arial,sans-serif;fill:#fff;letter-spacing:1px}</style>'''
    draws=[]; ledger={"schema_version":"render_ledger.v1","run_id":scene["run_id"],"revision":scene["revision"],
                     "occurrence_id":scene["occurrence_id"],"state_ref":copy.deepcopy(scene["state_ref"]),
                     "phase":phase,"rendered":[],"skipped":[],"status":"OK"}
    layers=sorted(scene["layers"], key=lambda x:ORDER.index(x["kind"]))
    for i, layer in enumerate(layers):
        if layer["kind"] not in PHASES[phase]:continue
        result=_draw_layer(scene,layer,i)
        if result is None:
            ledger["skipped"].append({"id":layer["id"],"reason":"missing_or_invalid_image_geometry"})
            continue
        draws.append(result)
        ledger["rendered"].append({"id":layer["id"],"kind":layer["kind"],"claim_id":layer.get("claim_id"),"evidence_refs":layer.get("evidence_refs",[])})
    if ledger["skipped"]:ledger["status"]="DEGRADED"
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}" viewBox="0 0 {w} {h}" data-renderer="broadcast_telestrator.v1">{defs}{css}{bg}{"".join(draws)}</svg>'
    ledger["svg_sha256"]=hashlib.sha256(svg.encode()).hexdigest()
    return svg,ledger


def render_scene(scene: Mapping[str, Any], background_path: str | Path | None,
                 svg_path: str | Path, png_path: str | Path | None = None,
                 phase: str = "explain") -> dict[str, Any]:
    svg,ledger=render_svg(scene,background_path,phase)
    out=Path(svg_path);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(svg,encoding="utf8")
    ledger["svg_path"]=str(out)
    if png_path:
        import cairosvg
        dst=Path(png_path);dst.parent.mkdir(parents=True,exist_ok=True)
        cairosvg.svg2png(bytestring=svg.encode(),write_to=str(dst),output_width=scene["frame"]["width"],output_height=scene["frame"]["height"])
        ledger["png_path"]=str(dst)
        ledger["png_sha256"]=hashlib.sha256(dst.read_bytes()).hexdigest()
    return ledger


def render_file(scene_path: str | Path, background_path: str | Path | None, output: str | Path, phase: str = "explain") -> dict[str,Any]:
    scene=json.loads(Path(scene_path).read_text(encoding="utf8"))
    p=Path(output)
    if p.suffix.lower()==".png":
        ledger=render_scene(scene,background_path,p.with_suffix(".svg"),p,phase)
    else:
        ledger=render_scene(scene,background_path,p,None,phase)
    log=p.with_suffix(".ledger.json")
    log.write_text(json.dumps(ledger,ensure_ascii=False,indent=2),encoding="utf8")
    return ledger


def main():
    a=argparse.ArgumentParser()
    a.add_argument("--spec",required=True)
    a.add_argument("--frame")
    a.add_argument("--output",required=True)
    a.add_argument("--phase",choices=list(PHASES),default="explain")
    args=a.parse_args()
    result=render_file(args.spec,args.frame,args.output,args.phase)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
