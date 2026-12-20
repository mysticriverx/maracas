/* Probe: does LZ4_decompress_safe accept a block violating doc end-of-block rules 2 and 3,
 * depending on dstCapacity? Block: token 0x40 "abcd" offset=4 (match len 4), then token 0x10 "x".
 * Decodes to "abcdabcdx" (9 bytes): last match starts 5 bytes before end (<12), last literals = 1 (<5). */
#include <stdio.h>
#include "lz4.h"
int main(void){
  const char blk[]={0x40,'a','b','c','d',0x04,0x00,0x10,'x'};
  int caps[]={9,10,20,21,22,100};
  for(unsigned i=0;i<sizeof caps/sizeof*caps;i++){ char dst[128];
    int r=LZ4_decompress_safe(blk,dst,sizeof blk,caps[i]);
    printf("dstCapacity=%d ret=%d%s%.*s\n",caps[i],r,r>0?" out=":"",r>0?r:0,dst);}
}
