#!/bin/sh
# build + review renders:  sh blender/car_run.sh <outdir> <views>
B=/Applications/Blender.app/Contents/MacOS/Blender
R=$(cd "$(dirname "$0")/.." && pwd)
$B -b -P $R/blender/car.py 2>&1 | grep -E "Error|Traceback|File \"|TRIS|SIZE|line [0-9]" 
$B -b -P $R/blender/car_render.py -- "$1" "$2" 2>&1 | grep -E "Error|Traceback|File \""
