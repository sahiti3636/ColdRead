"""Write docs/demo.html: the bytes, each answer's fields, the true fields and the errors, side by side.

Usage: build_demo.py [out.html]   (Linux only). Everything shown comes from saved answers, parsed by the same scorer."""

import html
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from coldread.structure import parse_files
from replay import RESULTS, build, saved_answers

PICK = {"frozen": ["fmt_0009", "fmt_0014"], "varied": ["var_0005", "var_0010", "var_0014", "var_0017"], "part1": ["rep_0014", "new_0001"],
        "wide": ["wide_0051", "wide_0057", "wide_0064"], "real": ["gzip", "ssh_public_key", "au"]}
ARMS = {"lora": "Fine-tuned 7B", "prompt": "7B, prompt only", "prompt_retrieved": "7B, retrieved examples", "script": "Script, full",
        "script_generic": "Script, generic only"}
TITLES = {"frozen": "trained layout", "varied": "unseen layout", "part1": "follow-up", "wide": "wide set", "real": "real format"}


def fields(ksy: str, path: Path) -> list[list] | None:
    """[offset, size, name] of every leaf, or None if the file does not parse."""
    ok, parsed = parse_files(ksy, {"x": path})
    if not ok or parsed["x"] is None:
        return None
    names = {(s, n): p.split("/")[-1].split("[")[0] for p, s, n in parsed["x"]["fields"]}
    return [[o, n, names.get((o, n), "")] for o, n in parsed["x"]["leaves"]]


def main() -> None:
    answers = {(a["arm"], a["format"]): a for a in saved_answers()}
    scores = {(r["arm"], r["format"]): r for r in json.loads((RESULTS / "replay/replay.json").read_text())["rows"]}
    data, root = [], Path(tempfile.mkdtemp())
    for name, wanted in PICK.items():
        built = build(name)
        for f in wanted:
            spec = built[f]
            sample = min(spec["shown"], key=lambda n: len(spec["shown"][n]))
            path = root / f"{f}.bin"
            path.write_bytes(spec["shown"][sample])
            key = [[x["offset"], x["length"], bool(x["is_giveaway"]), bool(x["internally_ambiguous"])] for x in spec.get("corrected", spec["key"])[sample]]
            truth = fields(spec["truth"], path) if spec["truth"] else [[o, n, "rest" if i and g else "signature" if g else ""]
                                                                      for i, (o, n, g, _) in enumerate(key)]
            shown = []
            for arm, label in ARMS.items():
                a = answers.get((arm, f))
                if a:
                    shown.append({"label": label, "f1": round(scores[arm, f]["corrected"], 3), "fields": fields(a["ksy"], path) if not a["truncated"] else None,
                                  "ksy": a["ksy"]})
            data.append({"format": f, "set": TITLES[name], "family": spec["family"], "hex": spec["shown"][sample].hex(), "key": key, "truth": truth,
                         "answers": shown})
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else RESULTS.parent / "docs/demo.html"
    out.write_text(PAGE.replace("@DATA@", payload), encoding="utf-8")
    print(out, len(data), "formats", out.stat().st_size, "bytes", html.escape(""))


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Cold Read: bytes and answers</title>
<style>
:root{--bg:#fff;--ink:#191919;--muted:#626262;--line:#d9d9d9;--a:#dcebfb;--b:#f1f1ee;--bad:#b3261e;--badbg:#fbe3e1;--ok:#17663a}
@media(prefers-color-scheme:dark){:root{--bg:#171717;--ink:#ececec;--muted:#a5a5a5;--line:#3b3b3b;--a:#1f3a57;--b:#2a2a2a;--bad:#ff9a91;--badbg:#4b211e;--ok:#7fd6a2}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif;padding:24px 16px}
main{max-width:1180px;margin:auto}h1{font-size:24px;margin:0 0 4px}p{max-width:72ch;margin:6px 0 14px}label{font-weight:600}
select{font:inherit;padding:6px 8px;background:var(--bg);color:var(--ink);border:1px solid var(--line);border-radius:4px;margin:0 16px 8px 6px;max-width:100%}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr));gap:28px;margin-top:12px}
h2{font-size:16px;margin:0 0 2px}.sub{color:var(--muted);margin:0 0 8px;font-size:14px}
.hex{font:13px/1.9 ui-monospace,Menlo,monospace;overflow-x:auto;white-space:nowrap}.off{color:var(--muted);margin-right:10px}
.x{display:inline-block;padding:0 4px}.f0{background:var(--a)}.f1{background:var(--b)}.s{border-left:2px solid var(--ink)}
.bad{background:var(--badbg);color:var(--bad);text-decoration:underline}.hot{outline:2px solid var(--ink);outline-offset:-2px}
table{border-collapse:collapse;width:100%;margin-top:12px;font-size:14px}td,th{text-align:left;padding:3px 8px 3px 0;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
.no{color:var(--bad)}.yes{color:var(--ok)}pre{font:12.5px/1.5 ui-monospace,Menlo,monospace;overflow-x:auto;border-top:1px solid var(--line);padding-top:8px}
.list{max-height:360px;overflow:auto}
</style></head><body><main>
<h1>Cold Read: bytes and answers</h1>
<p>Each format's smallest file, cut into fields by the answer key and by a saved answer. A vertical bar marks where a field starts. Red bytes belong to a predicted
field that is not in the key. Point at a byte to see its field.</p>
<div><label for="f">Format</label><select id="f"></select><label for="a">Answer</label><select id="a"></select></div>
<div class="cols"><section><h2>Answer key</h2><p class="sub" id="ks"></p><div class="hex" id="kh"></div><div class="list" id="kt"></div></section>
<section><h2 id="an"></h2><p class="sub" id="as"></p><div class="hex" id="ah"></div><div class="list" id="at"></div></section></div>
<details><summary>The answer as written</summary><pre id="ksy"></pre></details>
</main><script id="d" type="application/json">@DATA@</script><script>
const D=JSON.parse(document.getElementById('d').textContent),$=i=>document.getElementById(i);
D.forEach((d,i)=>$('f').add(new Option(`${d.format} (${d.family}, ${d.set})`,i)));
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function hex(el,bytes,fs,good){const at={};fs.forEach((f,i)=>{for(let k=0;k<f[1];k++)at[f[0]+k]=[i,k==0]});let h='';
 for(let r=0;r<bytes.length;r+=16){h+=`<div><span class="off">${r.toString(16).padStart(4,'0')}</span>`;
  for(let i=r;i<Math.min(r+16,bytes.length);i++){const a=at[i];h+=`<span class="x ${a?'f'+a[0]%2:''} ${a&&a[1]?'s':''} ${a&&good&&!good[a[0]]?'bad':''}" data-i="${a?a[0]:-1}" title="${a?esc((fs[a[0]][2]||'field')+', offset '+fs[a[0]][0]+', '+fs[a[0]][1]+' bytes'):'no field'}">${bytes[i]}</span>`}h+='</div>'}
 el.innerHTML=h;el.onmouseover=e=>{const i=e.target.dataset.i;el.querySelectorAll('.x').forEach(x=>x.classList.toggle('hot',i!==undefined&&i>=0&&x.dataset.i===i))};el.onmouseleave=()=>el.querySelectorAll('.hot').forEach(x=>x.classList.remove('hot'))}
function rows(fs,good){return '<table><tr><th>Offset</th><th>Bytes</th><th>Name</th>'+(good?'<th>In the key?</th>':'')+'</tr>'+fs.map((f,i)=>`<tr><td>${f[0]}</td><td>${f[1]}</td><td>${esc(f[2]||'')}</td>${good?`<td class="${good[i]?'yes':'no'}">${good[i]?'yes':'no'}</td>`:''}</tr>`).join('')+'</table>'}
function matches(fs,key){const have=new Set(key.map(k=>k[0]+':'+k[1])),good=fs.map(f=>have.has(f[0]+':'+f[1]));
 key.filter(k=>k[3]).forEach(k=>{const inside=fs.map((f,i)=>i).filter(i=>fs[i][0]>=k[0]&&fs[i][0]+fs[i][1]<=k[0]+k[1]);let p=k[0];for(const i of inside){if(fs[i][0]!=p)return;p+=fs[i][1]}if(p==k[0]+k[1])inside.forEach(i=>good[i]=true)});return good}
function answer(){const d=D[$('f').value],a=d.answers[$('a').value],b=d.hex.match(/../g);$('an').textContent=a.label;$('ksy').textContent=a.ksy;
 if(!a.fields){$('as').textContent='Boundary score 0: the answer does not parse this file.';hex($('ah'),b,[]);$('at').innerHTML='';return}
 const g=matches(a.fields,d.key),hit=g.filter(Boolean).length;$('as').textContent=`Boundary score over all eight files: ${a.f1}. In this file ${hit} of ${a.fields.length} fields are in the key.`;
 hex($('ah'),b,a.fields,g);$('at').innerHTML=rows(a.fields,g)}
function format(){const d=D[$('f').value],b=d.hex.match(/../g);$('ks').textContent=`${b.length} bytes, ${d.truth.length} fields`;hex($('kh'),b,d.truth);$('kt').innerHTML=rows(d.truth);
 const old=$('a').selectedOptions[0]?.text;$('a').innerHTML='';d.answers.forEach((a,i)=>$('a').add(new Option(a.label,i,false,a.label===old)));answer()}
$('f').onchange=format;$('a').onchange=answer;$('f').value=Math.max(0,D.findIndex(d=>d.format==='rep_0014'));format();
</script></body></html>
"""

if __name__ == "__main__":
    main()
