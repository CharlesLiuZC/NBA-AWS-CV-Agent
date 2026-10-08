"""Make an ILLUSTRATIVE, not real, basketball screenshot and a trusted-like demo."""
import json
import math
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from tools.broadcast_telestrator.renderer import render_scene
from tools.broadcast_telestrator.compiler import compile_directive

out=Path(__file__).resolve().parent
W,H=1600,900
im=Image.new('RGB',(W,H),(22,34,47));d=ImageDraw.Draw(im)
d.polygon([(0,0),(1600,0),(1600,900),(0,900)],fill=(38,61,64))
# Schematic camera-perspective court: purposely not an observed game.
d.polygon([(100,130),(1375,125),(1598,882),(0,860)],fill=(166,116,80))
for ix in range(15):
    t=ix/15
    left=125+(1260-125)*t
    right=140+(1510-140)*t
    if ix%2==0:
        d.polygon([(left,155),(right,170),(right+50,825),(left-50,825)],fill=(174,123,84,40))
d.line([(112,158),(1370,148),(1580,852),(29,833),(112,158)],fill=(246,229,193),width=6)
d.arc((485,135,1108,830),0,180,fill=(240,229,207),width=5)
d.rectangle((840,150,1055,365),outline=(240,229,207),width=5)
# illustrative player silhouettes: rectangles/ellipses; IDs not from any actual video.
players={
 'HOU_11':((760,690),(714,490,808,690),'attack','11'),
 'HOU_07':((473,472),(438,323,505,472),'attack','7'),
 'HOU_05':((1160,535),(1120,376,1195,535),'attack','5'),
 'DAL_02':((876,545),(842,398,913,545),'defense','2'),
 'DAL_12':((1230,335),(1194,215,1262,335),'defense','12'),
}
for pid,(foot,bb,tone,jersey) in players.items():
    x,y=foot
    shirt=(195,49,47) if tone=='attack' else (60,138,211)
    d.ellipse((x-22,bb[1]-35,x+22,bb[1]+7),fill=(177,128,99))
    d.polygon([(x-31,bb[1]+10),(x+30,bb[1]+10),(x+35,bb[1]+87),(x-36,bb[1]+87)],fill=shirt)
    d.line([(x-21,bb[1]+78),(x-23,y-3)],fill=(31,40,49),width=16)
    d.line([(x+22,bb[1]+78),(x+27,y-3)],fill=(31,40,49),width=16)
    d.line([(x-31,bb[1]+17),(x-47,bb[1]+94)],fill=(185,135,105),width=13)
    d.line([(x+30,bb[1]+17),(x+41,bb[1]+94)],fill=(185,135,105),width=13)
d.ellipse((781,578,812,610),fill=(235,117,40),outline=(43,36,22),width=3)
# tasteful background vignette and banner
im.save(out/'illustrative_court.png')
sref={'run_id':'illustrative-demo','revision':'r1','seg_id':'seg-demo','source_frame_index':321,'source_t_s':12.84,'cut_id':'cut-demo'}
anchors={pid:{'status':'KNOWN','footpoint_px':list(foot),'bbox_xyxy_px':list(bb),
              'state_ref':sref,'evidence_refs':[f'observation:{pid}:321']} for pid,(foot,bb,*_) in players.items()}
claims=[
 {'claim_id':'claim-space','status':'PASS','entity_refs':['HOU_11','DAL_02'],'evidence_refs':['derived:space-demo'],
  'allowed_visuals':[{'id':'space-right','kind':'zone','tone':'space','polygon_px':[[895,415],[1180,300],[1330,425],[1120,596],[967,558]]},
                     {'id':'space-link','kind':'link','from_target':'HOU_11','to_target':'HOU_07','tone':'neutral'}]},
 {'claim_id':'claim-route','status':'PASS','entity_refs':['HOU_11','HOU_05'],'evidence_refs':['scenario:route-demo'],
  'allowed_visuals':[{'id':'route-abc','kind':'route','tone':'choice','points_px':[[760,690],[856,642],[973,612],[1070,548],[1160,535]],
                      'semantic':'hypothesis','scenario_ref':'scene:option-B', 'style':'dashed'},
                     {'id':'route-note','kind':'caption','anchor_px':[660,160],'text':'B 方案：利用右侧空当（示意）','semantic':'hypothesis','scenario_ref':'scene:option-B'}]},
 {'claim_id':'claim-metric','status':'PASS','entity_refs':['HOU_11'],'evidence_refs':['derived:gravity-proxy-demo'],
  'allowed_visuals':[{'id':'metric-g','kind':'metric','target':'HOU_11','tone':'space','label':'GRAVITY PROXY','value':0.76,'source_kind':'proxy','format':'decimal'}]},
]
bundle={'schema_version':'overlay_evidence_bundle.v1','run_id':sref['run_id'],'revision':sref['revision'],
        'state_ref':sref,'frame':{'width':W,'height':H},'anchors':anchors,
        'claim_gate':{'state':'PASS','allowed_claim_ids':[c['claim_id'] for c in claims]},'claims':claims}
(out/'evidence_bundle.demo.json').write_text(json.dumps(bundle,ensure_ascii=False,indent=2),encoding='utf8')
directive={'occurrence_id':'illustrative-freeze-01','display_claim_ids':['claim-space','claim-route','claim-metric'],
           'highlight_player_ids':['HOU_11','HOU_05']}
(out/'agent_directive.demo.json').write_text(json.dumps(directive,ensure_ascii=False,indent=2),encoding='utf8')
scene=compile_directive(bundle,directive)
(out/'visual_spec.demo.json').write_text(json.dumps(scene,ensure_ascii=False,indent=2),encoding='utf8')
for phase in ('spatial','highlight','paths','explain'):
    ledger=render_scene(scene,out/'illustrative_court.png',out/f'illustrative_{phase}.svg',out/f'illustrative_{phase}.png',phase)
    (out/f'illustrative_{phase}.ledger.json').write_text(json.dumps(ledger,ensure_ascii=False,indent=2),encoding='utf8')
    print(phase,len(ledger['rendered']),len(ledger['skipped']),ledger['status'])
