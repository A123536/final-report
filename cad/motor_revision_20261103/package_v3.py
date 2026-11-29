"""Package the reviewable V3 calculations and8 dimensional drafts, with hashes."""
from pathlib import Path
import hashlib,json,zipfile

base=Path(__file__).resolve().parent
root=base/'solution_v3'
notice=root/'00_交付状态.txt'
notice.write_text('V3牵引修正：计算参数、验证结果及8种局部CAD尺寸草稿。\n'
    '完整118组件装配尚未修改。齿轮仍为包络，弹簧簧腿、导向、舱体内腔及完整制造验收未完成。\n'
    '不是可直接加工和组装的整机交付。请先阅读README.md中的条件和未完成项。\n'
    '用户确认电机：额定3kg.cm，单台158g。最终方案45T/45T、165mm支臂。\n',encoding='utf-8')
files=[]
for file in sorted(root.rglob('*')):
    if not file.is_file() or file.suffix.lower() in ('.bmp','.zip'):continue
    if file.name=='delivery_manifest.json' or file.name.startswith('~$'):continue
    if 'BORE_PENDING' in file.name:continue
    files.append(file)
assert len([p for p in files if p.suffix.upper()=='.SLDPRT'])==8
manifest=dict(status='calculation_and_dimensional_drafts_only',native_assembly_included=False,
    native_part_count=8,files=[dict(path=str(p.relative_to(root)).replace('\\','/'),
        bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in files])
mf=root/'delivery_manifest.json';mf.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
files.append(mf)
archive=base/'V型机器人_V3_牵引修正与局部CAD草稿.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for p in files:z.write(p,str(Path('V3_牵引修正与局部CAD草稿')/p.relative_to(root)))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert len([n for n in z.namelist() if n.upper().endswith('.SLDPRT')])==8
    for entry in manifest['files']:
        payload=z.read('V3_牵引修正与局部CAD草稿/'+entry['path'])
        assert hashlib.sha256(payload).hexdigest()==entry['sha256']
result=dict(archive=str(archive),bytes=archive.stat().st_size,sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
    file_count=len(files),native_parts=8,zip_crc_and_payload_hashes_verified=True)
(base/'v3_delivery_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
