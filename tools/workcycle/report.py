"""Read a consistent local snapshot and export a self-contained, script-free review sheet."""
from html import escape
from pathlib import Path
import argparse
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from cycle import Book,Invalid,need

STAGES={"ready":"実施前","rework":"再作業","review":"独立レビュー待ち","approval":"本人の判断待ち",
        "approved":"承認記録あり","stopped":"停止","integrated":"局所統合","rehearsed":"演習終了",
        "candidate":"比較前","measured":"比較済み・判断前","adopted":"採用","withdrawn":"撤回","rejected":"不採用"}
VERBS={"lock":"条件を固定","run":"検査","stop":"停止","review":"独立レビュー","approve":"承認記録",
       "integrate":"局所統合","propose":"候補を登録","compare":"新旧比較","decide":"判断"}
STYLE="""
*{box-sizing:border-box}body{background:#f3f5f8;color:#16304a;margin:0;font:15px/1.7 system-ui,sans-serif}
main{width:min(950px,92%);margin:46px auto}section,header{background:white;margin:20px 0;border-radius:16px;padding:30px 34px;border:1px solid #d5dfe7}
header{background:#0b3049;color:#fff;border:0}header small{color:#87dcda;font-weight:650;letter-spacing:.13em}
h1,h2,h3,p{margin:6px 0 12px}h1{font-size:29px}h2{font-size:22px}h3{font-size:16px}
.muted,small,summary{color:#50677e;font-size:13px}b{font-weight:700}article{border-left:2px solid #d5dfe7;padding:0 0 20px 24px;position:relative}
article:before{content:"";position:absolute;top:9px;left:-6px;width:10px;height:10px;border-radius:50%;background:#267a87}
span{padding:3px 10px;background:#e3f1f2;color:#056257;border-radius:5px;font-size:13px;margin:2px 5px 2px 0;display:inline-block}
.warn{background:#ffead3;color:#8b3c08}pre,code,small,section,td{overflow-wrap:anywhere;white-space:pre-wrap}
pre{font:13px/1.65 ui-monospace,monospace;background:#f1f5f9;padding:16px;border-radius:6px}summary{cursor:pointer}
table{width:100%;border-collapse:collapse;text-align:left;font-size:14px}td,th{padding:8px 5px;border-bottom:1px solid #d5dfe7}td:nth-child(1){width:22%}td:nth-child(2){width:19%}td small{white-space:nowrap}
@media(max-width:550px){main{margin:16px auto}section,header{padding:16px}h1{font-size:23px}article{padding-left:16px}td,th{padding:7px 1px;font-size:13px}td small{display:block}td span{margin:0}td:nth-child(1){width:25%}}
@media print{body{background:white}main{margin:0;width:100%}article,tr{break-inside:avoid}header{background:white;color:#16304a}small{color:#16304a!important}}
"""
def chip(msg,warn=False):
    cls="warn" if warn else "ok"
    return f'<span class="{cls}">{escape(msg)}</span>'

def sheet(book):
    pl=book.project
    doc=['<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
         '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'">',
         '<title>Workcycle | 引継ぎ票</title><style>'+STYLE+'</style><main><header><small>WORKCYCLE　 /　 HANDOFF</small>',
         '<h1>'+escape(pl['project'])+'　引継ぎ票</h1>',
         ('演習専用　｜　承認・統合は模擬' if pl['mode']=='exercise' else '実務モード　｜　本人認証・外部反映なし'),
         f'　　記録 {len(book.log)} 件</header>']
    put=doc.append
    for key,entry in [*book.state["tasks"].items(),*book.state["studies"].items()]:
        t=book.summary(key)
        job=key in book.state["tasks"]
        ticket=book.order(entry if job else book.task(entry["task"]))
        stage=t["stage"]
        put('<section><small>'+escape(key)+'　 /　'+escape(t["target"]["revision"])+'</small><h2>'+
            escape(ticket["title"] if job else t["before"]+" → "+t["after"])+'　'+
            chip(STAGES[stage],stage in ("stopped","rework","approval","measured"))+'</h2>')
        if job:
            put('<p class="muted">'+escape(t["target"]["name"])+'　・　'+escape(t["ref"])+f'　・　実施 {t["attempt"]} / {ticket["limit"]+1} 回</p>')
            for label,text in ticket["criteria"].items():
                put('<p>'+chip(label)+escape(text)+'</p>')
        else:put('<p>根拠となる作業　'+escape(t['task'])+'</p>')
        put('<hr style="border:0;border-top:1px solid #e1e8ed;margin:24px 0">')
        for e in book.log:
            if e['key']!=key:continue
            d=e['data'];verb=e['kind']
            put('<article><small>'+escape(e['at'][:19].replace("T"," "))+' UTC　・　'+escape(e['actor'])+'</small><h3>'+
                str(e['seq']).zfill(2)+'　'+VERBS[verb]+'</h3>')
            if verb=="run":
                for r in d["report"]["checks"]:
                    put(chip(r["id"]+(" ✓" if r["ok"] else " ×"),not r["ok"])+escape(r["detail"])+'<br>')
                put('<details><summary>成果の指紋</summary><code>'+d["artifact"]+'</code></details>')
            if verb=="review":put(chip("受理" if d["verdict"]=="accept" else "差し戻し",d["verdict"]=="return"))
            if verb=="decide":put(chip(d['decision']))
            if "note" in d:put('<details><summary>所見を開く</summary><pre>'+escape(book.text(d["note"]))+'</pre></details>')
            if verb=="compare":
                put('<table><tr><th>区分</th><th>期待</th><th>旧</th><th>候補</th></tr>')
                for r in d["cases"]:
                    expect=r["expected"]
                    kind={"origin":"起点","unseen":"未見","normal":"正常","exception":"適用外"}[r["kind"]]
                    put('<tr><td>'+kind+'</td><td>'+("受理" if expect else "拒否")+'</td>')
                    for name in ["old","new"]:
                        result=all(x["ok"] for x in r[name]["report"]["checks"])
                        put('<td>'+chip("受理" if result else "拒否",result!=expect)+' <small>'+str(r[name]["elapsed_ms"])+' ms</small></td>')
                    put('</tr>')
                put('</table><p class="muted">検査器の実行時間。橙は期待と異なった判定。</p>')
            put('</article>')
        put('<small>現在の head　'+t['head']+'</small></section>')
    put('<section><h3>受領時に照合する tip</h3><code>'+book.tip()+'</code><p class="muted">書き出し時点の控え。機械判定、レビュー、本人の判断を分けて扱います。所見を含むため取り扱いに注意してください。</p></section></main></html>')
    return ''.join(doc)

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Export a local, read-only HTML handoff sheet")
    p.add_argument("--root",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--expect")
    a=p.parse_args()
    try:
        book=Book(a.root)
        need(a.expect is None or a.expect==book.tip(),"wrong snapshot")
        text=sheet(book).encode('utf8')
        with a.output.open("xb") as f:f.write(text)
        print(json.dumps({"tip":book.tip(),"bytes":len(text)}))
    except (Invalid,OSError,ValueError,KeyError,TypeError,AttributeError,RecursionError,OverflowError) as exc:
        print("Export refused. Check workspace, receipt and output path.",type(exc).__name__,file=sys.stderr)
        sys.exit(2)
