"""Append a constrained8mm through-bore to the isolated active hub draft."""
import sys,json
from pathlib import Path
sys.path.insert(0,r'C:\Users\Lenovo\.codex\skills\solidworks-automation\scripts')
import win32com.client
from sw_connect import open_document,get_com_member,save_document
from sw_part import sketch,sketch_circle,extrude_cut
from sw_sketch_quality import fully_define_sketch,inspect_model_sketches

root=Path(__file__).resolve().parent/'solution_v3'/'cad_parts'
source=root/'WheelHub_V3_D18_L32_BORE_PENDING.SLDPRT'
dest=root/'ActiveWheelHub_V3_OD18_ID8_L32.SLDPRT'
if dest.exists():raise FileExistsError(dest)
sw=win32com.client.Dispatch('SldWorks.Application.34');sw.Visible=True;sw.UserControl=True
model=open_document(sw,str(source),silent=True,raise_on_error=True)
with sketch(model,'Front Plane') as name:
    sketch_circle(model,0,0,.004)
    evidence=fully_define_sketch(model)
cut=extrude_cut(model,name,0,both_directions=True)
if cut is None:raise RuntimeError('Native through-bore failed')
cut.Name='V3_ActiveHub_ThroughBore_D8'
if not get_com_member(model,'ForceRebuild3',False):raise RuntimeError('Bore rebuild failed')
if not save_document(model,str(dest)):raise RuntimeError('Bore save failed')
saved_title=get_com_member(model,'GetTitle');sw.CloseDoc(saved_title)
reopened=open_document(sw,str(dest),read_only=True,silent=True,raise_on_error=True)
quality=inspect_model_sketches(reopened)
sw.CloseDoc(get_com_member(reopened,'GetTitle'))
if quality['status']!='pass':raise RuntimeError('Reopened bore sketch requires review: '+str(quality))
(root/'active_hub_bore_edit.json').write_text(json.dumps(dict(source=str(source),output=str(dest),
    sketch_before_save=evidence,reopened_sketch_quality=quality,
    scope='active drive hubs only; central wheel bearing-seat variant still requires design'),ensure_ascii=False,indent=2),encoding='utf-8')
print('VERIFIED_CONSTRAINED_HUB_BORE',dest)
