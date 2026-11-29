"""Read-only visual/basic geometry review of the isolated V2 part drafts."""
from pathlib import Path
import json,sys
sys.path.insert(0,r'C:\Users\Lenovo\.codex\skills\solidworks-automation\scripts')
from sw_connect import open_document,get_com_member
from sw_review import run_review
from PIL import Image
import win32com.client

root=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parent/'solution_v2'
parts=root/'cad_parts'
out=root/'cad_review'
out.mkdir(exist_ok=True)
sw=win32com.client.Dispatch('SldWorks.Application.34')
sw.Visible=True
sw.UserControl=True
results=[]
for file in sorted(parts.glob('*.SLDPRT')):
    if 'BORE_PENDING' in file.name and (parts/'ActiveWheelHub_V3_OD18_ID8_L32.SLDPRT').exists():
        continue
    model=open_document(sw,str(file),read_only=True,silent=True,raise_on_error=True)
    report,path=run_review(model,str(out),basename=file.stem,
        views=['isometric','front','top','right'],expected_outputs=[str(file)])
    results.append(dict(file=file.name,evaluation=report['evaluation'],report=str(path)))
    # Convert exported CAD views for compact delivery, retain BMP QA evidence.
    for bmp in out.glob(file.stem+'_*.bmp'):
        with Image.open(bmp) as im:im.save(bmp.with_suffix('.png'))
    sw.CloseDoc(get_com_member(model,'GetTitle'))
    print('REVIEW',file.name,report['evaluation']['status'],flush=True)
(out/'review_index.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
