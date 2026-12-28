#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p work/detail
extract_region() {
  local pg=$1; local suffix=$2; local x=$3; local y=$4; local width=$5; local height=$6
  pdftoppm -png -singlefile -r 192 -f "$pg" -l "$pg" -x $((2*x)) -y $((2*y)) -W $((2*width)) -H $((2*height)) work/checked.pdf "work/detail/$pg-$suffix"
}
extract_region 8 utility 477 160 737 93
extract_region 10 seats 443 260 406 267
extract_region 11 kind 50 168 380 92
extract_region 12 fields 51 175 825 351
extract_region 13 curve 54 218 533 367
extract_region 13 four 621 220 580 365
extract_region 14 three 406 170 389 327
extract_region 15 grid 170 210 935 74
extract_region 15 update 260 328 366 322
extract_region 16 prob 696 260 463 90
extract_region 16 weights 230 417 806 90
extract_region 16 result 684 522 490 100
extract_region 18 norm 97 190 461 110
extract_region 18 case 144 443 1050 121
extract_region 19 result 79 566 655 100
extract_region 35 combine 105 291 570 64
extract_region 55 plan 805 156 393 423
