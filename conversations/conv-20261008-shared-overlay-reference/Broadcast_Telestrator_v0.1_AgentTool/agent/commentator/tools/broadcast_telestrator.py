"""AgentCore/Strands-compatible presentation tool; immutable published input only.

It reads a published evidence bundle rather than accepting direct PNG, coordinates,
or made-up metrics from the LLM. It writes STAGING files, not S3 current.json.
"""
from __future__ import annotations
import hashlib
import json
import os
import re
from pathlib import Path

try:
    from strands import tool
except ImportError:  # local/offline smoke
    def tool(fn): return fn


def _safe_component(value: str) -> str:
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}",value) or value in {".",".."}:
        raise ValueError("unsafe resource identifier")
    return value


@tool
def render_broadcast_frame(run_id: str, revision: str, source_frame_index: int,
                           occurrence_id: str, display_claim_ids: list[str],
                           highlight_player_ids: list[str], phase: str = "explain") -> str:
    """Render an evidence-checked broadcast keyframe with halos, beams, routes,
    zones, and metric cards. Only selects published PASS claim IDs and player IDs.
    Does NOT invent facts, mutate WorldState, or publish released artifacts.
    """
    try:
        from tools.broadcast_telestrator.compiler import compile_directive
        from tools.broadcast_telestrator.renderer import render_scene
        rid,rev,occ=map(_safe_component,(run_id,revision,occurrence_id))
        if isinstance(source_frame_index,bool) or not isinstance(source_frame_index,int) or source_frame_index<0:
            raise ValueError("source_frame_index must be non-negative integer")
        root=os.environ.get("NBAWS_PUBLISHED_ROOT")
        stage=os.environ.get("NBAWS_RENDER_STAGING_ROOT")
        if not root or not stage:
            return json.dumps({"status":"NOT_AVAILABLE","reason":"NBAWS_PUBLISHED_ROOT and NBAWS_RENDER_STAGING_ROOT required"})
        base=Path(root).resolve()/rid/rev
        bundle_path=(base/"overlay_evidence"/f"frame_{source_frame_index}.json").resolve()
        frame_path=(base/"frames"/f"frame_{source_frame_index}.png").resolve()
        if base.resolve() not in bundle_path.parents or base.resolve() not in frame_path.parents:
            raise ValueError("path escape rejected")
        if not bundle_path.is_file() or not frame_path.is_file():
            return json.dumps({"status":"NOT_AVAILABLE","reason":"published bundle or frame absent","run_id":rid,"revision":rev})
        bundle=json.loads(bundle_path.read_text(encoding="utf8"))
        ref=bundle.get("state_ref",{})
        if any((bundle.get(k)!=v or ref.get(k)!=v) for k,v in {"run_id":rid,"revision":rev}.items()) or ref.get("source_frame_index")!=source_frame_index:
            raise ValueError("published bundle identity mismatch")
        scene=compile_directive(bundle,{"occurrence_id":occ,"display_claim_ids":display_claim_ids,
                                        "highlight_player_ids":highlight_player_ids})
        outdir=Path(stage).resolve()/rid/rev/occ
        outdir.mkdir(parents=True,exist_ok=True)
        outfile=outdir/f"frame_{source_frame_index}.png"
        report=render_scene(scene,frame_path,outfile.with_suffix(".svg"),outfile,phase)
        report["bundle_sha256"]=hashlib.sha256(bundle_path.read_bytes()).hexdigest()
        report["input_frame_sha256"]=hashlib.sha256(frame_path.read_bytes()).hexdigest()
        ledger=outdir/f"frame_{source_frame_index}.ledger.json"
        ledger.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        return json.dumps({"status":report["status"],"output_png":str(outfile),
                           "output_svg":str(outfile.with_suffix(".svg")),
                           "render_ledger":str(ledger),"run_id":rid,"revision":rev,
                           "state_ref":ref,"occurrence_id":occ,"rendered":len(report["rendered"]),
                           "skipped":report["skipped"],"sha256":report.get("png_sha256")},ensure_ascii=False)
    except (ValueError,TypeError,OSError,ImportError,KeyError) as exc:
        return json.dumps({"status":"INVALID_REQUEST","reason":str(exc)},ensure_ascii=False)


TOOLS = [render_broadcast_frame]
