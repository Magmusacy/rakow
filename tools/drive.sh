#!/bin/zsh
# tools/drive.sh NAZWA "x,n x,n ..." [vmax]  -> przejazd autopilota z kolizjami
cd ${0:a:h}/..; O=${TMPDIR:-/tmp}/rakow_$1; R=$(python3 tools/route.py ${=2}) || { echo "$1 $R"; exit 1; }
timeout 58 node tools/shot.mjs $O --game --size=800x450 --timeout=35000 --wait=300 --js="window.VMAX=${3:-9};window.TMAX=240;window.NEAR=2.2;window.ROUTE=$R;$(cat tools/drive.js)" > $O.log
python3 - $O.log $1 <<'P'
import sys,json,re
t=open(sys.argv[1]).read();m=re.search(r'^js: (.*)$',t,re.M)
if not m: print(sys.argv[2],t[-500:])
else:
    d=json.loads(m[1]);print(sys.argv[2],'dojechał' if d['done'] else 'NIE',d['t'],'s; utknął',d.get('stuck'),'; uderzenia',len(d['hits']),d['hits'][:8],'; koniec',d['trace'][-1:])
P
