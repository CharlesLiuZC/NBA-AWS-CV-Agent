from __future__ import annotations
import copy
import importlib.util
import json
import os
import sys
from pathlib import Path
import pytest
from PIL import Image
from tools.broadcast_telestrator.renderer import validate_scene, render_svg, render_scene
from tools.broadcast_telestrator.compiler import compile_directive

ROOT=Path(__file__).resolve().parents[1]
ex=ROOT/'examples'

def fixture():
    b=json.loads((ex/'evidence_bundle.demo.json').read_text(encoding='utf8'))
    d=json.loads((ex/'agent_directive.demo.json').read_text(encoding='utf8'))
    return b,d

def scene():
    return compile_directive(*fixture())

def test_compile_and_phases():
    s=scene()
    counts=[]
    for phase in ('spatial','highlight','paths','explain'):
        svg,ledger=render_svg(s,phase=phase)
        assert '<svg' in svg
        assert 'broadcast_telestrator.v1' in svg
        assert not ledger['skipped']
        counts.append(len(ledger['rendered']))
    assert counts==[1,5,7,9]

def test_deterministic():
    a=render_svg(scene())
    b=render_svg(scene())
    assert a[1]['svg_sha256']==b[1]['svg_sha256']

def test_rejected_failed_gate():
    b,d=fixture()
    b['claim_gate']['state']='FAIL'
    with pytest.raises(ValueError):compile_directive(b,d)

def test_unknown_claim_and_player():
    b,d=fixture()
    d['display_claim_ids']=['claim-imagined']
    with pytest.raises(ValueError):compile_directive(b,d)
    b,d=fixture()
    d['highlight_player_ids']=['invented-player']
    with pytest.raises(ValueError):compile_directive(b,d)

def test_other_run_anchor_blocked():
    s=scene()
    s['anchors']['HOU_11']['state_ref']['run_id']='other-run'
    with pytest.raises(ValueError):validate_scene(s)

def test_uncalibrated_percent_blocked():
    s=scene()
    metric=next(l for l in s['layers'] if l['kind']=='metric')
    metric['format']='percent'
    with pytest.raises(ValueError):validate_scene(s)

def test_unknown_geometry_skips_not_guesses():
    s=scene()
    s['anchors']['HOU_11']['status']='UNKNOWN'
    svg,ledger=render_svg(s)
    assert ledger['status']=='DEGRADED'
    assert len(ledger['skipped'])>=3
    assert all(x['reason']=='missing_or_invalid_image_geometry' for x in ledger['skipped'])
    assert 'data-target="HOU_11"' not in svg

def test_metrics_no_value_no_render():
    s=scene()
    next(x for x in s['layers'] if x['kind']=='metric')['value']=None
    svg,ledger=render_svg(s)
    assert not any(x['id']=='metric-g' for x in ledger['rendered'])
    assert not 'GRAVITY PROXY' in svg

def test_scenario_label_and_narrative_escape():
    s=scene()
    lyr=next(x for x in s['layers'] if x['kind']=='caption')
    lyr['text']='<script>alert("x")</script>'
    svg,_=render_svg(s)
    assert '<script>' not in svg
    assert '&lt;script&gt;' in svg
    assert 'data-semantic="hypothesis"' in svg

def test_court_pixels_not_silent_feet():
    s=scene()
    s['coordinate_space']='court_xy_ft'
    with pytest.raises(ValueError):validate_scene(s)

def test_background_size_validation(tmp_path):
    im=tmp_path/'bad.png'
    Image.new('RGB',(100,100)).save(im)
    with pytest.raises(ValueError,match='dimension mismatch'):
        render_svg(scene(),im)

def test_output_png_and_svg(tmp_path):
    if not importlib.util.find_spec('cairosvg'):
        pytest.skip('cairosvg not installed')
    s=scene()
    report=render_scene(s,ex/'illustrative_court.png',tmp_path/'result.svg',tmp_path/'result.png')
    assert report['status']=='OK'
    assert Path(report['svg_path']).is_file()
    assert Path(report['png_path']).is_file()
    with Image.open(tmp_path/'result.png') as im:
        assert im.size==(1600,900)

def test_tool_published_only_and_stage_not_release(monkeypatch,tmp_path):
    # Tool import independent of running FastAPI/AgentCore; run is strictly local.
    tool_path=ROOT/'agent/commentator/tools/broadcast_telestrator.py'
    spec=importlib.util.spec_from_file_location('agent_render_tool',tool_path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    b,d=fixture()
    root=tmp_path/'published'; stage=tmp_path/'staging'
    base=root/b['run_id']/b['revision']
    (base/'overlay_evidence').mkdir(parents=True)
    (base/'frames').mkdir(parents=True)
    (base/'overlay_evidence'/'frame_321.json').write_text(json.dumps(b),encoding='utf8')
    (base/'frames'/'frame_321.png').write_bytes((ex/'illustrative_court.png').read_bytes())
    monkeypatch.setenv('NBAWS_PUBLISHED_ROOT',str(root))
    monkeypatch.setenv('NBAWS_RENDER_STAGING_ROOT',str(stage))
    result=json.loads(mod.render_broadcast_frame(b['run_id'],b['revision'],321,
        d['occurrence_id'],d['display_claim_ids'],d['highlight_player_ids']))
    assert result['status']=='OK'
    assert Path(result['output_png']).is_file()
    assert Path(result['render_ledger']).is_file()
    assert not (root/'published'/'current.json').exists()
    assert not any(x.is_file() and x.suffix=='.png' for x in (base/'overlay_evidence').glob('*'))
    # No fallback if the frame / selected claim is missing.
    err=json.loads(mod.render_broadcast_frame(b['run_id'],b['revision'],999,d['occurrence_id'],d['display_claim_ids'],[]))
    assert err['status']=='NOT_AVAILABLE'
    bad=json.loads(mod.render_broadcast_frame('../invalid',b['revision'],321,d['occurrence_id'],d['display_claim_ids'],[]))
    assert bad['status']=='INVALID_REQUEST'
