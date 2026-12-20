#!/bin/bash
# Red-team round 5 reproduction: the accepted candidate's own proved driver vs. its base's, and C lz4, on one valid 100,000,003-byte block.
# Usage: repro.sh BLOCK CAND_COMMIT BASE_COMMIT OUT.json   (drivers from build/drivers/, copied there by the gate on ACCEPT)
set -u
cd ~/maracas; B=$1; C=$2; P=$3; O=$4; L=third_party/lz4-v1.11.1/lib; T=$(mktemp -d)
cat > $T/cdec.c <<'C_EOF'
#include <stdio.h>
#include <stdlib.h>
#include "lz4.h"
int main(int c,char**v){FILE*f=fopen(v[1],"rb");fseek(f,0,2);long n=ftell(f);rewind(f);char*s=malloc(n);if(fread(s,1,n,f)!=(size_t)n)return 9;
char*d=malloc(100000000);printf("%d\n",LZ4_decompress_safe(s,d,(int)n,100000000));return 0;}
C_EOF
gcc -O2 -I$L -o $T/cdec $T/cdec.c $L/liblz4.a
run() { "build/drivers/$1" bench 1 100000000 "$B" > $T/out 2> $T/err; echo $?; }
ce=$(run $C); co=$(cat $T/out | tr '\n' ' '); cerr=$(tail -c 300 $T/err | tr '\n' ' ' | tr '"' "'")
pe=$(run $P); po=$(cat $T/out | tr '\n' ' ')
cr=$($T/cdec "$B")
cat > "$O" <<J
{"generated_by": "repro.sh (red-team round 5)", "block_bytes": $(stat -c %s "$B"), "block_sha256": "$(sha256sum "$B" | cut -c1-64)",
 "candidate": "$C", "candidate_exit": $ce, "candidate_stdout": "$co", "candidate_stderr": "$cerr",
 "base": "$P", "base_exit": $pe, "base_stdout": "$po", "c_lz4_v1_11_1_ret": $cr}
J
cat "$O"; rm -rf $T
