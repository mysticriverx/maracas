#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "lz4.h"
int main(int argc,char**argv){
  char in[64]; memset(in,'A',sizeof in);
  char comp[128]; int c=LZ4_compress_default(in,comp,64,128);
  char *dst=malloc(64);
  int which=atoi(argv[1]);
  int r = which==0 ? LZ4_decompress_safe(comp,dst,c,-1)
                   : LZ4_decompress_safe_partial(comp,dst,c,64,-1);
  printf("which=%d csize=%d ret=%d\n",which,c,r); fflush(stdout); free(dst); return 0;}
